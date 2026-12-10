/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   protocol.h
 * Objetivo:  Decodificación de tramas seriales por lotes y verificación de integridad mediante CRC.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#ifndef MARC5_PROTOCOL_H
#define MARC5_PROTOCOL_H

#include "motion.h"
#include <stddef.h>
#include <stdint.h>

#define M5_LINE_CAPACITY 160
#define M5_MAX_ARGS 9
#define M5_MAX_QUEUE_PLANS 96
#define M5_MAX_QUEUE_SEGMENTS M5_MAX_PROGRAM_SEGMENTS

typedef enum {
    M5_UNKNOWN, M5_HELLO_CMD, M5_PING_CMD, M5_HOME_CMD, M5_STOP_CMD, M5_DISABLE_CMD,
    M5_BEGIN_CMD, M5_POINT_CMD, M5_COMMIT_CMD, M5_START_CMD,
    M5_QINFO_CMD, M5_QBEGIN_CMD, M5_QCOMMIT_CMD, M5_QDROP_CMD, M5_LINFO_CMD, M5_LBEGIN_CMD
} m5_opcode;

typedef struct {
    m5_opcode op;
    int argc;
    int32_t args[M5_MAX_ARGS];
} m5_frame;

uint16_t m5_crc16(const char *data, size_t len);
int m5_frame_encode(char *line, size_t capacity, const char *payload);
int m5_frame_decode(char *line, size_t len, m5_frame *frame);


void m5_link_init(m5_segment *segments, void (*write)(const char *, size_t));
void m5_link_receive(const uint8_t *chunk, size_t bytes);
void m5_link_report(void);

#endif
