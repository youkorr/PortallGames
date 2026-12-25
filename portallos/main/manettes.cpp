// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "manettes.h"

#include <string.h>
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "pad.h"

namespace manettes {
using namespace esphome::usb_bluetooth;

struct Place {
  Pad pad;
  bool la, connue;           // connected; its maker's numbers were given to `pad`
  int8_t joueur;             // -1: none yet
  char nom[24];
};
static Place places[MAX_INPUTS];
static SemaphoreHandle_t verrou;
struct Prise {
  Prise() { xSemaphoreTake(verrou, portMAX_DELAY); }
  ~Prise() { xSemaphoreGive(verrou); }
};
static bool gardees;         // by the launcher
static bool relache = true;  // every button was up since

void lance() {
  verrou = xSemaphoreCreateMutex();
  for (Place &p : places) p.joueur = -1;
}

void presence(uint8_t i, bool la, const char *nom) {
  if (i >= MAX_INPUTS) return;
  Prise v;
  Place &p = places[i];
  strlcpy(p.nom, nom, sizeof p.nom);
  if (la == p.la) return;
  p.la = la;
  p.connue = false;
  p.joueur = -1;
  p.pad.branche(0, 0);
}
static void prend_place(Place &p) {  // the first player free
  for (int8_t j = 0; j < PAPP_MAX_PLAYERS; j++) {
    bool pris = false;
    for (const Place &q : places) pris |= q.la && q.joueur == j;
    if (!pris) {
      p.joueur = j;
      return;
    }
  }
}
void rapport(uint8_t i, const InputDevice &d, const uint8_t *r, uint16_t n) {
  if (i >= MAX_INPUTS || !d.map || !d.map->ready()) return;
  Prise v;
  Place &p = places[i];
  if (!p.connue || p.pad.vid() != d.vendor) {
    p.pad.branche(d.vendor, d.product);
    p.connue = true;
  }
  p.la = true;
  d.map->decode(r, n, [&](const HidField &f, int32_t x) {
    if (!f.array) p.pad.champ(f.usage_page, f.usage, x, f.logical_min, f.logical_max);
  });
  p.pad.fin();
  if (p.joueur < 0 && p.pad.vrai()) prend_place(p);
}

bool joueur(int i, papp_gamepad_t *out) {
  Prise v;
  uint32_t bas = 0;
  for (const Place &p : places)
    if (p.la) bas |= p.pad.boutons();
  if (!gardees && !bas) relache = true;
  for (const Place &p : places) {
    if (!p.la || p.joueur != i) continue;
    *out = p.pad.etat();
    if (gardees || !relache) {
      out->buttons = 0;
      out->lx = out->ly = out->rx = out->ry = 0;
      out->lt = out->rt = 0;
    }
    memcpy(out->name, p.nom, sizeof out->name);
    return true;
  }
  return false;
}
void garde(bool oui) {
  Prise v;
  gardees = oui;
  relache = false;
}
int nombre() {
  Prise v;
  int n = 0;
  for (const Place &p : places) n += p.la;
  return n;
}

// ── Keys ──────────────────────────────────────────────────────────────────
static uint32_t en_touches(const Pad &p) {       // one bit a Touche
  const papp_gamepad_t &e = p.etat();
  const uint32_t b = e.buttons;
  constexpr int LOIN = 18000;
  uint32_t t = 0;
  const auto met = [&](Touche k, bool oui) { t |= oui ? 1u << (unsigned)k : 0; };
  const bool x = abs(e.lx) > abs(e.ly);
  met(Touche::HAUT, b & PAPP_BTN_UP || (!x && e.ly < -LOIN));
  met(Touche::BAS, b & PAPP_BTN_DOWN || (!x && e.ly > LOIN));
  met(Touche::GAUCHE, b & PAPP_BTN_LEFT || (x && e.lx < -LOIN));
  met(Touche::DROITE, b & PAPP_BTN_RIGHT || (x && e.lx > LOIN));
  met(Touche::VALIDE, b & (PAPP_BTN_A | PAPP_BTN_START));
  met(Touche::RETOUR, b & PAPP_BTN_B);
  return t;
}
bool touche(Touche *k) {
  static uint32_t avant;
  static int64_t encore;
  uint32_t t = 0;
  {
    Prise v;
    for (const Place &p : places)
      if (p.la && p.pad.vrai()) t |= en_touches(p.pad);
  }
  const int64_t ici = esp_timer_get_time();
  uint32_t neuf = t & ~avant;
  avant = t;
  constexpr uint32_t SENS = 0xf;                 // HAUT, BAS, GAUCHE, DROITE
  static_assert((unsigned)Touche::DROITE == 3, "the four directions come first");
  if (neuf) {
    encore = ici + 400000;
  } else if (t & SENS && ici >= encore) {
    neuf = t & SENS;
    encore = ici + 110000;
  }
  for (unsigned i = 0; i < 6; i++)
    if (neuf >> i & 1) {
      *k = (Touche)i;
      return true;
    }
  return false;
}
bool maison() {
  static bool avant, tenus_dits;
  static int64_t depuis;
  uint32_t b = 0;
  bool deux = false;
  {
    Prise v;
    for (const Place &p : places) {
      if (!p.la) continue;
      b |= p.pad.boutons();
      constexpr uint32_t DEUX = PAPP_BTN_SELECT | PAPP_BTN_START;
      deux |= (p.pad.boutons() & DEUX) == DEUX;
    }
  }
  const bool la = b & PAPP_BTN_HOME;
  bool oui = la && !avant;
  avant = la;
  if (!deux) {
    depuis = 0;
    tenus_dits = false;
  } else if (!depuis) {
    depuis = esp_timer_get_time();
  } else if (!tenus_dits && esp_timer_get_time() - depuis > 1000000) {
    tenus_dits = oui = true;
  }
  return oui;
}
}  // namespace manettes
