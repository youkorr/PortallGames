// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "jpeg.h"

#include <string.h>
#include "carte.h"
#include "driver/jpeg_decode.h"
#include "ecran.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "image.h"

namespace jpeg {
static const char *TAG = "jpeg";
static constexpr size_t LIGNE = 128;             // the engine writes whole cache lines

static jpeg_decoder_handle_t moteur;
static SemaphoreHandle_t verrou;
static bool pret() {
  if (moteur) return true;
  if (!verrou && !(verrou = xSemaphoreCreateMutex())) return false;
  jpeg_decode_engine_cfg_t c = {};
  c.timeout_ms = 1000;
  const esp_err_t err = jpeg_new_decoder_engine(&c, &moteur);
  if (err != ESP_OK) ESP_LOGE(TAG, "no engine (%s)", esp_err_to_name(err));
  return err == ESP_OK;
}

struct Taille {
  int w, h, pw, ph;           // pw, ph: with the blocks of its edges whole
  bool j422;
};
static bool taille(const void *jpg, size_t n, Taille *t) {
  jpeg_decode_picture_info_t i = {};
  if (jpeg_decoder_get_info((const uint8_t *)jpg, n, &i) != ESP_OK || !i.width || !i.height || i.width > 4096 ||
      i.height > 4096)
    return false;
  const bool j420 = i.sample_method == JPEG_DOWN_SAMPLING_YUV420;
  t->j422 = i.sample_method == JPEG_DOWN_SAMPLING_YUV422;
  const int bw = j420 || t->j422 ? 16 : 8, bh = j420 ? 16 : 8;
  t->w = i.width;
  t->h = i.height;
  t->pw = (t->w + bw - 1) / bw * bw;
  t->ph = (t->h + bh - 1) / bh * bh;
  return true;
}
static bool passe(const void *jpg, size_t n, void *out, size_t place, jpeg_dec_output_format_t format) {
  jpeg_decode_cfg_t c = {};
  c.output_format = format;
  c.rgb_order = JPEG_DEC_RGB_ELEMENT_ORDER_BGR;  // little endian, as the panel and the processor read them
  c.conv_std = JPEG_YUV_RGB_CONV_STD_BT601;
  uint32_t ecrits = 0;
  xSemaphoreTake(verrou, portMAX_DELAY);
  const esp_err_t err = jpeg_decoder_process(moteur, &c, (const uint8_t *)jpg, n, (uint8_t *)out, place, &ecrits);
  xSemaphoreGive(verrou);
  return err == ESP_OK;
}
static uint8_t *reserve(size_t n) { return (uint8_t *)heap_caps_aligned_alloc(LIGNE, n, MALLOC_CAP_SPIRAM); }
static size_t octets(const Taille &t) { return ((size_t)t.pw * t.ph * 2 + LIGNE - 1) / LIGNE * LIGNE; }
// Where the picture cannot go straight to its place: RGB565, rows of t.pw pixels. For the game's thread only.
static const uint16_t *a_part(const void *jpg, size_t n, const Taille &t) {
  static uint8_t *px;
  static size_t place;
  const size_t faut = octets(t);
  if (place < faut) {
    heap_caps_free(px);
    px = reserve(faut);
    place = px ? faut : 0;
  }
  return px && passe(jpg, n, px, faut, JPEG_DECODE_OUT_FORMAT_RGB565) ? (const uint16_t *)px : nullptr;
}

bool decode(const void *jpg, size_t n, uint16_t *out, int pas, size_t place, int *w, int *h) {
  Taille t;
  if (!pret() || !taille(jpg, n, &t) || t.w > pas || ((size_t)(t.h - 1) * pas + t.w) * 2 > place) return false;
  *w = t.w;
  *h = t.h;
  const size_t faut = octets(t);
  const bool droit = t.pw == pas && (uintptr_t)out % LIGNE == 0 && faut <= place;
  bool yuv = carte_ou(out) >= 0 && carte_yuv();
  if (yuv && !(droit && t.j422)) {               // the panel must then read RGB565
    ecran::panneau(false);
    yuv = false;
  }
  if (droit) return passe(jpg, n, out, faut, yuv ? JPEG_DECODE_OUT_FORMAT_YUV422 : JPEG_DECODE_OUT_FORMAT_RGB565);
  const uint16_t *px = a_part(jpg, n, t);
  if (!px) return false;
  for (int y = 0; y < t.h; y++) memcpy(out + (size_t)y * pas, px + (size_t)y * t.pw, (size_t)t.w * 2);
  return true;
}
bool decode_tourne(const void *jpg, size_t n, uint16_t *out, int *w, int *h) {
  Taille t;
  if (!pret() || !taille(jpg, n, &t) || t.j422 || t.w != CARTE_W || t.h != CARTE_H) return false;
  const uint16_t *px = a_part(jpg, n, t);
  if (!px) return false;
  image::depuis_rgb565(px, t.pw, 0, 0, t.w, t.h, (uint8_t *)out, 0, carte_yuv());
  *w = t.w;
  *h = t.h;
  return true;
}

bool decode_rgb(const void *jpg, size_t n, uint32_t *out, int w, int h) {
  Taille t;
  if (!pret() || !taille(jpg, n, &t) || t.w != w || t.h != h) return false;
  // The engine reads the file itself: from memory it can reach, 16-byte aligned.
  const size_t na = (n + LIGNE - 1) / LIGNE * LIGNE;
  const size_t faut = ((size_t)t.pw * t.ph * 3 + LIGNE - 1) / LIGNE * LIGNE;
  uint8_t *entree = reserve(na), *px = reserve(faut);
  bool ok = entree && px;
  if (ok) {
    memcpy(entree, jpg, n);
    ok = passe(entree, n, px, faut, JPEG_DECODE_OUT_FORMAT_RGB888);
  }
  if (ok)
    for (int y = 0; y < h; y++) {
      const uint8_t *s = px + (size_t)y * t.pw * 3;
      for (int x = 0; x < w; x++, s += 3) *out++ = (uint32_t)s[2] << 16 | s[1] << 8 | s[0];
    }
  heap_caps_free(entree);
  heap_caps_free(px);
  return ok;
}
}  // namespace jpeg
