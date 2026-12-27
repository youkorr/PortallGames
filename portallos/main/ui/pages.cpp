// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "pages.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

// ── Colours: those of the PortallGames logo on a violet night ─────────────
static constexpr uint32_t CYAN = 0x00e4ff, CORAIL = 0xff5c5a, MENTHE = 0x2bfbb5, OR = 0xffce5c;
static constexpr uint32_t BLANC = 0xf6f1fa, GRIS = 0xb7a9cb, OMBRE = 0x8a7ba3;
static constexpr uint32_t NUIT_H = 0x1b1032, NUIT_B = 0x0d0719;
static constexpr uint32_t CARTE_H = 0x2f1f4e, CARTE_B = 0x241740;
static constexpr int MARGE = 32, HAUT_PAGE = 92;

// ── Little pictures ───────────────────────────────────────────────────────
static void logo(Toile &t, float x, float y, float s) {
  const float e = s * 0.092f, r = s * 0.2f, g = x + e / 2, h = y + e / 2, d = x + s - e / 2, b = y + s - e / 2;
  const Couleur c = teinte(CYAN);
  t.arc(g + r, h + r, r, e, 180, 270, c);
  t.arc(d - r, h + r, r, e, 270, 360, c);
  t.arc(g + r, b - r, r, e, 90, 180, c);
  t.arc(d - r, b - r, r, e, 0, 90, c);
  t.trait(g + r, h, d - r, h, e, c);
  t.trait(g + r, b, d - r, b, e, c);
  t.trait(g, h + r, g, b - r, e, c);
  t.trait(d, h + r, d, y + s * 0.255f, e, c);
  t.trait(d, b - r, d, y + s * 0.745f, e, c);
  const float k = s * 0.07f;
  t.triangle(x + s * 0.23f + k, y + s * 0.2f + k, x + s * 0.78f - k * 1.4f, y + s * 0.5f, x + s * 0.23f + k,
             y + s * 0.8f - k, k, c);
  t.disque(x + s * 0.89f, y + s * 0.405f, s * 0.085f, teinte(CORAIL));
  t.disque(x + s * 0.89f, y + s * 0.61f, s * 0.085f, teinte(MENTHE));
}
static void icone_wifi(Toile &t, float cx, float bas, float s, int niveau, uint32_t vif) {
  const Couleur pale = teinte(vif, 60), c = teinte(vif);
  t.disque(cx, bas - s * 0.09f, s * 0.09f, niveau > 0 ? c : pale);
  for (int i = 1; i <= 3; ++i)
    t.arc(cx, bas - s * 0.09f, s * 0.27f * i, s * 0.11f, 226, 314, niveau >= i ? c : pale);
}
static void icone_bt(Toile &t, float cx, float cy, float s, Couleur c) {
  const float e = s * 0.09f, w = s * 0.24f, h = s * 0.5f, q = s * 0.25f;
  t.trait(cx, cy - h, cx, cy + h, e, c);
  t.trait(cx, cy - h, cx + w, cy - q, e, c);
  t.trait(cx + w, cy - q, cx - w, cy + q, e, c);
  t.trait(cx, cy + h, cx + w, cy + q, e, c);
  t.trait(cx + w, cy + q, cx - w, cy - q, e, c);
}
static void icone_enceinte(Toile &t, float cx, float cy, float s, Couleur c) {
  const int w = (int)(s * 0.62f), h = (int)s;
  t.contour({(int)(cx - w / 2), (int)(cy - h / 2), w, h}, s * 0.16f, s * 0.09f, c);
  t.disque(cx, cy - s * 0.22f, s * 0.075f, c);
  t.arc(cx, cy + s * 0.14f, s * 0.15f, s * 0.09f, 0, 360, c);
}
static void icone_manette(Toile &t, float cx, float cy, float s, Couleur c) {
  const float e = s * 0.085f;
  const int w = (int)(s * 1.12f), h = (int)(s * 0.66f);
  t.contour({(int)(cx - w / 2), (int)(cy - h / 2), w, h}, h * 0.5f, e, c);
  const float gx = cx - s * 0.27f;
  t.trait(gx - s * 0.11f, cy, gx + s * 0.11f, cy, e, c);
  t.trait(gx, cy - s * 0.11f, gx, cy + s * 0.11f, e, c);
  t.disque(cx + s * 0.2f, cy + s * 0.07f, s * 0.062f, c);
  t.disque(cx + s * 0.35f, cy - s * 0.07f, s * 0.062f, c);
}
static void icone_reglages(Toile &t, float cx, float cy, float s, Couleur c, Couleur fond) {
  const float e = s * 0.085f, w = s * 0.46f;
  const float ou[3] = {0.18f, -0.2f, 0.06f};
  for (int i = 0; i < 3; ++i) {
    const float y = cy + (i - 1) * s * 0.31f, x = cx + ou[i] * s;
    t.trait(cx - w, y, cx + w, y, e, c);
    t.disque(x, y, s * 0.135f, fond);
    t.arc(x, y, s * 0.105f, e, 0, 360, c);
  }
}
static void icone_debit(Toile &t, float cx, float cy, float s, Couleur c) {
  const float r = s * 0.44f, e = s * 0.085f, y = cy + s * 0.16f;
  t.arc(cx, y, r, e, 160, 380, c);
  t.trait(cx, y, cx + s * 0.2f, y - s * 0.24f, e, c);
  t.disque(cx, y, s * 0.075f, c);
}
static void chevron(Toile &t, float x, float y, float s, int sens, Couleur c) {
  t.trait(x - sens * s * 0.25f, y - s * 0.5f, x + sens * s * 0.25f, y, s * 0.16f, c);
  t.trait(x + sens * s * 0.25f, y, x - sens * s * 0.25f, y + s * 0.5f, s * 0.16f, c);
}
static void croix(Toile &t, float x, float y, float s, Couleur c) {
  t.trait(x - s / 2, y - s / 2, x + s / 2, y + s / 2, s * 0.17f, c);
  t.trait(x - s / 2, y + s / 2, x + s / 2, y - s / 2, s * 0.17f, c);
}
static int touche_dessin(Toile &t, int x, int y, const char *nom, const char *dit) {
  const int l = Toile::largeur(police_petite, nom), w = l + 16 < 28 ? 28 : l + 16;
  t.contour({x, y - 19, w, 26}, 8, 1.6f, teinte(GRIS, 200));
  t.texte_centre(police_petite, x + w / 2, y - 1, nom, teinte(BLANC));
  return x + w + 10 + t.texte(police_petite, x + w + 10, y - 1, dit, teinte(GRIS)) + 26;
}

static void virgule(char *s) {
  for (; *s; ++s)
    if (*s == '.') *s = ',';
}
static int niveau_wifi(int rssi) { return rssi == 0 ? 0 : rssi > -58 ? 3 : rssi > -68 ? 2 : 1; }
static const Appareil *enceinte(const Modele &m) {        // the one the sound goes to
  for (int i = 0; i < m.nb_enceintes; ++i)
    if (m.enceintes[i].choisi) return &m.enceintes[i];
  return m.nb_enceintes ? &m.enceintes[0] : nullptr;
}
static bool enceinte_la(const Modele &m) {
  for (int i = 0; i < m.nb_enceintes; ++i)
    if (m.enceintes[i].la) return true;
  return false;
}
static int manettes_la(const Modele &m) {
  int n = 0;
  for (int i = 0; i < m.nb_manettes; ++i) n += m.manettes[i].la;
  return n;
}
static const char *mot_cle(Cle c) {                       // where a device would be
  switch (c) {
    case Cle::ABSENTE: return "Pas de clé Bluetooth";
    case Cle::DEMARRE: return "La clé démarre…";
    case Cle::AUTRE: return "Redémarre pour cette clé";
    case Cle::BLOQUEE: return "Clé bloquée, redémarre";
    case Cle::MUETTE: return "La clé ne répond pas";
    case Cle::PROGRAMME: return "Clé sans programme";
    case Cle::COUPEE: return "Bluetooth coupé";
    case Cle::PRETE: break;
  }
  return "";
}
static const char *aide_cle(Cle c) {
  switch (c) {
    case Cle::ABSENTE: return "Une clé USB Bluetooth, ou une carte Atom Lite préparée comme clé, dans la prise USB de l’écran.";
    case Cle::DEMARRE: return "Cela prend quelques secondes.";
    case Cle::AUTRE:
      return "Ce n’est pas la clé du démarrage : l’écran doit redémarrer pour s’en servir. "
             "Chaque clé a sa propre liste d’appareils.";
    case Cle::BLOQUEE:
      return "Le Bluetooth n’a pas fini de démarrer. Redémarre l’écran avec la clé branchée ; "
             "si cela recommence, essaie une autre clé.";
    case Cle::MUETTE: return "Elle est branchée mais ne dit rien. Retire-la, compte jusqu’à trois et remets-la.";
    case Cle::PROGRAMME: return "Une carte ESP32 a besoin du programme de clé Bluetooth, en version 2 ou plus récente.";
    case Cle::COUPEE:
      return "L’écran s’est arrêté trois fois de suite : il a démarré sans Bluetooth. Redémarre-le pour réessayer.";
    case Cle::PRETE: break;
  }
  return "Le Wi-Fi se coupe pendant la recherche et revient tout seul. "
         "Ensuite, tes appareils se reconnectent sans recherche.";
}

// ── What every page has ───────────────────────────────────────────────────
void Pages::fond(Toile &t) const { t.degrade({0, 0, LARGEUR, HAUTEUR}, teinte(NUIT_H), teinte(NUIT_B)); }

void Pages::bandeau(Toile &t, const Modele &m, const char *titre) const {
  if (Zone{0, 0, LARGEUR, 88}.dans(t.vue).vide()) return;
  if (titre) {
    t.texte(police_grande, 92, 55, titre, teinte(BLANC));
  } else {
    logo(t, MARGE, 24, 42);
    const int l = t.texte(police_grande, MARGE + 56, 55, "Portall", teinte(BLANC));
    t.texte(police_grande, MARGE + 56 + l, 55, "OS", teinte(CYAN));
  }
  int x = LARGEUR - MARGE;
  if (m.heure >= 0) {
    char h[12];
    snprintf(h, sizeof h, "%02d:%02d", m.heure, m.minute);
    x -= Toile::largeur(police_grande, h);
    t.texte(police_grande, x, 55, h, teinte(BLANC));
    x -= 26;
  }
  icone_wifi(t, x - 15, 56, 30, m.reseau == Reseau::CONNECTE ? niveau_wifi(m.rssi) : 0,
             m.reseau == Reseau::CONNECTE ? BLANC : OMBRE);
  x -= 52;
  const Appareil *e = enceinte(m);
  const bool lie = (e && e->la) || manettes_la(m);
  icone_bt(t, x - 4, 46, 23, lie ? teinte(CYAN) : teinte(OMBRE, m.cle == Cle::PRETE ? 255 : 110));
}

void Pages::aides(Toile &t, const Modele &m) const {
  if (Zone{0, 500, LARGEUR, 100}.dans(t.vue).vide()) return;
  const int y = 561;
  if (m.message[0]) {
    const int l = Toile::largeur(police_forte, m.message), w = l + 56 > LARGEUR - 64 ? LARGEUR - 64 : l + 56;
    const Zone z = {(LARGEUR - w) / 2, y - 32, w, 50};
    t.carte(z, 25, teinte(0x3b2a60));
    t.contour(z, 25, 1.5f, teinte(CYAN, 170));
    t.texte_centre(police_forte, LARGEUR / 2, y, m.message, teinte(BLANC), w - 40);
    return;
  }
  char s[80];
  if (m.reseau == Reseau::CONNECTE) snprintf(s, sizeof s, "%s   ·   %s", m.ssid, m.ip);
  else if (m.reseau == Reseau::RECHERCHE) snprintf(s, sizeof s, "Connexion à %s…", m.ssid[0] ? m.ssid : "ton Wi-Fi");
  else if (m.reseau == Reseau::SANS_CARTE) snprintf(s, sizeof s, "Pas de réseau enregistré sur la carte SD");
  else snprintf(s, sizeof s, "Pas de Wi-Fi");
  if (manette_) {
    int x = MARGE;
    x = touche_dessin(t, x, y, "A", "Ouvrir");
    if (page_ != ACCUEIL) x = touche_dessin(t, x, y, "B", "Retour");
    touche_dessin(t, x, y, "Croix", "Choisir");
    t.texte_droite(police_petite, LARGEUR - MARGE, y - 1, s, teinte(OMBRE), 460);
  } else {
    t.texte(police_petite, MARGE, y - 1, s, teinte(OMBRE), 600);
    snprintf(s, sizeof s, "Version %s", m.version);
    t.texte_droite(police_petite, LARGEUR - MARGE, y - 1, s, teinte(OMBRE), 330);
  }
}

static void pose_carte(Toile &t, const Zone &z, bool vise, bool tenu, float rayon = 20) {
  if (z.plus(20).dans(t.vue).vide()) return;
  if (vise) t.halo(z, rayon, 18, teinte(CYAN, 120));
  else t.halo(z, rayon, 14, teinte(0x05020c, 120), 4);
  t.carte(z, rayon, teinte(tenu ? 0x46306f : CARTE_H), teinte(tenu ? 0x38265c : CARTE_B));
  if (vise) t.contour(z, rayon, 3, teinte(CYAN));
  else t.contour(z, rayon, 1, teinte(BLANC, 26));
}
static void bouton_plein(Toile &t, const Zone &z, const char *dit, bool vise, bool tenu, bool premier,
                         bool danger = false) {
  if (z.plus(20).dans(t.vue).vide()) return;
  const uint32_t fond = danger ? CORAIL : BLANC;
  if (vise) t.halo(z, 99, 18, teinte(danger ? CORAIL : CYAN, 130));
  if (premier || danger) {
    t.carte(z, 99, teinte(tenu ? GRIS : fond));
    t.texte_centre(police_forte, z.x + z.w / 2, z.y + z.h / 2 + 7, dit, teinte(NUIT_B), z.w - 24);
  } else {
    t.carte(z, 99, teinte(tenu ? 0x46306f : CARTE_H));
    t.contour(z, 99, 1.6f, teinte(GRIS, 150));
    t.texte_centre(police_forte, z.x + z.w / 2, z.y + z.h / 2 + 7, dit, teinte(BLANC), z.w - 24);
  }
  if (vise) t.contour(z.plus(4), 99, 2.4f, teinte(CYAN));
}

// ── The buttons of each page ──────────────────────────────────────────────
static constexpr uint8_t NULLE_PART = 255;
static constexpr int RANG_Y = 136, RANG_H = 62, RANG_PAS = 70, COL_W = 468, COL_D = LARGEUR - MARGE - COL_W;

int Pages::boutons(const Modele &m, Bouton *b) const {
  int n = 0;
  auto un = [&](Zone z, Action a, int valeur = 0, uint8_t vers = NULLE_PART, bool curseur = false, bool danger = false) {
    b[n++] = {z, a, valeur, vers, curseur, danger};
  };
  if (m.provisoire) {
    un({232, 398, 268, 58}, Action::GARDER);
    un({524, 398, 268, 58}, Action::AUTRE_LAUNCHER);
    return n;
  }
  if (page_ == ACCUEIL) {
    un({MARGE, HAUT_PAGE, HEROS_W, HEROS_H}, Action::JOUER);
    un({660, HAUT_PAGE, 332, 88}, Action::RIEN, 0, BLUETOOTH);
    un({660, HAUT_PAGE + 104, 332, 88}, Action::RIEN, 1, BLUETOOTH);
    un({660, HAUT_PAGE + 208, 332, 88}, Action::RIEN, 0, DEBIT);
    un({660, HAUT_PAGE + 312, 332, 88}, Action::RIEN, 0, REGLAGES);
    return n;
  }
  un({20, 18, 58, 58}, Action::RIEN, 0, page_ == RESULTAT ? REGLAGES : ACCUEIL);
  if (page_ == BLUETOOTH) {
    for (int i = 0; i < m.nb_enceintes; ++i) {
      un({MARGE, RANG_Y + i * RANG_PAS, COL_W - 70, RANG_H}, Action::CHOISIR_ENCEINTE, i);
      un({MARGE + COL_W - 60, RANG_Y + i * RANG_PAS, 60, RANG_H}, Action::OUBLIER_ENCEINTE, i, NULLE_PART, false, true);
    }
    for (int i = 0; i < m.nb_manettes; ++i)
      un({COL_D + COL_W - 60, RANG_Y + i * RANG_PAS, 60, RANG_H}, Action::OUBLIER_MANETTE, i, NULLE_PART, false, true);
    un({MARGE, 432, COL_W, 58}, redemarrer_aide(m.cle) ? Action::REDEMARRER : Action::ASSOCIER);
  } else if (page_ == REGLAGES) {
    un({MARGE, 104, COL_W, 88}, Action::LUMINOSITE, 0, NULLE_PART, true);
    un({MARGE, 204, COL_W, 88}, Action::VOLUME, 0, NULLE_PART, true);
    un({MARGE, 304, COL_W, 88}, Action::AUTO_RETRO);
    un({MARGE, 404, COL_W, 88}, Action::MESURES);
    un({COL_D, 304, COL_W, 54}, Action::RIEN, 0, RESULTAT);
    un({COL_D, 371, COL_W, 54}, Action::REDEMARRER, 0, NULLE_PART, false, true);
    un({COL_D, 438, COL_W, 54}, Action::AUTRE_LAUNCHER, 0, NULLE_PART, false, true);
  } else if (page_ == DEBIT) {
    if (m.debit.court()) {
      un({56, 420, 344, 52}, Action::DEBIT, 0);
    } else {
      un({56, 420, 166, 52}, Action::DEBIT, 1);
      un({234, 420, 166, 52}, Action::DEBIT, 2);
    }
  }
  return n;
}

// ── Home ──────────────────────────────────────────────────────────────────
static void petite_carte(Toile &t, const Zone &z, const char *titre, const char *dit, uint32_t point) {
  const int x = z.x + 92, w = z.w - 92 - 40, y = z.y + z.h / 2;
  t.texte(police_forte, x, y - 6, titre, teinte(BLANC), w);
  int xd = x;
  if (point) {
    t.disque(x + 5, y + 15, 5, teinte(point));
    xd += 18;
  }
  t.texte(police_petite, xd, y + 20, dit, teinte(GRIS), w - (xd - x));
  chevron(t, z.x + z.w - 27, z.y + z.h / 2, 14, 1, teinte(OMBRE));
}

void Pages::page_accueil(Toile &t, const Modele &m, const Bouton *b, int) const {
  bandeau(t, m, nullptr);
  const bool vu = manette_;
  {
    const Zone z = b[0].z;
    const bool vise = vu && vise_ == 0;
    if (!z.plus(20).dans(t.vue).vide()) {
      if (vise) t.halo(z, 26, 18, teinte(CYAN, 120));
      else t.halo(z, 26, 16, teinte(0x05020c, 140), 5);
      if (heros_) t.image(heros_, HEROS_W, HEROS_H, z.x, z.y, 26);
      else t.carte(z, 26, teinte(CARTE_H), teinte(CARTE_B));
      if (tenu_ == 0) t.carte(z, 26, teinte(BLANC, 22));
      if (vise) t.contour(z, 26, 3, teinte(CYAN));
      else t.contour(z, 26, 1, teinte(BLANC, 30));
      t.texte(police_titre, z.x + 30, z.y + 288, "PortallRetro", teinte(BLANC));
      t.texte(police_texte, z.x + 31, z.y + 317, "Tes consoles, depuis Tower", teinte(0xd9cde6));
      const Zone j = {z.x + 30, z.y + 336, 148, 44};
      t.carte(j, 22, teinte(BLANC));
      t.triangle(j.x + 26, j.y + 15, j.x + 26, j.y + 29, j.x + 38, j.y + 22, 1.6f, teinte(NUIT_B));
      t.texte(police_forte, j.x + 52, j.y + 29, m.deja_joue ? "Rejouer" : "Jouer", teinte(NUIT_B));
    }
  }
  char s[64];
  const bool cle = m.cle == Cle::PRETE;
  const Appareil *e = enceinte(m);
  pose_carte(t, b[1].z, vu && vise_ == 1, tenu_ == 1);
  icone_enceinte(t, b[1].z.x + 48, b[1].z.y + 44, 44, teinte(e && e->la ? CYAN : GRIS));
  petite_carte(t, b[1].z, e ? e->nom : "Enceinte",
               !cle ? mot_cle(m.cle) : m.recherche ? "Recherche en cours…" :
               !e ? "Aucune, touche pour associer" : e->la ? "Connectée" : "Éteinte ou trop loin",
               e && cle ? e->la ? MENTHE : OR : 0);
  const int n = manettes_la(m);
  pose_carte(t, b[2].z, vu && vise_ == 2, tenu_ == 2);
  icone_manette(t, b[2].z.x + 48, b[2].z.y + 44, 42, teinte(n ? CYAN : GRIS));
  const Appareil *p = nullptr;
  for (int i = 0; i < m.nb_manettes && !p; ++i)
    if (m.manettes[i].la) p = &m.manettes[i];
  if (n > 1) snprintf(s, sizeof s, "%d manettes", n);
  else snprintf(s, sizeof s, "%s", p ? p->nom : "Manettes");
  char d[48];
  if (n == 1 && p->batterie >= 0) snprintf(d, sizeof d, "Connectée, %d %%", p->batterie);
  else snprintf(d, sizeof d, "%s", n > 1 ? "Connectées" : n ? "Connectée" : !cle ? mot_cle(m.cle) :
                m.nb_manettes ? "Appuie sur un bouton" : "Aucune, touche pour associer");
  petite_carte(t, b[2].z, s, d, n ? MENTHE : m.nb_manettes && cle ? OR : 0);
  pose_carte(t, b[3].z, vu && vise_ == 3, tenu_ == 3);
  icone_debit(t, b[3].z.x + 48, b[3].z.y + 44, 44, teinte(GRIS));
  if (m.debit.phase != Debit::FINI) snprintf(d, sizeof d, "Avec Tower ou Internet");
  else snprintf(d, sizeof d, "%s : %.1f Mbit/s", m.debit.internet ? "Internet" : "Tower", (double)(m.debit.internet ? m.debit.net : m.debit.sans).recoit);
  virgule(d);
  petite_carte(t, b[3].z, "Test de débit", d, 0);
  pose_carte(t, b[4].z, vu && vise_ == 4, tenu_ == 4);
  icone_reglages(t, b[4].z.x + 48, b[4].z.y + 44, 42, teinte(GRIS), teinte(0x2a1b47));
  petite_carte(t, b[4].z, "Réglages", "Lumière, son, mesures", 0);
}

// ── Bluetooth ─────────────────────────────────────────────────────────────
void Pages::page_bluetooth(Toile &t, const Modele &m, const Bouton *b, int n) const {
  bandeau(t, m, "Enceinte et manettes");
  t.texte(police_forte, MARGE + 4, 120, "Enceintes", teinte(GRIS));
  t.texte(police_forte, COL_D + 4, 120, "Manettes", teinte(GRIS));
  auto vise = [&](int i) { return manette_ && vise_ == i; };
  for (int i = 1; i < n; ++i) {
    const Zone &z = b[i].z;
    if (b[i].action == Action::CHOISIR_ENCEINTE) {
      const Appareil &a = m.enceintes[b[i].valeur];
      pose_carte(t, {z.x, z.y, COL_W, z.h}, false, tenu_ == i, 16);
      if (vise(i)) t.contour({z.x, z.y, COL_W, z.h}, 16, 3, teinte(CYAN));
      icone_enceinte(t, z.x + 34, z.y + z.h / 2, 32, teinte(a.la ? CYAN : GRIS));
      t.texte(police_forte, z.x + 66, z.y + 28, a.nom, teinte(BLANC), z.w - 76);
      t.texte(police_petite, z.x + 66, z.y + 49, a.la ? "Connectée" : a.choisi ? "Appelée, elle ne répond pas" : "Touche pour l’utiliser",
              teinte(a.la ? MENTHE : GRIS), z.w - 76);
    } else if (b[i].action == Action::OUBLIER_ENCEINTE || b[i].action == Action::OUBLIER_MANETTE) {
      const bool pad = b[i].action == Action::OUBLIER_MANETTE;
      if (pad) {
        const Appareil &a = m.manettes[b[i].valeur];
        const Zone r = {COL_D, z.y, COL_W, z.h};
        pose_carte(t, r, false, false, 16);
        icone_manette(t, r.x + 36, r.y + r.h / 2, 31, teinte(a.la ? CYAN : GRIS));
        t.texte(police_forte, r.x + 70, r.y + 28, a.nom, teinte(BLANC), COL_W - 150);
        char s[48];
        if (a.la && a.batterie >= 0) snprintf(s, sizeof s, "Connectée, batterie %d %%", a.batterie);
        else snprintf(s, sizeof s, "%s", a.la ? "Connectée" : "Appuie sur un de ses boutons");
        t.texte(police_petite, r.x + 70, r.y + 49, s, teinte(a.la ? MENTHE : GRIS), COL_W - 150);
      }
      if (arme_ == i) {
        const Zone c = {z.x - 92, z.y + 10, 144, z.h - 20};
        t.carte(c, 21, teinte(CORAIL));
        t.texte_centre(police_forte, c.x + c.w / 2, c.y + c.h / 2 + 7, "Oublier ?", teinte(NUIT_B));
      } else {
        if (tenu_ == i) t.disque(z.x + 30, z.y + z.h / 2, 21, teinte(BLANC, 40));
        croix(t, z.x + 30, z.y + z.h / 2, 13, teinte(GRIS));
      }
      if (vise(i)) t.arc(z.x + 30, z.y + z.h / 2, 21, 2.6f, 0, 360, teinte(CYAN));
    }
  }
  if (!m.nb_enceintes) {
    pose_carte(t, {MARGE, RANG_Y, COL_W, 132}, false, false, 16);
    t.paragraphe(police_texte, MARGE + 24, RANG_Y + 42, COL_W - 48, 27,
                 "Allume ton enceinte, mets-la en mode association, puis touche « Associer un appareil ».", teinte(GRIS));
  }
  if (!m.nb_manettes) {
    pose_carte(t, {COL_D, RANG_Y, COL_W, 132}, false, false, 16);
    t.paragraphe(police_texte, COL_D + 24, RANG_Y + 42, COL_W - 48, 27,
                 "Mets ta manette en mode association (sa lumière clignote vite), puis touche « Associer un appareil ».",
                 teinte(GRIS));
  }
  char s[96];
  const Bouton &a = b[n - 1];
  const bool cle = m.cle == Cle::PRETE, relance = redemarrer_aide(m.cle);
  if (m.recherche) snprintf(s, sizeof s, "Recherche… encore %d s", m.recherche);
  else snprintf(s, sizeof s, "%s", cle ? "Associer un appareil" : relance ? "Redémarrer l’écran" :
                m.cle == Cle::ABSENTE ? "Branche la clé Bluetooth" : mot_cle(m.cle));
  bouton_plein(t, a.z, s, vise(n - 1), tenu_ == n - 1, (cle && !m.recherche) || relance);
  int y = 455;
  if (m.cle_dite[0]) {
    snprintf(s, sizeof s, "Clé : %s", m.cle_dite);
    t.texte(police_petite, COL_D + 4, 442, s, teinte(GRIS), COL_W - 8);
    y = 466;
  }
  t.paragraphe(police_petite, COL_D + 4, y, COL_W - 8, 22, aide_cle(m.cle), teinte(OMBRE));
}

// ── Settings ──────────────────────────────────────────────────────────────
static void curseur(Toile &t, const Zone &z, const char *nom, int v, bool vise, bool tenu) {
  pose_carte(t, z, vise, false, 18);
  t.texte(police_forte, z.x + 24, z.y + 35, nom, teinte(BLANC));
  char s[12];
  snprintf(s, sizeof s, "%d %%", v);
  t.texte_droite(police_forte, z.x + z.w - 24, z.y + 35, s, teinte(CYAN));
  const int x0 = z.x + 30, x1 = z.x + z.w - 30, y = z.y + 61, x = x0 + (x1 - x0) * v / 100;
  t.trait(x0, y, x1, y, 8, teinte(0x120a22));
  if (v) t.trait(x0, y, x, y, 8, teinte(CYAN));
  t.disque(x, y, tenu ? 14 : 11, teinte(BLANC));
}
static void bascule(Toile &t, const Zone &z, const char *nom, const char *dit, bool v, bool vise, bool tenu) {
  pose_carte(t, z, vise, tenu, 18);
  t.texte(police_forte, z.x + 24, z.y + 38, nom, teinte(BLANC), z.w - 120);
  t.texte(police_petite, z.x + 24, z.y + 62, dit, teinte(GRIS), z.w - 120);
  const Zone i = {z.x + z.w - 82, z.y + z.h / 2 - 16, 58, 32};
  t.carte(i, 16, teinte(v ? MENTHE : 0x120a22));
  if (!v) t.contour(i, 16, 1.6f, teinte(OMBRE));
  t.disque(v ? i.x + 42.f : i.x + 16.f, i.y + 16.f, 11.5f, teinte(v ? NUIT_B : GRIS));
}

void Pages::page_reglages(Toile &t, const Modele &m, const Bouton *b, int) const {
  bandeau(t, m, "Réglages");
  auto vise = [&](int i) { return manette_ && vise_ == i; };
  curseur(t, b[1].z, "Luminosité", m.luminosite, vise(1), tenu_ == 1);
  curseur(t, b[2].z, "Volume Bluetooth", m.volume, vise(2), tenu_ == 2);
  bascule(t, b[3].z, "PortallRetro au démarrage", "S’ouvre dès que l’écran s’allume", m.auto_retro, vise(3), tenu_ == 3);
  bascule(t, b[4].z, "Mesures pendant le jeu", "Images et débit, en haut de l’écran", m.mesures, vise(4), tenu_ == 4);
  const Zone z = {COL_D, 104, COL_W, 188};
  pose_carte(t, z, false, false, 18);
  char s[80];
  const bool la = m.reseau == Reseau::CONNECTE;
  const char *noms[4] = {"Wi-Fi", "Adresse", "Signal", "Version"};
  for (int i = 0; i < 4; ++i) {
    const int y = z.y + 42 + i * 38;
    t.texte(police_texte, z.x + 24, y, noms[i], teinte(GRIS));
    if (i == 0) snprintf(s, sizeof s, "%s", m.ssid[0] ? m.ssid : "aucun");
    if (i == 1) snprintf(s, sizeof s, "%s", la ? m.ip : "pas connecté");
    if (i == 2 && la) snprintf(s, sizeof s, "%d dBm, %s", m.rssi, niveau_wifi(m.rssi) == 3 ? "très bon" : niveau_wifi(m.rssi) == 2 ? "bon" : "faible");
    if (i == 2 && !la) snprintf(s, sizeof s, "−");
    if (i == 3) snprintf(s, sizeof s, "PortallOS %s", m.version);
    t.texte_droite(police_forte, z.x + z.w - 24, y, s, teinte(BLANC), 300);
  }
  bouton_plein(t, b[5].z, "Essai du son : le résultat", vise(5), tenu_ == 5, false);
  bouton_plein(t, b[6].z, arme_ == 6 ? "Redémarrer maintenant ?" : "Redémarrer", vise(6), tenu_ == 6, false, arme_ == 6);
  bouton_plein(t, b[7].z, arme_ == 7 ? "Quitter PortallOS ?" : "Revenir au launcher de Gil", vise(7), tenu_ == 7, false,
               arme_ == 7);
}

// ── With and without the sound ────────────────────────────────────────────
static void colonne(Toile &t, const Zone &z, const char *titre, const Mesure &m, uint32_t c) {
  pose_carte(t, z, false, false, 20);
  t.texte(police_forte, z.x + 28, z.y + 42, titre, teinte(c));
  char s[40];
  snprintf(s, sizeof s, m.mbits < 9.95f ? "%.1f" : "%.0f", (double)m.mbits);
  virgule(s);
  const int l = t.texte(police_geante, z.x + 26, z.y + 120, s, teinte(BLANC));
  t.texte(police_grande, z.x + 36 + l, z.y + 120, "Mbit/s", teinte(GRIS));
  snprintf(s, sizeof s, "%.0f images par seconde", (double)m.images);
  t.texte(police_texte, z.x + 28, z.y + 160, s, teinte(BLANC));
  snprintf(s, sizeof s, "Processeur : %d %% et %d %%", m.coeur[0], m.coeur[1]);
  t.texte(police_petite, z.x + 28, z.y + 188, s, teinte(GRIS));
}

void Pages::page_resultat(Toile &t, const Modele &m, const Bouton *, int) const {
  bandeau(t, m, "Le son Bluetooth et le débit");
  const Essai &e = m.essai;
  if (!e.fait) {
    const Zone z = {MARGE, 104, LARGEUR - 2 * MARGE, 250};
    pose_carte(t, z, false, false, 20);
    t.texte(police_grande, z.x + 32, z.y + 56, "Pas encore d’essai", teinte(BLANC));
    t.paragraphe(police_texte, z.x + 32, z.y + 98, z.w - 64, 30,
                 "Connecte ton enceinte, lance un jeu et joue.\n"
                 "Appuie sur le bouton central de la manette (ou pose quatre doigts sur l’écran) : une barre s’ouvre.\n"
                 "Choisis « Essai du son » et continue à jouer. L’écran mesure le débit avec, puis sans le son, "
                 "plusieurs fois de suite, et le résultat s’affiche ici.", teinte(GRIS));
    return;
  }
  colonne(t, {MARGE, 104, COL_W, 214}, "Avec le son Bluetooth", e.avec, CYAN);
  colonne(t, {COL_D, 104, COL_W, 214}, "Sans le son", e.sans, MENTHE);
  const Zone z = {MARGE, 338, LARGEUR - 2 * MARGE, 154};
  const float perte = e.sans.mbits > 0.1f ? 100 * (1 - e.avec.mbits / e.sans.mbits) : 0;
  pose_carte(t, z, false, false, 20);
  char s[96];
  if (perte < 20) snprintf(s, sizeof s, "Le son ne gêne presque pas ce jeu");
  else snprintf(s, sizeof s, "Avec le son, le jeu reçoit %.0f %% de moins", (double)perte);
  t.disque(z.x + 38, z.y + 43, 8, teinte(perte < 20 ? MENTHE : perte < 45 ? OR : CORAIL));
  t.texte(police_grande, z.x + 60, z.y + 52, s, teinte(BLANC));
  const int plein = e.avec.coeur[0] > e.avec.coeur[1] ? e.avec.coeur[0] : e.avec.coeur[1];
  t.paragraphe(police_texte, z.x + 32, z.y + 92, z.w - 64, 28,
               perte < 20 ? "Sur ce launcher, l’enceinte et le jeu vont bien ensemble." :
               plein >= 92 ? "Un cœur du processeur est plein pendant le son : c’est du travail du launcher, pas la radio." :
               "Le processeur a de la marge : ce n’est pas lui. Sans le son, c’est Tower qui choisit le débit : le Wi-Fi perd peut-être plus. "
               "La commande PortallOS-debit.sh, sur Tower, cherche la cause.",
               teinte(GRIS));
}

// ── The speed test ────────────────────────────────────────────────────────
static constexpr Zone JAUGE = {MARGE, 104, 392, 388}, TABLE = {440, 104, 552, 276}, VERDICT = {440, 396, 552, 96};
static constexpr float PLEIN = 50;               // Mbit/s, more than this Wi-Fi ever gives

static void jauge(Toile &t, float mbits) {        // under 0: not measured
  const float cx = 228, cy = 252, r = 120, de = 150, tour = 240;
  t.arc(cx, cy, r, 16, de, de + tour, teinte(0x120a22));
  if (mbits > 0.05f) t.arc(cx, cy, r, 16, de, de + tour * (mbits > PLEIN ? PLEIN : mbits) / PLEIN, teinte(CYAN));
  char s[16];
  for (int i = 0; i <= 5; ++i) {
    const float a = (de + tour * i / 5) * 3.14159265f / 180;
    snprintf(s, sizeof s, "%d", 10 * i);
    t.texte_centre(police_petite, (int)(cx + 91 * cosf(a)), (int)(cy + 91 * sinf(a)) + 6, s, teinte(OMBRE));
  }
  snprintf(s, sizeof s, "%.1f", (double)mbits);
  virgule(s);
  if (mbits < 0) t.texte_centre(police_grande, (int)cx, (int)cy + 18, "–", teinte(OMBRE));
  else t.texte_centre(police_geante, (int)cx, (int)cy + 30, s, teinte(BLANC));
  t.texte_centre(police_texte, (int)cx, (int)cy + 62, "Mbit/s", teinte(GRIS));
}
static void vitesses(Toile &t, const Debit &d) {
  if (TABLE.plus(20).dans(t.vue).vide()) return;
  pose_carte(t, TABLE, false, false, 20);
  const char *const tetes[3][2] = {
      {"Tower", "sans le son"}, {"Tower", "avec le son"}, {"Internet", d.serveur ? d.serveur : "serveur public"}};
  static const char *const noms[3][2] = {{"Réception", "Mbit/s"}, {"Envoi", "Mbit/s"}, {"Délai", "ms"}};
  static const Debit::Phase phases[3] = {Debit::RECOIT, Debit::ENVOIE, Debit::DELAI};
  const Vitesse *const v[3] = {&d.sans, &d.avec, &d.net};
  const int g = TABLE.x + 24, bord = TABLE.x + TABLE.w - 24, mesuree = d.internet ? 2 : d.son;
  for (int k = 0; k < 3; ++k)
    for (int i = 0; i < 2; ++i)
      t.texte_droite(police_petite, bord - (2 - k) * 126, TABLE.y + 28 + i * 20, tetes[k][i], teinte(i ? GRIS : BLANC));
  for (int i = 0; i < 3; ++i) {
    const int y = TABLE.y + 60 + i * 71;
    t.plein({g, y, TABLE.w - 48, 1}, teinte(BLANC, 26));
    t.texte(police_forte, g, y + 32, noms[i][0], teinte(BLANC));
    t.texte(police_petite, g, y + 54, noms[i][1], teinte(GRIS));
    for (int k = 0; k < 3; ++k) {
      const float x = i == 0 ? v[k]->recoit : i == 1 ? v[k]->envoie : v[k]->delai;
      const bool vif = d.phase == phases[i] && k == mesuree;                // the dial has it
      const int xd = bord - (2 - k) * 126, bas = i == 2 && x > 0 && !vif ? y + 36 : y + 46;
      char s[24];
      if (vif || x <= 0) {
        t.texte_droite(police_grande, xd, bas, vif ? "…" : "–", teinte(vif ? CYAN : OMBRE));
        continue;
      }
      snprintf(s, sizeof s, x < 99.95f ? "%.1f" : "%.0f", (double)x);
      virgule(s);
      t.texte_droite(police_grande, xd, bas, s, teinte(BLANC));
      if (i < 2) continue;
      snprintf(s, sizeof s, "au pire %.0f", (double)v[k]->pire);
      t.texte_droite(police_petite, xd, bas + 21, s, teinte(OMBRE));
    }
  }
}
// What it means for a game: the real server and the real app, on a Wi-Fi made to go at each speed.
static uint32_t pour_les_jeux(const Debit &d, const char **titre, char *dit, size_t n) {
  const bool avec = d.avec.recoit > 0;
  const float v = avec ? d.avec.recoit : d.sans.recoit, perte = avec ? 100 * (1 - d.avec.recoit / d.sans.recoit) : 0;
  *titre = v >= 28 ? "Très bon pour les jeux" : v >= 18 ? "Bon pour les jeux" :
           v >= 11 ? "Un peu juste pour les jeux" : "Trop faible pour les jeux";
  const char *jeu = v >= 28 ? "de quoi afficher 50 à 60 images par seconde en Natif." :
                    v >= 18 ? "environ 50 images par seconde en Natif, un peu plus douces." :
                    v >= 11 ? "30 à 45 images par seconde en Natif." : "moins de 30 images par seconde en Natif.";
  char suite[64];
  if (!avec) snprintf(suite, sizeof suite, "Connecte l’enceinte pour comparer.");
  else if (perte < 5) snprintf(suite, sizeof suite, "Le son ne gêne pas le Wi-Fi.");
  else snprintf(suite, sizeof suite, "Le son prend %.0f %% du Wi-Fi.", (double)perte);
  snprintf(dit, n, "%s : %s %s", avec ? "Avec l’enceinte" : "Sans le son", jeu, suite);
  return v >= 18 ? MENTHE : v >= 11 ? OR : CORAIL;
}
static void verdict(Toile &t, const Modele &m) {
  if (VERDICT.plus(20).dans(t.vue).vide()) return;
  const Debit &d = m.debit;
  uint32_t point = GRIS;
  const char *titre, *dit;
  char s[176];
  if (d.court()) {
    titre = d.internet ? "Avec un serveur public" : "Sans passer par Internet";
    dit = d.internet ? "L’écran échange des octets vides avec lui, rien d’autre." : enceinte_la(m) ?
          "Une fois sans le son Bluetooth, une fois avec. L’enceinte reste muette." : "Tower envoie, l’écran compte, puis l’inverse.";
  } else if (d.phase == Debit::FINI && !d.internet) {
    point = pour_les_jeux(d, &titre, s, sizeof s);
    dit = s;
  } else if (d.phase == Debit::FINI) {
    // Tower's figure is what the Wi-Fi can do.
    const float tower = d.sans.recoit, net = d.net.recoit;
    point = net < 0.8f * tower ? OR : MENTHE;
    if (tower <= 0) {
      titre = "Internet répond";
      dit = "Fais aussi le test avec Tower : tu sauras si c’est le Wi-Fi de l’écran ou ta ligne qui limite.";
    } else if (net < 0.8f * tower) {
      titre = "Plus lent que Tower";
      dit = "Le Wi-Fi peut faire mieux : la limite est ta ligne Internet, ou le serveur. Les jeux n’en dépendent pas.";
    } else if (net > 1.25f * tower) {
      titre = "Plus rapide que Tower";
      dit = "Le Wi-Fi peut faire mieux que ta mesure avec Tower : refais-la, elle dira si c’était un mauvais moment.";
    } else {
      titre = "Aussi rapide que Tower";
      dit = "C’est le Wi-Fi de l’écran qui limite, pas ta ligne Internet. Les jeux, eux, viennent de Tower.";
    }
  } else if (d.phase == Debit::PERSONNE) {
    point = CORAIL;
    titre = d.internet ? "Internet ne répond pas" : "Tower ne répond pas";
    dit = d.internet ? "Vérifie que ta box est connectée à Internet, puis refais le test." :
                       "Le conteneur PortallRetro doit être allumé, sur le même réseau que cet écran.";
  } else if (d.phase == Debit::ANCIEN) {
    point = OR;
    titre = d.internet ? "Les serveurs de test refusent" : "Tower répond, mais ne connaît pas ce test";
    dit = d.internet ? "Internet marche, mais aucun serveur public n’a voulu faire la mesure. Réessaie plus tard." :
                       "Son image PortallRetro est trop ancienne : il faut « essai-debit », ou une plus récente.";
  } else if (d.phase == Debit::COUPE) {
    point = CORAIL;
    titre = "La liaison s’est coupée";
    dit = "Regarde la force du Wi-Fi en haut de l’écran, puis refais le test.";
  } else {
    titre = "Deux tests";
    dit = "Tower : le chemin des jeux, dans la maison. Internet : ta ligne, vue de cet écran, avec un serveur public.";
  }
  pose_carte(t, VERDICT, false, false, 20);
  t.disque(VERDICT.x + 32, VERDICT.y + 29, 7, teinte(point));
  t.texte(police_forte, VERDICT.x + 52, VERDICT.y + 36, titre, teinte(BLANC), VERDICT.w - 76);
  t.paragraphe(police_petite, VERDICT.x + 24, VERDICT.y + 62, VERDICT.w - 48, 21, dit, teinte(GRIS));
}

void Pages::page_debit(Toile &t, const Modele &m, const Bouton *b, int n) const {
  bandeau(t, m, "Test de débit");
  const Debit &d = m.debit;
  const bool court = d.court();
  if (!JAUGE.plus(20).dans(t.vue).vide()) {
    pose_carte(t, JAUGE, false, false, 20);
    const float fait = d.internet ? d.net.recoit : d.sans.recoit;
    jauge(t, d.phase == Debit::RECOIT || d.phase == Debit::ENVOIE ? d.direct : court ? 0 : fait > 0 ? fait : -1);
    const int cx = JAUGE.x + JAUGE.w / 2, y = court ? 354 : 366;
    const char *quoi = d.phase == Debit::CHERCHE ? d.internet ? "Je cherche un serveur…" : "Je cherche Tower…" :
                       d.phase == Debit::DELAI ? "Délai d’une réponse" :
                       d.phase == Debit::RECOIT ? d.internet ? "Internet → écran" : "Tower → écran" :
                       d.phase == Debit::ENVOIE ? d.internet ? "Écran → Internet" : "Écran → Tower" :
                       d.phase == Debit::ENCEINTE ? "L’enceinte se prépare…" : fait > 0 ? "Réception" :
                       d.phase == Debit::REPOS ? "Prêt" : "Pas de mesure";
    const char *dit = d.phase == Debit::CHERCHE ? "Quelques secondes" : court && d.son ? "Avec le son Bluetooth" :
                      court ? "Sans le son Bluetooth" : fait <= 0 ? "Moins d’une minute" :
                      d.internet ? "Depuis Internet" : "Depuis Tower, sans le son";
    t.texte_centre(police_forte, cx, y, quoi, teinte(BLANC));
    t.texte_centre(police_petite, cx, y + 24, dit, teinte(GRIS));
    if (court) {
      const int x0 = b[1].z.x + 4, x1 = b[1].z.x + b[1].z.w - 4;
      t.trait(x0, 400, x1, 400, 6, teinte(0x120a22));
      if (d.avance) t.trait(x0, 400, x0 + (x1 - x0) * d.avance / 100.f, 400, 6, teinte(CYAN));
    }
    for (int i = 1; i < n; ++i)
      bouton_plein(t, b[i].z, court ? "Arrêter" : i == 1 ? "Tester Tower" : "Tester Internet", manette_ && vise_ == i, tenu_ == i, !court);
  }
  vitesses(t, d);
  verdict(t, m);
}

// ── First start ───────────────────────────────────────────────────────────
void Pages::confirmation(Toile &t, const Modele &, const Bouton *b, int) const {
  t.plein({0, 0, LARGEUR, HAUTEUR}, teinte(0x07030f, 190));
  const Zone z = {192, 128, 640, 360};
  t.halo(z, 28, 40, teinte(0x000000, 170), 8);
  t.carte(z, 28, teinte(0x3a2860), teinte(0x291b48));
  t.contour(z, 28, 1.5f, teinte(BLANC, 40));
  logo(t, z.x + 40, z.y + 38, 44);
  t.texte(police_titre, z.x + 104, z.y + 74, "Bienvenue", teinte(BLANC));
  t.paragraphe(police_texte, z.x + 40, z.y + 128, z.w - 80, 29,
               "C’est le premier démarrage de PortallOS. Si l’image est belle et que le toucher répond, "
               "touche « Garder » : il démarrera tout seul la prochaine fois.\n"
               "Sinon, coupe le courant : le launcher de Gil revient.", teinte(0xd9cde6));
  bouton_plein(t, b[0].z, "Garder PortallOS", manette_ && vise_ == 0, tenu_ == 0, true);
  bouton_plein(t, b[1].z, "Launcher de Gil", manette_ && vise_ == 1, tenu_ == 1, false);
}

void Pages::dessine(Toile &t, const Modele &m) {
  Bouton b[MAX_BOUTONS];
  const int n = boutons(m, b);
  if (vise_ >= n) vise_ = n - 1;
  fond(t);
  if (m.provisoire) {
    Bouton a[MAX_BOUTONS];
    Modele v = m;
    v.provisoire = false;
    const Page garde = page_;
    const int tenu = tenu_, vise = vise_;
    page_ = ACCUEIL;
    tenu_ = vise_ = -1;
    page_accueil(t, v, a, boutons(v, a));
    page_ = garde;
    tenu_ = tenu;
    vise_ = vise;
    confirmation(t, m, b, n);
    return;
  }
  if (page_ == ACCUEIL) page_accueil(t, m, b, n);
  else {
    if (tenu_ == 0) t.disque(b[0].z.x + 29, b[0].z.y + 29, 26, teinte(BLANC, 36));
    if (manette_ && vise_ == 0) t.arc(b[0].z.x + 29, b[0].z.y + 29, 25, 2.6f, 0, 360, teinte(CYAN));
    chevron(t, b[0].z.x + 27, b[0].z.y + 29, 20, -1, teinte(BLANC));
    if (page_ == BLUETOOTH) page_bluetooth(t, m, b, n);
    if (page_ == REGLAGES) page_reglages(t, m, b, n);
    if (page_ == RESULTAT) page_resultat(t, m, b, n);
    if (page_ == DEBIT) page_debit(t, m, b, n);
  }
  aides(t, m);
}

// ── Moving about ──────────────────────────────────────────────────────────
Zone Pages::change() {
  const Zone z = sale_.dans({0, 0, LARGEUR, HAUTEUR});
  sale_ = {0, 0, 0, 0};
  return z;
}
void Pages::va(Page p) {
  retour_[page_] = (uint8_t)(vise_ < 0 ? 0 : vise_);
  const bool recule = p == ACCUEIL || (page_ == RESULTAT && p == REGLAGES);
  page_ = p;
  vise_ = recule ? retour_[p] : 1;
  arme_ = -1;
  tout();
}
Zone Pages::autour(const Bouton &b) {
  Zone z = b.z;
  if (b.action == Action::CHOISIR_ENCEINTE) z.w = COL_W;       // the whole row lights up
  return z.plus(20);
}
void Pages::vise(int i, const Modele &m) {
  Bouton b[MAX_BOUTONS];
  const int n = boutons(m, b);
  if (i < 0 || i >= n) return;
  if (arme_ >= 0) tout();
  arme_ = -1;
  if (vise_ >= 0 && vise_ < n) sale_ = sale_.avec(autour(b[vise_]));
  vise_ = i;
  sale_ = sale_.avec(autour(b[i]));
}

// A page nobody can see could not be put right.
static int borne(Action a, int v) {
  const int min = a == Action::LUMINOSITE ? 10 : 0;
  return v < min ? min : v > 100 ? 100 : v;
}

Demande Pages::presse(const Bouton &b, const Modele &m, int x) {
  if (b.vers != NULLE_PART) {
    va((Page)b.vers);
    return {Action::RIEN, 0};
  }
  sale_ = sale_.avec(autour(b));
  if (b.curseur) {
    const int x0 = b.z.x + 30, l = b.z.w - 60;
    int v = (int)lroundf((x - x0) * 20.f / l) * 5;
    return {b.action, borne(b.action, v)};
  }
  Bouton tous[MAX_BOUTONS];
  const int n = boutons(m, tous);
  if (b.danger) {
    int ici = -1;
    for (int i = 0; i < n; ++i)
      if (tous[i].action == b.action && tous[i].valeur == b.valeur) ici = i;
    if (arme_ != ici) {
      arme_ = ici;
      tout();
      return {Action::RIEN, 0};
    }
    arme_ = -1;
    tout();
  }
  if (b.action == Action::AUTO_RETRO) return {b.action, !m.auto_retro};
  if (b.action == Action::MESURES) return {b.action, !m.mesures};
  return {b.action, b.valeur};
}

Demande Pages::touche(Touche k, const Modele &m) {
  Bouton b[MAX_BOUTONS];
  const int n = boutons(m, b);
  if (!manette_) {                                        // the first press shows where we are
    manette_ = true;
    if (vise_ < 0 || vise_ >= n) vise_ = 0;
    tout();
    if (k != Touche::VALIDE && k != Touche::RETOUR) return {Action::RIEN, 0};
  }
  if (vise_ < 0 || vise_ >= n) vise_ = 0;
  const Bouton &ici = b[vise_];
  if (k == Touche::RETOUR) {
    if (arme_ >= 0) {
      arme_ = -1;
      tout();
    } else if (page_ != ACCUEIL && !m.provisoire) {
      va(page_ == RESULTAT ? REGLAGES : ACCUEIL);
    }
    return {Action::RIEN, 0};
  }
  if (k == Touche::VALIDE) return ici.curseur ? Demande{Action::RIEN, 0} : presse(ici, m, 0);
  if (ici.curseur && (k == Touche::GAUCHE || k == Touche::DROITE)) {
    int v = (ici.action == Action::VOLUME ? m.volume : m.luminosite) + (k == Touche::DROITE ? 5 : -5);
    sale_ = sale_.avec(autour(ici));
    return {ici.action, borne(ici.action, v)};
  }
  // The nearest button in that direction, straight ahead first.
  const int cx = ici.z.x + ici.z.w / 2, cy = ici.z.y + ici.z.h / 2;
  int mieux = -1, score = 1 << 30;
  for (int i = 0; i < n; ++i) {
    if (i == vise_) continue;
    const Zone &z = b[i].z;
    int devant, cote;
    if (k == Touche::DROITE) devant = z.x - (ici.z.x + ici.z.w - 1);
    else if (k == Touche::GAUCHE) devant = ici.z.x - (z.x + z.w - 1);
    else if (k == Touche::BAS) devant = z.y - (ici.z.y + ici.z.h - 1);
    else devant = ici.z.y - (z.y + z.h - 1);
    if (devant < 0) continue;
    if (k == Touche::DROITE || k == Touche::GAUCHE)
      cote = cy < z.y ? z.y - cy : cy >= z.y + z.h ? cy - z.y - z.h : 0;
    else
      cote = cx < z.x ? z.x - cx : cx >= z.x + z.w ? cx - z.x - z.w : 0;
    const int s = devant + 3 * cote;
    if (s < score) {
      score = s;
      mieux = i;
    }
  }
  if (mieux >= 0) vise(mieux, m);
  return {Action::RIEN, 0};
}

Demande Pages::doigt(int x, int y, bool pose, const Modele &m) {
  Bouton b[MAX_BOUTONS];
  const int n = boutons(m, b);
  if (manette_) {
    manette_ = false;
    tout();
  }
  int dessus = -1;
  for (int i = 0; i < n; ++i)
    if (b[i].z.contient(x, y)) dessus = i;
  if (pose) {
    if (tenu_ == -1) {                                     // it just came down
      tenu_ = dessus < 0 ? -2 : dessus;
      if (dessus >= 0) sale_ = sale_.avec(autour(b[dessus]));
      if (arme_ >= 0 && dessus != arme_) {
        arme_ = -1;
        tout();
      }
    }
    if (tenu_ >= 0 && tenu_ < n && b[tenu_].curseur) return presse(b[tenu_], m, x);
    return {Action::RIEN, 0};
  }
  const int avant = tenu_;
  tenu_ = -1;
  if (avant < 0 || avant >= n) return {Action::RIEN, 0};
  sale_ = sale_.avec(autour(b[avant]));
  if (avant != dessus || b[avant].curseur) return {Action::RIEN, 0};
  vise_ = avant;
  return presse(b[avant], m, x);
}

void Pages::suit(const Modele &a, const Modele &m) {
  const Zone haut = {0, 0, LARGEUR, 88}, bas = {0, 500, LARGEUR, 100}, milieu = {0, 88, LARGEUR, 432};
  auto wifi = [](const Modele &x) { return x.reseau == Reseau::CONNECTE ? niveau_wifi(x.rssi) : -1; };
  const bool bt = a.cle != m.cle || strcmp(a.cle_dite, m.cle_dite) || a.nb_enceintes != m.nb_enceintes || a.nb_manettes != m.nb_manettes ||
                  memcmp(a.enceintes, m.enceintes, sizeof m.enceintes) || memcmp(a.manettes, m.manettes, sizeof m.manettes);
  if (a.provisoire != m.provisoire) return tout();
  if (bt || wifi(a) != wifi(m) || a.heure != m.heure || a.minute != m.minute) sale_ = sale_.avec(haut);
  if (a.reseau != m.reseau || strcmp(a.message, m.message) || strcmp(a.ip, m.ip) || strcmp(a.ssid, m.ssid))
    sale_ = sale_.avec(bas);
  if (bt || a.recherche != m.recherche) {
    if (page_ == ACCUEIL) sale_ = sale_.avec({640, HAUT_PAGE - 20, 384, 232});
    if (page_ == BLUETOOTH) sale_ = sale_.avec(milieu);
  }
  if (page_ == REGLAGES && (a.luminosite != m.luminosite || a.volume != m.volume || a.auto_retro != m.auto_retro ||
                            a.mesures != m.mesures || a.reseau != m.reseau || wifi(a) != wifi(m)))
    sale_ = sale_.avec(milieu);
  if (page_ == RESULTAT && memcmp(&a.essai, &m.essai, sizeof m.essai)) sale_ = sale_.avec(milieu);
  if (page_ == ACCUEIL && a.deja_joue != m.deja_joue) sale_ = sale_.avec(milieu);
  if (memcmp(&a.debit, &m.debit, sizeof m.debit)) {
    if (page_ == ACCUEIL) sale_ = sale_.avec({640, HAUT_PAGE + 188, 384, 128});
    if (page_ == DEBIT) {
      // While a measure runs, the dial and the bar under it are all that moves: drawing takes processor from what is measured.
      Debit autre = m.debit;
      autre.avance = a.debit.avance;
      autre.direct = a.debit.direct;
      sale_ = sale_.avec(memcmp(&a.debit, &autre, sizeof autre) ? milieu : Zone{56, 116, 344, 292});
      if (a.debit.court() != m.debit.court()) {            // two buttons became one, or one became two
        if (vise_ > 0) vise_ = !m.debit.court() && m.debit.internet ? 2 : 1;
        if (tenu_ > 0) tenu_ = -2;
      }
    }
  }
  if (page_ == DEBIT && bt) sale_ = sale_.avec(VERDICT.plus(20));
}

// ── The bar over a game ───────────────────────────────────────────────────
static const int LARGEURS[] = {180, 236, 168, 214, 154};
Zone Barre::zone(int i) {
  int x = (LARGEUR - 180 - 236 - 168 - 214 - 154 - 4 * 10) / 2;
  for (int k = 0; k < i; ++k) x += LARGEURS[k] + 10;
  return {x, 26, LARGEURS[i], 62};
}
void Barre::dessine(Toile &t, const Modele &m) const {
  t.plein({0, 0, LARGEUR, BARRE_H}, teinte(0x160c2a));
  t.plein({0, 0, LARGEUR, 2}, teinte(CYAN, 150));
  char vol[24];
  snprintf(vol, sizeof vol, "Son  %d %%", m.volume);
  const char *noms[NOMBRE] = {"Reprendre", vol, m.mesures ? "Cacher" : "Mesures",
                              m.essai.etape ? "Arrêter l’essai" : "Essai du son", "Quitter"};
  for (int i = 0; i < NOMBRE; ++i) {
    const Zone z = zone(i);
    const bool vise = i == vise_;
    t.carte(z, 18, teinte(vise ? 0x4a3476 : 0x2b1c4a));
    if (vise) t.contour(z, 18, 3, teinte(CYAN));
    if (i == 1) {
      t.trait(z.x + 24, z.y + 31, z.x + 40, z.y + 31, 3, teinte(BLANC));
      t.trait(z.x + z.w - 40, z.y + 31, z.x + z.w - 24, z.y + 31, 3, teinte(BLANC));
      t.trait(z.x + z.w - 32, z.y + 23, z.x + z.w - 32, z.y + 39, 3, teinte(BLANC));
    }
    t.texte_centre(police_forte, z.x + z.w / 2, z.y + 38, noms[i], teinte(BLANC), z.w - 20);
  }
}
Demande Barre::presse(int i, const Modele &m, int sens) {
  switch (i) {
    case 0: return {Action::REPRENDRE, 0};
    case 1: {
      const int v = m.volume + 5 * sens;
      return sens ? Demande{Action::VOLUME, v < 0 ? 0 : v > 100 ? 100 : v} : Demande{Action::RIEN, 0};
    }
    case 2: return {Action::MESURES, !m.mesures};
    case 3: return {Action::ESSAI, !m.essai.etape};
    default: return {Action::QUITTER, 0};
  }
}
Demande Barre::touche(Touche k, const Modele &m) {
  if (k == Touche::RETOUR) return {Action::REPRENDRE, 0};
  if (k == Touche::VALIDE) return presse(vise_, m, 0);
  if (vise_ == 1 && (k == Touche::HAUT || k == Touche::BAS)) return presse(1, m, k == Touche::HAUT ? 1 : -1);
  if (k == Touche::GAUCHE) vise_ = (vise_ + NOMBRE - 1) % NOMBRE;        // left of "Reprendre": "Quitter"
  if (k == Touche::DROITE) vise_ = (vise_ + 1) % NOMBRE;
  return {Action::RIEN, 0};
}
Demande Barre::doigt(int x, int y, bool pose, const Modele &m) {
  const bool avant = pose_;
  pose_ = pose;
  if (!pose || avant) return {Action::RIEN, 0};
  if (y < 0) return {Action::REPRENDRE, 0};              // beside the bar: back to the game
  for (int i = 0; i < NOMBRE; ++i) {
    const Zone z = zone(i);
    if (!z.contient(x, y)) continue;
    vise_ = i;
    return presse(i, m, i == 1 ? x < z.x + z.w / 2 ? -1 : 1 : 0);
  }
  return {Action::RIEN, 0};
}

void dessine_ligne(Toile &t, const char *texte, const Modele &m) {
  t.plein({0, 0, LARGEUR, LIGNE_H}, teinte(0x160c2a));
  int x = 20;
  if (m.essai.etape) {
    char s[80];
    snprintf(s, sizeof s, "Essai %d/%d : %s, %d s", m.essai.etape, m.essai.etapes, m.essai.son_coupe ? "son coupé" : "avec le son",
             m.essai.reste);
    t.disque(x + 6, 20, 6, teinte(m.essai.son_coupe ? OR : CYAN));
    x += 22;
    x += t.texte(police_forte, x, 27, s, teinte(BLANC)) + 28;
  }
  t.texte(police_petite, x, 26, texte, teinte(GRIS), LARGEUR - x - 20);
}
