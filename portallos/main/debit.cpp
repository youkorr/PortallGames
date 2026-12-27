// SPDX-License-Identifier: MIT
// Copyright (c) 2026 youkorr
#include "debit.h"

#include <algorithm>
#include <atomic>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include "bluetooth.h"
#include "compteur.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lwip/dns.h"
#include "lwip/sockets.h"
#include "lwip/tcpip.h"
#include "reseau.h"

namespace debit {
static const char *TAG = "debit";
static constexpr uint16_t APPEL = 15062, PORTE = 5011, DERNIERE = 5019;    // Tower listens there, and comes here
static constexpr uint32_t PATIENCE = 20000, SILENCE = 5000;                // ms: until Tower comes; without a byte from it
static constexpr uint32_t RECEPTION = 6000, ENVOI = 5000;                  // ms, a first second that does not count included
static constexpr int QUESTIONS = 25, ECART = 40;                           // one every 40 ms
static constexpr uint32_t COLONNE = RECEPTION + ENVOI + QUESTIONS * (ECART + 5) + 700, MISE_EN_SON = 2000;     // ms, about
static constexpr size_t PLACE = 16 * 1024;

static portMUX_TYPE verrou = portMUX_INITIALIZER_UNLOCKED;
static Debit le_debit;                           // under the lock
static std::atomic<bool> tourne{false}, stop{false};
static int64_t parti;                            // the first question; 0 before
static uint32_t prevu;                           // ms from there to the end
static uint8_t *tampon;                          // a block to send, behind its length for Tower; what is received

static int64_t us() { return esp_timer_get_time(); }
template <class F> static void change(F f) {
  portENTER_CRITICAL(&verrou);
  f(le_debit);
  portEXIT_CRITICAL(&verrou);
}
static void montre(float direct) {
  const int64_t fait = parti ? (us() - parti) / 10 / prevu : 0;
  change([&](Debit &d) {
    d.direct = direct;
    d.avance = (uint8_t)(fait > 99 ? 99 : fait);
  });
}
static void montre(Compteur &k) {                // now and then: it goes by with every packet
  static int64_t vu;
  const int64_t t = us();
  if (t - vu < 50000) return;
  vu = t;
  montre(k.direct(t));
}
static void phase(Debit::Phase p, bool son = false) {
  change([&](Debit &d) {
    d.phase = p;
    d.son = son;
    d.direct = 0;
  });
  montre(0);
}

// ── What both need ────────────────────────────────────────────────────────
static void limite(int c, int quoi, uint32_t ms) {
  const timeval t = {(time_t)(ms / 1000), (suseconds_t)(ms % 1000 * 1000)};
  setsockopt(c, SOL_SOCKET, quoi, &t, sizeof t);
}
static int prepare(int c) {
  const int oui = 1;
  setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &oui, sizeof oui);
  limite(c, SO_RCVTIMEO, 200);                   // how long it takes to notice "stop"
  limite(c, SO_SNDTIMEO, 200);
  return c;
}
// recv() or send() brought nothing: is it worth another try?
static bool raccroche;                           // the other end closed the line
static bool insiste(int n, int64_t depuis) {
  raccroche = !n || errno == ECONNRESET;
  return n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK) && !stop && us() - depuis < SILENCE * 1000LL;
}
static bool lit(int c, void *vers, size_t reste) {
  int64_t depuis = us();
  for (uint8_t *p = (uint8_t *)vers; reste;) {
    const int n = recv(c, p, reste, 0);
    if (n > 0) {
      p += n;
      reste -= (size_t)n;
      depuis = us();
    } else if (!insiste(n, depuis)) {
      return false;
    }
  }
  return true;
}
static bool ecrit(int c, const void *quoi, size_t reste, Compteur *compte = nullptr) {
  int64_t depuis = us();
  for (const uint8_t *p = (const uint8_t *)quoi; reste;) {
    const int n = send(c, p, reste, 0);
    if (n > 0) {
      p += n;
      reste -= (size_t)n;
      depuis = us();
      if (compte) compte->passe(depuis, (uint32_t)n);
    } else if (!insiste(n, depuis)) {
      return false;
    }
  }
  return true;
}
// Counts what comes and throws it away: so many bytes, or until then. False: the line broke, or closed.
static bool avale(int c, Compteur &k, uint32_t reste, int64_t fin = INT64_MAX) {
  for (int64_t depuis = us(); reste && us() < fin;) {
    if (stop) return false;                      // bytes that keep coming never let insiste() say so
    const int n = recv(c, tampon, std::min<size_t>(reste, PLACE), 0);
    if (n > 0) {
      reste -= (uint32_t)n;
      k.passe(depuis = us(), (uint32_t)n);
    } else if (!insiste(n, depuis)) {
      return false;
    }
    montre(k);
  }
  return true;
}
static void resume(float *t, int n, Vitesse *v) {
  std::sort(t, t + n);
  v->delai = t[n / 2];
  v->pire = t[n - 1];
}
static bool joue() {
  static bluetooth::Etat b;                      // one task only comes here
  bluetooth::etat(&b);
  return b.joue;
}
// The sound runs on silence, or not at all. False: it does not do as it is told.
static bool regle(bool son) {
  bluetooth::regle_son(son ? bluetooth::Son::TENU : bluetooth::Son::COUPE);
  for (const int64_t fin = us() + 12000000; joue() != son; vTaskDelay(pdMS_TO_TICKS(100))) {
    if (stop || us() > fin) return false;
    montre(0);
  }
  for (int i = 0; i < 10 && !stop; i++) vTaskDelay(pdMS_TO_TICKS(son ? 100 : 30));        // and has settled
  return !stop;
}

// ── Tower: the line to it ─────────────────────────────────────────────────
static int porte(uint16_t *port) {
  const int p = socket(AF_INET, SOCK_STREAM, 0);
  if (p < 0) return -1;
  const int oui = 1;
  setsockopt(p, SOL_SOCKET, SO_REUSEADDR, &oui, sizeof oui);
  limite(p, SO_RCVTIMEO, 300);                   // of accept(): the time between two calls
  sockaddr_in a = {};
  a.sin_family = AF_INET;
  for (*port = PORTE; *port <= DERNIERE; ++*port) {
    a.sin_port = htons(*port);
    if (!bind(p, (const sockaddr *)&a, sizeof a) && !listen(p, 1)) return p;
  }
  close(p);
  return -1;
}
static int attend_tower() {
  reseau::Etat w;
  reseau::etat(&w);
  uint16_t port;
  const int p = porte(&port), u = socket(AF_INET, SOCK_DGRAM, 0), oui = 1;
  int c = -1;
  if (p >= 0 && u >= 0) {
    setsockopt(u, SOL_SOCKET, SO_BROADCAST, &oui, sizeof oui);
    char mot[40];
    const int n = snprintf(mot, sizeof mot, "PG1 PAD %02X%02X%02X%02X %u", w.mac[2], w.mac[3], w.mac[4], w.mac[5], port);
    sockaddr_in a = {};
    a.sin_family = AF_INET;
    a.sin_port = htons(APPEL);
    a.sin_addr.s_addr = htonl(INADDR_BROADCAST);
    for (const int64_t fin = us() + PATIENCE * 1000LL; c < 0 && !stop && us() < fin;) {
      sendto(u, mot, (size_t)n, 0, (const sockaddr *)&a, sizeof a);
      c = accept(p, nullptr, nullptr);
      if (c < 0 && errno != EAGAIN && errno != EWOULDBLOCK) vTaskDelay(pdMS_TO_TICKS(300));
    }
  }
  if (u >= 0) close(u);
  if (p >= 0) close(p);
  return c < 0 ? c : prepare(c);
}
// Both ways: a letter and a number, eight bytes.
struct Mot {
  char lettre, rien[3];
  uint32_t valeur;
};
static_assert(sizeof(Mot) == 8);
static bool demande(int c, char lettre, uint32_t valeur) {
  const Mot m = {lettre, {}, valeur};
  return ecrit(c, &m, sizeof m);
}
static bool reponse(int c, char lettre, uint32_t *valeur) {
  Mot m;
  if (!lit(c, &m, sizeof m) || m.lettre != lettre) return false;
  *valeur = m.valeur;
  return true;
}

// ── Tower: the three measures ─────────────────────────────────────────────
static bool delai(int c, Vitesse *v) {
  float t[QUESTIONS];
  for (int i = 0; i < QUESTIONS; i++) {
    if (stop) return false;
    const int64_t avant = us();
    uint32_t n;
    if (!demande(c, 'E', (uint32_t)i) || !reponse(c, 'E', &n) || n != (uint32_t)i) return false;
    t[i] = (float)(us() - avant) * 1e-3f;
    montre(0);
    vTaskDelay(pdMS_TO_TICKS(ECART));
  }
  resume(t, QUESTIONS, v);
  return true;
}
static bool recoit(int c, Vitesse *v) {          // the screen counts
  if (!demande(c, 'D', RECEPTION)) return false;
  Compteur k;
  for (uint32_t bloc;;) {
    if (!lit(c, &bloc, sizeof bloc) || bloc > 1 << 20) return false;
    if (!bloc) break;
    if (!avale(c, k, bloc)) return false;
  }
  v->recoit = k.total();
  return v->recoit > 0;
}
static bool envoie(int c, Vitesse *v) {          // Tower counts: here, only what leaves for the C6 is known
  if (!demande(c, 'U', 0)) return false;
  const uint32_t taille = PLACE, rien = 0;
  memcpy(tampon, &taille, sizeof taille);
  Compteur k;
  for (const int64_t fin = us() + ENVOI * 1000LL; us() < fin;) {
    if (stop || !ecrit(c, tampon, sizeof taille + PLACE, &k)) return false;
    montre(k);
  }
  uint32_t bits;
  if (!ecrit(c, &rien, sizeof rien) || !reponse(c, 'U', &bits)) return false;
  v->envoie = (float)bits * 1e-6f;
  return bits > 0;
}

static bool colonne(int c, bool son) {
  Vitesse v = {};
  phase(Debit::DELAI, son);
  bool bon = delai(c, &v);
  if (bon) {
    change([&](Debit &d) { (son ? d.avec : d.sans) = v; });
    phase(Debit::RECOIT, son);
    bon = recoit(c, &v);
  }
  if (bon) {
    change([&](Debit &d) { (son ? d.avec : d.sans) = v; });
    phase(Debit::ENVOIE, son);
    bon = envoie(c, &v);
  }
  // A speaker that went away meanwhile: this is not what it costs.
  if (son && !joue()) v = {};
  change([&](Debit &d) { (son ? d.avec : d.sans) = v; });
  return bon;
}
static void journal(const char *quoi, const Vitesse &v) {
  if (v.recoit > 0)
    ESP_LOGI(TAG, "%s: %.1f Mbit/s in, %.1f out, %.1f ms (%.0f at worst)", quoi, (double)v.recoit, (double)v.envoie, (double)v.delai,
             (double)v.pire);
}
static void raconte(int c) {                     // for Tower's log and for ours
  struct Colonne {
    uint32_t recoit, envoie;                     // kbit/s
    uint16_t delai, pire;                        // tenths of a ms
  };
  struct {
    Colonne sans, avec;
    int8_t dbm;
    uint8_t canal, rien[2];
  } r = {};
  static_assert(sizeof r == 28);
  Debit d;
  etat(&d);
  const auto dixiemes = [](float ms) { return (uint16_t)std::min(65535L, lroundf(ms * 10)); };
  const auto range = [&](const Vitesse &v) {
    return Colonne{(uint32_t)lroundf(v.recoit * 1000), (uint32_t)lroundf(v.envoie * 1000), dixiemes(v.delai), dixiemes(v.pire)};
  };
  reseau::Etat w;
  reseau::etat(&w);
  r.sans = range(d.sans);
  r.avec = range(d.avec);
  r.dbm = w.rssi;
  r.canal = w.canal;
  if (demande(c, 'R', sizeof r)) ecrit(c, &r, sizeof r);
  journal("Tower without the sound", d.sans);
  journal("Tower with the sound", d.avec);
}
static void ferme(int c) {                       // Tower has read everything
  shutdown(c, SHUT_WR);
  for (const int64_t fin = us() + 1000000; us() < fin && !stop;) {
    const int n = recv(c, tampon, PLACE, 0);
    if (!n || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) break;
  }
  close(c);
}
static Debit::Phase rate(Debit::Phase p) { return stop ? Debit::REPOS : p; }
static Debit::Phase tower() {
  const int c = attend_tower();
  if (c < 0) return rate(Debit::PERSONNE);
  uint32_t version;
  raccroche = false;
  if (!ecrit(c, "PGT\1\0\0\0", 7) || !reponse(c, 'G', &version)) {
    close(c);
    return rate(raccroche ? Debit::ANCIEN : Debit::COUPE);                 // an older server hangs up on such a word
  }
  prevu = bluetooth::enceinte_la() ? 2 * COLONNE + MISE_EN_SON : COLONNE;
  parti = us();
  bool bon = regle(false) && colonne(c, false);
  if (bon && bluetooth::enceinte_la()) {
    phase(Debit::ENCEINTE, true);
    if (regle(true)) bon = colonne(c, true);
    else bon = !stop;                            // it does not start: what is known without it is worth something
  }
  if (bon) raconte(c);
  ferme(c);
  return bon ? Debit::FINI : rate(Debit::COUPE);
}

// ── The Internet ──────────────────────────────────────────────────────────
// Servers open to everyone for this, in plain HTTP: nothing here is worth hiding, and ciphering would be measured too.
// The next one when one does not do as it should.
struct Serveur {
  const char *nom, *hote, *recoit, *envoie;
};
static constexpr Serveur SERVEURS[] = {
    {"Cloudflare", "speed.cloudflare.com", "GET /__down?bytes=50000000", "POST /__up"},
    {"Tele2", "speedtest.tele2.net", "GET /10GB.zip", "PUT /upload.php"},
    {"testdebit.info", "scaleway.testdebit.info", "GET /10G/10G.iso", "PUT /"},
};
static constexpr int APPELS = 10, LIGNES = 4;    // calls to know the delay; lines to send on

// getaddrinfo() can hold on for a quarter of a minute, and would not hear "stop".
static struct {
  uint32_t numero, ip;                           // the question; its answer, 0: there is none
  std::atomic<bool> repondu;
} dns;
static_assert(LWIP_TCPIP_CORE_LOCKING);
static void trouve(const char *, const ip_addr_t *a, void *numero) {       // with lwIP's lock
  if ((uint32_t)(uintptr_t)numero != dns.numero) return;                   // late, and to an earlier question
  dns.ip = a ? ip4_addr_get_u32(ip_2_ip4(a)) : 0;
  dns.repondu = true;
}
static uint32_t adresse(const char *nom) {
  ip_addr_t a;
  LOCK_TCPIP_CORE();
  void *const numero = (void *)(uintptr_t)++dns.numero;
  dns.repondu = false;
  const err_t e = dns_gethostbyname_addrtype(nom, &a, trouve, numero, LWIP_DNS_ADDRTYPE_IPV4);
  if (e != ERR_INPROGRESS) trouve(nom, e == ERR_OK ? &a : nullptr, numero);
  UNLOCK_TCPIP_CORE();
  for (const int64_t fin = us() + SILENCE * 1000LL; !dns.repondu && !stop && us() < fin;) vTaskDelay(pdMS_TO_TICKS(20));
  return dns.repondu ? dns.ip : 0;
}
// A line to it, and how many ms its "yes" took: the way there and back.
static int appelle(uint32_t ip, float *ms = nullptr) {
  const int c = socket(AF_INET, SOCK_STREAM, 0);
  if (c < 0) return c;
  sockaddr_in a = {};
  a.sin_family = AF_INET;
  a.sin_port = htons(80);
  a.sin_addr.s_addr = ip;
  fcntl(c, F_SETFL, O_NONBLOCK);
  const int64_t avant = us();
  int e = connect(c, (const sockaddr *)&a, sizeof a) ? errno : 0;
  while (e == EINPROGRESS && !stop && us() - avant < SILENCE * 1000LL) {
    fd_set la;
    FD_ZERO(&la);
    FD_SET(c, &la);
    timeval t = {0, 200000};
    socklen_t k = sizeof e;
    const int n = select(c + 1, nullptr, &la, nullptr, &t);
    if (n && (n < 0 || getsockopt(c, SOL_SOCKET, SO_ERROR, &e, &k))) e = errno;
  }
  if (ms) *ms = (float)(us() - avant) * 1e-3f;
  if (e) {
    close(c);
    return -1;
  }
  fcntl(c, F_SETFL, 0);
  return prepare(c);
}
static bool question(int c, const Serveur &s, const char *quoi, const char *de_plus = "") {
  const int n = snprintf((char *)tampon, PLACE, "%s HTTP/1.1\r\nHost: %s\r\nUser-Agent: speedtest\r\n%sConnection: close\r\n\r\n", quoi,
                         s.hote, de_plus);
  return ecrit(c, tampon, (size_t)n);
}
// What it answers, 200 for a yes and 0 for nothing. *corps: how much came behind it already.
static int code_http(int c, const Serveur &s, uint32_t *corps) {
  int code = 0;
  int64_t depuis = us();
  for (size_t n = 0; n < PLACE;) {
    const int k = recv(c, tampon + n, PLACE - n, 0);
    if (k <= 0) {
      if (insiste(k, depuis)) continue;
      break;
    }
    depuis = us();
    n += (size_t)k;
    tampon[n] = 0;
    const char *mot = (const char *)tampon, *fin = strstr(mot, "\r\n\r\n");
    if (!fin) continue;
    *corps = (uint32_t)(n - (size_t)(fin + 4 - mot));
    if (!strncmp(mot, "HTTP/1.", 7)) code = atoi(mot + 9);
    break;
  }
  if (code / 100 != 2 && !stop) ESP_LOGW(TAG, "%s: HTTP %d", s.hote, code);
  return code;
}
static bool delai_net(uint32_t ip, Vitesse *v) {
  float t[APPELS];
  for (float &ms : t) {
    const int c = appelle(ip, &ms);
    if (c < 0) return false;
    close(c);
    montre(0);
    vTaskDelay(pdMS_TO_TICKS(2 * ECART));
  }
  resume(t, APPELS, v);
  return true;
}
static bool recoit_net(uint32_t ip, const Serveur &s, Vitesse *v) {
  const int c = appelle(ip);
  if (c < 0) return false;
  uint32_t corps;
  Compteur k;
  if (question(c, s, s.recoit) && code_http(c, s, &corps) == 200) {
    k.passe(us(), corps);
    // The line may close before the time is over: it had no more to give.
    if (avale(c, k, UINT32_MAX, us() + RECEPTION * 1000LL) || raccroche) v->recoit = k.total();
  }
  close(c);
  return v->recoit > 0;
}
// The screen counts, on several lines: one has 64 KB on its way at most, and with a server 20 ms away that is 26 Mbit/s,
// less than the Wi-Fi can do. They announce more than there will be, and close when the time is over.
static bool envoie_net(uint32_t ip, const Serveur &s, Vitesse *v) {
  int c[LIGNES];
  bool va = true, repondu[LIGNES] = {};
  for (int &l : c) {
    l = va ? appelle(ip) : -1;
    va = l >= 0 && question(l, s, s.envoie, "Content-Type: application/octet-stream\r\nContent-Length: 50000000\r\n");
  }
  memset(tampon, 0, PLACE);
  Compteur k;
  int64_t depuis = us();
  const int64_t fin = depuis + ENVOI * 1000LL;
  for (int i = 0; va && us() < fin; i = (i + 1) % LIGNES) {
    char un;
    uint32_t corps;
    if (!repondu[i] && recv(c[i], &un, 1, MSG_PEEK | MSG_DONTWAIT) >= 0) {
      repondu[i] = true;                         // before it has it all: a no, or a server in a hurry
      va = code_http(c[i], s, &corps) / 100 == 2;
      memset(tampon, 0, PLACE);
    }
    const int n = va && !stop ? send(c[i], tampon, PLACE, 0) : 0;
    if (n > 0) k.passe(depuis = us(), (uint32_t)n);
    else if (!va || !insiste(n, depuis)) va = false;
    montre(k);
  }
  for (const int l : c)
    if (l >= 0) close(l);
  if (va) v->envoie = k.total();
  return v->envoie > 0;
}
// All three with one server. False: something is missing, that the next one may give.
static bool mesure_net(const Serveur &s, Vitesse *v, bool *joint) {
  const auto garde = [&] {
    change([&](Debit &d) {
      d.net = *v;
      d.serveur = s.nom;
    });
  };
  phase(Debit::CHERCHE);
  const uint32_t ip = adresse(s.hote);
  if (ip) phase(Debit::DELAI);
  if (!ip || !delai_net(ip, v)) {
    if (!stop) ESP_LOGW(TAG, "%s: %s", s.hote, ip ? "does not answer" : "no address");
    return false;
  }
  *joint = true;
  garde();
  phase(Debit::RECOIT);
  if (!recoit_net(ip, s, v)) return false;
  garde();
  phase(Debit::ENVOIE);
  return envoie_net(ip, s, v);
}
static Debit::Phase internet() {
  prevu = COLONNE;
  if (!regle(false)) return rate(Debit::COUPE);
  Vitesse mieux = {};                            // all of it, or as much as one of them gave
  const char *de = nullptr;
  bool joint = false;
  for (const Serveur &s : SERVEURS) {
    Vitesse v = {};
    parti = us();
    const bool tout = mesure_net(s, &v, &joint);
    if (stop) break;
    if (tout || (v.recoit > 0 && !de)) {
      mieux = v;
      de = s.nom;
    }
    if (tout) break;
  }
  if (stop) mieux = {};
  change([&](Debit &d) {
    d.net = mieux;
    d.serveur = de;
  });
  journal("Internet", mieux);
  return mieux.recoit > 0 ? Debit::FINI : rate(joint ? Debit::ANCIEN : Debit::PERSONNE);
}

// ── The task ──────────────────────────────────────────────────────────────
static void tache(void *net) {
  tampon = (uint8_t *)heap_caps_calloc(1, sizeof(uint32_t) + PLACE, MALLOC_CAP_SPIRAM);
  parti = 0;
  reseau::discret(true);
  const Debit::Phase fin = !tampon ? Debit::COUPE : net ? internet() : tower();
  bluetooth::regle_son(bluetooth::Son::LIBRE);
  reseau::discret(false);
  heap_caps_free(tampon);
  change([&](Debit &d) {
    d.phase = fin;
    d.direct = 0;
    if (fin == Debit::REPOS && d.sans.envoie <= 0) d.sans = {};            // half of a column says nothing
    tourne = false;
  });
  vTaskDelete(nullptr);
}

void commence(bool internet) {
  if (tourne.exchange(true)) return;
  stop = false;
  change([&](Debit &d) {                         // what the other test found stays
    if (internet) d.net = {}, d.serveur = nullptr;
    else d.sans = d.avec = {};
    d.internet = internet;
    d.son = false;
    d.avance = 0;
    d.phase = Debit::CHERCHE;
  });
  if (xTaskCreate(tache, "debit", 6144, internet ? (void *)1 : nullptr, 6, nullptr) == pdPASS) return;
  change([](Debit &d) { d.phase = Debit::COUPE; });
  tourne = false;
}
void arrete(bool attend) {
  if (!tourne) return;
  stop = true;
  while (attend && tourne) vTaskDelay(pdMS_TO_TICKS(20));
}
bool court() { return tourne; }
void etat(Debit *o) {
  change([&](Debit &d) { *o = d; });
}
}  // namespace debit
