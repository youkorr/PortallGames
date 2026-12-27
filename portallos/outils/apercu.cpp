// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// Draws the launcher's pages on a PC, as the board does: see apercu.py.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <string>
#include <vector>
#include "../main/ui/pages.h"

static std::vector<uint32_t> image(LARGEUR * HAUTEUR), heros(HEROS_W * HEROS_H);

static void ecrit(const std::string &nom, const Toile &t) {
  FILE *f = fopen(nom.c_str(), "wb");
  if (!f) exit(1);
  fprintf(f, "P6\n%d %d\n255\n", t.w, t.h);
  for (int i = 0; i < t.w * t.h; ++i) {
    const uint8_t p[3] = {(uint8_t)(t.px[i] >> 16), (uint8_t)(t.px[i] >> 8), (uint8_t)t.px[i]};
    fwrite(p, 1, 3, f);
  }
  fclose(f);
}

int main(int argc, char **argv) {
  if (argc < 3) return 2;
  const std::string ou = argv[1];
  FILE *f = fopen(argv[2], "rb");                     // the card's picture, 3 bytes a pixel
  for (auto &p : heros) {
    uint8_t c[3];
    if (!f || fread(c, 1, 3, f) != 3) return 3;
    p = c[0] << 16 | c[1] << 8 | c[2];
  }
  fclose(f);

  Toile t;
  t.ouvre(image.data(), LARGEUR, HAUTEUR);
  Modele m{};
  m.reseau = Reseau::CONNECTE;
  strcpy(m.ssid, "Livebox");
  strcpy(m.ip, "192.168.1.18");
  m.rssi = -52;
  m.cle = Cle::PRETE;
  strcpy(m.cle_dite, "TP-Link UB5A Adapter, Bluetooth 5.1");
  m.nb_enceintes = 2;
  strcpy(m.enceintes[0].nom, "JBL Flip 6");
  m.enceintes[0] = {"JBL Flip 6", true, true, -1};
  m.enceintes[1] = {"Salon", false, false, -1};
  m.nb_manettes = 2;
  m.manettes[0] = {"8BitDo Pro 2", true, true, 80};
  m.manettes[1] = {"Manette Xbox", false, false, -1};
  m.luminosite = 80;
  m.volume = 65;
  m.mesures = true;
  m.heure = 21;
  m.minute = 47;
  snprintf(m.version, sizeof m.version, "%s", VERSION);

  {
    Pages p;
    p.heros(heros.data());
    p.dessine(t, m);
    ecrit(ou + "/1-accueil.ppm", t);
    p.touche(Touche::DROITE, m);
    p.touche(Touche::DROITE, m);
    p.dessine(t, m);
    ecrit(ou + "/2-manette.ppm", t);
    p.touche(Touche::VALIDE, m);
    p.dessine(t, m);
    ecrit(ou + "/3-bluetooth.ppm", t);
    p.touche(Touche::RETOUR, m);
    for (int i = 0; i < 3; ++i) p.touche(Touche::BAS, m);
    p.touche(Touche::VALIDE, m);
    p.dessine(t, m);
    ecrit(ou + "/4-reglages.ppm", t);
  }
  {
    Pages p;
    p.heros(heros.data());
    Modele v = m;
    v.nb_enceintes = v.nb_manettes = 0;
    p.doigt(800, 150, true, v);
    p.doigt(800, 150, false, v);
    p.dessine(t, v);
    ecrit(ou + "/5-bluetooth-vide.ppm", t);
    v = m;
    v.essai = {true, 0, 0, 0, false, {12.4f, 24, {71, 58}}, {41, 38, {55, 49}}};
    Pages q;
    q.heros(heros.data());
    q.doigt(800, 420, true, v);
    q.doigt(800, 420, false, v);
    q.doigt(700, 330, true, v);
    q.doigt(700, 330, false, v);
    q.dessine(t, v);
    ecrit(ou + "/6-resultat.ppm", t);
  }
  {
    Pages p;
    p.heros(heros.data());
    Modele v = m;
    v.provisoire = true;
    p.dessine(t, v);
    ecrit(ou + "/7-bienvenue.ppm", t);
    std::vector<uint32_t> bande(LARGEUR * BARRE_H), ligne(LARGEUR * LIGNE_H);
    Toile b;
    b.ouvre(bande.data(), LARGEUR, BARRE_H);
    Barre barre;
    barre.ouvre();
    barre.dessine(b, m);
    ecrit(ou + "/8-barre.ppm", b);
    b.ouvre(ligne.data(), LARGEUR, LIGNE_H);
    v.essai = {false, 2, 6, 14, true, {}, {}};
    dessine_ligne(b, "38 images/s     41 Mbit/s     décodage 11 ms     cœurs 55 % et 49 %     enceinte connectée", v);
    ecrit(ou + "/9-ligne.ppm", b);
  }
  {
    // The speed tests, from the home's third card.
    using D = Debit;
    const Vitesse sans = {33.5f, 31.2f, 4.1f, 31}, avec = {24.9f, 12.4f, 9.2f, 84}, net = {31.8f, 28.4f, 13.6f, 41}, rien = {};
    const auto vue = [&](D::Phase p, bool internet, bool son, uint8_t avance, float direct, Vitesse a, Vitesse b, Vitesse c) {
      return D{p, internet, son, avance, direct, a, b, c, c.delai > 0 ? "Cloudflare" : nullptr};
    };
    const struct { const char *nom; D d; } vues[] = {
        {"debit-1", vue(D::REPOS, false, false, 0, 0, rien, rien, rien)},
        {"debit-2-cherche", vue(D::CHERCHE, false, false, 0, 0, rien, rien, rien)},
        {"debit-3-recoit", vue(D::RECOIT, false, false, 24, 34.2f, {0, 0, 4.1f, 31}, rien, rien)},
        {"debit-4-avec", vue(D::RECOIT, false, true, 71, 22.7f, sans, {0, 0, 9.2f, 84}, net)},
        {"debit-5-fini", vue(D::FINI, false, true, 100, 0, sans, avec, rien)},
        {"debit-6-sans-enceinte", vue(D::FINI, false, false, 100, 0, {15.2f, 104, 4.1f, 131}, rien, rien)},
        {"debit-7-personne", vue(D::PERSONNE, false, false, 0, 0, rien, rien, rien)},
        {"debit-8-ancien", vue(D::ANCIEN, false, false, 0, 0, rien, rien, rien)},
        {"debit-9-coupe", vue(D::COUPE, false, false, 30, 0, {0, 0, 4.1f, 31}, rien, rien)},
        {"net-1-recoit", vue(D::RECOIT, true, false, 40, 30.6f, sans, avec, {0, 0, 13.6f, 41})},
        {"net-2-fini", vue(D::FINI, true, false, 100, 0, sans, avec, net)},
        {"net-3-lent", vue(D::FINI, true, false, 100, 0, sans, avec, {12.3f, 0, 213.4f, 1041})},
        {"net-3-rapide", vue(D::FINI, true, false, 100, 0, {15.2f, 14.1f, 4.1f, 131}, rien, net)},
        {"net-4-seul", vue(D::FINI, true, false, 100, 0, rien, rien, net)},
        {"net-5-personne", vue(D::PERSONNE, true, false, 0, 0, sans, avec, rien)},
        {"net-6-refus", vue(D::ANCIEN, true, false, 0, 0, rien, rien, rien)}};
    for (const auto &v : vues) {
      Pages p;
      p.heros(heros.data());
      Modele x = m;
      x.debit = v.d;
      if (!strcmp(v.nom, "debit-6-sans-enceinte")) x.nb_enceintes = 0;
      if (v.d.phase == D::FINI && (v.d.son || v.d.sans.recoit <= 0)) {
        p.dessine(t, x);
        ecrit(ou + (v.d.son ? "/debit-0-accueil.ppm" : "/net-0-accueil.ppm"), t);
      }
      p.doigt(800, 344, true, x);
      p.doigt(800, 344, false, x);
      if (v.d.phase == D::RECOIT && v.d.son) p.touche(Touche::HAUT, x);
      if (!strcmp(v.nom, "net-2-fini"))                   // with a pad: down to Tower, right to the Internet
        for (Touche k : {Touche::HAUT, Touche::BAS, Touche::DROITE}) p.touche(k, x);
      p.dessine(t, x);
      ecrit(ou + "/" + v.nom + ".ppm", t);
    }
  }
  // Every state of the dongle, on the two pages that show it.
  static const struct { Cle c; const char *dite, *nom; } cles[] = {
      {Cle::ABSENTE, "", "absente"}, {Cle::DEMARRE, "", "demarre"}, {Cle::PRETE, "ESP32 2.0.0, Bluetooth 4.2", "atom"},
      {Cle::AUTRE, "Qualcomm/CSR, Bluetooth 2.0 + EDR", "autre"}, {Cle::BLOQUEE, "TP-Link UB5A Adapter, Bluetooth 5.1", "bloquee"},
      {Cle::MUETTE, "", "muette"}, {Cle::PROGRAMME, "", "programme"}, {Cle::COUPEE, "", "coupee"}};
  for (const auto &c : cles) {
    Pages p;
    p.heros(heros.data());
    Modele v = m;
    v.cle = c.c;
    strcpy(v.cle_dite, c.dite);
    if (c.c != Cle::PRETE)
      for (int i = 0; i < 2; ++i) v.enceintes[i].la = v.manettes[i].la = false;
    p.dessine(t, v);
    ecrit(ou + "/cle-" + c.nom + "-1.ppm", t);
    p.doigt(800, 150, true, v);
    p.doigt(800, 150, false, v);
    p.dessine(t, v);
    ecrit(ou + "/cle-" + c.nom + "-2.ppm", t);
  }
  return 0;
}
