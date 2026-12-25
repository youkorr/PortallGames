// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
//
// The Waveshare ESP32-P4-WIFI6-Touch-LCD-7B: its panel, light, glass and memory card.
// Wiring and timings are the ones measured on the board by the Mallow port (youkorr).
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

#define CARTE_W 1024
#define CARTE_H 600
#define CARTE_TAMPONS 3
#define CARTE_OCTETS (CARTE_W * CARTE_H * 2)

// The panel, black, its light still off. Pictures are two bytes a pixel, upside down like the panel in its case:
// yuv = U Y V Y with 8 bits of light a pixel (the panel then gets 24-bit colours), else RGB565.
esp_err_t carte_ecran(bool yuv);
// The other kind of picture. Everything is made again as at power-on: 0.3 s in the dark. The buffers stay, black.
void carte_format(bool yuv);
bool carte_yuv(void);

uint8_t *carte_tampon(int i);
int carte_ou(const void *p);         // which buffer an address is in, or -1
int carte_libre(int pris);           // a buffer neither on the glass nor next on it, nor `pris`
void carte_montre(int i);            // on the glass from the next refresh; waits for the one before
bool carte_attend(uint32_t ms);      // true once the last carte_montre is on the glass
int carte_visible(void);
void carte_lumiere(int pct);

typedef struct {
  uint8_t id;
  int16_t x, y;                      // as the picture is seen
} carte_doigt_t;
#define CARTE_DOIGTS 5
esp_err_t carte_toucher(void);
int carte_doigts(carte_doigt_t *d);  // fingers on the glass (0..CARTE_DOIGTS), -1 when the controller is mute

esp_err_t carte_sd(const char *ou);  // mounts the memory card
void carte_sd_range(const char *ou); // unmounts it and cuts its power

#ifdef __cplusplus
}
#endif
