// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
// What can be checked without the board: `python3 outils/essais.py`.
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string>
#include <vector>
#include "essai.h"
#include "../main/compteur.h"
#include "../main/image.h"
#include "../main/pad.h"
#include "../main/rythme.h"
#include "../main/ui/pages.h"
#include "aside.h"
#include "hci_quirks.h"
#include "radio.h"
#include "reserve.h"
#include "serial_line.h"
#include "usb_bluetooth.h"

static int faits, rates;
#define VERIFIE(c, ...)                                  \
  do {                                                   \
    faits++;                                             \
    if (!(c)) {                                          \
      rates++;                                           \
      printf("  RATE %s:%d %s : ", __FILE__, __LINE__, #c); \
      printf(__VA_ARGS__);                               \
      printf("\n");                                      \
    }                                                    \
  } while (0)

// ── The panel's pixels ────────────────────────────────────────────────────
static int clip(double v) { return v < 0 ? 0 : v > 255 ? 255 : (int)lround(v); }
static uint32_t du_panneau(const std::vector<uint8_t> &fb, int px, int py, bool yuv) {
  const uint8_t *p = &fb[(size_t)(py * 1024 + (px & ~1)) * 2];
  if (!yuv) {
    const unsigned v = fb[(size_t)(py * 1024 + px) * 2] | fb[(size_t)(py * 1024 + px) * 2 + 1] << 8;
    return (v >> 11 << 3) << 16 | (v >> 5 & 63) << 2 << 8 | (v & 31) << 3;
  }
  const double y = p[1 + 2 * (px & 1)], u = p[0] - 128., v = p[2] - 128.;
  return (uint32_t)clip(y + 1.402 * v) << 16 | (uint32_t)clip(y - 0.344136 * u - 0.714136 * v) << 8 |
         (uint32_t)clip(y + 1.772 * u);
}
static int ecart(uint32_t a, uint32_t b) {
  int m = 0;
  for (int s = 0; s < 24; s += 8) {
    const int d = abs((int)(a >> s & 255) - (int)(b >> s & 255));
    if (d > m) m = d;
  }
  return m;
}
static void essai_image() {
  std::vector<uint32_t> src(1024 * 600);
  std::vector<uint16_t> src5(1024 * 600);
  for (int y = 0; y < 600; y++)
    for (int x = 0; x < 1024; x += 2) {          // the same colour for two neighbours: what 4:2:2 keeps whole
      const uint32_t c = (uint32_t)rand() * 2654435761u >> 8;
      src[y * 1024 + x] = src[y * 1024 + x + 1] = c;
      src5[y * 1024 + x] = src5[y * 1024 + x + 1] = (uint16_t)c;
    }
  for (int yuv = 0; yuv < 2; yuv++) {
    std::vector<uint8_t> fb(1024 * 600 * 2, 0x55);
    image::depuis_rgb888(src.data(), 1024, 0, 0, 1024, 600, fb.data(), 0, yuv);
    int pire = 0;
    for (int y = 0; y < 600; y += 7)
      for (int x = 0; x < 1024; x += 3) {
        const int e = ecart(du_panneau(fb, 1023 - x, 599 - y, yuv), src[y * 1024 + x]);
        if (e > pire) pire = e;
      }
    VERIFIE(pire <= (yuv ? 4 : 7), "ecart %d (yuv %d)", pire, yuv);

    std::vector<uint8_t> f2(1024 * 600 * 2, 0x55);
    image::depuis_rgb565(src5.data(), 1024, 0, 0, 1024, 600, f2.data(), 0, yuv);
    pire = 0;
    for (int y = 0; y < 600; y += 7)
      for (int x = 0; x < 1024; x += 3) {
        const unsigned v = src5[y * 1024 + x];
        const uint32_t c = (v >> 11 << 3 | v >> 13) << 16 | ((v >> 5 & 63) << 2 | (v >> 9 & 3)) << 8 |
                           ((v & 31) << 3 | (v >> 2 & 7));
        const int e = ecart(du_panneau(f2, 1023 - x, 599 - y, yuv), c);
        if (e > pire) pire = e;
      }
    VERIFIE(pire <= 7, "ecart 565 %d (yuv %d)", pire, yuv);

    // A zone alone touches nothing else, and gives what the whole picture gave.
    std::vector<uint8_t> f3(1024 * 600 * 2, 0x55);
    image::depuis_rgb888(src.data(), 1024, 100, 50, 300, 77, f3.data(), 0, yuv);
    int faux = 0;
    for (int y = 0; y < 600; y++)
      for (int x = 0; x < 1024; x++) {
        const size_t o = (size_t)((599 - y) * 1024 + 1023 - x) * 2;
        const bool dedans = x >= 100 && x < 400 && y >= 50 && y < 127;
        faux += dedans ? f3[o] != fb[o] || f3[o + 1] != fb[o + 1] : f3[o] != 0x55 || f3[o + 1] != 0x55;
      }
    VERIFIE(!faux, "%d pixels de zone faux (yuv %d)", faux, yuv);

    // The bar over a game: a buffer of its own, from panel row 0.
    std::vector<uint8_t> f4(1024 * 112 * 2, 0x55);
    image::depuis_rgb888(&src[488 * 1024] - 488 * 1024, 1024, 0, 488, 1024, 112, f4.data(), 0, yuv);
    VERIFIE(!memcmp(f4.data(), fb.data(), f4.size()), "la barre differe (yuv %d)", yuv);
    std::vector<uint8_t> f5(1024 * 40 * 2, 0x55);
    image::depuis_rgb888(src.data(), 1024, 0, 0, 1024, 40, f5.data(), 560, yuv);
    VERIFIE(!memcmp(f5.data(), &fb[560 * 2048], f5.size()), "la ligne differe (yuv %d)", yuv);
  }
}

// ── The sound ─────────────────────────────────────────────────────────────
static void essai_son() {
  // One second of 1 kHz (left) and 5 kHz (right), in blocks of odd sizes as they come from the network.
  std::vector<int16_t> in(48000 * 2), out;
  for (int i = 0; i < 48000; i++) {
    in[2 * i] = (int16_t)lround(20000 * sin(2 * M_PI * 1000 * i / 48000.));
    in[2 * i + 1] = (int16_t)lround(12000 * sin(2 * M_PI * 5000 * i / 48000.));
  }
  Rythme r;
  const float pas = r.pas(48000, 240, 12000, 12000);
  int16_t bloc[2 * 700];
  for (int i = 0; i < 48000;) {
    int n = 1 + rand() % 512;
    if (n > 48000 - i) n = 48000 - i;
    const size_t o = r.passe(&in[2 * i], n, bloc, pas, 1.0f);
    VERIFIE(o <= (size_t)(n / pas) + 2, "%zu images pour %d", o, n);
    out.insert(out.end(), bloc, bloc + 2 * o);
    i += n;
  }
  const int m = (int)out.size() / 2;
  VERIFIE(abs(m - 44100) <= 2, "%d images", m);
  // Against the pure tones: the same frequency, almost nothing added.
  for (int c = 0; c < 2; c++) {
    const double f = c ? 5000 : 1000, amp = c ? 12000 : 20000;
    double s = 0, k = 0, e = 0;
    for (int i = 100; i < m - 100; i++) {
      s += out[2 * i + c] * sin(2 * M_PI * f * i / 44100.);
      k += out[2 * i + c] * cos(2 * M_PI * f * i / 44100.);
    }
    const int n = m - 200;
    s *= 2. / n;
    k *= 2. / n;
    for (int i = 100; i < m - 100; i++) {
      const double d = out[2 * i + c] - s * sin(2 * M_PI * f * i / 44100.) - k * cos(2 * M_PI * f * i / 44100.);
      e += d * d;
    }
    const double a = hypot(s, k), bruit = 10 * log10(e / n / (amp * amp / 2));
    VERIFIE(fabs(a / amp - 1) < 0.02, "voie %d : amplitude %.0f", c, a);
    VERIFIE(bruit < (c ? -30 : -55), "voie %d : bruit %.0f dB", c, bruit);
    printf("  son %.0f Hz : amplitude %.3f, reste %.0f dB\n", f, a / amp, bruit);
  }
  VERIFIE(pas == 48000 / 44100.f, "%f", pas);
  Rythme plein, vide;
  float p = 0, v = 0;
  for (int i = 0; i < 2000; i++) p = plein.pas(48000, 240, 24000, 12000), v = vide.pas(48000, 240, 0, 12000);
  VERIFIE(fabsf(p / pas - 1.005f) < 1e-4f && fabsf(v / pas - 0.95f) < 1e-4f, "corrections %f et %f", p / pas, v / pas);
  // The gain, and no wrap at full scale.
  Rythme g;
  int16_t fort[] = {32767, -32768, 32767, -32768, 32767, -32768, 32767, -32768, 32767, -32768, 32767, -32768}, o2[40];
  const size_t n = g.passe(fort, 6, o2, 1.0f, 1.0f);
  VERIFIE(n == 6 && o2[10] == 32767 && o2[11] == -32768, "pleine echelle %d %d", o2[10], o2[11]);
  g.passe(fort, 6, o2, 1.0f, 0.25f);
  VERIFIE(abs(o2[10] - 8192) <= 1, "gain %d", o2[10]);
}

// What waits before the speaker, 512 bytes at a time as Bluedroid asks for it.
using esphome::usb_bluetooth::Reserve;
using esphome::usb_bluetooth::Seam;
static constexpr uint32_t MS = Reserve::MS_10 / 10;                      // 176 bytes: near enough to count with
static void essai_reserve() {
  const auto dure = [](Reserve &r, uint32_t &la, uint32_t octets) {     // returns the bytes of silence
    uint32_t vide = 0;
    for (; octets >= 512; octets -= 512) {
      const Reserve::Part p = r.take(la, 512);
      VERIFIE(p.skip + p.play <= la && p.play <= 512 && p.skip % 4 == 0, "%u + %u de %u", p.skip, p.play, la);
      la -= p.skip + p.play;
      vide += 512 - p.play;
    }
    return vide;
  };
  Reserve r;
  uint32_t la = 0;
  VERIFIE(dure(r, la, 300 * MS) >= 299 * MS && r.breaks() == 0, "rien n'est attendu : pas de coupure");
  la = 99 * MS;
  dure(r, la, 30 * MS);
  VERIFIE(la == 99 * MS, "il attend d'en avoir assez : %u", la);
  la = 180 * MS;                                                          // while the stream was being set up
  VERIFIE(dure(r, la, 512) == 0 && la == Reserve::FIRST - 512, "commence par le plus recent : %u", la);
  // Fed as it is taken: nothing is lost and nothing is missing.
  for (int i = 0; i < 1000; i++) {
    la += 1024;
    VERIFIE(dure(r, la, 1024) == 0 && la == Reserve::FIRST - 512, "tour %d : %u", i, la);
  }
  // Nothing comes for 136 ms, then all of it at once: one hole, and it learns.
  uint32_t vide = dure(r, la, 136 * MS);
  VERIFIE(vide > 30 * MS && vide < 45 * MS, "trou de %u ms", vide / MS);
  la += 136 * MS;
  VERIFIE(dure(r, la, 512) == 0 && r.breaks() == 1, "%u coupures", r.breaks());
  VERIFIE(r.aim() >= 134 * MS && r.aim() < 145 * MS, "vise %u ms", r.aim() / MS);
  VERIFIE(la + 1024 >= r.aim() && la <= r.aim(), "rien de jete : %u pour %u", la, r.aim());
  for (int i = 0; i < 20; i++) {                                          // the same silence again and again
    VERIFIE(dure(r, la, 130 * MS) == 0, "encore un trou au tour %d", i);
    la += 130 * MS;
  }
  VERIFIE(r.breaks() == 1, "%u coupures", r.breaks());
  // What trickles in after a break waits until it is worth it.
  dure(r, la, 400 * MS);
  la = 20 * MS;
  VERIFIE(dure(r, la, 10 * MS) > 5 * MS && la == 20 * MS, "ne repart pas pour si peu : %u", la);
  la = Reserve::AGAIN;
  VERIFIE(dure(r, la, 512) == 0 && r.breaks() == 2 && r.aim() == Reserve::MOST, "vise %u ms", r.aim() / MS);
  // The game has stopped: what was left of it is not played when the next one starts, and a little less is aimed at.
  dure(r, la, 700 * MS);
  VERIFIE(r.aim() == Reserve::MOST - 20 * MS - 8, "vise %u", r.aim());
  la = 30 * MS;
  VERIFIE(dure(r, la, 1200 * MS) > 1190 * MS && la == 0 && r.breaks() == 2, "reste %u", la);
  // Far too much: one jump.
  la = r.aim();
  dure(r, la, 512);
  la = r.aim() + 200 * MS;
  const Reserve::Part saut = r.take(la, 512);
  VERIFIE(saut.skip == 200 * MS && saut.play == 512, "saute %u", saut.skip);
  // Anything, for a long time.
  Reserve q;
  for (int i = 0; i < 200000; i++) {
    la = (uint32_t)rand() % (Reserve::RING / 4 >> rand() % 12) * 4;
    dure(q, la, 512 * (1 + rand() % 80));
    VERIFIE(q.aim() >= Reserve::FIRST && q.aim() <= Reserve::MOST, "vise %u", q.aim());
  }
}
// The whole way: a block every 20 ms, a Wi-Fi that falls silent for 57 to 136 ms every two seconds or so, the pace, the
// reserve. A minute and a half; returns the holes a minute.
static float ecoute(float vitesse, float *hauteur) {
  Reserve r;
  Rythme rythme;
  static int16_t bloc[2 * 960], sortie[2 * 600];
  uint32_t la = 0, demande = 0;
  double silence = 700, reprise = 700, dernier = 0, somme = 0;
  int n = 0;
  size_t passes = 0;
  std::vector<double> arrive;
  for (double fait = 20 / vitesse; fait < 90000; fait += 20 / vitesse) {
    double t = fmax(fait, dernier + 10);
    while (t > reprise) silence = reprise + 100 + rand() % 4000, reprise = silence + 57 + rand() % 80;
    if (t > silence) t = reprise;
    arrive.push_back(dernier = t);
  }
  for (double t = 0; t < 90000; t += 30) {
    for (; passes < arrive.size() && arrive[passes] <= t; passes++)
      for (int i = 0; i < 4; i++) {
        const float pas = rythme.pas(48000, 240, la, r.aim());
        la += (uint32_t)rythme.passe(bloc, 240, sortie, pas, 1) * 4;
        somme += pas / (48000 / 44100.f), n++;
      }
    for (demande += 5292; demande >= 512; demande -= 512) {
      const Reserve::Part p = r.take(la, 512);
      la -= p.skip + p.play;
    }
  }
  *hauteur = (float)(somme / n);
  return (float)r.breaks() / 1.5f;
}
static void essai_ecoute() {
  float h, lent;
  const float normal = ecoute(1, &h), ralenti = ecoute(58 / 60.f, &lent);
  printf("  avec un Wi-Fi qui se tait : %.1f coupures par minute, %.1f si le jeu tourne a 58 images\n", (double)normal, (double)ralenti);
  VERIFIE(normal < 3 && ralenti < 5, "%.1f et %.1f coupures par minute", (double)normal, (double)ralenti);
  VERIFIE(fabsf(h - 1) < 0.002f && fabsf(lent - 58 / 60.f) < 0.004f, "joue a %.4f et %.4f", (double)h, (double)lent);
}
// No step where the sound stops, starts again or jumps.
static void essai_couture() {
  Seam s;
  int16_t b[2 * 128];
  int avant[2] = {0, 0}, pire = 0;
  long total = 0;
  double phase = 0;
  const auto passe = [&](uint32_t sound, bool saut) {
    if (saut) phase += 2;
    for (uint32_t i = 0; i < 128; i++) {
      b[2 * i] = i < sound ? (int16_t)lround(32767 * sin(phase)) : 77;          // the rest is whatever was there
      b[2 * i + 1] = (int16_t)-b[2 * i];
      phase += 2 * M_PI * 200 / 44100;
    }
    s.close(b, sound, 128, saut);
    for (uint32_t i = 0; i < 128; i++)
      for (int c = 0; c < 2; c++) {
        const int e = abs(b[2 * i + c] - avant[c]);
        if (e > pire) pire = e;
        avant[c] = b[2 * i + c];
      }
    total += b[255];
  };
  // 200 Hz at full scale moves by 934 a sample; 3 ms to go from one edge to the other adds 512 at most.
  for (int i = 0; i < 400; i++) {
    passe(128, i % 7 == 3);
    if (i % 11 == 5) {
      passe((uint32_t)rand() % 128, false);
      passe(0, false);
      VERIFIE(b[254] == 0 && b[255] == 0, "le silence n'est pas du silence : %d", b[254]);
    }
  }
  VERIFIE(pire < 1600, "saut de %d", pire);
  // Alone, it changes nothing.
  Seam seul;
  int16_t un[256], deux[256];
  for (int k = 0; k < 3; k++) {
    for (int i = 0; i < 256; i++) un[i] = deux[i] = (int16_t)rand();
    seul.close(un, 128, 128, false);
  }
  VERIFIE(!memcmp(un, deux, sizeof un), "un son sans trou est change");
}

// ── The pads, from their own descriptors ──────────────────────────────────
using esphome::usb_bluetooth::HidField;
using esphome::usb_bluetooth::HidReportMap;
static void rapport(HidReportMap &m, Pad &p, std::vector<uint8_t> r) {
  m.decode(r.data(), (uint16_t)r.size(), [&](const HidField &f, int32_t v) {
    if (!f.array) p.champ(f.usage_page, f.usage, v, f.logical_min, f.logical_max);
  });
  p.fin();
}
static void essai_pads() {
  // An Android pad: hat, four 8-bit sticks, brake and accelerator, fifteen buttons, Home on another report.
  static const uint8_t android[] = {
      0x05, 0x01, 0x09, 0x05, 0xa1, 0x01, 0x85, 0x01,
      0x09, 0x39, 0x15, 0x00, 0x25, 0x07, 0x75, 0x04, 0x95, 0x01, 0x81, 0x42,      // hat, null outside
      0x75, 0x04, 0x95, 0x01, 0x81, 0x03,
      0x09, 0x30, 0x09, 0x31, 0x09, 0x32, 0x09, 0x35, 0x15, 0x00, 0x26, 0xff, 0x00, 0x75, 0x08, 0x95, 0x04, 0x81, 0x02,
      0x05, 0x02, 0x09, 0xc5, 0x09, 0xc4, 0x95, 0x02, 0x81, 0x02,
      0x05, 0x09, 0x19, 0x01, 0x29, 0x0f, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x0f, 0x81, 0x02,
      0x95, 0x01, 0x81, 0x03,
      0x85, 0x02, 0x05, 0x0c, 0x0a, 0x23, 0x02, 0x0a, 0x24, 0x02, 0x95, 0x02, 0x81, 0x02, 0x95, 0x06, 0x81, 0x03,
      0xc0};
  auto *m = new HidReportMap();
  VERIFIE(m->parse(android, sizeof android), "descripteur refuse");
  Pad p;
  p.branche(0x0955, 0x7214);
  rapport(*m, p, {1, 0x0f, 128, 128, 128, 128, 0, 0, 0, 0});
  VERIFIE(p.boutons() == 0 && abs(p.etat().lx) < 300 && abs(p.etat().ry) < 300, "au repos %08x %d", p.boutons(), p.etat().lx);
  VERIFIE(p.vrai(), "c'est une manette");
  rapport(*m, p, {1, 0x01, 0, 255, 255, 0, 0, 255, 0x01 | 0x08, 0x08});
  VERIFIE(p.boutons() == (PAPP_BTN_UP | PAPP_BTN_RIGHT | PAPP_BTN_A | PAPP_BTN_X | PAPP_BTN_START | PAPP_BTN_R2),
          "%08x", p.boutons());
  VERIFIE(p.etat().lx == -32768 && p.etat().ly == 32767 && p.etat().rx == 32767 && p.etat().ry == -32768,
          "%d %d %d %d", p.etat().lx, p.etat().ly, p.etat().rx, p.etat().ry);
  VERIFIE(p.etat().lt == 0 && p.etat().rt == 65535, "%u %u", p.etat().lt, p.etat().rt);
  rapport(*m, p, {2, 0x01});
  VERIFIE(p.boutons() & PAPP_BTN_HOME && p.boutons() & PAPP_BTN_A, "Home seul : %08x", p.boutons());
  rapport(*m, p, {2, 0x02});
  VERIFIE(!(p.boutons() & PAPP_BTN_HOME) && p.boutons() & PAPP_BTN_SELECT, "Retour : %08x", p.boutons());
  rapport(*m, p, {2, 0x00});
  rapport(*m, p, {1, 0x0f, 128, 128, 128, 128, 0, 0, 0, 0});
  VERIFIE(p.boutons() == 0, "tout relache %08x", p.boutons());

  // A DualShock 4 in its simple mode: the triggers are Rx and Ry.
  static const uint8_t ds4[] = {
      0x05, 0x01, 0x09, 0x05, 0xa1, 0x01, 0x85, 0x01,
      0x09, 0x30, 0x09, 0x31, 0x09, 0x32, 0x09, 0x35, 0x15, 0x00, 0x26, 0xff, 0x00, 0x75, 0x08, 0x95, 0x04, 0x81, 0x02,
      0x09, 0x39, 0x15, 0x00, 0x25, 0x07, 0x75, 0x04, 0x95, 0x01, 0x81, 0x42,
      0x05, 0x09, 0x19, 0x01, 0x29, 0x0e, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x0e, 0x81, 0x02,
      0x75, 0x06, 0x95, 0x01, 0x81, 0x01,
      0x05, 0x01, 0x09, 0x33, 0x09, 0x34, 0x15, 0x00, 0x26, 0xff, 0x00, 0x75, 0x08, 0x95, 0x02, 0x81, 0x02, 0xc0};
  VERIFIE(m->parse(ds4, sizeof ds4), "descripteur DS4 refuse");
  p.branche(0x054C, 0x09CC);
  rapport(*m, p, {1, 128, 128, 128, 128, 0x28, 0x00, 0x00, 0, 0});              // cross
  VERIFIE(p.boutons() == PAPP_BTN_A, "croix : %08x", p.boutons());
  rapport(*m, p, {1, 128, 128, 255, 128, 0x18, 0x08, 0x01, 0, 200});            // square, R2, PS
  VERIFIE(p.boutons() == (PAPP_BTN_X | PAPP_BTN_R2 | PAPP_BTN_HOME), "carre, R2, PS : %08x", p.boutons());
  VERIFIE(p.etat().rx == 32767 && p.etat().rt == 200 * 257 && p.etat().lt == 0, "%d %u", p.etat().rx, p.etat().rt);
  rapport(*m, p, {1, 128, 128, 128, 128, 0x06, 0x00, 0x00, 0, 0});
  VERIFIE(p.boutons() == PAPP_BTN_LEFT, "croix gauche : %08x", p.boutons());
  delete m;
}

// ── The speed test's counter ──────────────────────────────────────────────
static void essai_compteur() {
  // 30 Mbit/s in pieces of 16 KB, after a first second four times slower.
  Compteur c;
  VERIFIE(c.total() == 0 && c.direct(5000000) == 0, "rien n'est passe : %.2f", (double)c.total());
  double t = 7300000;
  const double debut = t;
  float bas = 1e9f, haut = 0;
  for (; t < debut + 6e6; t += 16384 * 8 / (t < debut + 1e6 ? 7.5 : 30)) {
    c.passe((int64_t)t, 16384);
    if (t < debut + 2e6) continue;
    const float d = c.direct((int64_t)t);
    if (d < bas) bas = d;
    if (d > haut) haut = d;
  }
  VERIFIE(fabsf(c.total() - 30) < 0.1f, "%.2f Mbit/s", (double)c.total());
  VERIFIE(bas > 28.5f && haut < 31.5f, "en direct %.1f a %.1f", (double)bas, (double)haut);
  // A silence: it is felt at once on the dial, and it counts in the whole.
  VERIFIE(c.direct((int64_t)t + 300000) < 15 && c.direct((int64_t)t + 700000) == 0, "%.1f", (double)c.direct((int64_t)t + 700000));
  c.passe((int64_t)debut + 11000000, 1);
  VERIFIE(fabsf(c.total() - 15) < 0.1f, "%.2f apres un silence", (double)c.total());
  // Too short a measure says nothing, and time that starts at 0 is a time like another.
  Compteur court;
  for (int i = 0; i < 9; i++) court.passe(i * 100000, 1000);
  VERIFIE(court.total() == 0 && fabsf(court.direct(800000) - 0.08f) < 0.001f, "%.3f %.3f", (double)court.total(), (double)court.direct(800000));
}

// ── The pages: every button by finger and by pad ──────────────────────────
static Modele modele() {
  Modele m{};
  m.reseau = Reseau::CONNECTE;
  snprintf(m.ssid, sizeof m.ssid, "Maison");
  snprintf(m.ip, sizeof m.ip, "192.0.2.18");
  m.cle = Cle::PRETE;
  snprintf(m.cle_dite, sizeof m.cle_dite, "Realtek, Bluetooth 5.1");
  m.nb_enceintes = 2;
  m.nb_manettes = 1;
  snprintf(m.enceintes[0].nom, sizeof m.enceintes[0].nom, "Enceinte A");
  m.enceintes[0].la = m.enceintes[0].choisi = true;
  snprintf(m.enceintes[1].nom, sizeof m.enceintes[1].nom, "Enceinte B");
  snprintf(m.manettes[0].nom, sizeof m.manettes[0].nom, "Manette");
  m.manettes[0].la = true;
  m.manettes[0].batterie = 80;
  m.enceintes[0].batterie = m.enceintes[1].batterie = -1;
  m.luminosite = 70;
  m.volume = 50;
  m.heure = 12;
  m.minute = 34;
  snprintf(m.version, sizeof m.version, "0.1.1");
  return m;
}
// The speed test's page as main/debit.cpp leads it: both tests, by finger and by pad.
static void essai_page_debit() {
  std::vector<uint32_t> px(LARGEUR * HAUTEUR), entier(LARGEUR * HAUTEUR);
  Toile t, e;
  t.ouvre(px.data(), LARGEUR, HAUTEUR);
  e.ouvre(entier.data(), LARGEUR, HAUTEUR);
  Modele m = modele(), avant;
  Pages p;
  const auto voit = [&](const char *quand) {     // the parts redrawn give what the whole page would
    p.suit(avant, m);
    const Zone z = p.change();
    if (!z.vide()) {
      t.limite(z);
      p.dessine(t, m);
    }
    e.limite({0, 0, LARGEUR, HAUTEUR});
    p.dessine(e, m);
    VERIFIE(px == entier, "%s, phase %d, internet %d : des pixels en retard", quand, m.debit.phase, m.debit.internet);
    avant = m;
  };
  const auto tape = [&](int x, int y) {
    p.doigt(x, y, true, m);
    voit("doigt pose");
    return p.doigt(x, y, false, m);
  };
  avant = m;
  voit("accueil");
  tape(826, 344);
  VERIFIE(p.sur_debit(), "pas la page du test de debit");
  for (int i = 0; i < 4; i++) {
    const int quel = 1 + (i & 1), autre = 3 - quel;
    const bool manette = i & 2;
    Debit &d = m.debit;
    Demande r = {};
    if (manette) {
      for (Touche k : {Touche::HAUT, Touche::HAUT, Touche::BAS}) p.touche(k, m);
      if (quel == 2) p.touche(Touche::DROITE, m);
      voit("croix");
      r = p.touche(Touche::VALIDE, m);
    } else {
      r = tape(quel == 2 ? 317 : 139, 446);
    }
    VERIFIE(r.action == Action::DEBIT && r.valeur == quel, "bouton %d : %d, %d", quel, (int)r.action, r.valeur);
    d.internet = quel == 2;
    d.phase = Debit::CHERCHE;
    d.avance = 0;
    (d.internet ? d.net : d.sans) = d.avec = {};
    voit("cherche");
    for (int son = 0; son < 3 - quel; son++) {
      Vitesse &v = d.internet ? d.net : son ? d.avec : d.sans;
      const Vitesse tout = {32.5f, 29.1f, 8.4f, 31};
      for (Debit::Phase f : {Debit::DELAI, Debit::RECOIT, Debit::ENVOIE}) {
        d.phase = f;
        d.son = son;
        voit("etape");
        for (int k = 0; k < 3; k++) {
          d.direct = f == Debit::DELAI ? 0 : 20.f + (float)(9 * k);
          d.avance = (uint8_t)(d.avance + 5);
          voit("aiguille");
        }
        // The button does what it says, whichever was pressed to start.
        r = manette ? p.touche(Touche::VALIDE, m) : tape(quel == 2 ? 317 : 139, 446);
        VERIFIE(r.action == Action::DEBIT && !r.valeur, "arreter : %d, %d", (int)r.action, r.valeur);
        if (f == Debit::DELAI) v.delai = tout.delai, v.pire = tout.pire;
        if (f == Debit::RECOIT) v.recoit = tout.recoit;
        if (f == Debit::ENVOIE) v.envoie = tout.envoie;
        if (d.internet) d.serveur = "Cloudflare";
        voit("chiffre");                         // written a moment before the next step
      }
    }
    if (!manette) {                              // the finger comes up as the test ends: it wanted to stop, not to start
      p.doigt(139, 446, true, m);
      avant = m;
      d.phase = Debit::FINI;
      voit("fini sous le doigt");
      r = p.doigt(139, 446, false, m);
      VERIFIE(r.action == Action::RIEN, "relance sous le doigt : %d, %d", (int)r.action, r.valeur);
      continue;
    }
    d.phase = Debit::FINI;
    voit("fini");
    r = p.touche(Touche::VALIDE, m);             // the same once more
    VERIFIE(r.action == Action::DEBIT && r.valeur == quel, "encore %d : %d, %d", quel, (int)r.action, r.valeur);
    p.touche(quel == 2 ? Touche::GAUCHE : Touche::DROITE, m);
    r = p.touche(Touche::VALIDE, m);
    VERIFIE(r.action == Action::DEBIT && r.valeur == autre, "l'autre %d : %d, %d", autre, (int)r.action, r.valeur);
  }
}
static void essai_pages() {
  std::vector<uint32_t> px(LARGEUR * HAUTEUR), entier(LARGEUR * HAUTEUR);
  Toile t;
  t.ouvre(px.data(), LARGEUR, HAUTEUR);
  Toile e;
  e.ouvre(entier.data(), LARGEUR, HAUTEUR);
  unsigned vues = 0;                             // the actions met
  Modele m = modele();
  // A blind user: fingers and keys at random. The part redrawn must give what the whole page would.
  Pages p;
  srand(7);
  int gestes = 0;
  for (int tour = 0; tour < 6000; tour++) {
    const Modele avant = m;
    Demande d{};
    if (rand() % 3) {
      const int x = rand() % LARGEUR, y = rand() % HAUTEUR;
      Demande a = p.doigt(x, y, true, m), b = p.doigt(x, y, false, m);
      d = a.action != Action::RIEN ? a : b;
    } else {
      d = p.touche((Touche)(rand() % 6), m);
    }
    if (d.action != Action::RIEN) {
      gestes++;
      vues |= 1u << (unsigned)d.action;
      switch (d.action) {
        case Action::LUMINOSITE: m.luminosite = (uint8_t)d.valeur; break;
        case Action::VOLUME: m.volume = (uint8_t)d.valeur; break;
        case Action::AUTO_RETRO: m.auto_retro = d.valeur; break;
        case Action::MESURES: m.mesures = d.valeur; break;
        case Action::ASSOCIER: m.recherche = m.recherche ? 0 : 10; break;
        case Action::DEBIT:
          VERIFIE((d.valeur == 1 || d.valeur == 2) == !m.debit.court() && p.sur_debit(), "test de debit %d, phase %d", d.valeur, m.debit.phase);
          m.debit.phase = d.valeur ? Debit::CHERCHE : Debit::REPOS;
          m.debit.internet = d.valeur == 2;
          break;
        case Action::CHOISIR_ENCEINTE:
          VERIFIE(d.valeur >= 0 && d.valeur < m.nb_enceintes, "enceinte %d", d.valeur);
          for (int i = 0; i < m.nb_enceintes; i++) m.enceintes[i].choisi = m.enceintes[i].la = i == d.valeur;
          break;
        case Action::OUBLIER_ENCEINTE:
          VERIFIE(d.valeur >= 0 && d.valeur < m.nb_enceintes, "enceinte %d", d.valeur);
          m.nb_enceintes--;
          break;
        case Action::OUBLIER_MANETTE:
          VERIFIE(d.valeur >= 0 && d.valeur < m.nb_manettes, "manette %d", d.valeur);
          m.nb_manettes--;
          break;
        default: break;
      }
      VERIFIE(m.luminosite >= 5 && m.luminosite <= 100 && m.volume <= 100, "%d %d", m.luminosite, m.volume);
    }
    if (tour % 50 == 49) m = modele();
    if (tour % 400 == 399) {
      m.essai.fait = true;
      m.essai.avec = {21.5f, 28.2f, {60, 41}};
      m.essai.sans = {24.f, 30.1f, {52, 38}};
    }
    if (tour % 45 == 0) {
      m.cle = tour % 90 ? Cle::PRETE : (Cle)(rand() % 8);
      snprintf(m.cle_dite, sizeof m.cle_dite, "%s", rand() % 3 ? "CSR, Bluetooth 2.0 + EDR" : "");
    }
    if (tour % 7 == 0 && m.debit.phase != Debit::REPOS) {                  // the test goes on, and ends in every way
      const auto v = [] { return (float)(rand() % 420) / 10; };
      if (rand() % 3 == 0) m.debit.phase = (Debit::Phase)(1 + rand() % 9);
      m.debit.son = rand() & 1;
      m.debit.avance = (uint8_t)(rand() % 100);
      m.debit.direct = v();
      (m.debit.internet ? m.debit.net : m.debit.son ? m.debit.avec : m.debit.sans) = Vitesse{v(), v(), v(), v() * 9};
      m.debit.serveur = rand() & 1 ? "testdebit.info" : nullptr;
    }
    p.suit(avant, m);
    const Zone z = p.change();
    if (!z.vide()) {
      t.limite(z);
      p.dessine(t, m);
    }
    if (tour % 40 == 0) {                        // is every pixel what a full drawing gives?
      e.limite({0, 0, LARGEUR, HAUTEUR});
      p.dessine(e, m);
      int faux = 0, x0 = 9999, y0 = 9999;
      for (int i = 0; i < LARGEUR * HAUTEUR; i++)
        if (px[i] != entier[i]) {
          faux++;
          if (i % LARGEUR < x0) x0 = i % LARGEUR;
          if (i / LARGEUR < y0) y0 = i / LARGEUR;
        }
      VERIFIE(!faux, "tour %d : %d pixels en retard, des %d,%d", tour, faux, x0, y0);
      if (faux) px = entier;
    }
  }
  for (const Action a : {Action::JOUER, Action::ASSOCIER, Action::CHOISIR_ENCEINTE, Action::OUBLIER_ENCEINTE,
                         Action::OUBLIER_MANETTE, Action::LUMINOSITE, Action::VOLUME, Action::AUTO_RETRO,
                         Action::MESURES, Action::REDEMARRER, Action::AUTRE_LAUNCHER, Action::DEBIT})
    VERIFIE(vues >> (unsigned)a & 1, "action %u jamais obtenue", (unsigned)a);
  VERIFIE(!(vues >> (unsigned)Action::GARDER & 1), "GARDER hors du premier demarrage");
  printf("  pages : %d demandes, actions vues %05x\n", gestes, vues);

  // The first start: only the two answers of the dialog.
  Modele premier = modele();
  premier.provisoire = true;
  unsigned dites = 0;
  Pages q;
  for (int tour = 0; tour < 3000; tour++) {
    Demande d{};
    if (rand() & 1) {
      const int x = rand() % LARGEUR, y = rand() % HAUTEUR;
      Demande a = q.doigt(x, y, true, premier), b = q.doigt(x, y, false, premier);
      d = a.action != Action::RIEN ? a : b;
    } else {
      d = q.touche((Touche)(rand() % 6), premier);
    }
    dites |= 1u << (unsigned)d.action;
  }
  VERIFIE((dites & ~1u) == (1u << (unsigned)Action::GARDER | 1u << (unsigned)Action::AUTRE_LAUNCHER),
          "premier demarrage : %05x", dites);

  // The bar over a game.
  Barre b;
  unsigned du_jeu = 0;
  for (int tour = 0; tour < 3000; tour++) {
    if (!b.ouverte()) b.ouvre();
    Demande d{};
    if (rand() & 1) {
      const int x = rand() % LARGEUR, y = rand() % HAUTEUR - (HAUTEUR - BARRE_H);
      Demande a = b.doigt(x, y, true, m), c = b.doigt(x, y, false, m);
      d = a.action != Action::RIEN ? a : c;
    } else {
      d = b.touche((Touche)(rand() % 6), m);
    }
    du_jeu |= 1u << (unsigned)d.action;
    if (d.action == Action::ESSAI) m.essai.etapes = d.valeur ? 4 : 0;
    if (d.action == Action::REPRENDRE || d.action == Action::QUITTER) b.ferme();
    t.ouvre(px.data(), LARGEUR, BARRE_H);
    b.dessine(t, m);
  }
  for (const Action a : {Action::REPRENDRE, Action::VOLUME, Action::MESURES, Action::ESSAI, Action::QUITTER})
    VERIFIE(du_jeu >> (unsigned)a & 1, "barre : action %u jamais obtenue", (unsigned)a);
}

// ── With and without the sound ────────────────────────────────────────────
static void essai_comparaison() {
  // The speaker as the engine has it: silent 10 s after the last sound, back 2 s after the first.
  struct Jeu {
    Comparaison c;
    Releve r = {1000000000u, 5, {0, 0}, true};             // the counters wrap on the way
    int silence = 0, son = 9, secondes = 0;
    bool enceinte = true;
    bool seconde() {
      const bool coupe = c.coupe();
      silence = coupe ? silence + 1 : 0;
      son = coupe ? 0 : son + 1;
      r.joue = enceinte && (coupe ? r.joue && silence < 10 : r.joue || son > 2);
      r.octets += r.joue ? 1500000 : 3750000;              // 12 and 30 Mbit/s
      r.images += r.joue ? 22 : 30;
      r.coeur[0] = r.joue ? 71 : 52;
      r.coeur[1] = r.joue ? 40 : 38;
      secondes++;
      return c.passe(r);
    }
  };
  {
    Jeu j;
    j.r.octets = 0xfff00000u;
    j.c.commence();
    int etapes = 0, derniere = 0;
    bool bon = true;
    while (j.c.court() && j.secondes < 400) {
      Essai e;
      j.c.dit(&e);
      if (e.etape != derniere) etapes++;
      derniere = e.etape;
      VERIFIE(e.etapes == 4 && e.reste <= 15 && e.son_coupe == (e.etape % 2 == 0), "etape %d, reste %d", e.etape, e.reste);
      bon &= j.seconde();
    }
    Essai e;
    j.c.dit(&e);
    VERIFIE(bon && e.fait && !e.etape && etapes == 4, "comparaison : bon %d fait %d etapes %d", bon, e.fait, etapes);
    VERIFIE(fabsf(e.avec.mbits - 12) < 0.01f && fabsf(e.sans.mbits - 30) < 0.01f, "debits %.2f et %.2f", e.avec.mbits, e.sans.mbits);
    VERIFIE(fabsf(e.avec.images - 22) < 0.01f && fabsf(e.sans.images - 30) < 0.01f, "images %.2f et %.2f", e.avec.images, e.sans.images);
    VERIFIE(e.avec.coeur[0] == 71 && e.avec.coeur[1] == 40 && e.sans.coeur[0] == 52 && e.sans.coeur[1] == 38, "coeurs");
    VERIFIE(j.secondes < 110, "%d secondes", j.secondes);
    VERIFIE(!j.c.coupe(), "le son revient");
  }
  {                                                        // no speaker: it says so, soon
    Jeu j;
    j.enceinte = j.r.joue = false;
    j.c.commence();
    while (j.seconde() && j.secondes < 400) {}
    Essai e;
    j.c.dit(&e);
    VERIFIE(!j.c.court() && !e.fait && j.secondes < 30, "sans enceinte : %d s", j.secondes);
  }
  {                                                        // one that comes and goes: it ends too
    Jeu j;
    j.c.commence();
    bool suite = true;
    while (suite && j.c.court() && j.secondes < 1000) {
      j.enceinte = j.secondes % 12 < 8;
      suite = j.seconde();
    }
    VERIFIE(!j.c.court() && j.secondes < 400, "enceinte instable : %d s", j.secondes);
  }
  {                                                        // stopped by the user in a quiet step
    Jeu j;
    j.c.commence();
    while (!j.c.coupe() && j.secondes < 400) j.seconde();
    j.c.arrete();
    VERIFIE(!j.c.coupe() && !j.c.court(), "arret");
  }
}

// ── What an old dongle does not say (hci_quirks.h) ────────────────────────
using Octets = std::vector<uint8_t>;
using esphome::usb_bluetooth::HciQuirks;
using esphome::usb_bluetooth::SerialLine;
static std::vector<Octets> dits;
static void dit(const uint8_t *e, uint16_t n, void *) { dits.emplace_back(e, e + n); }
// The commands Bluedroid's start waits for, and what its parser wants behind the status.
static const struct { uint16_t op; uint8_t apres; } ATTENDUES[] = {
    {0x0C03, 0}, {0x1005, 7}, {0x0C33, 0}, {0x1001, 8}, {0x1009, 6}, {0x1002, 64}, {0x1004, 10}, {0x0C56, 0}, {0x0C6D, 0}, {0x0C7A, 0},
    {0x0C01, 0}, {0x200F, 1}, {0x2002, 3}, {0x201C, 8}, {0x2003, 8}, {0x202A, 1}, {0x2024, 0}, {0x2023, 4}, {0x2001, 0}};
static bool prend(HciQuirks &q, uint16_t op, Octets suite = {}) {
  Octets c = {(uint8_t)op, (uint8_t)(op >> 8), (uint8_t)suite.size()};
  c.insert(c.end(), suite.begin(), suite.end());
  dits.clear();
  const bool pris = q.takes(c.data(), (uint16_t)c.size(), dit, nullptr);
  VERIFIE(dits.size() == pris, "%04x : %zu reponses", op, dits.size());
  return pris;
}
static Octets passe(HciQuirks &q, Octets e) {              // an event on its way to Bluedroid
  const uint16_t n = (uint16_t)e.size();
  e.resize(72, 0xEE);
  e.resize(q.event(e.data(), n, 72));
  return e;
}
static void essai_vieilles_cles() {
  static const uint8_t csr[8] = {0xFF, 0xFF, 0x8F, 0xFE, 0x9B, 0xF9, 0x00, 0x80};     // Bluetooth 2.0: no LE, no pages
  static const uint8_t copie[8] = {0xFF, 0xFF, 0x8F, 0xFE, 0xDB, 0xFF, 0x5B, 0x87};   // it has LE, and says it has no page 1
  static const uint8_t recente[8] = {0xFF, 0xFF, 0xFF, 0xFE, 0xDB, 0xFD, 0x7B, 0x87};
  HciQuirks q;
  q.set_random([] { return 0x01020304u; });

  q.learn(csr);
  VERIFIE(!q.has_le(), "du LE dans une 2.0");
  for (unsigned op = 0x2001; op < 0x2080; op++) {          // LE is answered here, in either of the two shapes
    if (!prend(q, (uint16_t)op, Octets(40))) {
      VERIFIE(false, "%04x va jusqu'a la cle", op);
      continue;
    }
    const Octets &e = dits[0];
    const bool fini = e[0] == 0x0E;
    VERIFIE(e.size() == e[1] + 2u && (fini || e[0] == 0x0F), "%04x : %02x, %zu octets", op, e[0], e.size());
    VERIFIE((fini ? e[3] | e[4] << 8 : e[4] | e[5] << 8) == (int)op && e[fini ? 2 : 3] == 1, "%04x : pour une autre", op);
    VERIFIE((fini ? e[5] : e[2]) == (fini ? 0 : 1), "%04x : etat %d", op, e[fini ? 5 : 2]);
  }
  VERIFIE(prend(q, 0x2002) && dits[0][6] == 251 && dits[0][8] == 2, "des tampons a elle");
  VERIFIE(prend(q, 0x2018) && dits[0][6] == 4 && dits[0][13] == 1, "LE Rand");
  VERIFIE(prend(q, 0x200D, Octets(25)) && dits[0][0] == 0x0F, "LE Create Connection");
  VERIFIE(prend(q, 0x0C6D, {1, 0}), "Write LE Host Support");
  for (const uint16_t op : {0x0405, 0x0401, 0x0C03, 0x0C01, 0x1001, 0x1002, 0x1005, 0x1009, 0x0C1A, 0xFC20})
    VERIFIE(!prend(q, op, Octets(8)), "%04x n'arrive pas a la cle", op);
  // Its features: page 0 is asked of it, says "unknown", and is told as Bluedroid must read it; page 1 is ours.
  VERIFIE(!prend(q, 0x1004, {0}), "la page 0 se demande a la cle");
  Octets e = passe(q, {0x0E, 4, 1, 0x04, 0x10, 1});
  VERIFIE(e.size() == 16 && e[5] == 0 && e[6] == 0 && e[7] == 1 && e[8] == 0xFF && e[12] == (0x9B | 0x40), "%zu octets, %02x", e.size(), e[12]);
  VERIFIE(prend(q, 0x1004, {1}) && dits[0].size() == 16 && dits[0][6] == 1 && dits[0][8] == 2, "la page 1 : le LE seul");
  for (const auto &a : ATTENDUES)
    for (const bool etat : {false, true}) {                // refused in four bytes, or with a Command Status
      const Octets refus = etat ? Octets{0x0F, 4, 1, 1, (uint8_t)a.op, (uint8_t)(a.op >> 8)} :
                                  Octets{0x0E, 4, 1, (uint8_t)a.op, (uint8_t)(a.op >> 8), 1};
      const Octets r = passe(q, refus);
      VERIFIE(r.size() == 6u + a.apres && r[0] == 0x0E && r[1] == 4 + a.apres && (r[3] | r[4] << 8) == a.op, "%04x : %zu octets", a.op, r.size());
    }

  q.learn(copie);
  q.learn_le_buffers(0);
  VERIFIE(q.has_le() && q.shares_buffers(), "la copie");
  VERIFIE(!prend(q, 0x2002) && !prend(q, 0x2018) && !prend(q, 0x0C6D, {1, 0}), "son LE est a elle");
  VERIFIE(!prend(q, 0x1004, {0}), "page 0");
  e = {0x0E, 14, 1, 0x04, 0x10, 0, 0, 0};
  e.insert(e.end(), copie, copie + 8);
  e = passe(q, e);
  VERIFIE(e.size() == 16 && e[7] == 1, "une page 1 de plus : %d", e[7]);
  VERIFIE(prend(q, 0x1004, {1}) && dits[0][8] == 7, "SSP, LE et les deux : %02x", dits[0][8]);
  e = passe(q, {0x0E, 11, 1, 0x05, 0x10, 0, 0x36, 1, 0x40, 10, 0, 8, 0});
  VERIFIE(e[9] == 6 && e[10] == 0, "%d tampons pour le son", e[9]);
  e = passe(q, {0x0E, 7, 1, 0x02, 0x20, 0, 0, 0, 0});
  VERIFIE(e[8] == HciQuirks::LE_SHARE, "%d pour le LE", e[8]);

  q.learn(recente);                                        // says all of it: nothing is touched
  q.learn_le_buffers(8);
  int change = 0;
  for (int tour = 0; tour < 4000; tour++) {
    const uint16_t op = tour % 3 ? ATTENDUES[rand() % 19].op : (uint16_t)rand();
    if (op != 0x1004) VERIFIE(!prend(q, op, Octets(8)), "%04x n'arrive pas a la cle", op);
    uint8_t apres = 64;
    for (const auto &a : ATTENDUES) apres = a.op == op ? a.apres : apres;
    Octets ev = {0x0E, (uint8_t)(4 + apres), 1, (uint8_t)op, (uint8_t)(op >> 8), 0};
    for (int i = 0; i < apres; i++) ev.push_back((uint8_t)rand());
    if (op == 0x1004) ev[6] = 0, ev[7] = 2, ev[12] |= 0x40;
    if (tour % 7 == 0) ev[0] = (uint8_t)(rand() % 0x0E);
    change += passe(q, ev) != ev;
  }
  VERIFIE(!change, "%d evenements d'une cle recente changes", change);
}

// ── The Atom's serial line (serial_line.h) ────────────────────────────────
static uint16_t crc_lent(uint16_t v, const Octets &o) {    // bit by bit, as the standard has it
  for (const uint8_t b : o) {
    v ^= (uint16_t)(b << 8);
    for (int i = 0; i < 8; i++) v = (uint16_t)(v & 0x8000 ? v << 1 ^ 0x1021 : v << 1);
  }
  return v;
}
static Octets scelle(Octets o, uint8_t epoque) {
  const uint16_t v = crc_lent((uint16_t)(0xFFFF ^ (epoque << 8 | epoque)), o);
  o.push_back((uint8_t)v);
  o.push_back((uint8_t)(v >> 8));
  return o;
}
static Octets trame(uint8_t epoque, uint16_t no, const Octets &h4) {
  Octets o = {0xC5, (uint8_t)no, (uint8_t)h4.size(), (uint8_t)(h4.size() >> 8)};
  o.push_back((uint8_t)(o[1] ^ o[2] ^ o[3] ^ epoque ^ 0x5A));
  o.insert(o.end(), h4.begin(), h4.end());
  return scelle(o, epoque);
}
static Octets bat(uint8_t epoque, uint16_t suivant) { return scelle({0xC6, (uint8_t)suivant, (uint8_t)(suivant >> 8)}, epoque); }
static Octets paquet(uint16_t no) {                        // its number in it, and the frames' own marks here and there
  Octets p = {4, (uint8_t)no, (uint8_t)(no >> 8)};
  for (int i = rand() % 400; i > 0; i--) p.push_back((uint8_t)(rand() % 6 ? rand() : 0xC5 + rand() % 3));
  return p;
}
static std::vector<Octets> recus;
static std::vector<uint8_t> redemandes;
static bool sourde;                                        // no room to ask for anything
static void donne(SerialLine &l, const Octets &o, uint32_t t) { l.feed(o.data(), o.size(), t); }
static void neuve(SerialLine &l, uint8_t epoque, uint32_t t) {
  recus.clear();
  redemandes.clear();
  sourde = false;
  l.number(epoque, t);
}
static void essai_ligne() {
  static SerialLine l;
  l.set_hooks({[](uint8_t *p, uint16_t n) { recus.emplace_back(p, p + n); },
               [](uint8_t de) {
                 if (!sourde) redemandes.push_back(de);
                 return !sourde;
               }});
  VERIFIE(SerialLine::crc16(0xFFFF, (const uint8_t *)"123456789", 9) == 0x29B1, "CRC");

  // Who it is, in the middle of anything, whatever pieces it comes in.
  static const Octets carte = {4, 0x0E, 19, 1, 0x7E, 0xFC, 0, 'L', 'X', 'B', 'T', 2, 2, 0, 1, 0xB0, 0x71, 0x0B, 0, 0x0B, 7, 4};
  for (size_t morceau = 1; morceau < 30; morceau += 4) {
    Octets o = {4, 0x0E, 4, 4, 0xFF, 0x0E};
    o.insert(o.end(), carte.begin(), carte.end());
    l.listen();
    SerialLine::Identity qui{};
    VERIFIE(!l.identity(&qui), "sait deja");
    for (size_t i = 0; i < o.size(); i += morceau) l.feed(&o[i], std::min(morceau, o.size() - i), 100);
    VERIFIE(l.identity(&qui) && qui.protocol == 2 && qui.version[2] == 1 && qui.baud == 750000 && qui.flags == 0x0B, "par %zu", morceau);
  }
  l.mute();
  donne(l, trame(9, 0, paquet(0)), 100);
  VERIFIE(recus.empty() && !l.trouble(90000), "muette");

  // Every packet once and in order, past the number that starts again at 0 (twice over).
  uint32_t t = 1000;
  std::vector<Octets> partis;
  neuve(l, 9, t);
  for (uint16_t i = 0; i < 700; i++) {
    partis.push_back(paquet(i));
    donne(l, trame(9, i, partis.back()), t);
    if (i % 5 == 0) donne(l, bat(9, (uint16_t)(i + 1)), t);
    if (i % 11 == 0 || i % 256 == 255) donne(l, trame(9, i, partis.back()), t);      // twice
    if (i % 13 == 0) donne(l, trame(8, (uint16_t)(i + 1), paquet(0)), t);    // of a time before
    t += 3;
  }
  VERIFIE(recus == partis && redemandes.empty() && !l.trouble(t), "%zu recus, %zu redemandes", recus.size(), redemandes.size());

  // Two are lost: asked for at once, once every 60 ms, then all of them in order.
  const uint32_t trous = l.gaps();
  neuve(l, 10, t);
  donne(l, trame(10, 0, paquet(0)), t);
  sourde = true;
  donne(l, trame(10, 3, paquet(3)), t);
  VERIFIE(redemandes.empty(), "pas de place");
  sourde = false;
  for (int i = 0; i < 100; i += 10) donne(l, trame(10, 4, paquet(4)), t + i);
  VERIFIE((redemandes == std::vector<uint8_t>{1, 1}), "%zu demandes", redemandes.size());
  for (uint16_t i = 1; i < 5; i++) donne(l, trame(10, i, paquet(i)), t + 110);
  VERIFIE(recus.size() == 5 && recus[4][1] == 4 && l.gaps() == trous + 1 && !l.trouble(t + 2500), "%zu recus", recus.size());
  // The last one is lost, and only the beat can tell.
  donne(l, bat(10, 6), t + 200);
  VERIFIE(redemandes.size() == 3 && redemandes[2] == 5, "%zu demandes", redemandes.size());
  // Half a frame, then nothing, then a whole one, too short to complete the first.
  Octets demi = trame(10, 5, Octets(300, 7));
  demi.resize(100);
  donne(l, demi, t + 210);
  donne(l, trame(10, 5, {4, 5, 0}), t + 250);
  VERIFIE(recus.size() == 6 && recus[5][1] == 5, "%zu recus", recus.size());

  // When it is to be given up.
  VERIFIE(!l.trouble(t + 250 + 2900) && l.trouble(t + 250 + 3100), "3 s sans rien");
  donne(l, scelle({0xC7, 4, 0}, 0), t + 260);
  VERIFIE(l.trouble(t + 261), "il a redemarre");
  neuve(l, 11, t += 5000);
  VERIFIE(!l.trouble(t + 1), "repartie");
  donne(l, bat(11, 2), t);
  for (int i = 0; i < 3100; i += 100) donne(l, bat(11, 2), t + i);
  VERIFIE(l.trouble(t + 3050), "ce qui manque ne revient pas");
  neuve(l, 12, t += 5000);
  donne(l, bat(12, 200), t);
  VERIFIE(l.trouble(t + 1), "plus qu'il n'en garde");

  // A line that loses and changes bytes, and an Atom that sends again what it is asked for; time is counted, not waited for.
  neuve(l, 13, t += 5000);
  partis.clear();
  Octets fil;                                              // what its UART has still to send
  size_t lu = 0, touches = 0;
  std::vector<std::pair<uint32_t, uint8_t>> demandes;      // on their way to it
  uint32_t battu = t, servi = t;
  while ((recus.size() < 3000 || partis.size() < 3000) && t < 200000 && !l.trouble(t)) {
    t++;
    if (partis.size() < 3000 && fil.size() - lu < 2000 && partis.size() < recus.size() + 100) {
      partis.push_back(paquet((uint16_t)partis.size()));
      const Octets o = trame(13, (uint16_t)(partis.size() - 1), partis.back());
      fil.insert(fil.end(), o.begin(), o.end());
    }
    for (const uint8_t d : redemandes) demandes.push_back({t + 4, d});
    redemandes.clear();
    while (!demandes.empty() && demandes[0].first <= t && t - servi > 40) {
      servi = t;
      for (size_t i = partis.size() - (uint8_t)(partis.size() - demandes[0].second); i < partis.size(); i++) {
        const Octets o = trame(13, (uint16_t)i, partis[i]);
        fil.insert(fil.end(), o.begin(), o.end());
      }
      demandes.erase(demandes.begin());
    }
    if (t - battu >= 100) {
      battu = t;
      const Octets o = bat(13, (uint16_t)partis.size());
      fil.insert(fil.end(), o.begin(), o.end());
    }
    Octets passe_ici;
    for (int i = 0; i < 75 && lu < fil.size(); i++) {
      uint8_t b = fil[lu++];
      const int h = rand() % 6000;
      touches += h < 2;
      if (h == 0) continue;
      passe_ici.push_back(h == 1 ? (uint8_t)(b ^ 1 << rand() % 8) : b);
    }
    donne(l, passe_ici, t);
  }
  VERIFIE(recus == partis && touches > 60, "%zu recus sur %zu, %zu octets touches, %s", recus.size(), partis.size(), touches,
          l.trouble(t) ? l.trouble(t) : "ligne ouverte");
  printf("  ligne serie : %zu paquets, %zu octets touches, rien de perdu\n", recus.size(), touches);
}

// Bluetooth's channel k is 2402 + k MHz; Wi-Fi's 1 to 13 are 22 MHz wide around 2412 to 2472.
static void essai_sauts() {
  using esphome::usb_bluetooth::radio_map;
  uint8_t m[10];
  for (int canal = 0; canal < 16; canal++)
    for (int mhz = 0; mhz <= 25; mhz++) {
      radio_map((uint8_t)canal, (uint8_t)mhz, m);
      const bool connu = canal >= 1 && canal <= 13 && mhz;
      int n = 0, faux = 0;
      for (int k = 0; k < 80; k++) {
        const bool la = m[k / 8] >> k % 8 & 1;
        n += la;
        faux += la != (k < 79 && (!connu || abs(2402 + k - (2412 + 5 * (canal - 1))) > mhz));
      }
      VERIFIE(!faux && n >= 20, "canal %d, %d MHz : %d faux, %d canaux", canal, mhz, faux, n);
    }
}

// What the engine asks a dongle for itself: which event answers, a CSR's questions byte for byte, whose handle is whose,
// and the sound's packets among the others.
static void essai_a_part() {
  using namespace esphome::usb_bluetooth;
  const uint8_t *q = nullptr;
  const uint8_t complet[] = {0x0E, 7, 1, 0x2D, 0x0C, 0, 0x42, 0, 0xEC}, statut[] = {0x0F, 4, 1, 1, 0, 0xFC}, vendeur[] = {0xFF, 4, 0xC2, 1, 0, 9};
  VERIFIE(aside_answer(0x0C2D, complet, 9, &q) == 4 && q == complet + 5, "complet");
  VERIFIE(aside_answer(0x0C2E, complet, 9, &q) < 0 && aside_answer(0x0C2D, complet, 8, &q) < 0, "une autre, ou coupé");
  VERIFIE(aside_answer(HCI_CSR, statut, 6, &q) == 1 && q[0] == 1 && aside_answer(0x0C2D, statut, 6, &q) < 0, "refusé");
  VERIFIE(aside_answer(HCI_CSR, vendeur, 6, &q) == 4 && q == vendeur + 2 && aside_answer(0x0C2D, vendeur, 6, &q) < 0, "du fabricant");
  uint8_t c[CSR_LENGTH + 1] = {};
  c[CSR_LENGTH] = 0xAA;
  csr_question(true, 0x0102, CSR_POWER_MOST, -20, c);
  static const uint8_t veut[] = {0xC2, 2, 0, 9, 0, 2, 1, 0x27, 0x68, 0, 0, 0xEC, 0xFF, 0, 0, 0, 0, 0, 0, 0xAA};
  VERIFIE(!memcmp(c, veut, sizeof veut), "la question");
  int8_t v = 0;
  VERIFIE(!csr_value(c, CSR_LENGTH, CSR_POWER_MOST, &v), "une question n'est pas une réponse");
  c[1] = 1;
  VERIFIE(csr_value(c, CSR_LENGTH, CSR_POWER_MOST, &v) && v == -20, "%d", v);
  VERIFIE(!csr_value(c, CSR_LENGTH, CSR_POWER_FIRST, &v) && !csr_value(c, 11, CSR_POWER_MOST, &v) && !csr_value(c, -1, CSR_POWER_MOST, &v), "autre ou courte");
  c[9] = 4;
  VERIFIE(!csr_value(c, CSR_LENGTH, CSR_POWER_MOST, &v), "refusée");

  Links l;
  const uint8_t a[6] = {0x46, 0xE8, 1, 2, 3, 4}, b[6] = {9, 9, 9, 9, 9, 9};
  uint8_t ouvre[13] = {3, 11, 0, 0x42, 0x20, 4, 3, 2, 1, 0xE8, 0x46, 1, 0};
  l.note(ouvre, 13);
  VERIFIE(l.handle(a) == 0x042 && l.handle(b) < 0, "%d", l.handle(a));
  ouvre[2] = 4;                                  // an attempt that failed, a voice channel: no link
  ouvre[3] = 0x43;
  l.note(ouvre, 13);
  ouvre[2] = 0;
  ouvre[11] = 0;
  l.note(ouvre, 13);
  VERIFIE(l.handle(a) == 0x042, "%d", l.handle(a));
  const uint8_t autre[6] = {5, 4, 0, 0x41, 0, 0x13}, ferme[6] = {5, 4, 0, 0x42, 0, 0x13};
  l.note(autre, 6);
  VERIFIE(l.handle(a) == 0x042, "une autre se ferme");
  l.note(ferme, 6);
  VERIFIE(l.handle(a) < 0, "elle se ferme");
  ouvre[11] = 1;
  for (int i = 0; i < 30; i++) {                 // it never fills up
    ouvre[3] = (uint8_t)i;
    l.note(ouvre, 13);
    VERIFIE(l.handle(a) >= 0, "liaison %d", i);
    if (i < 6) continue;
    uint8_t f[6] = {5, 4, 0, (uint8_t)(i - 6), 0, 0x13};
    l.note(f, 6);
  }
  l.clear();
  VERIFIE(l.handle(a) < 0, "la clé est partie");

  SoundSieve s;
  const auto garde = [&](uint8_t poignee, uint8_t bouts, uint16_t l2cap, bool voulu) {
    uint8_t p[40] = {poignee, bouts, 36, 0, (uint8_t)l2cap, (uint8_t)(l2cap >> 8), 0x45, 0};
    return s.keeps(p, sizeof p, voulu);
  };
  VERIFIE(garde(0x42, 0x20, 608, true) && garde(0x42, 0x10, 0, true) && garde(0x42, 0x10, 0, false), "le son, et la suite d'un paquet commencé");
  VERIFIE(!garde(0x42, 0x20, 608, false) && !garde(0x42, 0x10, 0, true), "un paquet parti continue de partir");
  VERIFIE(garde(0x42, 0x00, 128, true) && !garde(0x41, 0x10, 0, true), "la suite d'une autre liaison");
  VERIFIE(!garde(0x42, 0x20, 127, true) && !s.keeps(ouvre, 3, true), "court");
}

int main() {
  essai_sauts();
  essai_a_part();
  essai_comparaison();
  essai_vieilles_cles();
  essai_ligne();
  essai_image();
  essai_son();
  essai_reserve();
  essai_ecoute();
  essai_couture();
  essai_pads();
  essai_compteur();
  essai_page_debit();
  essai_pages();
  printf("%d verifications, %d ratees\n", faits, rates);
  return rates != 0;
}
