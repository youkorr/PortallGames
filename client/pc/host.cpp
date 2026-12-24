// SPDX-License-Identifier: MIT
// The PortallRetro app on a PC, for tests: client/main.cpp unchanged, between a stand-in for the
// P4 Launcher and real sockets. host WIDTH HEIGHT RESERVED PREFIX, then one command a line:
//   a (press A)  count  port  gap (longest wait between two pictures, ms)  home (leave)  anything else: a picture, PREFIX<word>.ppm
// RESERVED: 0 = Gil's launcher, 258 = panel surfaces turned half a turn, 513 and 515 = by a quarter,
// one way and the other. HOST_IP=<this machine>
// announces the screen on the LAN as the board does; without it only 127.0.0.1 can connect.
#include <papp/papp.h>
#include <arpa/inet.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <netinet/tcp.h>
#include <unistd.h>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <deque>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <csetjmp>
#include <jpeglib.h>
using namespace std;
int app_main(int, char **);
static const char *LAN = getenv("HOST_IP"); static int PW, PH, CAPS; static string OUT;
static atomic<bool> leave{false}, press{false};
static atomic<int> gap{0}; static atomic<int64_t> before{0};  // the longest time between two pictures, ms
static atomic<int> presents{0}, bad{0}, decoded{0}, surfaces{0}, threads{0}, socks{0};
static mutex shot_m; static vector<uint16_t> last; static int lw, lh, lturn;
static int64_t us() { return chrono::duration_cast<chrono::microseconds>(chrono::steady_clock::now().time_since_epoch()).count(); }
static void nap(int u) { this_thread::sleep_for(chrono::microseconds(u)); }
struct papp_surface { int w, h; bool panel; int at; vector<uint16_t> px[2]; int64_t shown; };
struct papp_sock { int fd; };
struct papp_thread { thread t; atomic<bool> done{false}; int code; };
struct papp_queue { size_t n, sz; deque<vector<uint8_t>> d; mutex m; condition_variable c; };
struct papp_audio_stream { int x; };
#define FAIL(...) do { fprintf(stderr, "ERREUR " __VA_ARGS__); fputc('\n', stderr); bad++; } while (0)
extern "C" {
void papp_log(const char *f, ...) { va_list a; va_start(a, f); char b[300]; vsnprintf(b, sizeof b, f, a); va_end(a); if (!strstr(b, "fps")) fprintf(stderr, "app: %s\n", b); }
// PG_PREEMPT=n: one call in n is followed by 2 ms of another thread's work, as when the reader takes the core.
int64_t papp_time_us(void) {
  static const int one_in = getenv("PG_PREEMPT") ? atoi(getenv("PG_PREEMPT")) : 0;
  static atomic<int> calls{0};
  const int64_t t = us();
  if (one_in && ++calls % one_in == 0) nap(2000);
  return t;
}
void papp_delay_ms(uint32_t ms) { this_thread::sleep_for(chrono::milliseconds(ms)); }
bool papp_exit_requested(void) { return leave; }
void *papp_alloc(size_t n, uint32_t, size_t al) { return aligned_alloc(al, (n + al - 1) / al * al); }
void papp_free(void *p) { free(p); }
bool papp_disp_info(papp_disp_info_t *o) { *o = {}; o->width = PW; o->height = PH; o->refresh_hz = 60; o->reserved = CAPS; return true; }
papp_surface_t *papp_disp_surface_create(const papp_surface_cfg_t *c) {
  if (surfaces) { FAIL("deuxieme surface"); return nullptr; }
  bool upright = (CAPS >> 8 & 2) && (c->reserved[0] & 1) && c->width == PH && c->height == PW;
  if ((c->width > PW || c->height > PH) && !upright) FAIL("surface trop grande %dx%d", c->width, c->height);
  auto s = new papp_surface{}; s->w = c->width; s->h = c->height; s->panel = upright || ((CAPS >> 8 & 1) && (c->reserved[0] & 1) && c->width == PW && c->height == PH);
  for (auto &p : s->px) p.assign((size_t)s->w * s->h, 0);
  surfaces++; return (papp_surface_t *)s; }
void papp_disp_surface_destroy(papp_surface_t *p) { if (p) { delete (papp_surface *)p; surfaces--; } }
void *papp_disp_lock(papp_surface_t *p, int *st) { auto s = (papp_surface *)p; *st = s->w; int64_t w = s->shown + 16000 - us(); if (w > 0) nap(w); return s->px[s->at].data(); }
int papp_disp_present(papp_surface_t *p) { auto s = (papp_surface *)p; { lock_guard<mutex> l(shot_m); last = s->px[s->at]; lw = s->w; lh = s->h; lturn = s->panel ? CAPS & 255 : 0; }
  s->at ^= 1; const int64_t t = us(); gap = max(gap.load(), int((t - before) / 1000)); before = t; s->shown = t; presents++; return 0; }
int papp_disp_touch(papp_surface_t *, papp_touch_point_t *, int) { return 0; }
bool papp_input_gamepad(int i, papp_gamepad_t *o) { if (i) return false; *o = {}; o->connected = 1; o->vid = 1; o->pid = 2; o->buttons = press ? PAPP_BTN_A : 0; return true; }
bool papp_input_key_down(uint16_t) { return false; }
void papp_ui_message(const char *a, const char *b) { FAIL("message %s: %s", a, b); }
papp_audio_stream_t *papp_audio_open(const papp_audio_cfg_t *) { return (papp_audio_stream_t *)new papp_audio_stream{}; }
void papp_audio_close(papp_audio_stream_t *s) { delete (papp_audio_stream *)s; }
size_t papp_audio_write(papp_audio_stream_t *, const void *, size_t n, uint32_t) { return n; }
papp_thread_t *papp_thread_create(papp_thread_fn_t f, void *a, const papp_thread_cfg_t *) { auto t = new papp_thread{}; threads++; t->t = thread([=] { t->code = f(a); t->done = true; }); return (papp_thread_t *)t; }
bool papp_thread_join(papp_thread_t *p, uint32_t ms, int *c) { auto t = (papp_thread *)p; int64_t end = us() + ms * 1000ll;
  while (!t->done) { if (ms != PAPP_WAIT_FOREVER && us() > end) return false; nap(500); }
  t->t.join(); if (c) *c = t->code; delete t; threads--; return true; }
papp_queue_t *papp_queue_create(uint32_t n, uint32_t sz) { auto q = new papp_queue{}; q->n = n; q->sz = sz; return (papp_queue_t *)q; }
void papp_queue_destroy(papp_queue_t *q) { delete (papp_queue *)q; }
}
template <class F> static bool hold(papp_queue *q, unique_lock<mutex> &l, uint32_t ms, F f) {
  if (ms == PAPP_WAIT_FOREVER) { q->c.wait(l, f); return true; }
  return q->c.wait_until(l, chrono::system_clock::now() + chrono::milliseconds(ms), f); }
extern "C" {
bool papp_queue_send(papp_queue_t *p, const void *i, uint32_t ms) { auto q = (papp_queue *)p; unique_lock<mutex> l(q->m); if (!hold(q, l, ms, [&] { return q->d.size() < q->n; })) return false;
  auto b = (const uint8_t *)i; q->d.emplace_back(b, b + q->sz); q->c.notify_all(); return true; }
bool papp_queue_recv(papp_queue_t *p, void *o, uint32_t ms) { auto q = (papp_queue *)p; unique_lock<mutex> l(q->m); if (!hold(q, l, ms, [&] { return !q->d.empty(); })) return false;
  memcpy(o, q->d.front().data(), q->sz); q->d.pop_front(); q->c.notify_all(); return true; }
uint32_t papp_queue_count(papp_queue_t *p) { auto q = (papp_queue *)p; lock_guard<mutex> l(q->m); return q->d.size(); }
}
static atomic<int> myport{0};
static bool ready(int fd, short e, uint32_t ms) { pollfd p{fd, e, 0}; return poll(&p, 1, ms) > 0; }
static papp_sock_t *mk(int fd) { socks++; return (papp_sock_t *)new papp_sock{fd}; }
#define FD(s) (((papp_sock *)s)->fd)
struct Err { jpeg_error_mgr m; jmp_buf j; };
static int decode(const void *jpg, size_t len, uint16_t *out, int stride, size_t room, uint16_t *w, uint16_t *h) {
  jpeg_decompress_struct c; Err e; c.err = jpeg_std_error(&e.m); e.m.error_exit = [](j_common_ptr p) { longjmp(((Err *)p->err)->j, 1); };
  if (setjmp(e.j)) { jpeg_destroy_decompress(&c); FAIL("JPEG abime"); return PAPP_E_IO; }
  jpeg_create_decompress(&c); jpeg_mem_src(&c, (const unsigned char *)jpg, len); jpeg_read_header(&c, TRUE);
  *w = c.image_width; *h = c.image_height;
  if ((*w & 7) || (*h & 7)) { FAIL("taille %dx%d refusee par le decodeur du P4", *w, *h); jpeg_destroy_decompress(&c); return PAPP_E_UNSUPPORTED; }
  if (((size_t)stride * (*h - 1) + *w) * 2 > room) { FAIL("tampon trop petit"); jpeg_destroy_decompress(&c); return PAPP_E_LIMIT; }
  c.out_color_space = JCS_RGB; jpeg_start_decompress(&c); vector<uint8_t> row(*w * 3); JSAMPROW r = row.data();
  while (c.output_scanline < c.output_height) { uint16_t *to = out + c.output_scanline * stride; jpeg_read_scanlines(&c, &r, 1); for (int x = 0; x < *w; x++) to[x] = PAPP_RGB565(row[x * 3], row[x * 3 + 1], row[x * 3 + 2]); }
  jpeg_finish_decompress(&c); jpeg_destroy_decompress(&c); nap(4000); decoded++; return PAPP_E_OK; }
extern "C" const papp_if_codc_t *papp_codc(void) { static papp_if_codc_t c = [] { papp_if_codc_t t{}; t.jpeg_decode = decode; return t; }(); return &c; }
// PG_LOSS=ms: every 2 s all that leaves for that long is lost. A datagram is gone. As in the P4's lwIP, a TCP packet
// lost leaves again once three later ones have got through, one lost packet at a time, or all of them after a second;
// the add-on sees nothing newer before that. PG_NO_UDP=1: no datagram ever gets through.
struct Segment { vector<uint8_t> b; bool lost; };
static mutex kept_m; static deque<Segment> kept;
static bool dark() { static const int span = getenv("PG_LOSS") ? atoi(getenv("PG_LOSS")) : 0; return us() / 1000 % 2000 < span; }
static bool lost(int fd, const void *b, size_t n) {
  static int later, sock; static int64_t timer;
  lock_guard<mutex> l(kept_m); const int64_t now = us(); const uint8_t *p = (const uint8_t *)b;
  if (!kept.empty() && sock != fd) kept.clear();
  if (kept.empty()) {
    if (!b || !dark()) return false;
    later = 0; sock = fd; timer = now; }
  if (b) { const bool gone = dark(); kept.push_back({{p, p + n}, gone}); later += !gone; }
  const bool all = now - timer > 1000000;
  if (!dark() && (later >= 3 || all)) {
    kept.front().lost = false; later = 0; timer = now;
    while (!kept.empty() && (all || !kept.front().lost)) { (void)!send(fd, kept.front().b.data(), kept.front().b.size(), MSG_NOSIGNAL); kept.pop_front(); } }
  return b != nullptr; }
extern "C" const papp_if_net_t *papp_net(void) { static papp_if_net_t n = [] { papp_if_net_t t{};
  t.up = [](uint32_t) { return 0; };
  t.info = [](papp_net_info_t *o) { *o = {}; uint32_t me = inet_addr(LAN ? LAN : "192.168.1.50"); memcpy(o->ip, &me, 4); for (int i = 0; i < 6; i++) o->mac[i] = 0x10 + i; };
  t.socket = [](int k, int *) { return mk(socket(AF_INET, k == PAPP_SOCK_TCP ? SOCK_STREAM : SOCK_DGRAM, 0)); };
  t.bind = [](papp_sock_t *s, uint16_t p) { sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons(p); a.sin_addr.s_addr = htonl(LAN ? INADDR_ANY : INADDR_LOOPBACK); if (bind(FD(s), (sockaddr *)&a, sizeof a)) return (int)PAPP_E_ARG; myport = p; return 0; };
  t.listen = [](papp_sock_t *s, int b) { return listen(FD(s), b) ? (int)PAPP_E_ARG : 0; };
  t.accept = [](papp_sock_t *s, papp_addr_t *from, uint32_t ms, int *) -> papp_sock_t * { if (!ready(FD(s), POLLIN, ms)) return nullptr; sockaddr_in a{}; socklen_t n = sizeof a; int fd = accept(FD(s), (sockaddr *)&a, &n);
    *from = {}; from->family = PAPP_AF_INET; from->port = ntohs(a.sin_port); memcpy(from->ip, &a.sin_addr, 4); return mk(fd); };
  // PG_STALL=ms: every 3 s nothing leaves for that long, as on a Wi-Fi link that is full.
  t.send = [](papp_sock_t *s, const void *b, size_t n, uint32_t ms) {
    static const int64_t stall = getenv("PG_STALL") ? atoll(getenv("PG_STALL")) : 0;
    const int64_t at = papp_time_us() / 1000 % 3000;
    if (at < stall) {
      const int64_t rest = stall - at;
      this_thread::sleep_for(chrono::milliseconds(min<int64_t>(rest, ms)));
      if (rest > ms) return (int)PAPP_E_TIMEOUT;
    }
    if (getenv("PG_LOSS") && lost(FD(s), b, n)) return (int)n;
    int r = send(FD(s), b, n, MSG_NOSIGNAL); return r < 0 ? (int)PAPP_E_RESET : r; };
  t.recv = [](papp_sock_t *s, void *b, size_t n, uint32_t ms) { if (getenv("PG_LOSS")) lost(FD(s), nullptr, 0); if (leave) return (int)PAPP_E_EXIT; if (!ready(FD(s), POLLIN, ms)) return (int)PAPP_E_TIMEOUT; int r = recv(FD(s), b, n, 0); return r < 0 ? (int)PAPP_E_RESET : r; };
  t.sendto = [](papp_sock_t *s, const void *b, size_t n, const papp_addr_t *to) { const bool all = to->ip[0] == 255; if (all && !LAN) return (int)n;
    if (!all && (getenv("PG_NO_UDP") || dark())) return (int)n;
    sockaddr_in a{}; a.sin_family = AF_INET; a.sin_port = htons(to->port); memcpy(&a.sin_addr, to->ip, 4); if (all) a.sin_addr.s_addr = inet_addr(LAN); return (int)sendto(FD(s), b, n, 0, (sockaddr *)&a, sizeof a); };
  t.set_opt = [](papp_sock_t *s, int o, int v) { if (o == PAPP_SO_REUSEADDR) setsockopt(FD(s), SOL_SOCKET, SO_REUSEADDR, &v, sizeof v); if (o == PAPP_SO_NODELAY) setsockopt(FD(s), IPPROTO_TCP, TCP_NODELAY, &v, sizeof v); return 0; };
  t.close = [](papp_sock_t *s) { { lock_guard<mutex> l(kept_m); int k = 0; socklen_t n = sizeof k; getsockopt(FD(s), SOL_SOCKET, SO_TYPE, &k, &n); if (k == SOCK_STREAM) kept.clear(); } close(FD(s)); delete (papp_sock *)s; socks--; };
  return t; }(); return &n; }
// The picture as the player sees it: turned back clockwise by the panel's quarter turns.
static int seen_w() { return lturn & 1 ? lh : lw; } static int seen_h() { return lturn & 1 ? lw : lh; }
static uint16_t seen(int x, int y) { int w = seen_w(), h = seen_h();
  return lturn == 1 ? last[(w - 1 - x) * lw + y] : lturn == 2 ? last[(h - 1 - y) * lw + w - 1 - x] : lturn == 3 ? last[x * lw + h - 1 - y] : last[y * lw + x]; }
static void shot(const string &name) { lock_guard<mutex> l(shot_m); if (last.empty()) return; FILE *f = fopen((OUT + name + ".ppm").c_str(), "wb"); fprintf(f, "P6 %d %d 255\n", seen_w(), seen_h());
  for (int y = 0; y < seen_h(); y++) for (int x = 0; x < seen_w(); x++) { uint16_t v = seen(x, y); uint8_t c[3] = {uint8_t(v >> 11 << 3), uint8_t((v >> 5 & 63) << 2), uint8_t((v & 31) << 3)}; fwrite(c, 1, 3, f); } fclose(f); }
int main(int, char **v) { PW = atoi(v[1]); PH = atoi(v[2]); CAPS = atoi(v[3]); OUT = v[4]; atomic<bool> done{false}; int code = -99;
  thread app([&] { code = app_main(0, nullptr); done = true; });
  char line[64]; while (fgets(line, sizeof line, stdin)) { string c(line); c.pop_back();
    if (c == "a") { press = true; do nap(120000); while (dark()); press = false;  /* a player presses until it answers */ } else if (c == "home") { leave = true; int64_t t = us(); while (!done && us() - t < 5000000) nap(5000); if (!done) { FAIL("HOME ne ferme pas l'application"); _exit(3); } printf("home %lld ms\n", (long long)(us() - t) / 1000); }
    else if (c == "count") { lock_guard<mutex> l(shot_m); printf("%d %d %dx%d %d\n", presents.load(), decoded.load(), seen_w(), seen_h(), lturn); } else if (c == "port") printf("%d\n", myport.load()); else if (c == "gap") printf("%d\n", gap.exchange(0)); else shot(c);
    if (c != "count" && c != "home" && c != "port" && c != "gap") puts("ok");
    fflush(stdout); }
  app.join(); if (surfaces || threads || socks) FAIL("restes: surfaces %d taches %d sockets %d", surfaces.load(), threads.load(), socks.load());
  return code || bad ? 1 : 0; }
