"""Pictures between those the game draws, computed by the graphics chip.

Many games move their world 30 times a second, or 20, however fast the machine: they were written so for their console, and
faster they would only play faster. A television makes such films smooth by computing the pictures in between, and so do we:
where does each part of a picture come from in the one before? Half way is where it was in the middle.

Everything runs on the chip that already draws the game, through OpenGL ES and without a window. The compiler of its programs
takes its time, so they are made in a thread of their own while the game loads, and tried out: a chip that is too slow, or none
at all, and the pictures stay as the game draws them."""
import ctypes
import os
import statistics
import threading
import time
from collections import deque

from PIL import Image

LIMIT = .009        # seconds one of them may take: the emulator, the capture and the JPEG need the rest of a 60th
OFF = .013          # with less work too: that chip has no time for this
FAR = 4             # sixtieths of a second between two pictures of the game: longer than that, nothing between them is computed
MOVED = .02         # the share of the picture that differs, at least, when the world moved: someone walks in a still room
WORLD = .1          # and when all of it did
LOOK = 240          # pictures of the emulator that say what the game's habit is

VERTEX = """#version 300 es
out vec2 at;
void main() { at = vec2(gl_VertexID & 1, gl_VertexID >> 1)*2.; gl_Position = vec4(at*2. - 1., 0, 1); }"""
HEAD = """#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
in vec2 at; out vec4 o;
uniform sampler2D A, B, V;  // the game's last two pictures, with their smaller copies; the movement found so far
uniform vec2 px;            // one pixel of the full picture
bool inside(vec2 p) { return p.x >= 0. && p.y >= 0. && p.x <= 1. && p.y <= 1.; }
float gapof(vec3 a, vec3 b) { vec3 d = abs(a - b); return d.r + d.g + d.b; }
// How unlike the two pictures are around p, if what is there goes by v pixels from A to B and is half way.
float unlike(vec2 p, vec2 v, float level, float gap, int r) {
    float sum = 0., n = 0.; vec2 h = .5*v*px;
    for (int y = -r; y <= r; y++) for (int x = -r; x <= r; x++) {
        vec2 q = p + vec2(x, y)*gap*px, a = q - h, b = q + h;
        if (inside(a) && inside(b)) { sum += min(gapof(textureLod(A, a, level).rgb, textureLod(B, b, level).rgb), .9); n += 1.; } }
    float all = float((2*r + 1)*(2*r + 1)); return n*3. < all ? .35 : sum/n; }
"""
# On a road at full speed the ground goes by more than a hundred pixels, and its marks all look the same: nothing to find by
# looking around. But all of it moves as one flat thing under the eye does, and four numbers say how.
GROUND = """
// g: how far it goes near the bottom (pixels), height of the horizon, turn and nod (pixels).
float speed(vec4 g) { float y = (.95 - g.y)/px.y, r = min(g.x/(2.*y), .9); return 2.*r/((1. - r*r)*y); }
vec2 ground(vec2 p, vec4 g, float k) {
    vec2 m = (p - vec2(.5, g.y))/px; float q = k*m.y;
    return m.y <= 0. ? g.zw : m*(q < .01 ? q : 2.*(sqrt(1. + q*q) - 1.)/q) + g.zw; }
float drive(vec4 g, ivec2 n, float level) {
    float sum = 0., k = speed(g);
    for (int y = 0; y < n.y; y++) for (int x = 0; x < n.x; x++) {
        vec2 p = vec2((float(x) + .25 + .5*float(y & 1))/float(n.x), mix(.46, .98, (float(y) + .5)/float(n.y)));
        vec2 h = .5*px*ground(p, g, k), a = p - h, b = p + h; if (!inside(a) || !inside(b)) a = b = p;
        sum += min(gapof(textureLod(A, a, level).rgb, textureLod(B, b, level).rgb), .5); }
    return sum/float(n.x*n.y); }
vec4 anywhere(ivec2 i, vec4 was) {
    return i.y == 99 ? was + vec4(3*(i.x - 20), 0, 0, 0) : vec4(float(i.x)*10., .3 + .03*float(i.y/9), 14.*float(i.y%9 - 4), 0.); }
vec4 nearby(ivec2 i, vec4 was, vec4 unit) { return was + unit*vec4(i.x%5 - 2, i.x/5 - 2, i.y%5 - 2, i.y/5 - 1); }
"""
SHADERS = {
    "speeds": GROUND + """
uniform sampler2D G;
void main() { o = vec4(drive(anywhere(ivec2(gl_FragCoord.xy), texelFetch(G, ivec2(0), 0)), ivec2(20, 14), 3.), 0, 0, 1); }""",
    "around": GROUND + """
uniform sampler2D G; uniform vec4 unit; uniform float level;
void main() { o = vec4(drive(nearby(ivec2(gl_FragCoord.xy), texelFetch(G, ivec2(0), 0), unit), ivec2(28, 18), level), 0, 0, 1); }""",
    # The best of them, and beside it how much more it explains than no movement at all.
    "pick": GROUND + """
uniform sampler2D G, C; uniform vec4 unit; uniform int again; uniform float habit;
void main() {
    ivec2 n = textureSize(C, 0); vec4 was = texelFetch(G, ivec2(0), 0), best = vec4(0); float low = 1e9, calm = 1.;
    if (gl_FragCoord.x > 1. && again > 0) { o = texelFetch(G, ivec2(1, 0), 0); return; }
    for (int y = 0; y < n.y; y++) for (int x = 0; x < n.x; x++) {
        ivec2 i = ivec2(x, y); float c = texelFetch(C, i, 0).r; vec4 g = again > 0 ? nearby(i, was, unit) : anywhere(i, was);
        if (again == 0) { if (x == 0 && y%9 == 4 && y < 99) calm = min(calm, c); c += habit*(min(abs(g.x - was.x)/40., 1.) + min(abs(g.y - was.y)/.1, 1.)); }
        if (c < low) { low = c; best = g; } }
    o = gl_FragCoord.x > 1. ? vec4((calm - low)/max(calm, .004), 0, 0, 0) : best; }""",
    # The movement of large parts first, looked for all around; then of smaller and smaller ones, near what was found.
    "first": """
void main() {
    vec2 best = vec2(0); float low = unlike(at, best, 5., 32., 1) - .02;
    for (int y = -8; y <= 8; y++) for (int x = -8; x <= 8; x++) {
        vec2 v = vec2(x, y)*16.; float c = unlike(at, v, 5., 32., 1) + .0002*length(v); if (c < low) { low = c; best = v; } }
    o = vec4(best, low, 0); }""",
    "next": GROUND + """
uniform sampler2D P, G; uniform vec2 cell; uniform float level, gap, step0, step1; uniform int r, past, few;
void main() {
    vec2 mid = textureLod(V, at, 0.).xy, best = vec2(0); float low = unlike(at, best, level, gap, r) + .0008*min(length(mid), 40.) - .02;
    vec2 seen[10]; int n = 0;
    for (int i = 0; i < 9 + past; i++) {
        vec2 v = i == 9 ? textureLod(P, at, 0.).xy : textureLod(V, at + vec2(i%3 - 1, i/3 - 1)*cell, 0.).xy; bool old = false;
        for (int k = 0; k < n; k++) old = old || distance(seen[k], v) < .75;
        if (old) continue;
        seen[n++] = v; float c = unlike(at, v, level, gap, r) + .0008*min(distance(v, mid), 40.); if (c < low) { low = c; best = v; } }
    vec4 g = texelFetch(G, ivec2(0), 0); if (at.y > g.y + .01) {
        vec2 v = ground(at, g, speed(g)); float c = unlike(at, v, level, gap, r) - .05*smoothstep(.04, .2, texelFetch(G, ivec2(1, 0), 0).r);
        if (c < low) { low = c; best = v; } }
    for (float s = step0; s >= step1; s *= .5) {
        vec2 from = best;
        for (int i = 0; i < 9; i++) {
            if (i == 4 || (few > 0 && (i & 1) == 0)) continue;
            vec2 v = from + s*vec2(i%3 - 1, i/3 - 1); float c = unlike(at, v, level, gap, r) + .0008*min(distance(v, mid), 40.);
            if (c < low) { low = c; best = v; } } }
    o = vec4(best, low, 0); }""",
    # One part that goes its own way among its neighbours is a mistake.
    "calm": """
uniform vec2 cell;
void main() {
    vec4 v[9]; for (int i = 0; i < 9; i++) v[i] = textureLod(V, at + vec2(i%3 - 1, i/3 - 1)*cell, 0.);
    float low = 1e9; int k = 4;
    for (int i = 0; i < 9; i++) { float s = 0.; for (int j = 0; j < 9; j++) s += distance(v[i].xy, v[j].xy); if (i == 4) s *= .8; if (s < low) { low = s; k = i; } }
    o = v[k]; }""",
    # Counters, maps, lives: what keeps its outlines in place for a while, over a world that moves.
    "still": """
uniform sampler2D P;
void main() {
    float same = 0., other = 0., was = textureLod(P, at, 0.).r, moves = 0.;
    for (int i = 0; i < 24; i++) moves += min(length(textureLod(V, (vec2(i%6, i/6) + .5)/vec2(6, 4), 0.).xy), 8.);
    if (moves > 24.) {
        for (int y = 0; y < 8; y++) for (int x = 0; x < 8; x++) {
            vec2 q = at + (vec2(x, y) - 3.5)*px; vec3 b = textureLod(B, q, 0.).rgb;
            float edge = max(gapof(b, textureLod(B, q + vec2(1.5, 0)*px, 0.).rgb), gapof(b, textureLod(B, q + vec2(0, 1.5)*px, 0.).rgb));
            if (edge > .45) { if (gapof(textureLod(A, q, 0.).rgb, b) < .06) same += 1.; else other += 1.; } }
        was = same + other < 4. ? was*.99 : mix(was, same > other*1.5 ? 1. : 0., .15); }
    o = vec4(was, 0, 0, 1); }""",
    "spread": """
uniform sampler2D S; uniform vec2 cell;
void main() {
    float m = 0.; for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) m += smoothstep(.45, .6, textureLod(S, at + vec2(x, y)*cell, 0.).r);
    o = vec4(smoothstep(.1, .2, m/25.), 0, 0, 1); }""",
    # Another place: nothing in one picture is in the other.
    "cut": """
void main() {
    float n = 0.; for (int y = 0; y < 18; y++) for (int x = 0; x < 32; x++) n += step(.3, textureLod(V, (vec2(x, y) + .5)/vec2(32, 18), 0.).z);
    o = vec4(n/576.); }""",
    # Each pixel goes with one of the movements around it, whichever makes the two pictures agree best there.
    "last": """
uniform sampler2D S, T; uniform vec2 grid; uniform float f; uniform int more;
void main() {
    vec3 now = textureLod(B, at, 0.).rgb; o = vec4(now, 1);
    float held = textureLod(S, at, 0.).r; if (held > .99 || texelFetch(T, ivec2(0), 0).r > .6) return;
    vec2 p = at*grid - .5, base = floor(p), part = p - base, far = vec2(0), v = textureLod(V, at, 0.).xy;
    for (int i = 0; i < 4; i++) far = max(far, abs(v - texelFetch(V, clamp(ivec2(base) + ivec2(i & 1, i >> 1), ivec2(0), ivec2(grid) - 1), 0).xy));
    vec2 a = at - f*v*px, b = at + (1. - f)*v*px;
    if (max(far.x, far.y) < 1. && inside(a) && inside(b)) {
        vec3 ca = textureLod(A, a, 0.).rgb, cb = textureLod(B, b, 0.).rgb; if (gapof(ca, cb) < .08) { o.rgb = mix(mix(ca, cb, f), now, held); return; } }
    vec3 sum = vec3(0), alone = vec3(0); float all = 0., low = 9.;
    for (int i = 0; i < 5 + more; i++) {
        float w = .15; v = vec2(0);
        if (i < 4) { vec2 c = vec2(i & 1, i >> 1); v = textureLod(V, (base + c + .5)/grid, 0.).xy; w = mix(1. - part.x, part.x, c.x)*mix(1. - part.y, part.y, c.y) + .04; }
        else if (i > 4) { int j = i - 5; vec2 c = j < 4 ? vec2(j & 1, j >> 1)*2. - 1. : 1.6*vec2(j == 4 ? -1 : j == 5 ? 1 : 0, j == 6 ? -1 : j == 7 ? 1 : 0); v = textureLod(V, at + c*2.5/grid, 0.).xy; w = .06; }
        a = at - f*v*px; b = at + (1. - f)*v*px; bool ia = inside(a), ib = inside(b);
        vec3 ca = textureLod(A, a, 0.).rgb, cb = textureLod(B, b, 0.).rgb;
        float e = ia && ib ? gapof(ca, cb) + 1.5*gapof(textureLod(A, a, 1.5).rgb, textureLod(B, b, 1.5).rgb) : .3;
        w *= exp(-9.*e); sum += w*(ia && ib ? mix(ca, cb, f) : ia ? ca : cb); all += w; if (e < low) { low = e; alone = ib ? cb : ca; } }
    o.rgb = mix(mix(sum/max(all, 1e-9), alone, smoothstep(.35, .7, low)), now, held); }""",
}
# How the search for the ground closes in: steps of its four numbers, and the size of the copies it looks at.
CLOSER = ((5, .015, 7, 5), 3), ((2.5, .008, 3, 2.5), 2), ((1.2, .004, 1.4, 1.2), 2), ((.6, .002, .6, .6), 1)

INT, UINT, FLOAT, PTR, TEXT = ctypes.c_int, ctypes.c_uint, ctypes.c_float, ctypes.c_void_p, ctypes.c_char_p
CALLS = {
    "CreateShader": (UINT, UINT), "ShaderSource": (None, UINT, INT, PTR, PTR), "CompileShader": (None, UINT),
    "GetShaderiv": (None, UINT, UINT, PTR), "GetShaderInfoLog": (None, UINT, INT, PTR, TEXT), "CreateProgram": (UINT,),
    "AttachShader": (None, UINT, UINT), "LinkProgram": (None, UINT), "GetProgramiv": (None, UINT, UINT, PTR),
    "GetProgramInfoLog": (None, UINT, INT, PTR, TEXT), "UseProgram": (None, UINT), "GetUniformLocation": (INT, UINT, TEXT),
    "Uniform1i": (None, INT, INT), "Uniform1f": (None, INT, FLOAT), "Uniform2f": (None, INT, FLOAT, FLOAT),
    "Uniform4f": (None, INT, FLOAT, FLOAT, FLOAT, FLOAT), "GenTextures": (None, INT, PTR), "BindTexture": (None, UINT, UINT),
    "DeleteTextures": (None, INT, PTR), "TexStorage2D": (None, UINT, INT, UINT, INT, INT), "PixelStorei": (None, UINT, INT),
    "TexSubImage2D": (None, UINT, INT, INT, INT, INT, INT, UINT, UINT, PTR), "TexParameteri": (None, UINT, UINT, INT),
    "GenerateMipmap": (None, UINT), "ActiveTexture": (None, UINT), "GenFramebuffers": (None, INT, PTR),
    "DeleteFramebuffers": (None, INT, PTR), "BindFramebuffer": (None, UINT, UINT),
    "FramebufferTexture2D": (None, UINT, UINT, UINT, UINT, INT), "CheckFramebufferStatus": (UINT, UINT),
    "Viewport": (None, INT, INT, INT, INT), "DrawArrays": (None, UINT, INT, INT), "GenVertexArrays": (None, INT, PTR),
    "BindVertexArray": (None, UINT), "Clear": (None, UINT), "ClearColor": (None, FLOAT, FLOAT, FLOAT, FLOAT),
    "ReadPixels": (None, INT, INT, INT, INT, UINT, UINT, PTR), "GetError": (UINT,), "GetString": (TEXT, UINT)}
FLAT, FRAME, BYTES = 0xDE1, 0x8D40, 0x1401
OPAQUE, PIXELS, NUMBERS = 0x8051, 0x8058, 0x881A        # RGB8, RGBA8, RGBA16F


class Chip:
    """A context of OpenGL ES without a window. It belongs to one thread at a time: use(), then leave()."""
    def __init__(self):
        egl = self.egl = ctypes.CDLL("libEGL.so.1")
        egl.eglGetProcAddress.restype, egl.eglGetProcAddress.argtypes = PTR, [TEXT]
        for name, *types in (("eglInitialize", PTR, PTR, PTR), ("eglBindAPI", UINT), ("eglMakeCurrent", PTR, PTR, PTR, PTR)):
            getattr(egl, name).argtypes = types
        egl.eglCreateContext.restype, egl.eglCreateContext.argtypes = PTR, [PTR]*4
        open_display = egl.eglGetProcAddress(b"eglGetPlatformDisplayEXT")
        if not open_display:
            raise OSError("EGL incomplet")
        # Mesa's platform without a screen: the first graphics chip we may use, or the processor.
        self.display = ctypes.CFUNCTYPE(PTR, UINT, PTR, PTR)(open_display)(0x31DD, None, None)
        if not self.display or not egl.eglInitialize(self.display, None, None) or not egl.eglBindAPI(0x30A0):
            raise OSError("EGL sans écran refusé")
        self.context = egl.eglCreateContext(self.display, None, None, (INT*3)(0x3098, 3, 0x3038))
        if not self.context:
            raise OSError("OpenGL ES 3 absent")
        self.use()
        for name, (result, *types) in CALLS.items():
            where = egl.eglGetProcAddress(b"gl" + name.encode())
            if not where:
                raise OSError("gl" + name + " absent")
            setattr(self, name, ctypes.CFUNCTYPE(result, *types)(where))
        self.name = self.GetString(0x1F01).decode(errors="replace")
        one = UINT()
        self.GenVertexArrays(1, ctypes.byref(one))
        self.BindVertexArray(one.value)
        self.PixelStorei(0xCF5, 1)      # lines of pixels follow each other without gaps

    def use(self):
        if not self.egl.eglMakeCurrent(self.display, None, None, self.context):
            raise OSError("OpenGL ES pris ailleurs")

    def leave(self):
        self.egl.eglMakeCurrent(self.display, None, None, None)


class Grid:
    """Pixels or numbers in the chip's memory, that a program can read and write."""
    def __init__(self, chip, size, kind=NUMBERS, copies=1):
        self.chip, self.size, self.copies = chip, size, copies
        one = UINT()
        chip.GenTextures(1, ctypes.byref(one))
        self.name = one.value
        chip.BindTexture(FLAT, self.name)
        chip.TexStorage2D(FLAT, copies, kind, *size)
        for key, value in ((0x2801, 0x2703 if copies > 1 else 0x2601), (0x2800, 0x2601), (0x2802, 0x812F), (0x2803, 0x812F)):
            chip.TexParameteri(FLAT, key, value)
        chip.GenFramebuffers(1, ctypes.byref(one))
        self.frame = one.value
        chip.BindFramebuffer(FRAME, self.frame)
        chip.FramebufferTexture2D(FRAME, 0x8CE0, FLAT, self.name, 0)
        if chip.CheckFramebufferStatus(FRAME) != 0x8CD5:
            raise OSError("format refusé")
        chip.ClearColor(0, 0, 0, 0)
        chip.Clear(0x4000)

    def put(self, pixels):
        chip = self.chip
        chip.BindTexture(FLAT, self.name)
        chip.TexSubImage2D(FLAT, 0, 0, 0, *self.size, 0x1907, BYTES, pixels)
        chip.GenerateMipmap(FLAT)

    def get(self):
        pixels = ctypes.create_string_buffer(self.size[0]*self.size[1]*4)
        self.chip.BindFramebuffer(FRAME, self.frame)
        self.chip.ReadPixels(0, 0, *self.size, 0x1908, BYTES, pixels)
        return pixels

    def clear(self):
        self.chip.BindFramebuffer(FRAME, self.frame)
        self.chip.Clear(0x4000)

    def free(self):
        self.chip.DeleteFramebuffers(1, ctypes.byref(UINT(self.frame)))
        self.chip.DeleteTextures(1, ctypes.byref(UINT(self.name)))


class Program:
    def __init__(self, chip, text):
        self.chip, self.places, self.values = chip, {}, {}
        self.name = chip.CreateProgram()
        for kind, source in ((0x8B31, VERTEX), (0x8B30, HEAD + text)):
            part = chip.CreateShader(kind)
            chip.ShaderSource(part, 1, ctypes.byref(TEXT(source.encode())), None)
            chip.CompileShader(part)
            self.check(part, chip.GetShaderiv, 0x8B81, chip.GetShaderInfoLog)
            chip.AttachShader(self.name, part)
        chip.LinkProgram(self.name)
        self.check(self.name, chip.GetProgramiv, 0x8B82, chip.GetProgramInfoLog)

    @staticmethod
    def check(what, ask, key, log):
        good = INT()
        ask(what, key, ctypes.byref(good))
        if not good.value:
            text = ctypes.create_string_buffer(400)
            log(what, 400, None, text)
            raise OSError("programme refusé : " + text.value.decode(errors="replace").strip())

    def __call__(self, out, **named):
        chip = self.chip
        chip.UseProgram(self.name)
        unit = 0
        for name, value in named.items():
            grid = isinstance(value, Grid)
            if grid:
                chip.ActiveTexture(0x84C0 + unit)
                chip.BindTexture(FLAT, value.name)
                value, unit = unit, unit + 1
            if self.values.get(name) == value:
                continue
            self.values[name] = value
            if name not in self.places:
                self.places[name] = chip.GetUniformLocation(self.name, name.encode())
            place = self.places[name]
            if isinstance(value, int):
                chip.Uniform1i(place, value)
            elif isinstance(value, float):
                chip.Uniform1f(place, value)
            else:
                (chip.Uniform2f if len(value) == 2 else chip.Uniform4f)(place, *value)
        chip.BindFramebuffer(FRAME, out.frame)
        chip.Viewport(0, 0, *out.size)
        chip.DrawArrays(4, 0, 3)
        return out


class Between:
    """push() each picture of the game, then picture(f) for the one a share f of the way from the last but one to the last."""
    def __init__(self, chip, size):
        self.chip, self.size, self.light = chip, size, False
        self.programs = {name: Program(chip, text) for name, text in SHADERS.items()}
        self.resize(size)

    def resize(self, size):
        for grid in getattr(self, "grids", ()):
            grid.free()
        self.size, self.grids = size, []

        def grid(size, *more):
            self.grids.append(Grid(self.chip, size, *more))
            return self.grids[-1]
        width, height = size
        self.game = [grid(size, OPAQUE, 6) for _ in range(2)]
        self.out = grid(size, PIXELS)
        self.parts = {n: (max(1, width >> n), max(1, height >> n)) for n in (2, 3, 4, 5)}
        self.moves = {n: [grid(part) for _ in range(2)] for n, part in self.parts.items()}
        self.past = grid(self.parts[3])
        self.still = [grid(self.parts[3], PIXELS) for _ in range(2)]
        self.held = grid(self.parts[3], PIXELS)
        self.ground = [grid((2, 1)) for _ in range(2)]
        self.wide, self.close = grid((41, 100)), grid((25, 15))
        self.cut = grid((1, 1))
        self.reset()

    def reset(self):
        """Another game, or another moment of it."""
        self.pictures = self.fields = 0
        self.found = False
        for grid in (*self.still, self.held):
            grid.clear()

    def push(self, pixels):
        self.game.reverse()
        self.game[1].put(pixels)
        self.pictures += 1
        self.found = False

    def drive(self, both):
        run, ground = self.programs, self.ground
        run["speeds"](self.wide, G=ground[0], **both)
        run["pick"](ground[1], A=both["A"], G=ground[0], C=self.wide, px=both["px"], again=0, habit=.004 if self.fields else 0.)
        ground.reverse()
        for unit, level in CLOSER:
            run["around"](self.close, G=ground[0], unit=unit, level=float(level), **both)
            run["pick"](ground[1], A=both["A"], G=ground[0], C=self.close, px=both["px"], again=1, unit=unit)
            ground.reverse()

    def find(self):
        """Where each part of the picture comes from."""
        run = self.programs
        both = dict(A=self.game[0], B=self.game[1], px=(1/self.size[0], 1/self.size[1]))
        self.drive(both)
        move = run["first"](self.moves[5][0], **both)
        for n in (4, 3) if self.light else (4, 3, 2):
            cell = tuple(1/x for x in self.parts[n + 1])
            move = run["next"](self.moves[n][0], V=move, P=self.past, G=self.ground[0], cell=cell, level=float(n), gap=float(1 << n),
                               step0=float(1 << n) if n > 2 else 1., step1={4: 8., 3: 1., 2: .5}[n],
                               r=2 if n == 4 and not self.light else 1, past=int(self.fields > 0 and n > 2), few=int(n == 2), **both)
            move = run["calm"](self.moves[n][1], V=move, cell=tuple(1/x for x in self.parts[n]))
        run["still"](self.still[1], V=self.moves[4][1], P=self.still[0], **both)
        self.still.reverse()
        run["spread"](self.held, S=self.still[0], cell=tuple(1/x for x in self.parts[3]))
        run["cut"](self.cut, V=self.moves[4][1])
        self.move = move
        # Next time, what was found now is a first guess.
        self.moves[3][1], self.past = self.past, self.moves[3][1]
        self.found = True
        self.fields += 1

    def picture(self, f):
        if not self.found:
            self.find()
        # The movement at 1/8 size has changed its name since: self.move is still that grid.
        self.programs["last"](self.out, A=self.game[0], B=self.game[1], V=self.move, S=self.held, T=self.cut, grid=self.move.size,
                              px=(1/self.size[0], 1/self.size[1]), f=float(f), more=4 if self.light else 8)
        pixels = self.out.get()
        error = self.chip.GetError()
        if error:
            raise OSError(f"OpenGL ES {error:#x}")
        return Image.frombytes("RGB", self.size, pixels, "raw", "RGBX")


class Engine:
    """The chip at work for whoever asks: made ready in a thread, given up for good when something goes wrong."""
    def __init__(self):
        self.maker = self.work = self.owner = None
        self.off = os.getenv("PG_RENDER", "cpu") == "cpu" and os.getenv("PG_BETWEEN") != "1"        # the latter for tests
        self.took = []          # seconds, for each one since the last line of the log
        self.recent = []

    def prepare(self, size):
        """Another game starts. Returns at once."""
        if not self.off and not self.maker:
            self.maker = threading.Thread(target=self.make, args=(size,), daemon=True)
            self.maker.start()

    def make(self, size):
        try:
            work = Between(Chip(), size)
            soft = any(word in work.chip.name.lower() for word in ("llvmpipe", "softpipe", "software"))
            if soft and os.getenv("PG_BETWEEN") != "1":
                raise OSError("pas de puce graphique")
            cost = self.trial(work)
            if cost > LIMIT and not soft:
                work.light = True
                cost = self.trial(work)
            if cost > OFF and not soft:
                raise OSError(f"{work.chip.name} : {cost*1000:.0f} ms par image, trop lent")
            work.reset()
            work.chip.leave()
            print(f"Images calculées • {work.chip.name} • {cost*1000:.1f} ms" + " • version légère"*work.light, flush=True)
            self.work = work
        except Exception as err:        # whatever it is, games go on without
            self.stop(err)

    @staticmethod
    def trial(work):
        """How long one takes, on made-up pictures that move. The first ones do not count: a chip at rest is slow to wake up."""
        width, height = work.size
        wide = Image.effect_noise((width//8 + 40, height//8 + 8), 90).resize((width + 320, height + 64)).convert("RGB")
        views = [wide.crop((9*n, 2*n, 9*n + width, 2*n + height)).tobytes() for n in range(6)]
        work.push(views[-1])
        start, spent = time.perf_counter(), []
        while len(spent) < 6 or len(spent) < 120 and time.perf_counter() - start < 1:
            work.push(views[len(spent) % 6])
            begin = time.perf_counter()
            work.picture(.5)
            spent.append(time.perf_counter() - begin)
        return statistics.median(spent[-20:])

    def stop(self, why):
        self.off, self.work = True, None
        print("Images calculées • arrêtées :", why, flush=True)

    @property
    def ready(self):
        return self.work is not None and not self.off

    def run(self, what):
        """what: a function of the one who works. None when it is over."""
        if not self.ready:
            return None
        try:
            if self.owner != threading.get_ident():
                self.work.chip.use()
                self.owner = threading.get_ident()
            return what(self.work)
        except Exception as err:
            self.stop(err)
            return None

    def push(self, size, pixels):
        def push(work):
            if work.size != size:
                work.resize(size)
            work.push(pixels)
        self.run(push)

    def reset(self):
        self.run(lambda work: work.reset())

    def picture(self, f):
        """None: there is none."""
        begin = time.perf_counter()
        im = self.run(lambda work: work.picture(f) if work.pictures > 1 else None)
        if im:
            spent = time.perf_counter() - begin
            self.took.append(spent)
            self.recent.append(spent)
            if len(self.recent) == 120:
                self.judge(statistics.median(self.recent))
                self.recent.clear()
        return im

    def judge(self, cost):
        if os.getenv("PG_BETWEEN") == "1" or not self.ready:
            return
        if cost > OFF and self.work.light:
            self.stop(f"{cost*1000:.0f} ms par image pendant le jeu, trop lent")
        elif cost > LIMIT and not self.work.light:
            self.work.light, self.work.found = True, False
            print(f"Images calculées • {cost*1000:.0f} ms pendant le jeu, version légère", flush=True)


ENGINE = Engine()


class Flow:
    """What to show at each moment, from the pictures where the game's world moved.

    A moment is a picture of the emulator: RetroArch draws 60 a second, the same one again when the game has nothing new. What
    the game drew at one is shown `late` moments after it. By then its next one is known, and what lies between can be computed."""
    def __init__(self, engine=ENGINE):
        self.engine = engine
        self.late = 0                   # 0: pictures go as the game draws them
        self.each = 1                   # moments for a picture of the emulator: some draw only when the game does
        self.pace = 60                  # pictures of the emulator a second
        self.seen = deque(maxlen=LOOK)  # (number, share of the picture that differs from the one before)
        self.calm = 0
        self.clear()

    def clear(self):
        self.old = self.new = None      # the game's last two: (moment, picture)
        self.number = self.when = self.moment = 0
        self.shown = self.due = -9
        self.stamp = 0
        self.engine.reset()

    def learn(self, number, change):
        """change: the share of the picture that differs from the one before."""
        self.seen.append((number, change))

    @property
    def usual(self):
        """How many pictures of the emulator from one move of the world to the next, at most, but for the odd one. 0: not known."""
        seen = [one for one in self.seen if one[0] > self.seen[-1][0] - LOOK]
        most = sorted(change for _, change in seen)[len(seen)*9//10] if seen else 0
        gaps, last, moved = [], None, None
        for number, change in seen:
            if number - 1 != last:
                moved = None            # nobody knows what came between
            last = number
            # A stopwatch is not the world. Leaves and torches that move by themselves in a still picture are slower.
            if change >= max(MOVED, most/4):
                if moved and number - moved <= (FAR if most >= WORLD else 3):
                    gaps.append(number - moved)
                moved = number
        return sorted(gaps)[int(len(gaps)*.85)] if len(gaps) >= 20 else 0

    def settle(self, pace, able):
        """Once a second: how late? A game that draws 60 pictures a second needs none of this, and no delay.
        able: there is a chip, and the Wi-Fi carries so many pictures. True when it begins or ends."""
        before = self.late > 0
        self.pace = pace or 60
        turns = 60/self.pace
        self.each = round(turns) if 1.8 < turns < 3.3 and abs(turns - round(turns)) < .2 else 1
        usual = self.usual
        if not able:
            self.late = 0
        elif usual:
            wanted = min(2, usual*self.each - 1)
            self.calm = self.calm + 1 if wanted < self.late else 0
            if wanted > self.late or self.calm > 1:
                self.late, self.calm = wanted, 0
        if before == (self.late > 0):
            return False
        self.clear()
        return True

    @property
    def delay(self):
        """The same, in seconds."""
        return self.late/(self.pace*self.each)

    def look(self, im, pixels, number, when, kind):
        """The emulator drew this one, its number-th. kind: 0 the world moved, 1 only something small, 2 nothing."""
        step = max(1, number - self.number)*self.each if self.number else 1
        before, self.moment = self.moment, self.moment + step
        self.number, self.when = number, when
        if not self.new or not kind:
            at = self.moment
            if self.new and step > self.each:
                # We were busy when some were drawn. This one is likelier to have come after the usual time than just now.
                usual = self.new[0] + self.late + 1
                at = usual if before < usual < at else at
            self.old, self.new = self.new, (at, im)
            self.engine.push(im.size, pixels)
        elif kind == 1:
            self.new = self.new[0], im
            if self.shown >= self.new[0]:       # to be shown again, for that small thing
                self.shown, self.due = self.new[0] - .5, -9

    def tick(self, now):
        """Is there a new one to show at this moment?"""
        if not self.new:
            return False
        beat = 1/(self.pace*self.each)
        # When the emulator's next picture does not come, the last one of the game is shown all the same.
        ahead = max(0, int((now - self.when)/beat - (.25 if self.each == 1 else 0)))
        moment = min(self.moment + ahead - self.late, self.new[0])
        if moment <= self.shown:
            return False
        if moment < self.new[0]:
            if not self.old or moment < self.old[0] or moment > self.old[0] and self.new[0] - self.old[0] > FAR:
                return False
        if moment != self.due:
            self.due, self.stamp = moment, self.when + ahead*beat
        return True

    def wait(self, now):
        """How long until tick() may say something else by itself."""
        if not self.new or self.shown >= self.new[0]:
            return 1
        beat = 1/(self.pace*self.each)
        late = .25 if self.each == 1 else 0
        return self.when + (int(max(0, (now - self.when)/beat - late)) + 1 + late)*beat - now

    def picture(self):
        """The one tick() found."""
        moment = self.shown = self.due
        if self.old and moment <= self.old[0]:
            return self.old[1]
        if moment < self.new[0]:
            im = self.engine.picture((moment - self.old[0])/(self.new[0] - self.old[0]))
            if im:
                return im
            self.shown = self.new[0]
        return self.new[1]


if __name__ == "__main__":      # what this machine's chip can do
    ENGINE.off = False
    ENGINE.make((1024, 600))
    if not ENGINE.ready:
        raise SystemExit(1)
    if not ENGINE.work.light:
        ENGINE.work.chip.use()
        ENGINE.work.light = True
        print(f"Version légère • {ENGINE.trial(ENGINE.work)*1000:.1f} ms", flush=True)
