/* ============================================
 * Proyecto:  M.A.R.C-5 (Manipulador Articulado Robótico Colaborativo de 5 ejes)
 * Archivo:   app.c
 * Objetivo:  Punto de entrada del firmware en ESP-IDF; inicializa periféricos y atiende comandos seriales USB-UART.
 * Equipo:    Hernández Hernández José Manuel (23240073), Sepúlveda Becerra Frida Paulina (23240043), Silva Sánchez Enrique (23240035)
 * Materia:   Sistemas Programables — ISC TecNM León
 * Semestre:  ago-dic-2026
 * ============================================ */
#include "board.h"
#include "protocol.h"
#include "driver/uart.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define USB_UART UART_NUM_0
#define USB_BAUD 115200
#define REPORT_US 50000

// Memoria interna compartida por los planes normales y la cola de apilado.
static m5_segment segments[M5_MAX_QUEUE_SEGMENTS];

static void uart_send(const char *data, size_t size)
{
    uart_write_bytes(USB_UART, data, size);
}

static void usb_task(void *arg)
{
    (void)arg;
    const uart_config_t config = {
        .baud_rate = USB_BAUD, .data_bits = UART_DATA_8_BITS, .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1, .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_param_config(USB_UART, &config));
    ESP_ERROR_CHECK(uart_set_pin(USB_UART, 1, 3, UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    ESP_ERROR_CHECK(uart_driver_install(USB_UART, 4096, 2048, 0, NULL, 0));
    uint8_t chunk[256];
    int64_t last_report = esp_timer_get_time();
    for (;;) {
        const int bytes = uart_read_bytes(USB_UART, chunk, sizeof(chunk), pdMS_TO_TICKS(5));
        if (bytes > 0) m5_link_receive(chunk, (size_t)bytes);
        const int64_t now = esp_timer_get_time();
        if (now - last_report >= REPORT_US) {
            m5_link_report();
            last_report = now;
        }
    }
}

void app_main(void)
{
    m5_link_init(segments, uart_send);
    m5_board_spawn();
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(usb_task, "marc5_usb", 4096, NULL, 5, NULL, 0)
                    == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}
