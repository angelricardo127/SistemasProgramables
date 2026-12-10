/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   motion.h
 * Objetivo:  Ejecución determinística de segmentos STEP/DIR y rampas de movimiento articular.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#ifndef MARC5_MOTION_H
#define MARC5_MOTION_H

#include <stdbool.h>
#include <stdint.h>

#define M5_AXES 4
#define M5_JOINTS 6
#define M5_TICK_US 20
#define M5_MAX_SEGMENTS 4096
#define M5_MAX_PROGRAM_SEGMENTS 16384
#define M5_MIN_TICKS 250
#define M5_MAX_TICKS 1250
#define M5_PULSES_PER_REV 80000
#define M5_STEPS_PER_MOTOR_REV (200U * 16U)
#define M5_MOTOR_RPM 150U
#define M5_MAX_HZ (M5_STEPS_PER_MOTOR_REV * M5_MOTOR_RPM / 60U)
// Margen para el jitter del ISR. El límite nominal lo valida el plan.
#define M5_MIN_STEP_US (1000000U / M5_MAX_HZ - 10U)
#define M5_SERVO_MAX_US_PER_S 250U
#define M5_HIGH_US 10
#define M5_DIR_SETUP_US 20
#define M5_START_US 100
#define M5_LATE_LIMIT_US 1000
#define M5_WATCHDOG_MS 1000
#define M5_SERVO_GAP_MS 600
#define M5_NEVER UINT32_MAX
// Bits de DIR que se invierten respecto al sentido articular: J0 y J1.
#define M5_DIR_INVERT_MASK 0x03U
#define M5_DIR_POSITIVE(axis) (1U ^ ((M5_DIR_INVERT_MASK >> (axis)) & 1U))

extern const int32_t m5_home[M5_JOINTS];
extern const int32_t m5_lower[M5_JOINTS];
extern const int32_t m5_upper[M5_JOINTS];
extern const uint8_t m5_dir_positive[M5_AXES];

typedef struct {
    uint32_t ticks_steps01;
    uint32_t steps23_servo;
} m5_segment;

typedef struct {
    m5_segment *segments;
    int32_t raw[M5_JOINTS];
    uint32_t tid;
    uint16_t count;
    uint16_t loaded;
    int8_t servo_axis;
    bool committed;
} m5_plan;

typedef enum {
    M5_OK, M5_INDEX, M5_RANGE, M5_PERIOD, M5_RATE, M5_SERVO_PAIR, M5_SERVO_RATE
} m5_error;

typedef enum {
    M5_RUNNING, M5_DONE, M5_STOP, M5_TIMEOUT, M5_TIMING, M5_COUNTER, M5_PWM, M5_HARDWARE
} m5_result;

typedef struct {
    uint8_t rise, fall, direction, positive;
} m5_edges;

typedef struct {
    uint32_t rise_at, fall_at, last_rise;
    uint16_t count, issued;
    int8_t sign;
} m5_axis;

typedef struct {
    const m5_segment *segments;
    m5_axis axis[M5_AXES];
    int32_t position[M5_AXES];
    uint32_t emitted[M5_AXES];
    uint32_t next_us, row_start, row_end, progress_us, ticks, peak_late_us;
    uint16_t count, segment, servo_us;
    m5_result result;
} m5_motion;

void m5_plan_begin(m5_plan *plan, uint32_t tid, uint16_t count, const int32_t raw[M5_JOINTS]);
m5_error m5_plan_append(m5_plan *plan, uint16_t index, uint16_t ticks, const int32_t raw[M5_JOINTS]);
void m5_motion_begin(m5_motion *motion, const m5_plan *plan, const int32_t raw[M5_JOINTS]);
m5_edges m5_motion_event(m5_motion *motion, uint32_t now_us, m5_result stop);
void m5_motion_edges_written(m5_motion *motion, uint8_t rises, uint32_t actual_us);

#endif
