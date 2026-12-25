// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "essai.h"

Mesure Comparaison::Somme::moyenne() const {
  const float k = n ? 1.0f / (float)n : 0;
  const auto pct = [&](float v) { return (uint8_t)(v * k + 0.5f); };
  return {mbits * k, images * k, {pct(coeur[0]), pct(coeur[1])}};
}
void Comparaison::etape(int e) {
  etape_ = e;
  depuis_ = stable_ = mesure_ = 0;
}
void Comparaison::commence() {
  somme_[0] = somme_[1] = {};
  total_ = 0;
  etape(1);
}

bool Comparaison::passe(const Releve &r) {
  if (!court()) return true;
  const Releve a = avant_;
  avant_ = r;
  if (++total_ > MAX) {                          // a speaker that comes and goes
    arrete();
    return false;
  }
  if (!mesure_) {
    // The speaker keeps its link a while after the last sound, and takes a while to have it back.
    stable_ = r.joue != coupe() ? stable_ + 1 : 0;
    if (stable_ > MISE) mesure_ = 1;             // from the next second on
    else if (++depuis_ > PATIENCE) {
      arrete();
      return false;
    }
    return true;
  }
  if (r.joue == coupe()) {                       // it changed its mind: this step again
    etape(etape_);
    return true;
  }
  Somme &s = somme_[coupe()];
  s.mbits += (float)(r.octets - a.octets) * 8e-6f;
  s.images += (float)(r.images - a.images);
  for (int i = 0; i < 2; i++) s.coeur[i] += r.coeur[i];
  s.n++;
  if (mesure_++ < MESURE) return true;
  if (etape_ < ETAPES) {
    etape(etape_ + 1);
    return true;
  }
  avec_ = somme_[0].moyenne();
  sans_ = somme_[1].moyenne();
  fait_ = true;
  arrete();
  return true;
}

void Comparaison::dit(Essai *e) const {
  e->fait = fait_;
  e->avec = avec_;
  e->sans = sans_;
  e->etape = (uint8_t)etape_;
  e->etapes = ETAPES;
  e->son_coupe = coupe();
  e->reste = (uint8_t)(!court() ? 0 : mesure_ ? MESURE - mesure_ + 1 : MESURE);
}
