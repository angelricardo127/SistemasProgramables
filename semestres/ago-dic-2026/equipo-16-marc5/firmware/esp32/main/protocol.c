/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   protocol.c
 * Objetivo:  Decodificación de tramas seriales por lotes y verificación de integridad mediante CRC.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#include "protocol.h"
#include "board.h"
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

uint16_t m5_crc16(const char *data, size_t len)
{
    uint16_t crc = 0xffff;
    for (size_t i = 0; i < len; ++i) {
        crc ^= (uint16_t)((uint8_t)data[i] << 8);
        for (int bit = 0; bit < 8; ++bit) {
            crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000U) ? 0x1021U : 0U));
        }
    }
    return crc;
}

int m5_frame_encode(char *line, size_t capacity, const char *payload)
{
    const int len = snprintf(line, capacity, "%s*%04X\n", payload,
                             (unsigned)m5_crc16(payload, strlen(payload)));
    return len > 0 && (size_t)len < capacity ? len : 0;
}

int m5_frame_decode(char *line, size_t len, m5_frame *frame)
{
    if (len < 6 || len >= M5_LINE_CAPACITY || line[len - 5] != '*') return 0;
    uint16_t supplied = 0;
    for (size_t i = len - 4; i < len; ++i) {
        const char c = line[i];
        int value = c >= '0' && c <= '9' ? c - '0' :
                    c >= 'A' && c <= 'F' ? c - 'A' + 10 :
                    c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
        if (value < 0) return 0;
        supplied = (uint16_t)((supplied << 4) | (uint16_t)value);
    }
    if (m5_crc16(line, len - 5) != supplied || memchr(line, '\0', len - 5)) return 0;

    static const char *const names[] = {
        "", "HELLO", "PING", "HOME", "STOP", "DISABLE", "BEGIN", "P", "COMMIT", "START",
        "QINFO", "QBEGIN", "QCOMMIT", "QDROP", "LINFO", "LBEGIN"
    };
    line[len - 5] = '\0';
    char *save = NULL;
    const char *command = strtok_r(line, " ", &save);
    frame->op = M5_UNKNOWN;
    frame->argc = 0;
    if (!command) return -1;
    for (size_t i = 1; i < sizeof(names) / sizeof(names[0]); ++i) {
        if (!strcmp(command, names[i])) {
            frame->op = (m5_opcode)i;
            break;
        }
    }
    char *word;
    while ((word = strtok_r(NULL, " ", &save))) {
        if (frame->argc == M5_MAX_ARGS) return -1;
        char *end;
        errno = 0;
        const long value = strtol(word, &end, 10);
        if (*end || end == word || errno == ERANGE || value < INT32_MIN || value > INT32_MAX) return -1;
        frame->args[frame->argc++] = (int32_t)value;
    }
    return 1;
}

static m5_segment *storage;
static m5_plan single;
static m5_plan *staged;
static bool long_program;
static int32_t long_start[M5_JOINTS];
static struct {
    m5_plan plans[M5_MAX_QUEUE_PLANS];
    int32_t start[M5_JOINTS];
    uint32_t id;
    uint16_t count, loaded, next, rows;
    bool committed;
} queue;
static bool home_pending;
static void (*write_bytes)(const char *, size_t);
static char rx_line[M5_LINE_CAPACITY];
static size_t rx_length;
static bool rx_drop;

void m5_link_init(m5_segment *segments, void (*write)(const char *, size_t))
{
    storage = segments;
    write_bytes = write;
}
static uint32_t reported_fault, reported_done;

static void send(const char *format, ...)
{
    char payload[M5_LINE_CAPACITY], line[M5_LINE_CAPACITY];
    va_list args;
    va_start(args, format);
    const int n = vsnprintf(payload, sizeof(payload), format, args);
    va_end(args);
    if (n < 0 || (size_t)n >= sizeof(payload)) return;
    const int len = m5_frame_encode(line, sizeof(line), payload);
    if (len > 0) write_bytes(line, (size_t)len);
}

static void send_state(const m5_state *s)
{
    send("STATE %u %u %u %u %d %d %d %d %d %d %u %u",
         s->tid, s->moving, s->homed, s->enabled,
         s->raw[0], s->raw[1], s->raw[2], s->raw[3], s->raw[4], s->raw[5], s->segment, s->ticks);
}

static void ready(void)
{
    send("READY NATIVE2 %u %u %u %u %d %d %u %u %u %u",
         M5_MAX_SEGMENTS, M5_TICK_US, M5_MAX_HZ, M5_PULSES_PER_REV, m5_lower[5], m5_home[5],
         m5_dir_positive[0], m5_dir_positive[1], m5_dir_positive[2], m5_dir_positive[3]);
}

void m5_link_report(void)
{
    m5_state s;
    m5_board_snapshot(&s);
    if (s.fault && s.fault != reported_fault) {
        if (s.fault == M5_COUNTER) {
            send("FAULT CONTEO_STEP J%u emitidos=%u leidos=%u", s.fault_axis, s.expected, s.counted);
        } else if (s.fault == M5_TIMING) {
            send("FAULT RELOJ_STEP segmento=%u atraso_us=%u", s.segment, s.peak_late_us);
        } else {
            const char *message = s.fault == M5_TIMEOUT ? "WATCHDOG" :
                                  s.fault == M5_PWM ? "PWM" : "PERIFERICO";
            send("FAULT %s", message);
        }
    }
    reported_fault = s.fault;
    if (home_pending && (s.homed || !s.homing)) {
        home_pending = false;
        send_state(&s);
        if (s.homed) {
            reported_done = 0;
            send("OK HOME");
        } else {
            send("ERR HOME");
        }
    } else if (s.finished && s.tid != reported_done) {
        reported_done = s.tid;
        send("DONE %u %u %u", s.tid, s.elapsed_us, s.peak_late_us);
        send_state(&s);
    } else {
        send_state(&s);
    }
}

static void drop_plans(void)
{
    staged = NULL;
    long_program = false;
    queue.id = 0;
    queue.count = queue.loaded = queue.next = queue.rows = 0;
    queue.committed = false;
}

static void begin_plan(int32_t tid, int32_t count, const m5_state *s)
{
    if (tid <= 0 || count < 1 || count > M5_MAX_SEGMENTS) {
        send("ERR TAMANO_PLAN");
        return;
    }
    const int32_t *start = s->raw;
    if (queue.id) {
        if (queue.committed || staged || queue.loaded >= queue.count ||
            queue.rows + count > M5_MAX_QUEUE_SEGMENTS) {
            send("ERR COLA_CARGA");
            return;
        }
        for (uint16_t i = 0; i < queue.loaded; ++i) {
            if (queue.plans[i].tid == (uint32_t)tid) {
                send("ERR ID_PLAN_REPETIDO");
                return;
            }
        }
        start = queue.loaded ? queue.plans[queue.loaded - 1].raw : queue.start;
        staged = &queue.plans[queue.loaded];
        staged->segments = storage + queue.rows;
    } else {
        long_program = false;
        staged = &single;
        staged->segments = storage;
    }
    m5_plan_begin(staged, (uint32_t)tid, (uint16_t)count, start);
    send("OK BEGIN %u", staged->tid);
}

static void start_plan(int32_t tid, const m5_state *s)
{
    m5_plan *plan = staged;
    if (queue.id) {
        if (!queue.committed || queue.next >= queue.count) {
            send("ERR COLA_NO_LISTA");
            return;
        }
        const m5_plan *previous = queue.next ? &queue.plans[queue.next - 1] : NULL;
        const int32_t *start = previous ? previous->raw : queue.start;
        if ((previous && (!s->finished || s->tid != previous->tid)) ||
            memcmp(s->raw, start, sizeof(queue.start))) {
            send("ERR INICIO_COLA");
            return;
        }
        plan = &queue.plans[queue.next];
    }
    if (long_program && memcmp(s->raw, long_start, sizeof(long_start))) {
        send("ERR INICIO_PROGRAMA");
        return;
    }
    if (!plan || tid <= 0 || (uint32_t)tid != plan->tid || !plan->committed) {
        send("ERR ID_PLAN");
        return;
    }
    if (!m5_board_command(M5_START, plan)) {
        send("ERR ORDEN");
        return;
    }
    // La tarea de movimiento mantiene el búfer hasta el estado terminal.
    staged = NULL;
    if (queue.id) ++queue.next;
    reported_done = 0;
    send("OK START %u", plan->tid);
}

static void command(const m5_frame *f)
{
    const int32_t *a = f->args;
    const int n = f->argc;
    if (f->op == M5_PING_CMD && n == 0) {
        m5_board_ping();
        return;
    }
    if (f->op == M5_QINFO_CMD && n == 0) {
        send("OK QINFO %u %u", M5_MAX_QUEUE_PLANS, M5_MAX_QUEUE_SEGMENTS);
        return;
    }
    if (f->op == M5_LINFO_CMD && n == 0) {
        send("OK LINFO %u", M5_MAX_PROGRAM_SEGMENTS);
        return;
    }
    if ((f->op == M5_STOP_CMD || f->op == M5_DISABLE_CMD || f->op == M5_HELLO_CMD) && n == 0) {
        home_pending = false;
        m5_board_command(f->op == M5_DISABLE_CMD ? M5_DISABLE : M5_HALT, NULL);
        drop_plans();
        m5_state s;
        m5_board_snapshot(&s);
        if (f->op == M5_HELLO_CMD) {
            ready();
            send_state(&s);
        } else {
            send_state(&s);
            send(f->op == M5_DISABLE_CMD ? "OK DISABLE" : "OK STOP");
        }
        return;
    }
    if (f->op == M5_HOME_CMD && n == 0) {
        if (!home_pending && m5_board_command(M5_HOME, NULL)) {
            home_pending = true;
            drop_plans();
        } else {
            send("ERR OCUPADO");
        }
        return;
    }

    m5_state s;
    m5_board_snapshot(&s);
    if (f->op == M5_QDROP_CMD && n == 0) {
        if (s.moving || home_pending) {
            send("ERR OCUPADO");
            return;
        }
        drop_plans();
        send("OK QDROP");
        return;
    }
    if (!s.homed || !s.enabled || s.moving || home_pending) {
        send("ERR FALTA_HOME_U_OCUPADO");
        return;
    }
    if (f->op == M5_QBEGIN_CMD && n == 2 + M5_JOINTS) {
        if (a[0] <= 0 || a[1] < 1 || a[1] > M5_MAX_QUEUE_PLANS ||
            memcmp(a + 2, s.raw, sizeof(queue.start))) {
            send("ERR INICIO_COLA");
            return;
        }
        drop_plans();
        queue.id = (uint32_t)a[0];
        queue.count = (uint16_t)a[1];
        memcpy(queue.start, s.raw, sizeof(queue.start));
        send("OK QBEGIN %u", queue.id);
        return;
    }
    if (f->op == M5_LBEGIN_CMD && n == 2 + M5_JOINTS) {
        if (a[0] <= 0 || a[1] < 1 || a[1] > M5_MAX_PROGRAM_SEGMENTS ||
            memcmp(a + 2, s.raw, sizeof(long_start))) {
            send("ERR INICIO_PROGRAMA");
            return;
        }
        drop_plans();
        long_program = true;
        memcpy(long_start, s.raw, sizeof(long_start));
        staged = &single;
        staged->segments = storage;
        m5_plan_begin(staged, (uint32_t)a[0], (uint16_t)a[1], long_start);
        send("OK LBEGIN %u", staged->tid);
        return;
    }
    if (f->op == M5_QCOMMIT_CMD && n == 1) {
        if (!queue.id || a[0] <= 0 || (uint32_t)a[0] != queue.id || queue.committed ||
            queue.loaded != queue.count || staged || memcmp(s.raw, queue.start, sizeof(queue.start))) {
            send("ERR COLA_INCOMPLETA");
            return;
        }
        queue.committed = true;
        send("OK QCOMMIT %u", queue.id);
        return;
    }
    if (f->op == M5_BEGIN_CMD && n == 2) {
        begin_plan(a[0], a[1], &s);
        return;
    }
    if (f->op == M5_START_CMD && n == 1) {
        start_plan(a[0], &s);
        return;
    }
    if (!n || !staged || a[0] <= 0 || (uint32_t)a[0] != staged->tid) {
        send("ERR ID_PLAN");
        return;
    }
    if (f->op == M5_POINT_CMD && n == 9) {
        if (a[1] < 0 || a[1] >= staged->count || a[2] < M5_MIN_TICKS || a[2] > M5_MAX_TICKS) {
            send("ERR INDICE_O_INTERVALO");
            return;
        }
        const m5_error error = m5_plan_append(staged, (uint16_t)a[1], (uint16_t)a[2], a + 3);
        if (error == M5_OK) {
            send("OK P %u %d", staged->tid, a[1]);
        } else {
            static const char *const errors[] = {
                "", "INDICE", "LIMITE", "INTERVALO", "FRECUENCIA", "SERVOS_SECUENCIALES", "VELOCIDAD_SERVO"
            };
            send("ERR %s segmento=%d", errors[error], a[1]);
        }
    } else if (f->op == M5_COMMIT_CMD && n == 1 && staged->loaded == staged->count) {
        staged->committed = true;
        send("OK COMMIT %u", staged->tid);
        if (queue.id) {
            queue.rows = (uint16_t)(queue.rows + staged->count);
            ++queue.loaded;
            staged = NULL;
        }
    } else {
        send("ERR ORDEN");
    }
}

void m5_link_receive(const uint8_t *chunk, size_t bytes)
{
    for (size_t i = 0; i < bytes; ++i) {
        const uint8_t byte = chunk[i];
        if (byte == '\r' || byte == '\n') {
            if (!rx_drop && rx_length) {
                m5_frame f;
                const int decoded = m5_frame_decode(rx_line, rx_length, &f);
                if (decoded > 0) command(&f);
                else if (decoded < 0) send("ERR FORMATO");
            }
            rx_drop = false;
            rx_length = 0;
        } else if (rx_length == sizeof(rx_line) - 1) {
            rx_drop = true;
        } else if (!rx_drop) {
            rx_line[rx_length++] = (char)byte;
        }
    }
}
