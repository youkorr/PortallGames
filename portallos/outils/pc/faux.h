// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The names of ESP-IDF that main/ is written with, for a PC: maquette.cpp does what the chip would. Ours, and only
// what is used: maquette.py makes every header of ESP-IDF that main/ includes point here.
#pragma once
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <sys/types.h>

#if __GLIBC__ == 2 && __GLIBC_MINOR__ < 38
extern "C" size_t strlcpy(char *d, const char *s, size_t n);
#endif

typedef int esp_err_t;
enum { ESP_OK = 0, ESP_FAIL = -1, ESP_ERR_NO_MEM = 0x101, ESP_ERR_INVALID_ARG, ESP_ERR_INVALID_STATE, ESP_ERR_NOT_FOUND = 0x105, ESP_ERR_NOT_SUPPORTED };
const char *esp_err_to_name(esp_err_t e);

// ── Log ───────────────────────────────────────────────────────────────────
typedef int (*vprintf_like_t)(const char *, va_list);
vprintf_like_t esp_log_set_vprintf(vprintf_like_t f);
void faux_log(char niveau, const char *tag, const char *fmt, ...) __attribute__((format(printf, 3, 4)));
#define ESP_LOGE(tag, ...) faux_log('E', tag, __VA_ARGS__)
#define ESP_LOGW(tag, ...) faux_log('W', tag, __VA_ARGS__)
#define ESP_LOGI(tag, ...) faux_log('I', tag, __VA_ARGS__)
#define ESP_LOGD(tag, ...) ((void)(tag))
#define ESP_LOGV(tag, ...) ((void)(tag))

// ── FreeRTOS ──────────────────────────────────────────────────────────────
typedef uint32_t TickType_t;
typedef int BaseType_t;
typedef unsigned UBaseType_t;
enum { pdFALSE = 0, pdTRUE = 1, pdPASS = 1 };
#define portMAX_DELAY 0xffffffffu
#define pdMS_TO_TICKS(x) ((TickType_t)(x))
#define tskNO_AFFINITY 0x7fffffff
struct FauxQueue;
typedef FauxQueue *QueueHandle_t, *SemaphoreHandle_t;
typedef void *TaskHandle_t;
QueueHandle_t xQueueCreate(unsigned n, unsigned taille);
void vQueueDelete(QueueHandle_t q);
BaseType_t xQueueSend(QueueHandle_t q, const void *x, TickType_t t);
BaseType_t xQueueReceive(QueueHandle_t q, void *x, TickType_t t);
UBaseType_t uxQueueMessagesWaiting(QueueHandle_t q);
SemaphoreHandle_t xSemaphoreCreateMutex();
SemaphoreHandle_t xSemaphoreCreateBinary();
BaseType_t xSemaphoreTake(SemaphoreHandle_t s, TickType_t t);
BaseType_t xSemaphoreGive(SemaphoreHandle_t s);
void vSemaphoreDelete(SemaphoreHandle_t s);
BaseType_t xTaskCreatePinnedToCore(void (*f)(void *), const char *nom, uint32_t pile, void *x, UBaseType_t p, TaskHandle_t *h, BaseType_t coeur);
inline BaseType_t xTaskCreate(void (*f)(void *), const char *nom, uint32_t pile, void *x, UBaseType_t p, TaskHandle_t *h) {
  return xTaskCreatePinnedToCore(f, nom, pile, x, p, h, tskNO_AFFINITY);
}
[[noreturn]] void vTaskDelete(TaskHandle_t h);
void vTaskDelay(TickType_t t);
uint32_t ulTaskGetIdleRunTimeCounterForCore(int coeur);
struct portMUX_TYPE { int x; };
#define portMUX_INITIALIZER_UNLOCKED {0}
void portENTER_CRITICAL(portMUX_TYPE *);
void portEXIT_CRITICAL(portMUX_TYPE *);

// ── Memory, time, system ──────────────────────────────────────────────────
enum { MALLOC_CAP_SPIRAM = 1, MALLOC_CAP_INTERNAL = 2, MALLOC_CAP_8BIT = 4 };
void *heap_caps_malloc(size_t n, unsigned c);
void *heap_caps_calloc(size_t k, size_t n, unsigned c);
void *heap_caps_aligned_alloc(size_t a, size_t n, unsigned c);
void *heap_caps_aligned_calloc(size_t a, size_t k, size_t n, unsigned c);
void heap_caps_free(void *p);
size_t heap_caps_get_free_size(unsigned c);
size_t heap_caps_get_minimum_free_size(unsigned c);
size_t heap_caps_get_largest_free_block(unsigned c);
int64_t esp_timer_get_time();
enum { ESP_CACHE_MSYNC_FLAG_DIR_C2M = 1, ESP_CACHE_MSYNC_FLAG_UNALIGNED = 2 };
inline esp_err_t esp_cache_msync(void *, size_t, int) { return ESP_OK; }
#define RTC_NOINIT_ATTR __attribute__((section("rtc_noinit")))     // maquette.cpp keeps it from one start to the next
enum esp_reset_reason_t { ESP_RST_POWERON, ESP_RST_SW, ESP_RST_PANIC, ESP_RST_INT_WDT, ESP_RST_TASK_WDT, ESP_RST_WDT, ESP_RST_BROWNOUT };
esp_reset_reason_t esp_reset_reason();
[[noreturn]] void esp_restart();

// ── Which program runs, and the other one ─────────────────────────────────
struct esp_app_desc_t { char version[32]; };
const esp_app_desc_t *esp_app_get_description();
int esp_app_get_elf_sha256(char *d, size_t n);
struct esp_partition_t { int n; };
enum esp_ota_img_states_t { ESP_OTA_IMG_NEW, ESP_OTA_IMG_PENDING_VERIFY, ESP_OTA_IMG_VALID };
const esp_partition_t *esp_ota_get_running_partition();
const esp_partition_t *esp_ota_get_next_update_partition(const esp_partition_t *);
esp_err_t esp_ota_get_state_partition(const esp_partition_t *, esp_ota_img_states_t *s);
esp_err_t esp_ota_get_partition_description(const esp_partition_t *, esp_app_desc_t *d);
esp_err_t esp_ota_set_boot_partition(const esp_partition_t *);
esp_err_t esp_ota_mark_app_valid_cancel_rollback();
esp_err_t esp_ota_mark_app_invalid_rollback_and_reboot();
struct esp_core_dump_summary_t {
  char exc_task[16];
  uint32_t exc_pc;
  struct { uint32_t ra, mcause, mtval; } ex_info;
  uint8_t app_elf_sha256[10];
};
inline esp_err_t esp_core_dump_get_summary(esp_core_dump_summary_t *) { return ESP_ERR_NOT_FOUND; }
inline esp_err_t esp_core_dump_get_panic_reason(char *, size_t) { return ESP_ERR_NOT_FOUND; }

// ── Settings ──────────────────────────────────────────────────────────────
typedef int nvs_handle_t;
enum { NVS_READONLY, NVS_READWRITE };
esp_err_t nvs_flash_init();
esp_err_t nvs_open(const char *espace, int mode, nvs_handle_t *h);
void nvs_close(nvs_handle_t h);
esp_err_t nvs_commit(nvs_handle_t h);
esp_err_t nvs_get_u8(nvs_handle_t h, const char *nom, uint8_t *v);
esp_err_t nvs_set_u8(nvs_handle_t h, const char *nom, uint8_t v);
esp_err_t nvs_get_str(nvs_handle_t h, const char *nom, char *v, size_t *n);
esp_err_t nvs_set_str(nvs_handle_t h, const char *nom, const char *v);

// ── JPEG engine ───────────────────────────────────────────────────────────
typedef struct FauxJpeg *jpeg_decoder_handle_t;
struct jpeg_decode_engine_cfg_t { int intr_priority, timeout_ms; };
enum jpeg_down_sampling_type_t { JPEG_DOWN_SAMPLING_YUV444, JPEG_DOWN_SAMPLING_YUV422, JPEG_DOWN_SAMPLING_YUV420, JPEG_DOWN_SAMPLING_GRAY };
struct jpeg_decode_picture_info_t { uint32_t width, height; jpeg_down_sampling_type_t sample_method; };
enum jpeg_dec_output_format_t { JPEG_DECODE_OUT_FORMAT_RGB888, JPEG_DECODE_OUT_FORMAT_RGB565, JPEG_DECODE_OUT_FORMAT_YUV422 };
enum { JPEG_DEC_RGB_ELEMENT_ORDER_BGR };
enum { JPEG_YUV_RGB_CONV_STD_BT601 };
struct jpeg_decode_cfg_t { jpeg_dec_output_format_t output_format; int rgb_order, conv_std; };
esp_err_t jpeg_new_decoder_engine(const jpeg_decode_engine_cfg_t *c, jpeg_decoder_handle_t *h);
esp_err_t jpeg_decoder_get_info(const uint8_t *jpg, uint32_t n, jpeg_decode_picture_info_t *i);
esp_err_t jpeg_decoder_process(jpeg_decoder_handle_t h, const jpeg_decode_cfg_t *c, const uint8_t *jpg, uint32_t n, uint8_t *out, uint32_t place, uint32_t *ecrits);

// ── Scaler ────────────────────────────────────────────────────────────────
typedef struct FauxPpa *ppa_client_handle_t;
enum { PPA_OPERATION_SRM };
enum { PPA_SRM_COLOR_MODE_RGB565 };
enum { PPA_SRM_ROTATION_ANGLE_180 = 2 };
enum { PPA_TRANS_MODE_BLOCKING };
struct ppa_client_config_t { int oper_type; uint32_t max_pending_trans_num; };
struct ppa_srm_oper_config_t {
  struct { const void *buffer; uint32_t pic_w, pic_h, block_w, block_h, block_offset_x, block_offset_y; int srm_cm; } in;
  struct { void *buffer; uint32_t buffer_size, pic_w, pic_h, block_offset_x, block_offset_y; int srm_cm; } out;
  int rotation_angle;
  float scale_x, scale_y;
  int mode;
};
esp_err_t ppa_register_client(const ppa_client_config_t *c, ppa_client_handle_t *h);
esp_err_t ppa_do_scale_rotate_mirror(ppa_client_handle_t h, const ppa_srm_oper_config_t *c);

// ── The diagnostic page ───────────────────────────────────────────────────
struct httpd_req_t { void *vers; };
typedef void *httpd_handle_t;
struct httpd_config_t { int max_open_sockets, stack_size, task_priority; bool lru_purge_enable; };
#define HTTPD_DEFAULT_CONFIG() {}
enum { HTTP_GET };
struct httpd_uri_t { const char *uri; int method; esp_err_t (*handler)(httpd_req_t *); void *user_ctx; };
esp_err_t httpd_start(httpd_handle_t *h, const httpd_config_t *c);
esp_err_t httpd_register_uri_handler(httpd_handle_t h, const httpd_uri_t *u);
esp_err_t httpd_resp_set_type(httpd_req_t *r, const char *t);
esp_err_t httpd_resp_sendstr_chunk(httpd_req_t *r, const char *s);
esp_err_t httpd_resp_send(httpd_req_t *r, const char *s, ssize_t n);
esp_err_t httpd_resp_send_500(httpd_req_t *r);

// ── Names: only with lwIP's lock ──────────────────────────────────────────
typedef signed char err_t;
enum { ERR_OK = 0, ERR_INPROGRESS = -5 };
struct ip4_addr_t { uint32_t addr; };
struct ip_addr_t { ip4_addr_t ip4; };
#define ip_2_ip4(a) (&(a)->ip4)
#define ip4_addr_get_u32(a) ((a)->addr)
enum { LWIP_DNS_ADDRTYPE_IPV4 };
typedef void (*dns_found_callback)(const char *nom, const ip_addr_t *a, void *x);
err_t dns_gethostbyname_addrtype(const char *nom, ip_addr_t *a, dns_found_callback trouve, void *x, uint8_t sorte);
#define LWIP_TCPIP_CORE_LOCKING 1
void faux_coeur(bool pris);
#define LOCK_TCPIP_CORE() faux_coeur(true)
#define UNLOCK_TCPIP_CORE() faux_coeur(false)

// ── Sockets: the PC's own ─────────────────────────────────────────────────
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>
#ifndef MAQUETTE                     // for main/ only
ssize_t faux_sendto(int fd, const void *b, size_t n, int drapeaux, const sockaddr *a, socklen_t k);
ssize_t faux_recv(int fd, void *b, size_t n, int drapeaux);
ssize_t faux_send(int fd, const void *b, size_t n, int drapeaux);
int faux_bind(int fd, const sockaddr *a, socklen_t k);
int faux_connect(int fd, const sockaddr *a, socklen_t k);
FILE *faux_fopen(const char *nom, const char *mode);
#define sendto faux_sendto
#define recv faux_recv
#define send faux_send
#define bind faux_bind
#define connect faux_connect
#define fopen faux_fopen
#endif
