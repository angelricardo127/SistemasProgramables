/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   board.c
 * Objetivo:  Configuración de pines GPIO, temporizador GPTimer, módulo LEDC (PWM) y periférico PCNT.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#include "board.h"
#include "driver/gpio.h"
#include "driver/gptimer.h"
#include "driver/ledc.h"
#include "driver/pulse_cnt.h"
#include "esp_attr.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "soc/gpio_reg.h"
#include "soc/soc.h"
#include <string.h>

#if CONFIG_FREERTOS_UNICORE
#error El MARC-5 necesita un ESP32 clasico con FreeRTOS en dos nucleos.
#endif

#define ENABLE_GPIO GPIO_NUM_23
#define STEP_LOW_BANK ((1U << 26) | (1U << 14) | (1U << 19))
#define STEP_HIGH_BANK (1U << (33 - 32))
#define COUNT_LIMIT 30000
#define TIMER_PROGRESS_MS 50
#define COPY_WORDS (sizeof(m5_state) / sizeof(uint32_t))

static const gpio_num_t step_gpio[M5_AXES] = {33, 26, 14, 19};
static const gpio_num_t dir_gpio[M5_AXES] = {25, 27, 32, 18};
static const gpio_num_t servo_gpio[2] = {21, 22};

typedef struct {
    m5_command command;
    const m5_plan *plan;
} control_request;

typedef struct {
    int32_t position[M5_AXES];
    uint32_t emitted[M5_AXES];
    uint32_t observed_us, segment, servo_us;
    m5_result result;
} motion_view;

static QueueHandle_t commands, replies;
static gptimer_handle_t timer;
static pcnt_unit_handle_t counters[M5_AXES];

// El ISR y la tarea de movimiento son los únicos que acceden al ejecutor.
static m5_motion motion;
static uint32_t isr_revision, isr_clock_us, requested_stop;
static uint32_t last_ping_ms;
static m5_state state;
static uint32_t published[COPY_WORDS], published_revision;
static uint32_t writer_revision;
static const m5_plan *waiting_plan;
static uint32_t due_ms, last_servo_ms, last_timer_ms, checked_revision;
static int8_t last_servo = -1, servo_axis;
static bool timer_running;
static int mismatch_axis = -1;
static int32_t mismatch_delta;

static uint32_t milliseconds(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static void publish(void)
{
    uint32_t copy[COPY_WORDS];
    memcpy(copy, &state, sizeof(copy));
    __atomic_store_n(&published_revision, ++writer_revision, __ATOMIC_SEQ_CST);
    for (size_t i = 0; i < COPY_WORDS; ++i) {
        __atomic_store_n(&published[i], copy[i], __ATOMIC_RELAXED);
    }
    __atomic_store_n(&published_revision, ++writer_revision, __ATOMIC_RELEASE);
}

void m5_board_snapshot(m5_state *out)
{
    uint32_t copy[COPY_WORDS];
    for (;;) {
        const uint32_t revision = __atomic_load_n(&published_revision, __ATOMIC_ACQUIRE);
        if (revision & 1U) continue;
        for (size_t i = 0; i < COPY_WORDS; ++i) {
            copy[i] = __atomic_load_n(&published[i], __ATOMIC_RELAXED);
        }
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        if (revision == __atomic_load_n(&published_revision, __ATOMIC_RELAXED)) {
            memcpy(out, copy, sizeof(copy));
            return;
        }
    }
}

void m5_board_ping(void)
{
    __atomic_store_n(&last_ping_ms, milliseconds(), __ATOMIC_RELEASE);
}

static void IRAM_ATTR step_outputs(uint8_t mask, bool high)
{
    const uint32_t bank0 = ((mask & 2U) ? 1U << 26 : 0) |
                           ((mask & 4U) ? 1U << 14 : 0) |
                           ((mask & 8U) ? 1U << 19 : 0);
    REG_WRITE(high ? GPIO_OUT_W1TS_REG : GPIO_OUT_W1TC_REG, bank0);
    REG_WRITE(high ? GPIO_OUT1_W1TS_REG : GPIO_OUT1_W1TC_REG,
              (mask & 1U) ? STEP_HIGH_BANK : 0);
}

static void IRAM_ATTR dir_outputs(uint8_t changed, uint8_t positive)
{
    const uint8_t high = (uint8_t)((positive ^ M5_DIR_INVERT_MASK) & changed);
    const uint8_t low = (uint8_t)(changed & ~high);
    REG_WRITE(GPIO_OUT_W1TS_REG,
        ((high & 1U) ? 1U << 25 : 0) | ((high & 2U) ? 1U << 27 : 0) |
        ((high & 8U) ? 1U << 18 : 0));
    REG_WRITE(GPIO_OUT_W1TC_REG,
        ((low & 1U) ? 1U << 25 : 0) | ((low & 2U) ? 1U << 27 : 0) |
        ((low & 8U) ? 1U << 18 : 0));
    REG_WRITE(GPIO_OUT1_W1TS_REG, (high & 4U) ? 1U : 0);
    REG_WRITE(GPIO_OUT1_W1TC_REG, (low & 4U) ? 1U : 0);
}

static bool IRAM_ATTR timer_alarm(gptimer_handle_t handle,
                                 const gptimer_alarm_event_data_t *event, void *arg)
{
    (void)arg;
    const uint32_t revision = __atomic_load_n(&isr_revision, __ATOMIC_RELAXED);
    __atomic_store_n(&isr_revision, revision + 1U, __ATOMIC_SEQ_CST);
    uint64_t now = event->count_value;
    gptimer_get_raw_count(handle, &now);
    const m5_result stop = __atomic_load_n(&requested_stop, __ATOMIC_ACQUIRE);
    const m5_edges edges = m5_motion_event(&motion, (uint32_t)now, stop);
    if (edges.fall) step_outputs(edges.fall, false);
    if (edges.direction) dir_outputs(edges.direction, edges.positive);
    if (edges.rise) {
        step_outputs(edges.rise, true);
        gptimer_get_raw_count(handle, &now);
        m5_motion_edges_written(&motion, edges.rise, (uint32_t)now);
    }
    if (motion.next_us != M5_NEVER) {
        gptimer_get_raw_count(handle, &now);
        const uint64_t earliest = now + 10U;
        const gptimer_alarm_config_t alarm = {
            .alarm_count = motion.next_us > earliest ? motion.next_us : earliest,
        };
        if (gptimer_set_alarm_action(handle, &alarm) != ESP_OK) {
            step_outputs(0x0f, false);
            motion.result = M5_HARDWARE;
            motion.next_us = M5_NEVER;
        }
    }
    isr_clock_us = (uint32_t)now;
    __atomic_store_n(&isr_revision, revision + 2U, __ATOMIC_RELEASE);
    return false;
}

static bool servo_write(int axis, uint32_t pulse)
{
    const uint32_t duty = (pulse * (1U << 16) + 10000U) / 20000U;
    // Sólo la tarea de movimiento escribe estos canales.
    const ledc_channel_t channel = (ledc_channel_t)axis;
    if (ledc_set_duty(LEDC_LOW_SPEED_MODE, channel, duty) != ESP_OK ||
        ledc_update_duty(LEDC_LOW_SPEED_MODE, channel) != ESP_OK) {
        return false;
    }
    state.raw[M5_AXES + axis] = (int32_t)pulse;
    last_servo = (int8_t)axis;
    last_servo_ms = milliseconds();
    return true;
}

static void hardware_init(void)
{
    gpio_set_level(ENABLE_GPIO, 1);
    ESP_ERROR_CHECK(gpio_set_direction(ENABLE_GPIO, GPIO_MODE_OUTPUT));
    for (int i = 0; i < M5_AXES; ++i) {
        gpio_set_level(dir_gpio[i], m5_dir_positive[i]);
        ESP_ERROR_CHECK(gpio_set_direction(dir_gpio[i], GPIO_MODE_OUTPUT));
        gpio_set_level(step_gpio[i], 0);
        const pcnt_unit_config_t unit = {
            .low_limit = -COUNT_LIMIT, .high_limit = COUNT_LIMIT, .flags.accum_count = true,
        };
        const pcnt_chan_config_t channel_config = {
            .edge_gpio_num = step_gpio[i], .level_gpio_num = -1,
        };
        pcnt_channel_handle_t channel;
        ESP_ERROR_CHECK(pcnt_new_unit(&unit, &counters[i]));
        ESP_ERROR_CHECK(pcnt_new_channel(counters[i], &channel_config, &channel));
        ESP_ERROR_CHECK(pcnt_channel_set_edge_action(channel, PCNT_CHANNEL_EDGE_ACTION_INCREASE,
                                                   PCNT_CHANNEL_EDGE_ACTION_HOLD));
        ESP_ERROR_CHECK(pcnt_unit_add_watch_point(counters[i], COUNT_LIMIT));
        ESP_ERROR_CHECK(pcnt_unit_add_watch_point(counters[i], -COUNT_LIMIT));
        ESP_ERROR_CHECK(gpio_set_direction(step_gpio[i], GPIO_MODE_INPUT_OUTPUT));
        ESP_ERROR_CHECK(pcnt_unit_enable(counters[i]));
        ESP_ERROR_CHECK(pcnt_unit_clear_count(counters[i]));
        ESP_ERROR_CHECK(pcnt_unit_start(counters[i]));
    }

    const ledc_timer_config_t pwm = {
        .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_16_BIT,
        .timer_num = LEDC_TIMER_0, .freq_hz = 50, .clk_cfg = LEDC_USE_APB_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&pwm));
    for (int i = 0; i < 2; ++i) {
        const ledc_channel_config_t channel = {
            .gpio_num = servo_gpio[i], .speed_mode = LEDC_LOW_SPEED_MODE,
            .channel = (ledc_channel_t)i, .timer_sel = LEDC_TIMER_0, .duty = 0,
        };
        ESP_ERROR_CHECK(ledc_channel_config(&channel));
    }

    const gptimer_config_t config = {
        .clk_src = GPTIMER_CLK_SRC_APB, .direction = GPTIMER_COUNT_UP,
        .resolution_hz = 1000000, .intr_priority = 3,
    };
    const gptimer_event_callbacks_t callback = {.on_alarm = timer_alarm};
    ESP_ERROR_CHECK(gptimer_new_timer(&config, &timer));
    // El driver asigna la interrupción aquí, desde la tarea fijada al núcleo 1.
    ESP_ERROR_CHECK(gptimer_register_event_callbacks(timer, &callback, NULL));
    ESP_ERROR_CHECK(gptimer_enable(timer));
}

static void end_motion(m5_result result)
{
    __atomic_store_n(&requested_stop, result, __ATOMIC_RELEASE);
    if (timer_running) {
        gptimer_stop(timer);
        timer_running = false;
        state.elapsed_us = isr_clock_us > M5_START_US ? isr_clock_us - M5_START_US : 0;
        state.peak_late_us = motion.peak_late_us;
        state.segment = motion.segment;
        state.ticks = motion.progress_us / M5_TICK_US;
        memcpy(state.raw, motion.position, sizeof(motion.position));
    }
    step_outputs(0x0f, false);
    waiting_plan = NULL;
    state.moving = state.homing = 0;
    state.finished = result == M5_DONE;
    if (result != M5_DONE) {
        state.homed = 0;
        if (result != M5_STOP) state.fault = result;
    }
}

static bool start_timer(const m5_plan *plan)
{
    for (int i = 0; i < M5_AXES; ++i) {
        if (pcnt_unit_clear_count(counters[i]) != ESP_OK) return false;
    }
    mismatch_axis = -1;
    isr_clock_us = 0;
    m5_motion_begin(&motion, plan, state.raw);
    const gptimer_alarm_config_t alarm = {.alarm_count = motion.next_us};
    __atomic_store_n(&requested_stop, M5_RUNNING, __ATOMIC_RELEASE);
    if (gptimer_set_raw_count(timer, 0) != ESP_OK ||
        gptimer_set_alarm_action(timer, &alarm) != ESP_OK || gptimer_start(timer) != ESP_OK) {
        return false;
    }
    timer_running = true;
    last_timer_ms = milliseconds();
    checked_revision = __atomic_load_n(&isr_revision, __ATOMIC_ACQUIRE);
    return true;
}

static bool view_motion(motion_view *view, int measured[M5_AXES])
{
    // Lectura consistente sin detener el temporizador ni usar un lock del USB.
    for (int attempt = 0; attempt < 4; ++attempt) {
        const uint32_t revision = __atomic_load_n(&isr_revision, __ATOMIC_ACQUIRE);
        for (int i = 0; i < M5_AXES; ++i) {
            view->position[i] = motion.position[i];
            view->emitted[i] = motion.emitted[i];
            if (pcnt_unit_get_count(counters[i], &measured[i]) != ESP_OK) {
                end_motion(M5_HARDWARE);
                return false;
            }
        }
        view->observed_us = motion.progress_us;
        view->segment = motion.segment;
        view->servo_us = motion.servo_us;
        view->result = motion.result;
        __atomic_thread_fence(__ATOMIC_ACQUIRE);
        if (revision == __atomic_load_n(&isr_revision, __ATOMIC_RELAXED)) return true;
    }
    return false;
}

static void service_motion(void)
{
    motion_view view;
    int measured[M5_AXES];
    if (!view_motion(&view, measured)) return;
    if (view.result != M5_RUNNING && view.result != M5_DONE) {
        end_motion(view.result);
        return;
    }
    for (int i = 0; i < M5_AXES; ++i) {
        const int32_t difference = (int32_t)view.emitted[i] - measured[i];
        if (difference) {
            // Una muestra puede coincidir con la propagación de un flanco o
            // con el desborde de PCNT. Confirma la misma diferencia otra vez.
            if (mismatch_axis == i && (mismatch_delta > 0) == (difference > 0)) {
                state.fault_axis = (uint32_t)i;
                state.expected = view.emitted[i];
                state.counted = (uint32_t)measured[i];
                end_motion(M5_COUNTER);
            } else {
                mismatch_axis = i;
                mismatch_delta = difference;
            }
            return;
        }
    }
    mismatch_axis = -1;
    memcpy(state.raw, view.position, sizeof(view.position));
    state.segment = view.segment;
    state.ticks = view.observed_us / M5_TICK_US;
    if (servo_axis >= 0 && view.servo_us && state.raw[M5_AXES + servo_axis] != view.servo_us) {
        if (!servo_write(servo_axis, view.servo_us)) {
            end_motion(M5_PWM);
            return;
        }
    }
    if (view.result == M5_DONE) end_motion(M5_DONE);
}

static bool handle(control_request request)
{
    const uint32_t now = milliseconds();
    if (request.command == M5_HALT || request.command == M5_DISABLE) {
        end_motion(M5_STOP);
        if (request.command == M5_DISABLE) {
            gpio_set_level(ENABLE_GPIO, 1);
            state.enabled = 0;
        }
        return true;
    }
    if (state.moving || state.homing) return false;
    if (request.command == M5_HOME) {
        state.homed = state.finished = 0;
        state.segment = state.ticks = state.tid = 0;
        memset(state.raw, 0, sizeof(motion.position));
        gpio_set_level(ENABLE_GPIO, 0);
        state.enabled = 1;
        state.homing = 1;
        const uint32_t age = now - last_servo_ms;
        due_ms = now + (last_servo == 1 && age < M5_SERVO_GAP_MS ? M5_SERVO_GAP_MS - age : 0);
        return true;
    }
    if (!state.homed || !state.enabled || state.fault || !request.plan || !request.plan->committed) {
        return false;
    }
    state.tid = request.plan->tid;
    state.finished = state.segment = state.ticks = state.elapsed_us = state.peak_late_us = 0;
    state.moving = 1;
    waiting_plan = request.plan;
    servo_axis = request.plan->servo_axis;
    const uint32_t age = now - last_servo_ms;
    const bool switching = last_servo >= 0 && servo_axis >= 0 && servo_axis != last_servo;
    due_ms = now + (switching && age < M5_SERVO_GAP_MS ? M5_SERVO_GAP_MS - age : 0);
    m5_board_ping();
    return true;
}

static void motion_task(void *arg)
{
    (void)arg;
    hardware_init();
    memcpy(state.raw, m5_home, sizeof(state.raw));
    publish();
    for (;;) {
        control_request request;
        if (xQueueReceive(commands, &request, pdMS_TO_TICKS(2)) == pdPASS) {
            const bool accepted = handle(request);
            publish();
            xQueueSend(replies, &accepted, portMAX_DELAY);
        }
        const uint32_t now = milliseconds();
        if (state.homing && (int32_t)(now - due_ms) >= 0) {
            if (state.homing == 3) {
                state.homing = state.fault = 0;
                state.homed = 1;
                m5_board_ping();
            } else {
                const int axis = (int)state.homing - 1;
                if (!servo_write(axis, (uint32_t)m5_home[M5_AXES + axis])) {
                    end_motion(M5_PWM);
                } else {
                    state.homing++;
                    due_ms = now + (axis == 0 ? 1000 : M5_SERVO_GAP_MS);
                }
            }
        }
        if (state.homed && (int32_t)(now - __atomic_load_n(&last_ping_ms, __ATOMIC_ACQUIRE)) > M5_WATCHDOG_MS) {
            end_motion(M5_TIMEOUT);
        }
        if (waiting_plan && (int32_t)(now - due_ms) >= 0) {
            const m5_plan *plan = waiting_plan;
            waiting_plan = NULL;
            if (!start_timer(plan)) end_motion(M5_HARDWARE);
        }
        if (timer_running) {
            service_motion();
            const uint32_t revision = __atomic_load_n(&isr_revision, __ATOMIC_ACQUIRE);
            if (revision != checked_revision) {
                checked_revision = revision;
                last_timer_ms = now;
            } else if (timer_running && (int32_t)(now - last_timer_ms) > TIMER_PROGRESS_MS) {
                end_motion(M5_TIMING);
                state.peak_late_us = (now - last_timer_ms)*1000U;
            }
        }
        publish();
    }
}

void m5_board_spawn(void)
{
    commands = xQueueCreate(1, sizeof(control_request));
    replies = xQueueCreate(1, sizeof(bool));
    ESP_ERROR_CHECK(commands && replies ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(motion_task, "marc5_motion", 4096, NULL, 8, NULL, 1)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}

bool m5_board_command(m5_command command, const m5_plan *plan)
{
    if (command == M5_HALT || command == M5_DISABLE) {
        __atomic_store_n(&requested_stop, M5_STOP, __ATOMIC_RELEASE);
    }
    const control_request request = {.command = command, .plan = plan};
    bool accepted;
    xQueueSend(commands, &request, portMAX_DELAY);
    xQueueReceive(replies, &accepted, portMAX_DELAY);
    return accepted;
}
