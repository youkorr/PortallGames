// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Who has the glass: the launcher's pages, or a game with, over it, the launcher's bar and line of figures.
#pragma once
#include <stdint.h>
#include "esp_err.h"
#include "ui/toile.h"

namespace ecran {

esp_err_t ouvre();

// ── The pages ─────────────────────────────────────────────────────────────
Toile &toile();                      // LARGEUR x HAUTEUR
void page(const Zone &z);            // puts this part of it on the glass

// ── A game ────────────────────────────────────────────────────────────────
void jeu(bool oui);                  // it takes the glass, or gives it back (the pages then draw everything again)
bool panneau(bool yuv);              // what the panel reads. Changing takes 0.3 s in the dark
// Panel pictures: decoded where the panel reads them, upside down like it, in what it reads.
uint8_t *tampon();
void montre(uint8_t *tampon);
void lache();                        // the one tampon() gave will not come back
// Ordinary ones, RGB565, w x h: turned and stretched over the glass. `video`: many a second.
void montre_image(const uint16_t *px, int w, int h, int pas, bool video);

enum Bande { BARRE, LIGNE };
Toile &bande(Bande b);               // to draw it in
void bande_montre(Bande b, bool oui);
void bandes_a_jour();                // now and then: a game that sends no picture has them too

}  // namespace ecran
