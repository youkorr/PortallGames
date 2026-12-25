// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "carte.h"

#include <stdlib.h>
#include <string.h>
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "driver/sdmmc_host.h"
#include "esp_attr.h"
#include "esp_cache.h"
#include "esp_check.h"
#include "esp_lcd_mipi_dsi.h"
#include "esp_lcd_panel_interface.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_ldo_regulator.h"
#include "esp_log.h"
#include "esp_private/dw_gdma.h"
#include "esp_system.h"
#include "esp_vfs_fat.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
#include "hal/mipi_dsi_brg_ll.h"
#include "hal/mipi_dsi_host_ll.h"
#include "hal/mipi_dsi_ll.h"
#include "sd_pwr_ctrl_by_on_chip_ldo.h"
#include "sdmmc_cmd.h"

static const char *TAG = "carte";

#define LCD_LUMIERE GPIO_NUM_32      // PWM, active low
#define LCD_RESET GPIO_NUM_33
#define LCD_LDO 3                    // the display link's own supply
#define TP_RESET GPIO_NUM_23
#define I2C_SDA GPIO_NUM_7
#define I2C_SCL GPIO_NUM_8
#define SD_LDO 4

// ── The panel (EK79007, two display-link lanes) ───────────────────────────
static esp_lcd_dsi_bus_handle_t bus;
static esp_lcd_panel_io_handle_t io;
static esp_lcd_panel_handle_t panneau;
static uint8_t *tampon[CARTE_TAMPONS];
static SemaphoreHandle_t image;      // given at each refresh of the glass
static int visible, avant = -1, lumiere = 100;
static volatile bool en_attente;
static bool en_yuv;

static bool IRAM_ATTR fin_image(esp_lcd_panel_handle_t p, esp_lcd_dpi_panel_event_data_t *e, void *ctx) {
  BaseType_t reveil = pdFALSE;
  xSemaphoreGiveFromISR(image, &reveil);
  return reveil == pdTRUE;
}

static void duty(int pct) {
  if (!image) return;                // before carte_ecran
  ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 1023 - 1023 * pct / 100);
  ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
}
void carte_lumiere(int pct) {
  lumiere = pct < 0 ? 0 : pct > 100 ? 100 : pct;
  duty(lumiere);
}

// The start of esp_lcd 5.5.6's own panel record: its buffers and its DMA channel have no public door.
struct tete {
  esp_lcd_panel_t base;
  esp_lcd_dsi_bus_handle_t bus;
  uint8_t virtual_channel, cur_fb_index, num_fbs;
  uint8_t *fbs[3];
  uint32_t h_pixels, v_pixels;
  size_t fb_size, bits_per_pixel;
  lcd_color_format_t in, out;
  dw_gdma_channel_handle_t dma;
};
static struct tete *tete(void) {
  struct tete *p = (struct tete *)panneau;
  const bool sur = p && p->bus == bus && p->num_fbs == CARTE_TAMPONS && p->h_pixels == CARTE_W &&
                   p->v_pixels == CARTE_H && p->bits_per_pixel == 16 && p->fb_size == CARTE_OCTETS && p->dma;
  return sur ? p : NULL;
}

static void noir(uint8_t *p, bool yuv) {
  uint32_t *m = (uint32_t *)p;
  for (int i = 0; i < CARTE_OCTETS / 4; i++) m[i] = yuv ? 0x00800080u : 0;    // U 128, Y 0, V 128, Y 0
  esp_cache_msync(p, CARTE_OCTETS, ESP_CACHE_MSYNC_FLAG_DIR_C2M);
}

// Bus, panel and first refreshes, as at power-on. `garde`: the buffers to go on with.
static esp_err_t allume(bool yuv, bool garde) {
  const esp_lcd_dsi_bus_config_t cb = {
      .bus_id = 0, .num_data_lanes = 2, .phy_clk_src = MIPI_DSI_PHY_CLK_SRC_DEFAULT, .lane_bit_rate_mbps = 900};
  ESP_RETURN_ON_ERROR(esp_lcd_new_dsi_bus(&cb, &bus), TAG, "display link");
  const esp_lcd_dbi_io_config_t ci = {.virtual_channel = 0, .lcd_cmd_bits = 8, .lcd_param_bits = 8};
  ESP_RETURN_ON_ERROR(esp_lcd_new_panel_io_dbi(bus, &ci, &io), TAG, "panel commands");
  const esp_lcd_dpi_panel_config_t cp = {
      .dpi_clk_src = MIPI_DSI_DPI_CLK_SRC_DEFAULT,
      .dpi_clock_freq_mhz = 52,
      .virtual_channel = 0,
      .pixel_format = LCD_COLOR_PIXEL_FORMAT_RGB565,
      .in_color_format = yuv ? LCD_COLOR_FMT_YUV422 : 0,
      .out_color_format = yuv ? LCD_COLOR_FMT_RGB888 : 0,
      .num_fbs = CARTE_TAMPONS,
      .video_timing = {.h_size = CARTE_W, .v_size = CARTE_H,
                       .hsync_pulse_width = 10, .hsync_back_porch = 160, .hsync_front_porch = 160,
                       .vsync_pulse_width = 1, .vsync_back_porch = 23, .vsync_front_porch = 12},
  };
  ESP_RETURN_ON_ERROR(esp_lcd_new_panel_dpi(bus, &cp, &panneau), TAG, "panel");
  if (yuv) {                         // as the JPEG engine writes them: U Y V Y, 0..255
    dsi_brg_dev_t *b = MIPI_DSI_LL_GET_BRG(0);
    mipi_dsi_brg_ll_set_yuv422_pack_order(b, LCD_YUV422_PACK_ORDER_UYVY);
    mipi_dsi_brg_ll_set_yuv_convert_std(b, LCD_YUV_CONV_STD_BT601);
  }
  if (garde) {
    struct tete *p = tete();
    ESP_RETURN_ON_FALSE(p, ESP_ERR_NOT_SUPPORTED, TAG, "another esp_lcd");
    for (int i = 0; i < CARTE_TAMPONS; i++) {
      free(p->fbs[i]);
      p->fbs[i] = tampon[i];
    }
  }

  const gpio_config_t r = {.pin_bit_mask = 1ULL << LCD_RESET, .mode = GPIO_MODE_OUTPUT};
  ESP_RETURN_ON_ERROR(gpio_config(&r), TAG, "reset line");
  gpio_set_level(LCD_RESET, 1);
  vTaskDelay(pdMS_TO_TICKS(5));
  gpio_set_level(LCD_RESET, 0);
  vTaskDelay(pdMS_TO_TICKS(5));
  gpio_set_level(LCD_RESET, 1);
  vTaskDelay(pdMS_TO_TICKS(120));
  const uint8_t reglages[][2] = {{0x80, 0x8B}, {0x81, 0x78}, {0x82, 0x84}, {0x83, 0x88}, {0x84, 0xA8},
                                 {0x85, 0xE3}, {0x86, 0x88}, {0xB2, 0x10}, {0x3A, yuv ? 0x77 : 0x55}};
  for (size_t i = 0; i < sizeof reglages / sizeof reglages[0]; i++)
    ESP_RETURN_ON_ERROR(esp_lcd_panel_io_tx_param(io, reglages[i][0], &reglages[i][1], 1), TAG, "panel settings");
  ESP_RETURN_ON_ERROR(esp_lcd_panel_io_tx_param(io, 0x11, NULL, 0), TAG, "panel awake");
  vTaskDelay(pdMS_TO_TICKS(120));

  const esp_lcd_dpi_panel_event_callbacks_t cbs = {.on_refresh_done = fin_image};
  ESP_RETURN_ON_ERROR(esp_lcd_dpi_panel_register_event_callbacks(panneau, &cbs, NULL), TAG, "refresh events");
  ESP_RETURN_ON_ERROR(esp_lcd_panel_init(panneau), TAG, "panel start");
  void *t[3] = {NULL, NULL, NULL};
  ESP_RETURN_ON_ERROR(esp_lcd_dpi_panel_get_frame_buffer(panneau, 3, &t[0], &t[1], &t[2]), TAG, "buffers");
  for (int i = 0; i < CARTE_TAMPONS; i++) tampon[i] = t[i];
  en_yuv = yuv;
  return ESP_OK;
}

esp_err_t carte_ecran(bool yuv) {
  const ledc_timer_config_t t = {.speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
                                 .timer_num = LEDC_TIMER_0, .freq_hz = 1000, .clk_cfg = LEDC_AUTO_CLK};
  const ledc_channel_config_t c = {.gpio_num = LCD_LUMIERE, .speed_mode = LEDC_LOW_SPEED_MODE,
                                   .channel = LEDC_CHANNEL_0, .timer_sel = LEDC_TIMER_0, .duty = 1023};
  ESP_RETURN_ON_ERROR(ledc_timer_config(&t), TAG, "light");
  ESP_RETURN_ON_ERROR(ledc_channel_config(&c), TAG, "light");
  esp_ldo_channel_handle_t ldo = NULL;
  const esp_ldo_channel_config_t cl = {.chan_id = LCD_LDO, .voltage_mv = 2500};
  ESP_RETURN_ON_ERROR(esp_ldo_acquire_channel(&cl, &ldo), TAG, "display link supply");
  image = xSemaphoreCreateBinary();
  ESP_RETURN_ON_FALSE(image, ESP_ERR_NO_MEM, TAG, "no memory");
  ESP_RETURN_ON_ERROR(allume(yuv, false), TAG, "panel");
  for (int i = 0; i < CARTE_TAMPONS; i++) noir(tampon[i], yuv);
  carte_montre(0);
  return esp_lcd_panel_io_tx_param(io, 0x29, NULL, 0);
}

void carte_format(bool yuv) {
  if (yuv == en_yuv) return;
  struct tete *p = tete();
  if (!p) {
    ESP_LOGE(TAG, "another esp_lcd: the panel stays as it is");
    return;
  }
  duty(0);
  carte_attend(100);
  // The DMA must not run when its panel goes: esp_lcd 5.5 frees the channel without stopping it.
  // Twice: its end-of-picture interrupt may have started it again meanwhile.
  dsi_brg_dev_t *b = MIPI_DSI_LL_GET_BRG(0);
  mipi_dsi_brg_ll_enable_interrupt(b, MIPI_DSI_BRG_LL_EVENT_UNDERRUN, false);
  dw_gdma_channel_abort(p->dma);
  vTaskDelay(pdMS_TO_TICKS(2));
  dw_gdma_channel_abort(p->dma);
  mipi_dsi_brg_ll_enable_dpi_output(b, false);
  mipi_dsi_brg_ll_update_dpi_config(b);
  mipi_dsi_host_ll_enable_video_mode(MIPI_DSI_LL_GET_HOST(0), false);
  for (int i = 0; i < CARTE_TAMPONS; i++) p->fbs[i] = NULL;      // not the driver's to free
  esp_lcd_panel_del(panneau);
  esp_lcd_panel_io_del(io);
  esp_lcd_del_dsi_bus(bus);
  panneau = NULL;
  for (int i = 0; i < CARTE_TAMPONS; i++) noir(tampon[i], yuv);
  esp_err_t err = allume(yuv, true);
  if (err == ESP_OK) err = esp_lcd_panel_io_tx_param(io, 0x29, NULL, 0);
  if (err != ESP_OK) {
    ESP_LOGE(TAG, "the panel did not come back (%s): restarting", esp_err_to_name(err));
    vTaskDelay(pdMS_TO_TICKS(100));
    esp_restart();
  }
  en_attente = false;
  carte_montre(0);
  carte_attend(100);
  duty(lumiere);
}

bool carte_yuv(void) { return en_yuv; }
uint8_t *carte_tampon(int i) { return tampon[i]; }
int carte_visible(void) { return visible; }
int carte_ou(const void *p) {
  for (int i = 0; i < CARTE_TAMPONS; i++)
    if (tampon[i] && (const uint8_t *)p >= tampon[i] && (const uint8_t *)p < tampon[i] + CARTE_OCTETS) return i;
  return -1;
}

bool carte_attend(uint32_t ms) {
  if (!en_attente) return true;
  if (xSemaphoreTake(image, pdMS_TO_TICKS(ms)) != pdTRUE) return false;
  en_attente = false;
  return true;
}
int carte_libre(int pris) {
  for (int essai = 0; essai < 3; essai++) {
    const bool pose = carte_attend(0);
    for (int i = 0; i < CARTE_TAMPONS; i++)
      if (i != visible && i != pris && (pose || i != avant)) return i;
    carte_attend(50);
  }
  for (int i = 0; i < CARTE_TAMPONS; i++)      // the panel stopped refreshing: anything but the one shown
    if (i != visible && i != pris) return i;
  return (visible + 1) % CARTE_TAMPONS;
}
void carte_montre(int i) {
  carte_attend(50);                  // one change at a time: the one before is on the glass
  // One of the driver's own buffers: it writes the cache back and reads that one from the next refresh on.
  if (esp_lcd_panel_draw_bitmap(panneau, 0, 0, CARTE_W, CARTE_H, tampon[i]) != ESP_OK) return;
  avant = visible;
  visible = i;
  xSemaphoreTake(image, 0);
  en_attente = true;
}

// ── The glass (GT911) ─────────────────────────────────────────────────────
static i2c_master_dev_handle_t gt;
static uint16_t gt_w = CARTE_W, gt_h = CARTE_H;
static carte_doigt_t derniers[CARTE_DOIGTS];
static int nb_derniers;

static esp_err_t gt_lit(uint16_t reg, uint8_t *quoi, size_t n) {
  const uint8_t a[2] = {reg >> 8, reg & 0xff};
  return i2c_master_transmit_receive(gt, a, 2, quoi, n, 50);
}

esp_err_t carte_toucher(void) {
  const i2c_master_bus_config_t cb = {.i2c_port = 1, .sda_io_num = I2C_SDA, .scl_io_num = I2C_SCL,
                                      .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
                                      .flags.enable_internal_pullup = 1};
  i2c_master_bus_handle_t i2c;
  ESP_RETURN_ON_ERROR(i2c_new_master_bus(&cb, &i2c), TAG, "I2C");
  const gpio_config_t r = {.pin_bit_mask = 1ULL << TP_RESET, .mode = GPIO_MODE_OUTPUT};
  gpio_config(&r);
  gpio_set_level(TP_RESET, 0);
  vTaskDelay(pdMS_TO_TICKS(10));
  gpio_set_level(TP_RESET, 1);
  vTaskDelay(pdMS_TO_TICKS(100));
  // Its address follows a line this board does not drive: ask at both. No I2C probe, it upsets the chip.
  const uint8_t adresses[] = {0x5D, 0x14};
  for (int i = 0; i < 2; i++) {
    const i2c_device_config_t cd = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = adresses[i],
                                    .scl_speed_hz = 400000};
    if (i2c_master_bus_add_device(i2c, &cd, &gt) != ESP_OK) continue;
    uint8_t nom[4], c[5];
    if (gt_lit(0x8140, nom, 4) == ESP_OK && gt_lit(0x8047, c, 5) == ESP_OK) {
      const uint16_t w = c[1] | c[2] << 8, h = c[3] | c[4] << 8;
      if (w && h) {
        gt_w = w;
        gt_h = h;
      }
      ESP_LOGI(TAG, "glass GT%.4s at 0x%02x, %ux%u", (const char *)nom, adresses[i], gt_w, gt_h);
      return ESP_OK;
    }
    i2c_master_bus_rm_device(gt);
    gt = NULL;
  }
  return ESP_ERR_NOT_FOUND;
}

int carte_doigts(carte_doigt_t *d) {
  static int muet;                   // after five tries in a row, one in fifty: each one waits and fills the log
  if (!gt || (muet > 5 && muet++ % 50)) return -1;
  uint8_t etat;
  if (gt_lit(0x814E, &etat, 1) != ESP_OK) {
    muet++;
    return -1;
  }
  muet = 0;
  if (etat & 0x80) {                 // something new since the last time
    int n = etat & 0x0f;
    if (n > CARTE_DOIGTS) n = CARTE_DOIGTS;
    uint8_t p[CARTE_DOIGTS * 8];
    const esp_err_t err = n ? gt_lit(0x814F, p, n * 8) : ESP_OK;
    const uint8_t lu[3] = {0x81, 0x4E, 0};
    i2c_master_transmit(gt, lu, 3, 50);
    if (err != ESP_OK) return -1;
    for (int i = 0; i < n; i++) {
      const uint8_t *q = p + 8 * i;
      int x = (q[1] | q[2] << 8) * CARTE_W / gt_w, y = (q[3] | q[4] << 8) * CARTE_H / gt_h;
      derniers[i].id = q[0];
      derniers[i].x = x >= CARTE_W ? CARTE_W - 1 : x;
      derniers[i].y = y >= CARTE_H ? CARTE_H - 1 : y;
    }
    nb_derniers = n;
  }
  memcpy(d, derniers, sizeof derniers);
  return nb_derniers;
}

// ── The memory card ───────────────────────────────────────────────────────
static sdmmc_card_t *carte;
static sd_pwr_ctrl_handle_t courant;

esp_err_t carte_sd(const char *ou) {
  esp_err_t err = ESP_FAIL;
  for (int essai = 0; essai < 3; essai++) {
    if (essai) vTaskDelay(pdMS_TO_TICKS(500));     // a card sometimes needs its power cut
    const sd_pwr_ctrl_ldo_config_t cl = {.ldo_chan_id = SD_LDO};
    err = sd_pwr_ctrl_new_on_chip_ldo(&cl, &courant);
    if (err != ESP_OK) return err;
    if (essai) vTaskDelay(pdMS_TO_TICKS(200));
    sdmmc_host_t h = SDMMC_HOST_DEFAULT();
    h.slot = SDMMC_HOST_SLOT_0;
    h.max_freq_khz = SDMMC_FREQ_HIGHSPEED;
    h.pwr_ctrl_handle = courant;
    sdmmc_slot_config_t s = SDMMC_SLOT_CONFIG_DEFAULT();
    s.width = 4;
    s.clk = GPIO_NUM_43;
    s.cmd = GPIO_NUM_44;
    s.d0 = GPIO_NUM_39;
    s.d1 = GPIO_NUM_40;
    s.d2 = GPIO_NUM_41;
    s.d3 = GPIO_NUM_42;
    s.flags |= SDMMC_SLOT_FLAG_INTERNAL_PULLUP;
    const esp_vfs_fat_sdmmc_mount_config_t m = {.format_if_mount_failed = false, .max_files = 4,
                                                .allocation_unit_size = 16 * 1024};
    err = esp_vfs_fat_sdmmc_mount(ou, &h, &s, &m, &carte);
    if (err == ESP_OK) return ESP_OK;
    ESP_LOGW(TAG, "memory card, try %d: %s", essai + 1, esp_err_to_name(err));
    carte = NULL;
    sd_pwr_ctrl_del_on_chip_ldo(courant);
    courant = NULL;
  }
  return err;
}

// The Wi-Fi chip shares the card's controller: only the card goes.
static esp_err_t garde_controleur(void) { return ESP_OK; }
void carte_sd_range(const char *ou) {
  if (!carte) return;
  carte->host.flags &= ~SDMMC_HOST_FLAG_DEINIT_ARG;
  carte->host.deinit = garde_controleur;
  esp_vfs_fat_sdcard_unmount(ou, carte);
  carte = NULL;
  if (courant) sd_pwr_ctrl_del_on_chip_ldo(courant);
  courant = NULL;
}
