// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The names of ESP-IDF, CherryUSB and Bluedroid that components/usb_bluetooth is written with, for a PC: cles.cpp does
// what they would. Ours, and only what is used: cles.py makes every header of theirs the engine includes point here.
#pragma once
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if __GLIBC__ == 2 && __GLIBC_MINOR__ < 38
extern "C" size_t strlcpy(char *d, const char *s, size_t n);
#endif

typedef int esp_err_t;
enum { ESP_OK = 0, ESP_FAIL = -1 };

void faux_log(char niveau, const char *tag, const char *fmt, ...) __attribute__((format(printf, 3, 4)));
#define ESP_LOGE(tag, ...) faux_log('E', tag, __VA_ARGS__)
#define ESP_LOGW(tag, ...) faux_log('W', tag, __VA_ARGS__)
#define ESP_LOGI(tag, ...) faux_log('I', tag, __VA_ARGS__)
#define ESP_LOGD(tag, ...) ((void)(tag), (void)sizeof(printf(__VA_ARGS__)))
#define ESP_LOGV(tag, ...) ((void)(tag), (void)sizeof(printf(__VA_ARGS__)))

// ── FreeRTOS ──────────────────────────────────────────────────────────────
typedef uint32_t TickType_t;
typedef int BaseType_t;
typedef unsigned UBaseType_t;
enum { pdFALSE = 0, pdTRUE = 1, pdPASS = 1 };
#define portMAX_DELAY 0xffffffffu
#define portTICK_PERIOD_MS 1
#define pdMS_TO_TICKS(x) ((TickType_t)(x))
struct FauxQueue;
struct FauxTache;
typedef FauxQueue *QueueHandle_t, *SemaphoreHandle_t;
typedef FauxTache *TaskHandle_t;
QueueHandle_t xQueueCreate(unsigned n, unsigned taille);
BaseType_t xQueueSend(QueueHandle_t q, const void *x, TickType_t t);
BaseType_t xQueueReceive(QueueHandle_t q, void *x, TickType_t t);
SemaphoreHandle_t xSemaphoreCreateMutex(), xSemaphoreCreateBinary();
BaseType_t xSemaphoreTake(SemaphoreHandle_t s, TickType_t t);
BaseType_t xSemaphoreGive(SemaphoreHandle_t s);
BaseType_t xTaskCreate(void (*f)(void *), const char *nom, uint32_t pile, void *x, UBaseType_t p, TaskHandle_t *h);
inline BaseType_t xTaskCreatePinnedToCore(void (*f)(void *), const char *nom, uint32_t pile, void *x, UBaseType_t p, TaskHandle_t *h, BaseType_t) {
  return xTaskCreate(f, nom, pile, x, p, h);
}
[[noreturn]] void vTaskDelete(TaskHandle_t h);
void vTaskDelay(TickType_t t);
TickType_t xTaskGetTickCount();
TaskHandle_t xTaskGetCurrentTaskHandle();
uint32_t ulTaskNotifyTake(BaseType_t vide, TickType_t t);
void vTaskNotifyGiveFromISR(TaskHandle_t h, BaseType_t *plus_haute);
#define portYIELD_FROM_ISR(x) ((void)(x))
struct portMUX_TYPE { int x; };
#define portMUX_INITIALIZER_UNLOCKED {0}
void taskENTER_CRITICAL(portMUX_TYPE *);
void taskEXIT_CRITICAL(portMUX_TYPE *);

// ── Memory, time, chance ──────────────────────────────────────────────────
enum { MALLOC_CAP_SPIRAM = 1, MALLOC_CAP_INTERNAL = 2, MALLOC_CAP_DMA = 4, MALLOC_CAP_8BIT = 8 };
void *heap_caps_aligned_alloc(size_t a, size_t n, unsigned c);
void *heap_caps_malloc(size_t n, unsigned c);
void heap_caps_free(void *p);
int64_t esp_timer_get_time();
uint32_t esp_random();

// ── Settings: a folder's file, so that a second run finds them ────────────
typedef int nvs_handle_t;
enum { NVS_READONLY, NVS_READWRITE };
esp_err_t nvs_open(const char *espace, int mode, nvs_handle_t *h);
void nvs_close(nvs_handle_t h);
esp_err_t nvs_commit(nvs_handle_t h);
esp_err_t nvs_get_blob(nvs_handle_t h, const char *nom, void *v, size_t *n);
esp_err_t nvs_set_blob(nvs_handle_t h, const char *nom, const void *v, size_t n);

// ── CherryUSB 1.6.1 ───────────────────────────────────────────────────────
#define CONFIG_USBHOST_MAX_INTERFACES 8
#define CONFIG_USBHOST_MAX_ENDPOINTS 4
#define ESP_USB_HS0_BASE 1
#define ESP_USB_FS0_BASE 2
#define USB_NOCACHE_RAM_SECTION
#define EXT_RAM_BSS_ATTR
#define USB_MEM_ALIGNX __attribute__((aligned(64)))
enum { USB_ERR_NOMEM = 1, USB_ERR_INVAL, USB_ERR_NODEV, USB_ERR_NOTCONN, USB_ERR_NOTSUPP, USB_ERR_BUSY, USB_ERR_RANGE,
       USB_ERR_STALL, USB_ERR_BABBLE, USB_ERR_NAK, USB_ERR_DT, USB_ERR_IO, USB_ERR_SHUTDOWN, USB_ERR_TIMEOUT };
enum { USB_SPEED_LOW = 1, USB_SPEED_FULL, USB_SPEED_HIGH };
enum { USBH_EVENT_DEVICE_CONNECTED = 3, USBH_EVENT_DEVICE_DISCONNECTED, USBH_EVENT_DEVICE_CONFIGURED,
       USBH_EVENT_INTERFACE_UNSUPPORTED = 9, USBH_EVENT_INTERFACE_STOP = 11 };
#define USB_REQUEST_DIR_OUT 0x00
#define USB_REQUEST_CLASS 0x20
#define USB_REQUEST_VENDOR 0x40
#define USB_REQUEST_RECIPIENT_DEVICE 0x00
#define USB_ENDPOINT_TYPE_BULK 2
#define USB_GET_ENDPOINT_TYPE(x) ((x) & 3)
#define USB_GET_MAXPACKETSIZE(x) ((x) & 0x7ff)
struct usb_setup_packet { uint8_t bmRequestType, bRequest; uint16_t wValue, wIndex, wLength; };
struct usb_device_descriptor { uint8_t bDeviceClass, bDeviceSubClass, bDeviceProtocol; uint16_t idVendor, idProduct; };
struct usb_configuration_descriptor { uint8_t bNumInterfaces; };
struct usb_interface_descriptor { uint8_t bInterfaceNumber, bNumEndpoints, bInterfaceClass, bInterfaceSubClass, bInterfaceProtocol; };
struct usb_endpoint_descriptor { uint8_t bEndpointAddress, bmAttributes; uint16_t wMaxPacketSize; uint8_t bInterval; };
struct usbh_endpoint { usb_endpoint_descriptor ep_desc; };
struct usbh_interface_altsetting { usb_interface_descriptor intf_desc; usbh_endpoint ep[CONFIG_USBHOST_MAX_ENDPOINTS]; };
struct usbh_interface { usbh_interface_altsetting altsetting[1]; };
struct usbh_configuration { usb_configuration_descriptor config_desc; usbh_interface intf[CONFIG_USBHOST_MAX_INTERFACES]; };
struct usbh_hubport {
  volatile bool connected;
  uint8_t port, dev_addr, speed;
  usb_device_descriptor device_desc;
  usbh_configuration config;
  const char *iManufacturer, *iProduct;
  usb_setup_packet *setup;
};
typedef void (*usbh_complete_callback_t)(void *arg, int nbytes);
struct usbh_urb {
  usbh_hubport *hport;
  usb_endpoint_descriptor *ep;
  uint8_t data_toggle;
  uint8_t *transfer_buffer;
  uint32_t transfer_buffer_length, actual_length, timeout;
  volatile int errorcode;
  usbh_complete_callback_t complete;
  void *arg;
  uint32_t branchement;              // ours: the plugging it was submitted under
};
typedef void (*usbh_event_handler_t)(uint8_t busid, uint8_t hub_index, uint8_t hub_port, uint8_t intf, uint8_t event);
int usbh_initialize(uint8_t busid, uintptr_t reg_base, usbh_event_handler_t event_handler);
usbh_hubport *usbh_find_hubport(uint8_t busid, uint8_t hub_index, uint8_t hub_port);
int usbh_control_transfer(usbh_hubport *hport, usb_setup_packet *setup, uint8_t *buffer);
int usbh_set_interface(usbh_hubport *hport, uint8_t intf, uint8_t altsetting);
int usbh_submit_urb(usbh_urb *urb);
int usbh_kill_urb(usbh_urb *urb);
inline void usbh_bulk_urb_fill(usbh_urb *u, usbh_hubport *h, usb_endpoint_descriptor *ep, uint8_t *b, uint32_t n, uint32_t t,
                               usbh_complete_callback_t c, void *arg) {
  u->hport = h;
  u->ep = ep;
  u->transfer_buffer = b;
  u->transfer_buffer_length = n;
  u->timeout = t;
  u->complete = c;
  u->arg = arg;
}
#define usbh_int_urb_fill usbh_bulk_urb_fill

// ── Bluedroid ─────────────────────────────────────────────────────────────
struct esp_bluedroid_hci_driver_callbacks_t {
  void (*notify_host_send_available)(void);
  int (*notify_host_recv)(uint8_t *data, uint16_t len);
};
struct esp_bluedroid_hci_driver_operations_t {
  void (*send)(uint8_t *data, uint16_t len);
  bool (*check_send_available)(void);
  esp_err_t (*register_host_callback)(const esp_bluedroid_hci_driver_callbacks_t *callback);
};
esp_err_t esp_bluedroid_attach_hci_driver(const esp_bluedroid_hci_driver_operations_t *p_ops);
esp_err_t esp_bluedroid_init();
esp_err_t esp_bluedroid_enable();
const uint8_t *esp_bt_dev_get_address();
esp_err_t esp_bt_config_file_path_update(const char *nom);

// The keys of a speaker (AVRCP's numbers).
enum { ESP_AVRC_PT_CMD_SELECT = 0, ESP_AVRC_PT_CMD_UP, ESP_AVRC_PT_CMD_DOWN, ESP_AVRC_PT_CMD_LEFT, ESP_AVRC_PT_CMD_RIGHT,
       ESP_AVRC_PT_CMD_ROOT_MENU = 0x09, ESP_AVRC_PT_CMD_EXIT = 0x0D, ESP_AVRC_PT_CMD_ENTER = 0x2B, ESP_AVRC_PT_CMD_PAGE_UP = 0x37,
       ESP_AVRC_PT_CMD_PAGE_DOWN, ESP_AVRC_PT_CMD_PLAY = 0x44, ESP_AVRC_PT_CMD_STOP, ESP_AVRC_PT_CMD_PAUSE,
       ESP_AVRC_PT_CMD_REWIND = 0x48, ESP_AVRC_PT_CMD_FAST_FORWARD, ESP_AVRC_PT_CMD_FORWARD = 0x4B, ESP_AVRC_PT_CMD_BACKWARD };

typedef uint8_t esp_bd_addr_t[6];
typedef uint8_t esp_bt_pin_code_t[16];
enum { ESP_BT_STATUS_SUCCESS };
typedef uint8_t esp_bt_io_cap_t;
enum { ESP_BT_IO_CAP_NONE = 3 };
enum { ESP_BT_SP_IOCAP_MODE };
enum { ESP_BT_NON_CONNECTABLE, ESP_BT_CONNECTABLE };
enum { ESP_BT_NON_DISCOVERABLE, ESP_BT_LIMITED_DISCOVERABLE, ESP_BT_GENERAL_DISCOVERABLE };
enum { ESP_BT_COD_MAJOR_DEV_AV = 4, ESP_BT_COD_MAJOR_DEV_PERIPHERAL = 5 };
enum { ESP_BT_GAP_DISCOVERY_STOPPED, ESP_BT_GAP_DISCOVERY_STARTED };
enum { ESP_BT_INQ_MODE_GENERAL_INQUIRY };
enum { ESP_BT_GAP_DEV_PROP_BDNAME = 1, ESP_BT_GAP_DEV_PROP_COD };
enum esp_bt_gap_cb_event_t { ESP_BT_GAP_DISC_RES_EVT, ESP_BT_GAP_DISC_STATE_CHANGED_EVT, ESP_BT_GAP_AUTH_CMPL_EVT,
                             ESP_BT_GAP_PIN_REQ_EVT, ESP_BT_GAP_CFM_REQ_EVT, ESP_BT_GAP_READ_REMOTE_NAME_EVT, ESP_BT_GAP_AUTRE_EVT };
struct esp_bt_gap_dev_prop_t { int type, len; void *val; };
union esp_bt_gap_cb_param_t {
  struct { esp_bd_addr_t bda; int num_prop; esp_bt_gap_dev_prop_t *prop; } disc_res;
  struct { int state; } disc_st_chg;
  struct { esp_bd_addr_t bda; int stat; uint8_t device_name[249]; } auth_cmpl;
  struct { esp_bd_addr_t bda; } pin_req, cfm_req;
  struct { esp_bd_addr_t bda; int stat; uint8_t rmt_name[249]; } read_rmt_name;
};
typedef void (*esp_bt_gap_cb_t)(esp_bt_gap_cb_event_t event, esp_bt_gap_cb_param_t *param);
esp_err_t esp_bt_gap_register_callback(esp_bt_gap_cb_t f);
esp_err_t esp_bt_gap_set_device_name(const char *nom);
esp_err_t esp_bt_gap_set_security_param(int quoi, void *v, uint8_t n);
esp_err_t esp_bt_gap_set_scan_mode(int c, int d);
esp_err_t esp_bt_gap_start_discovery(int mode, uint8_t duree, uint8_t n);
esp_err_t esp_bt_gap_cancel_discovery();
int esp_bt_gap_get_bond_device_num();
esp_err_t esp_bt_gap_get_bond_device_list(int *n, esp_bd_addr_t *l);
esp_err_t esp_bt_gap_remove_bond_device(uint8_t *a);
esp_err_t esp_bt_gap_read_remote_name(uint8_t *a);
esp_err_t esp_bt_gap_pin_reply(uint8_t *a, bool oui, uint8_t n, uint8_t *pin);
esp_err_t esp_bt_gap_ssp_confirm_reply(uint8_t *a, bool oui);
typedef uint8_t esp_bt_gap_afh_channels[10];
esp_err_t esp_bt_gap_set_afh_channels(esp_bt_gap_afh_channels c);
esp_err_t esp_bt_gap_set_acl_pkt_types(esp_bd_addr_t a, uint16_t types);

// The speaker: its sound (A2DP), and its buttons (AVRCP).
enum { ESP_AVRC_PT_CMD_POWER = 0x40, ESP_AVRC_PT_CMD_VOL_UP, ESP_AVRC_PT_CMD_VOL_DOWN, ESP_AVRC_PT_CMD_MUTE };
enum { ESP_AVRC_PT_CMD_STATE_PRESSED, ESP_AVRC_PT_CMD_STATE_RELEASED };
enum { ESP_AVRC_PSTH_FILTER_ALLOWED_CMD, ESP_AVRC_PSTH_FILTER_SUPPORTED_CMD };
struct esp_avrc_psth_bit_mask_t { uint16_t bits[8]; };
enum esp_avrc_tg_cb_event_t { ESP_AVRC_TG_CONNECTION_STATE_EVT, ESP_AVRC_TG_PASSTHROUGH_CMD_EVT, ESP_AVRC_TG_SET_ABSOLUTE_VOLUME_CMD_EVT };
union esp_avrc_tg_cb_param_t {
  struct { bool connected; } conn_stat;
  struct { uint8_t key_code, key_state; } psth_cmd;
  struct { uint8_t volume; } set_abs_vol;
};
inline esp_err_t esp_avrc_tg_register_callback(void (*)(esp_avrc_tg_cb_event_t, esp_avrc_tg_cb_param_t *)) { return ESP_OK; }
inline esp_err_t esp_avrc_tg_init() { return ESP_OK; }
inline esp_err_t esp_avrc_tg_get_psth_cmd_filter(int, esp_avrc_psth_bit_mask_t *) { return ESP_OK; }
inline esp_err_t esp_avrc_tg_set_psth_cmd_filter(int, const esp_avrc_psth_bit_mask_t *) { return ESP_OK; }
enum esp_a2d_cb_event_t { ESP_A2D_CONNECTION_STATE_EVT, ESP_A2D_AUDIO_STATE_EVT, ESP_A2D_MEDIA_CTRL_ACK_EVT, ESP_A2D_PROF_STATE_EVT };
enum { ESP_A2D_CONNECTION_STATE_DISCONNECTED, ESP_A2D_CONNECTION_STATE_CONNECTING, ESP_A2D_CONNECTION_STATE_CONNECTED };
enum { ESP_A2D_DISC_RSN_NORMAL, ESP_A2D_DISC_RSN_ABNORMAL };
enum { ESP_A2D_AUDIO_STATE_SUSPEND, ESP_A2D_AUDIO_STATE_STARTED };
enum esp_a2d_media_ctrl_t { ESP_A2D_MEDIA_CTRL_NONE, ESP_A2D_MEDIA_CTRL_CHECK_SRC_RDY, ESP_A2D_MEDIA_CTRL_START, ESP_A2D_MEDIA_CTRL_SUSPEND };
enum { ESP_A2D_MEDIA_CTRL_ACK_SUCCESS, ESP_A2D_MEDIA_CTRL_ACK_FAILURE };
enum { ESP_A2D_INIT_SUCCESS = 1 };
union esp_a2d_cb_param_t {
  struct { int state; esp_bd_addr_t remote_bda; int disc_rsn; } conn_stat;
  struct { int state; esp_bd_addr_t remote_bda; } audio_stat;
  struct { int cmd, status; } media_ctrl_stat;
  struct { int init_state; } a2d_prof_stat;
};
typedef void (*esp_a2d_cb_t)(esp_a2d_cb_event_t event, esp_a2d_cb_param_t *param);
esp_err_t esp_a2d_register_callback(esp_a2d_cb_t f);
esp_err_t esp_a2d_source_register_data_callback(int32_t (*f)(uint8_t *buf, int32_t len));
esp_err_t esp_a2d_source_init();
esp_err_t esp_a2d_source_connect(uint8_t *a);
esp_err_t esp_a2d_source_disconnect(uint8_t *a);
esp_err_t esp_a2d_media_ctrl(esp_a2d_media_ctrl_t quoi);
inline uint32_t esp_bt_gap_get_cod_major_dev(uint32_t cod) { return cod >> 8 & 0x1f; }
