// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "ecran.h"

#include <string.h>
#include "carte.h"
#include "driver/ppa.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "image.h"
#include "ui/pages.h"

namespace ecran {
static const char *TAG = "ecran";
static_assert(LARGEUR == CARTE_W && HAUTEUR == CARTE_H, "the pages are drawn for this panel");

static SemaphoreHandle_t verrou;     // the pages' task, the game's and the one that shows its small pictures
struct Prise {
  Prise() { xSemaphoreTake(verrou, portMAX_DELAY); }
  ~Prise() { xSemaphoreGive(verrou); }
};

static Toile la_toile;
static Zone retard[CARTE_TAMPONS];   // what each buffer lacks of the page
static bool en_jeu, image_du_jeu;
static int au_jeu = -1;              // the buffer the game draws in
static int64_t vue_a;                // when its last picture came
static uint32_t derniere;            // the app's own screen on the glass (its fingerprint), 0: something else
static ppa_client_handle_t ppa;

struct UneBande {
  Toile t;
  int rang, rangs;                   // rows of the panel
  uint8_t *px, *dessous;             // as the panel reads them; what the game had there
  bool voulue, posee, changee;
  size_t octets() const { return (size_t)rangs * CARTE_W * 2; }
  uint8_t *dans(int i) const { return carte_tampon(i) + (size_t)rang * CARTE_W * 2; }
  void convertit() {
    image::depuis_rgb888(t.px - (size_t)(CARTE_H - rang - rangs) * t.pas, t.pas, 0, CARTE_H - rang - rangs, CARTE_W, rangs,
                         px, rang, carte_yuv());
  }
};
static UneBande bandes[2];

static void *grand(size_t n) {
  void *p = heap_caps_aligned_calloc(128, 1, n, MALLOC_CAP_SPIRAM);
  if (!p) ESP_LOGE(TAG, "no memory for %u bytes", (unsigned)n);
  return p;
}

esp_err_t ouvre() {
  verrou = xSemaphoreCreateMutex();
  uint32_t *px = (uint32_t *)grand(LARGEUR * HAUTEUR * 4);
  if (!verrou || !px) return ESP_ERR_NO_MEM;
  la_toile.ouvre(px, LARGEUR, HAUTEUR);
  bandes[BARRE].rang = 0;                                  // the bottom of the picture: the panel's first rows
  bandes[BARRE].rangs = BARRE_H;
  bandes[LIGNE].rang = CARTE_H - LIGNE_H;
  bandes[LIGNE].rangs = LIGNE_H;
  for (UneBande &b : bandes) {
    uint32_t *t = (uint32_t *)grand(b.octets() * 2);
    b.px = (uint8_t *)grand(b.octets());
    b.dessous = (uint8_t *)grand(b.octets());
    if (!t || !b.px || !b.dessous) return ESP_ERR_NO_MEM;
    b.t.ouvre(t, CARTE_W, b.rangs);
  }
  ppa_client_config_t c = {};
  c.oper_type = PPA_OPERATION_SRM;
  c.max_pending_trans_num = 1;
  const esp_err_t err = ppa_register_client(&c, &ppa);
  if (err != ESP_OK) return err;
  for (Zone &z : retard) z = {0, 0, LARGEUR, HAUTEUR};
  return carte_ecran(true);
}

static void format(bool yuv) {       // under the lock
  if (yuv == carte_yuv()) return;
  carte_format(yuv);                                       // black, all of them: the game keeps the one it draws in
  if (carte_visible() == au_jeu) carte_montre(carte_libre(au_jeu));
  carte_attend(50);
  for (Zone &z : retard) z = {0, 0, LARGEUR, HAUTEUR};
  image_du_jeu = false;
  for (UneBande &b : bandes) {
    b.posee = false;
    if (b.voulue) b.convertit();
  }
}
bool panneau(bool yuv) {
  Prise p;
  format(yuv);
  return carte_yuv() == yuv;
}

// ── The pages ─────────────────────────────────────────────────────────────
Toile &toile() { return la_toile; }
void page(const Zone &demande) {
  Zone z = demande.dans({0, 0, LARGEUR, HAUTEUR});
  if (z.vide()) return;
  const int x1 = (z.x + z.w + 1) & ~1;                     // two pixels share their colour
  z.x &= ~1;
  z.w = x1 - z.x;
  Prise p;
  for (Zone &r : retard) r = r.vide() ? z : r.avec(z);
  if (en_jeu) return;
  format(true);
  const int i = carte_libre(-1);
  const Zone &r = retard[i];
  image::depuis_rgb888(la_toile.px, la_toile.pas, r.x, r.y, r.w, r.h, carte_tampon(i), 0, carte_yuv());
  retard[i] = {0, 0, 0, 0};
  carte_montre(i);
}

// ── A game ────────────────────────────────────────────────────────────────
void jeu(bool oui) {
  Prise p;
  en_jeu = oui;
  image_du_jeu = false;
  au_jeu = -1;
  for (UneBande &b : bandes) b.voulue = b.posee = b.changee = false;
  for (Zone &z : retard) z = {0, 0, LARGEUR, HAUTEUR};
}

static void pose_bandes(int i) {     // over the picture in buffer i, which goes on the glass
  for (UneBande &b : bandes) {
    if (b.voulue) {
      memcpy(b.dessous, b.dans(i), b.octets());
      memcpy(b.dans(i), b.px, b.octets());
    }
    b.posee = b.voulue;
    b.changee = false;
  }
  image_du_jeu = true;
  vue_a = esp_timer_get_time();
}

uint8_t *tampon() {
  Prise p;
  if (au_jeu < 0) au_jeu = carte_libre(-1);
  return carte_tampon(au_jeu);
}
void montre(uint8_t *t) {
  const int i = carte_ou(t);
  if (i < 0) return;
  Prise p;
  derniere = 0;
  pose_bandes(i);
  carte_montre(i);
  au_jeu = -1;
}

void lache() {
  Prise p;
  au_jeu = -1;
}

static uint32_t empreinte(const uint16_t *px, int w, int h, int pas) {
  uint32_t e = 2166136261u;
  for (int y = 0; y < h; y++) {
    const uint32_t *l = (const uint32_t *)(px + (size_t)y * pas);
    for (int x = 0; x < w / 2; x++) e = (e ^ l[x]) * 16777619u;
  }
  return e;
}

void montre_image(const uint16_t *px, int w, int h, int pas, bool video) {
  // The app draws its waiting screen again twenty times a second: once is enough.
  const bool entiere = w == CARTE_W && h == CARTE_H;
  const uint32_t e = video ? 0 : empreinte(px, w, h, pas);
  Prise p;
  bool change = bandes[BARRE].changee || bandes[LIGNE].changee || !image_du_jeu;
  if (!video && !change && e == derniere) return;
  derniere = e;
  if (video || !entiere) format(false);                    // only then can the chip's scaler write for the panel
  const int i = carte_libre(-1);
  if (carte_yuv()) {
    image::depuis_rgb565(px, pas, 0, 0, w, h, carte_tampon(i), 0, true);
  } else {
    // It stretches by sixteenths: the nearest below, and black around.
    const int sx = CARTE_W * 16 / w, sy = CARTE_H * 16 / h, lw = w * sx / 16, lh = h * sy / 16;
    const int ox = (CARTE_W - lw) / 2, oy = (CARTE_H - lh) / 2;
    ppa_srm_oper_config_t c = {};
    c.in.buffer = px;
    c.in.pic_w = pas;
    c.in.pic_h = h;
    c.in.block_w = w;
    c.in.block_h = h;
    c.in.srm_cm = PPA_SRM_COLOR_MODE_RGB565;
    c.out.buffer = carte_tampon(i);
    c.out.buffer_size = CARTE_OCTETS;
    c.out.pic_w = CARTE_W;
    c.out.pic_h = CARTE_H;
    c.out.block_offset_x = ox;
    c.out.block_offset_y = oy;
    c.out.srm_cm = PPA_SRM_COLOR_MODE_RGB565;
    c.rotation_angle = PPA_SRM_ROTATION_ANGLE_180;
    c.scale_x = sx / 16.0f;
    c.scale_y = sy / 16.0f;
    c.mode = PPA_TRANS_MODE_BLOCKING;
    const esp_err_t err = ppa_do_scale_rotate_mirror(ppa, &c);
    if (err != ESP_OK) {
      static bool dit;
      if (!dit) ESP_LOGE(TAG, "%dx%d was not drawn (%s)", w, h, esp_err_to_name(err));
      dit = true;
      return;
    }
    uint16_t *t = (uint16_t *)carte_tampon(i);             // the bands leave their ends there
    for (int y = 0; y < CARTE_H; y++, t += CARTE_W)
      if (y < oy || y >= oy + lh) memset(t, 0, CARTE_W * 2);
      else
        for (int x = 0; x < ox; x++) t[x] = t[CARTE_W - 1 - x] = 0;
  }
  pose_bandes(i);
  carte_montre(i);
}

// ── Over the game ─────────────────────────────────────────────────────────
Toile &bande(Bande b) { return bandes[b].t; }
void bande_montre(Bande quoi, bool oui) {
  UneBande &b = bandes[quoi];
  Prise p;
  if (!oui && !b.voulue) return;
  if (oui) b.convertit();
  b.voulue = oui && en_jeu;
  b.changee = true;
}
void bandes_a_jour() {
  Prise p;
  if (!en_jeu || !image_du_jeu || !(bandes[BARRE].changee || bandes[LIGNE].changee)) return;
  if (esp_timer_get_time() - vue_a < 100000) return;       // the next picture brings them
  const int v = carte_visible(), i = carte_libre(au_jeu);
  memcpy(carte_tampon(i), carte_tampon(v), CARTE_OCTETS);
  for (UneBande &b : bandes)
    if (b.posee) memcpy(b.dans(i), b.dessous, b.octets());
  const int64_t avant = vue_a;
  pose_bandes(i);
  vue_a = avant;
  carte_montre(i);
}
}  // namespace ecran
