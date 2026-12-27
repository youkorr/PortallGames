// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// The launcher's pages: what they show (Modele), what the user asks (Action).
// Plain C++: no hardware here, outils/apercu.cpp draws and drives them on a PC.
#pragma once
#include <stdint.h>
#include "toile.h"

static constexpr int LARGEUR = 1024, HAUTEUR = 600;
static constexpr int HEROS_W = 608, HEROS_H = 400;
static constexpr int MAX_ENCEINTES = 4, MAX_MANETTES = 4;

struct Appareil {
  char nom[40];          // its name, or its address while the name is unknown
  bool la, choisi;       // connected; for a speaker, the one the sound goes to
  int8_t batterie;       // percent, -1 unknown
};

enum class Reseau : uint8_t { ABSENT, RECHERCHE, CONNECTE, SANS_CARTE };

// The Bluetooth dongle.
enum class Cle : uint8_t {
  ABSENTE, DEMARRE, PRETE,
  AUTRE,                 // not the one Bluetooth started on: it needs a restart
  BLOQUEE,               // Bluetooth will never finish starting on it: the same
  MUETTE,                // it does not answer
  PROGRAMME,             // an ESP32 board without the dongle's program
  COUPEE,                // three crashes in a row: started without Bluetooth
};
inline bool redemarrer_aide(Cle c) { return c == Cle::AUTRE || c == Cle::BLOQUEE || c == Cle::COUPEE; }

// One comparison: the same game with and without the Bluetooth sound.
struct Mesure {
  float mbits, images;   // per second
  uint8_t coeur[2];      // percent
};
struct Essai {
  bool fait;             // there is a result
  uint8_t etape, etapes; // while it runs, 0 otherwise
  uint8_t reste;         // seconds in this step
  bool son_coupe;        // this step
  Mesure avec, sans;
};

// The speed tests, with Tower or a public server at the other end. 0: not measured.
struct Vitesse {
  float recoit, envoie;  // Mbit/s, for the screen
  float delai, pire;     // ms until an answer, as a rule and at worst
};
struct Debit {
  enum Phase : uint8_t {
    REPOS, CHERCHE, DELAI, RECOIT, ENVOIE, ENCEINTE, FINI,
    PERSONNE, ANCIEN, COUPE,         // nobody there; somebody who does not know the test; the link broke
  } phase;
  bool internet;         // the test that runs, or the last one: with a public server, not with Tower
  bool son;              // with the Bluetooth sound, at this moment
  uint8_t avance;        // percent of it all
  float direct;          // Mbit/s at this moment
  Vitesse sans, avec;    // Tower
  Vitesse net;
  const char *serveur;   // the public server's name
  bool court() const { return phase > REPOS && phase < FINI; }
};

struct Modele {
  Reseau reseau;
  char ssid[33], ip[16];
  int8_t rssi;
  Cle cle;
  char cle_dite[64];     // what it is: "Realtek, Bluetooth 5.1", or nothing
  uint8_t recherche;     // seconds left of a pairing scan, 0 none
  Appareil enceintes[MAX_ENCEINTES], manettes[MAX_MANETTES];
  uint8_t nb_enceintes, nb_manettes;
  uint8_t luminosite, volume;      // percent
  bool auto_retro;       // opens PortallRetro when the board starts
  bool mesures;          // the line of figures over the game
  bool provisoire;       // this firmware was just installed and is not kept yet
  bool deja_joue;
  int8_t heure, minute;  // -1: not known
  char version[24];
  char message[120];     // a line at the bottom for a few seconds
  Essai essai;
  Debit debit;
};

enum class Action : uint8_t {
  RIEN, JOUER, GARDER, ASSOCIER, CHOISIR_ENCEINTE, OUBLIER_ENCEINTE, OUBLIER_MANETTE,
  LUMINOSITE, VOLUME, AUTO_RETRO, MESURES, REDEMARRER, AUTRE_LAUNCHER,
  DEBIT,                 // valeur: 1 starts the speed test with Tower, 2 with the Internet, 0 stops it
  // of the bar over a game
  REPRENDRE, ESSAI, QUITTER,
};
struct Demande {
  Action action;
  int valeur;            // the slot, or the new percent
};

enum class Touche : uint8_t { HAUT, BAS, GAUCHE, DROITE, VALIDE, RETOUR };

class Pages {
 public:
  void heros(const uint32_t *pixels) { heros_ = pixels; }    // HEROS_W x HEROS_H
  // Draws the page inside t.vue.
  void dessine(Toile &t, const Modele &m);
  Demande touche(Touche k, const Modele &m);
  // A finger down, moving or up, in the picture's pixels.
  Demande doigt(int x, int y, bool pose, const Modele &m);
  // What changed on the screen since the last call (empty: nothing).
  Zone change();
  void tout() { sale_ = {0, 0, LARGEUR, HAUTEUR}; }
  // The model changed: the parts that show it.
  void suit(const Modele &avant, const Modele &m);
  bool sur_debit() const { return page_ == DEBIT; }          // the speed test's page is open

 private:
  enum Page : uint8_t { ACCUEIL, BLUETOOTH, REGLAGES, RESULTAT, DEBIT };
  struct Bouton {
    Zone z;
    Action action;
    int valeur;
    uint8_t vers;        // a page to open, 255 none
    bool curseur;        // a slider: left and right change it
    bool danger;         // asks for a second press
  };
  static constexpr int MAX_BOUTONS = 20;
  static Zone autour(const Bouton &b);     // all that shows its state
  int boutons(const Modele &m, Bouton *b) const;
  Demande presse(const Bouton &b, const Modele &m, int x);
  void va(Page p);
  void vise(int i, const Modele &m);
  void fond(Toile &t) const;
  void bandeau(Toile &t, const Modele &m, const char *titre) const;
  void aides(Toile &t, const Modele &m) const;
  void page_accueil(Toile &t, const Modele &m, const Bouton *b, int n) const;
  void page_bluetooth(Toile &t, const Modele &m, const Bouton *b, int n) const;
  void page_reglages(Toile &t, const Modele &m, const Bouton *b, int n) const;
  void page_resultat(Toile &t, const Modele &m, const Bouton *b, int n) const;
  void page_debit(Toile &t, const Modele &m, const Bouton *b, int n) const;
  void confirmation(Toile &t, const Modele &m, const Bouton *b, int n) const;

  const uint32_t *heros_ = nullptr;
  Page page_ = ACCUEIL;
  uint8_t retour_[5] = {};   // the button left on each page
  int vise_ = 0;
  int arme_ = -1;            // a dangerous button pressed once
  int tenu_ = -1;            // the one under the finger
  bool manette_ = false;     // the focus is shown: a pad is in use
  Zone sale_ = {0, 0, LARGEUR, HAUTEUR};
};

// The bar over a game: BARRE_H rows at the bottom of the picture.
static constexpr int BARRE_H = 112;
class Barre {
 public:
  void ouvre() { ouverte_ = true; vise_ = 0; pose_ = false; }
  void ferme() { ouverte_ = false; }
  bool ouverte() const { return ouverte_; }
  // t: LARGEUR x BARRE_H.
  void dessine(Toile &t, const Modele &m) const;
  Demande touche(Touche k, const Modele &m);
  Demande doigt(int x, int y, bool pose, const Modele &m);    // y from the top of the bar

 private:
  static constexpr int NOMBRE = 5;
  static Zone zone(int i);
  Demande presse(int i, const Modele &m, int sens);
  bool ouverte_ = false;
  int vise_ = 0;
  bool pose_ = false;
};
// The line of figures over a game (LARGEUR x LIGNE_H, at the top), and what the
// comparison is doing.
static constexpr int LIGNE_H = 40;
void dessine_ligne(Toile &t, const char *texte, const Modele &m);
