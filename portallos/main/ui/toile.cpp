// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "toile.h"

#include <math.h>
#include <string.h>

// ── Zones ─────────────────────────────────────────────────────────────────
Zone Zone::avec(const Zone &o) const {
  if (vide()) return o;
  if (o.vide()) return *this;
  const int x0 = x < o.x ? x : o.x, y0 = y < o.y ? y : o.y;
  const int x1 = x + w > o.x + o.w ? x + w : o.x + o.w, y1 = y + h > o.y + o.h ? y + h : o.y + o.h;
  return {x0, y0, x1 - x0, y1 - y0};
}
Zone Zone::dans(const Zone &o) const {
  const int x0 = x > o.x ? x : o.x, y0 = y > o.y ? y : o.y;
  const int x1 = x + w < o.x + o.w ? x + w : o.x + o.w, y1 = y + h < o.y + o.h ? y + h : o.y + o.h;
  return x1 > x0 && y1 > y0 ? Zone{x0, y0, x1 - x0, y1 - y0} : Zone{x0, y0, 0, 0};
}

// ── Pixels ────────────────────────────────────────────────────────────────
static inline uint32_t entre(uint32_t a, uint32_t b, unsigned t) {      // t 0..256
  const uint32_t rb = ((a & 0xff00ff) * (256 - t) + (b & 0xff00ff) * t) >> 8 & 0xff00ff;
  const uint32_t g = ((a & 0x00ff00) * (256 - t) + (b & 0x00ff00) * t) >> 8 & 0x00ff00;
  return rb | g;
}
static inline unsigned opacite(Couleur c) {                             // 0..256
  const unsigned a = c >> 24;
  return a + (a >> 7);
}
// How much of a pixel is inside, from its centre's distance to the edge.
static inline float part(float d) { return d <= -0.5f ? 1.f : d >= 0.5f ? 0.f : 0.5f - d; }

void Toile::mele(int x, int y, uint32_t rgb, unsigned a) {
  if (!a || x < vue.x || y < vue.y || x >= vue.x + vue.w || y >= vue.y + vue.h) return;
  uint32_t &p = px[y * pas + x];
  p = a >= 256 ? rgb & 0xffffff : entre(p, rgb, a);
}

void Toile::plein(const Zone &z, Couleur c) { degrade(z, c, c); }

void Toile::degrade(const Zone &z, Couleur haut, Couleur bas) {
  const Zone v = z.dans(vue);
  for (int y = v.y; y < v.y + v.h; ++y) {
    const unsigned t = z.h > 1 ? (unsigned)((y - z.y) * 256 / (z.h - 1)) : 0;
    const uint32_t rgb = entre(haut, bas, t);
    const unsigned a = (opacite(haut) * (256 - t) + opacite(bas) * t) >> 8;
    uint32_t *p = px + y * pas + v.x;
    if (a >= 256)
      for (int i = 0; i < v.w; ++i) p[i] = rgb;
    else if (a)
      for (int i = 0; i < v.w; ++i) p[i] = entre(p[i], rgb, a);
  }
}

// ── Rounded cards ─────────────────────────────────────────────────────────
// Distance from a pixel's centre to the edge of z with rounded corners.
static inline float bord(const Zone &z, float rayon, int x, int y) {
  const float hw = z.w * 0.5f, hh = z.h * 0.5f;
  const float dx = fabsf(x + 0.5f - z.x - hw) - (hw - rayon), dy = fabsf(y + 0.5f - z.y - hh) - (hh - rayon);
  if (dx <= 0 && dy <= 0) return (dx > dy ? dx : dy) - rayon;
  if (dx <= 0) return dy - rayon;
  if (dy <= 0) return dx - rayon;
  return sqrtf(dx * dx + dy * dy) - rayon;
}

void Toile::carte(const Zone &z, float rayon, Couleur haut, Couleur bas) {
  const float petit = (z.w < z.h ? z.w : z.h) * 0.5f;
  if (rayon > petit) rayon = petit;
  const int coin = (int)ceilf(rayon);
  const Zone v = z.dans(vue);
  for (int y = v.y; y < v.y + v.h; ++y) {
    const unsigned t = z.h > 1 ? (unsigned)((y - z.y) * 256 / (z.h - 1)) : 0;
    const uint32_t rgb = entre(haut, bas, t);
    const unsigned a = (opacite(haut) * (256 - t) + opacite(bas) * t) >> 8;
    const bool rond = y < z.y + coin || y >= z.y + z.h - coin;
    uint32_t *p = px + y * pas;
    for (int x = v.x; x < v.x + v.w; ++x) {
      unsigned k = a;
      if (rond && (x < z.x + coin || x >= z.x + z.w - coin)) k = (unsigned)(a * part(bord(z, rayon, x, y)));
      if (k >= 256) p[x] = rgb;
      else if (k) p[x] = entre(p[x], rgb, k);
    }
  }
}

void Toile::contour(const Zone &z, float rayon, float trait, Couleur c) {
  const float petit = (z.w < z.h ? z.w : z.h) * 0.5f;
  if (rayon > petit) rayon = petit;
  const Zone v = z.dans(vue);
  const int coin = (int)ceilf(rayon > trait ? rayon : trait) + 1;
  const unsigned a = opacite(c);
  for (int y = v.y; y < v.y + v.h; ++y) {
    const bool rond = y < z.y + coin || y >= z.y + z.h - coin;
    for (int x = v.x; x < v.x + v.w; ++x) {
      if (!rond && x == z.x + coin) {                   // the inside has nothing to draw
        x = z.x + z.w - coin - 1;
        continue;
      }
      const float d = bord(z, rayon, x, y);
      mele(x, y, c, (unsigned)(a * (part(d) - part(d + trait))));
    }
  }
}

void Toile::halo(const Zone &z, float rayon, float portee, Couleur c, int dy) {
  const Zone s = {z.x, z.y + dy, z.w, z.h};
  const Zone v = s.plus((int)portee).dans(vue);
  const float petit = (z.w < z.h ? z.w : z.h) * 0.5f;
  if (rayon > petit) rayon = petit;
  const unsigned a = opacite(c);
  const int dedans = (int)rayon + 2;
  for (int y = v.y; y < v.y + v.h; ++y)
    for (int x = v.x; x < v.x + v.w; ++x) {
      if (y >= s.y + dedans && y < s.y + s.h - dedans && x == s.x + dedans && s.w > 2 * dedans)
        x = s.x + s.w - dedans;                         // covered by what casts it
      const float d = bord(s, rayon, x, y);
      if (d >= portee) continue;
      const float f = d <= 0 ? 1.f : 1.f - d / portee;
      mele(x, y, c, (unsigned)(a * f * f));
    }
}

// ── Shapes ────────────────────────────────────────────────────────────────
static Zone autour(float x0, float y0, float x1, float y1, float m) {
  const float gx = (x0 < x1 ? x0 : x1) - m, gy = (y0 < y1 ? y0 : y1) - m;
  const float dx = (x0 > x1 ? x0 : x1) + m, dy = (y0 > y1 ? y0 : y1) + m;
  const int x = (int)floorf(gx) - 1, y = (int)floorf(gy) - 1;
  return {x, y, (int)ceilf(dx) + 1 - x, (int)ceilf(dy) + 1 - y};
}

void Toile::disque(float cx, float cy, float r, Couleur c) {
  const Zone v = autour(cx, cy, cx, cy, r).dans(vue);
  const unsigned a = opacite(c);
  for (int y = v.y; y < v.y + v.h; ++y)
    for (int x = v.x; x < v.x + v.w; ++x) {
      const float dx = x + 0.5f - cx, dy = y + 0.5f - cy;
      mele(x, y, c, (unsigned)(a * part(sqrtf(dx * dx + dy * dy) - r)));
    }
}

void Toile::arc(float cx, float cy, float r, float trait, float de, float a, Couleur c) {
  const float pi = 3.14159265f, milieu = (de + a) * pi / 360, demi = (a - de) * pi / 360;
  const float cm = cosf(milieu), sm = sinf(milieu), cd = cosf(demi);
  const float ex = r * cosf(a * pi / 180), ey = r * sinf(a * pi / 180);
  const float fx = r * cosf(de * pi / 180), fy = r * sinf(de * pi / 180);
  const Zone v = autour(cx, cy, cx, cy, r + trait).dans(vue);
  const unsigned op = opacite(c);
  for (int y = v.y; y < v.y + v.h; ++y)
    for (int x = v.x; x < v.x + v.w; ++x) {
      const float dx = x + 0.5f - cx, dy = y + 0.5f - cy, l = sqrtf(dx * dx + dy * dy);
      float d;
      if (demi >= pi || (l > 0 && (dx * cm + dy * sm) / l >= cd)) {
        d = fabsf(l - r);
      } else {
        const float d0 = (dx - ex) * (dx - ex) + (dy - ey) * (dy - ey);
        const float d1 = (dx - fx) * (dx - fx) + (dy - fy) * (dy - fy);
        d = sqrtf(d0 < d1 ? d0 : d1);
      }
      mele(x, y, c, (unsigned)(op * part(d - trait * 0.5f)));
    }
}

static inline float au_segment(float px, float py, float x0, float y0, float x1, float y1) {
  const float vx = x1 - x0, vy = y1 - y0, wx = px - x0, wy = py - y0, n = vx * vx + vy * vy;
  float t = n > 0 ? (wx * vx + wy * vy) / n : 0;
  t = t < 0 ? 0 : t > 1 ? 1 : t;
  const float dx = wx - t * vx, dy = wy - t * vy;
  return sqrtf(dx * dx + dy * dy);
}

void Toile::trait(float x0, float y0, float x1, float y1, float epais, Couleur c) {
  const Zone v = autour(x0, y0, x1, y1, epais).dans(vue);
  const unsigned a = opacite(c);
  for (int y = v.y; y < v.y + v.h; ++y)
    for (int x = v.x; x < v.x + v.w; ++x)
      mele(x, y, c, (unsigned)(a * part(au_segment(x + 0.5f, y + 0.5f, x0, y0, x1, y1) - epais * 0.5f)));
}

void Toile::triangle(float x0, float y0, float x1, float y1, float x2, float y2, float rond, Couleur c) {
  const Zone v = autour(x0, y0, x1, y1, rond + 1).avec(autour(x2, y2, x2, y2, rond + 1)).dans(vue);
  const unsigned a = opacite(c);
  const float s = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0) < 0 ? -1.f : 1.f;
  for (int y = v.y; y < v.y + v.h; ++y)
    for (int x = v.x; x < v.x + v.w; ++x) {
      const float qx = x + 0.5f, qy = y + 0.5f;
      const float a0 = s * ((x1 - x0) * (qy - y0) - (y1 - y0) * (qx - x0));
      const float a1 = s * ((x2 - x1) * (qy - y1) - (y2 - y1) * (qx - x1));
      const float a2 = s * ((x0 - x2) * (qy - y2) - (y0 - y2) * (qx - x2));
      const float d0 = au_segment(qx, qy, x0, y0, x1, y1), d1 = au_segment(qx, qy, x1, y1, x2, y2);
      const float d2 = au_segment(qx, qy, x2, y2, x0, y0);
      float d = d0 < d1 ? d0 : d1;
      d = d < d2 ? d : d2;
      if (a0 >= 0 && a1 >= 0 && a2 >= 0) d = -d;
      mele(x, y, c, (unsigned)(a * part(d - rond)));
    }
}

void Toile::image(const uint32_t *src, int sw, int sh, int x, int y, float rayon) {
  const Zone z = {x, y, sw, sh}, v = z.dans(vue);
  const int coin = (int)ceilf(rayon);
  for (int j = v.y; j < v.y + v.h; ++j) {
    const uint32_t *s = src + (j - y) * sw - x;
    if (j >= y + coin && j < y + sh - coin) {
      memcpy(px + j * pas + v.x, s + v.x, (size_t)v.w * 4);
      continue;
    }
    for (int i = v.x; i < v.x + v.w; ++i)
      mele(i, j, s[i], (unsigned)(256 * part(bord(z, rayon, i, j))));
  }
}

// ── Text ──────────────────────────────────────────────────────────────────
static uint32_t suivant(const char *&s) {              // UTF-8
  const unsigned char c = (unsigned char)*s++;
  if (c < 0x80) return c;
  const int n = c >= 0xf0 ? 3 : c >= 0xe0 ? 2 : c >= 0xc0 ? 1 : 0;
  if (!n) return '?';
  uint32_t u = c & (0x3f >> n);
  for (int i = 0; i < n; ++i) {
    if (((unsigned char)*s & 0xc0) != 0x80) return '?';
    u = u << 6 | ((unsigned char)*s++ & 0x3f);
  }
  return u;
}
static const Glyphe *cherche(const Police &f, uint32_t u) {
  if (u == 0xa0 || u == 0x202f) u = ' ';
  int bas = 0, haut = f.nombre - 1;
  while (bas <= haut) {
    const int m = (bas + haut) / 2;
    if (f.glyphes[m].code == u) return &f.glyphes[m];
    if (f.glyphes[m].code < u) bas = m + 1;
    else haut = m - 1;
  }
  return u == '?' ? nullptr : cherche(f, '?');
}
static int ecart(const Police &f, uint32_t g, uint32_t d) {
  if (!g || g > 0xffff || d > 0xffff) return 0;
  const uint32_t cle = g << 16 | d;
  int bas = 0, haut = f.nombre_paires - 1;
  while (bas <= haut) {
    const int m = (bas + haut) / 2;
    if (f.paires[m].cle == cle) return f.paires[m].ecart;
    if (f.paires[m].cle < cle) bas = m + 1;
    else haut = m - 1;
  }
  return 0;
}

int Toile::largeur(const Police &f, const char *s) {
  int x = 0;
  for (uint32_t avant = 0; *s;) {
    const uint32_t u = suivant(s);
    const Glyphe *g = cherche(f, u);
    if (g) x += ecart(f, avant, u) + g->avance;
    avant = u;
  }
  return (x + 15) / 16;
}

int Toile::texte(const Police &f, int x0, int y, const char *s, Couleur c, int max) {
  static const char POINTS[] = "\u2026";
  const bool coupe = max > 0 && largeur(f, s) > max;
  const int fin = coupe ? (max - largeur(f, POINTS)) * 16 : 0;
  const unsigned op = opacite(c);
  int x = 0;
  for (uint32_t avant = 0; *s;) {
    const uint32_t u = suivant(s);
    const Glyphe *g = cherche(f, u);
    if (!g) continue;
    const int k = ecart(f, avant, u);
    if (coupe && x + k + g->avance > fin) return (x + 15) / 16 + texte(f, x0 + (x + 8) / 16, y, POINTS, c);
    x += k;
    const uint8_t *b = f.bits + g->debut;
    const int rang = (g->w + 1) / 2, gx = x0 + (x + 8) / 16 + g->x, gy = y + g->y;
    if (gy + g->h > vue.y && gy < vue.y + vue.h && gx + g->w > vue.x && gx < vue.x + vue.w)
      for (int j = 0; j < g->h; ++j)
        for (int i = 0; i < g->w; ++i) {
          const unsigned v = i & 1 ? b[j * rang + i / 2] & 15 : b[j * rang + i / 2] >> 4;
          if (v) mele(gx + i, gy + j, c, v * op / 15);
        }
    x += g->avance;
    avant = u;
  }
  return (x + 15) / 16;
}
int Toile::texte_centre(const Police &f, int cx, int y, const char *s, Couleur c, int max) {
  int l = largeur(f, s);
  if (max > 0 && l > max) l = max;
  return texte(f, cx - l / 2, y, s, c, max);
}
int Toile::texte_droite(const Police &f, int xd, int y, const char *s, Couleur c, int max) {
  int l = largeur(f, s);
  if (max > 0 && l > max) l = max;
  return texte(f, xd - l, y, s, c, max);
}

int Toile::paragraphe(const Police &f, int x, int y, int max, int interligne, const char *s, Couleur c) {
  int lignes = 0;
  char ligne[256];
  while (*s) {
    size_t n = 0, bon = 0;
    while (s[n] && s[n] != '\n') {                       // a word more, while it fits
      size_t m = n;
      while (s[m] == ' ') ++m;
      while (s[m] && s[m] != ' ' && s[m] != '\n') ++m;
      if (m >= sizeof ligne) break;
      memcpy(ligne, s, m);
      ligne[m] = 0;
      if (bon && largeur(f, ligne) > max) break;
      n = bon = m;
    }
    memcpy(ligne, s, bon);
    ligne[bon] = 0;
    texte(f, x, y + lignes * interligne, ligne, c, max);
    ++lignes;
    s += bon;
    while (*s == ' ') ++s;
    if (*s == '\n') ++s;
    else if (!bon) break;
  }
  return lignes;
}
