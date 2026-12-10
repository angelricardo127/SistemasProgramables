/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   motion.c
 * Objetivo:  Ejecución determinística de segmentos STEP/DIR y rampas de movimiento articular.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#include "motion.h"
#include <string.h>

#ifdef ESP_PLATFORM
#include "esp_attr.h"
#define M5_IRAM IRAM_ATTR
#else
#define M5_IRAM
#endif

const int32_t m5_home[M5_JOINTS] = {0, 0, 0, 0, 1500, 2167};
const int32_t m5_lower[M5_JOINTS] = {-40000, -26667, -33333, -20000, 500, 1500};
const int32_t m5_upper[M5_JOINTS] = {40000, 26667, 33333, 20000, 2500, 2167};
const uint8_t m5_dir_positive[M5_AXES] = {
    M5_DIR_POSITIVE(0), M5_DIR_POSITIVE(1), M5_DIR_POSITIVE(2), M5_DIR_POSITIVE(3)
};
// 10 bits para el intervalo y 9 para cada incremento. El PWM conserva
// sus microsegundos absolutos en la parte alta de la segunda palabra.
#define STEP_BITS 9U
#define STEP_BIAS 256
#define STEP_MASK 511U
#define TICKS_BITS 10U
#define TICKS_MASK 1023U
#define SERVO_SHIFT (2U * STEP_BITS)
_Static_assert(sizeof(m5_segment) == 8, "segmento compacto");
_Static_assert(M5_MAX_TICKS - M5_MIN_TICKS <= TICKS_MASK, "intervalo codificable");
_Static_assert(M5_MAX_PROGRAM_SEGMENTS < UINT16_MAX, "índice del programa");
_Static_assert((uint64_t)M5_MAX_PROGRAM_SEGMENTS * M5_MAX_TICKS * M5_TICK_US + M5_START_US < UINT32_MAX,
               "duración del temporizador");
_Static_assert(M5_MAX_HZ * (M5_MAX_TICKS * M5_TICK_US) / 1000000U < STEP_BIAS,
               "incremento de paso codificable");

static inline uint16_t M5_IRAM segment_ticks(const m5_segment *row)
{
    return (uint16_t)((row->ticks_steps01 & TICKS_MASK) + M5_MIN_TICKS);
}

void m5_plan_begin(m5_plan *p, uint32_t tid, uint16_t count, const int32_t raw[M5_JOINTS])
{
    p->tid = tid;
    p->count = count;
    p->loaded = 0;
    p->committed = false;
    p->servo_axis = -1;
    memcpy(p->raw, raw, sizeof(p->raw));
}

m5_error m5_plan_append(m5_plan *p, uint16_t index, uint16_t ticks, const int32_t raw[M5_JOINTS])
{
    if (p->committed || index != p->loaded || index >= p->count || index >= M5_MAX_PROGRAM_SEGMENTS) {
        return M5_INDEX;
    }
    if (ticks < M5_MIN_TICKS || ticks > M5_MAX_TICKS) {
        return M5_PERIOD;
    }
    const uint32_t us = (uint32_t)ticks * M5_TICK_US;
    uint32_t step[M5_AXES];
    uint32_t servo_us = 0;
    int8_t servo = p->servo_axis;
    for (int i = 0; i < M5_JOINTS; ++i) {
        if (raw[i] < m5_lower[i] || raw[i] > m5_upper[i]) {
            return M5_RANGE;
        }
        const int delta = raw[i] - p->raw[i];
        const uint32_t size = (uint32_t)(delta < 0 ? -delta : delta);
        if (i < M5_AXES) {
            if (size > us * M5_MAX_HZ / 1000000U) {
                return M5_RATE;
            }
            step[i] = (uint32_t)(delta + STEP_BIAS);
        } else if (size) {
            if (servo >= 0 && servo != i - M5_AXES) {
                return M5_SERVO_PAIR;
            }
            if ((size - 1) * 1000000U > M5_SERVO_MAX_US_PER_S * us) {
                return M5_SERVO_RATE;
            }
            servo = (int8_t)(i - M5_AXES);
            servo_us = (uint32_t)raw[i];
        }
    }
    p->segments[p->loaded++] = (m5_segment){
        .ticks_steps01 = (uint32_t)(ticks - M5_MIN_TICKS) | (step[0] << TICKS_BITS) |
                         (step[1] << (TICKS_BITS + STEP_BITS)),
        .steps23_servo = step[2] | (step[3] << STEP_BITS) | (servo_us << SERVO_SHIFT)
    };
    p->servo_axis = servo;
    memcpy(p->raw, raw, sizeof(p->raw));
    return M5_OK;
}

void m5_motion_begin(m5_motion *m, const m5_plan *p, const int32_t raw[M5_JOINTS])
{
    memset(m, 0, sizeof(*m));
    m->segments = p->segments;
    m->count = p->count;
    m->next_us = m->row_end = M5_START_US;
    for (int i = 0; i < M5_AXES; ++i) {
        m->position[i] = raw[i];
        m->axis[i].rise_at = m->axis[i].fall_at = M5_NEVER;
    }
}

static uint32_t M5_IRAM next_rise(const m5_motion *m, const m5_axis *a)
{
    // La mitad del intervalo queda a ambos lados del tren. Al cambiar
    // de nudo se conserva la fase temporal de cada eje por separado.
    return m->row_start + (2U * a->issued + 1U) * (m->row_end - m->row_start) / (2U * a->count);
}

static void M5_IRAM enter_row(m5_motion *m, uint32_t now, m5_edges *e)
{
    const m5_segment *row = &m->segments[m->segment];
    m->row_start = m->row_end;
    m->row_end = m->row_start + (uint32_t)segment_ticks(row) * M5_TICK_US;
    const uint32_t pasos01 = row->ticks_steps01 >> TICKS_BITS;
    const uint32_t pasos23 = row->steps23_servo;
    for (int i = 0; i < M5_AXES; ++i) {
        m5_axis *a = &m->axis[i];
        const uint32_t par = i < 2 ? pasos01 : pasos23;
        const int delta = (int)((par >> (STEP_BITS * (unsigned)(i & 1))) & STEP_MASK) - STEP_BIAS;
        a->count = (uint16_t)(delta < 0 ? -delta : delta);
        a->issued = 0;
        if (delta) {
            const int8_t sign = delta > 0 ? 1 : -1;
            const uint8_t mask = (uint8_t)(1U << i);
            a->rise_at = next_rise(m, a);
            if (a->sign != sign) {
                e->direction |= mask;
                if (sign > 0) {
                    e->positive |= mask;
                }
                if (a->rise_at < now + M5_DIR_SETUP_US + 5) {
                    a->rise_at = now + M5_DIR_SETUP_US + 5;
                }
                a->sign = sign;
            }
            if (m->emitted[i] && a->rise_at < a->last_rise + M5_MIN_STEP_US) {
                a->rise_at = a->last_rise + M5_MIN_STEP_US;
            }
        }
    }
}

static m5_edges M5_IRAM finish(m5_motion *m, m5_result result)
{
    m->result = result;
    m->next_us = M5_NEVER;
    return (m5_edges){.fall = 0x0f};
}

m5_edges M5_IRAM m5_motion_event(m5_motion *m, uint32_t now, m5_result stop)
{
    m5_edges e = {0};
    if (m->result != M5_RUNNING) {
        return e;
    }
    if (stop != M5_RUNNING) {
        return finish(m, stop);
    }
    if (now < m->next_us) {
        return e;
    }
    if (now - m->next_us > M5_LATE_LIMIT_US) {
        m->peak_late_us = now - m->next_us;
        return finish(m, M5_TIMING);
    }

    // Verifica el grupo completo antes de contabilizar cualquier flanco.
    for (int i = 0; i < M5_AXES; ++i) {
        const m5_axis *a = &m->axis[i];
        if (a->rise_at <= now) {
            const uint32_t late = now - next_rise(m, a);
            if (late > m->peak_late_us) m->peak_late_us = late;
            if (late > M5_LATE_LIMIT_US) return finish(m, M5_TIMING);
        }
    }
    uint32_t next = M5_NEVER;
    for (int i = 0; i < M5_AXES; ++i) {
        m5_axis *a = &m->axis[i];
        const uint8_t bit = (uint8_t)(1U << i);
        if (a->fall_at <= now) {
            e.fall |= bit;
            a->fall_at = M5_NEVER;
            if (a->rise_at <= now) a->rise_at = now + M5_HIGH_US;
        }
        if (a->rise_at <= now) {
            e.rise |= bit;
            a->fall_at = now + M5_HIGH_US;
            a->issued++;
            m->position[i] += a->sign;
            m->emitted[i]++;
            a->rise_at = a->issued < a->count ? next_rise(m, a) : M5_NEVER;
        }
        if (a->rise_at < next) next = a->rise_at;
        if (a->fall_at < next) next = a->fall_at;
    }

    if (now >= m->row_end && next == M5_NEVER) {
        if (m->row_end != M5_START_US) {
            const m5_segment *row = &m->segments[m->segment];
            const uint16_t servo = (uint16_t)(row->steps23_servo >> SERVO_SHIFT);
            if (servo) m->servo_us = servo;
            m->ticks += segment_ticks(row);
            m->segment++;
        }
        if (m->segment == m->count) {
            m->progress_us = m->ticks * M5_TICK_US;
            return finish(m, M5_DONE);
        }
        enter_row(m, now, &e);
        next = m->row_end;
        for (int i = 0; i < M5_AXES; ++i) {
            if (m->axis[i].rise_at < next) next = m->axis[i].rise_at;
        }
    } else if (now < m->row_end && m->row_end < next) {
        next = m->row_end;
    }
    const uint32_t nominal_end = m->row_end - M5_START_US;
    const uint32_t elapsed = now - M5_START_US;
    m->progress_us = elapsed < nominal_end ? elapsed : nominal_end;
    m->next_us = next;
    return e;
}

void M5_IRAM m5_motion_edges_written(m5_motion *m, uint8_t rises, uint32_t actual)
{
    for (int i = 0; i < M5_AXES; ++i) {
        if (!(rises & (1U << i))) continue;
        m5_axis *a = &m->axis[i];
        a->last_rise = actual;
        a->fall_at = actual + M5_HIGH_US;
        if (a->rise_at != M5_NEVER && a->rise_at < actual + M5_MIN_STEP_US) {
            a->rise_at = actual + M5_MIN_STEP_US;
        }
    }
    // El reloj de cada flanco alto se toma después de escribir el GPIO.
    if (rises) {
        uint32_t next = m->row_end > actual ? m->row_end : M5_NEVER;
        for (int i = 0; i < M5_AXES; ++i) {
            if (m->axis[i].fall_at < next) next = m->axis[i].fall_at;
            if (m->axis[i].rise_at < next) next = m->axis[i].rise_at;
        }
        m->next_us = next;
    }
}
