"""RetroArch's filter for the "Sharp" video profile, when the emulator cannot draw finer than the console did.

A Saturn game is 352 x 224: enlarged to the panel each of its pixels becomes a square, whose edges also weigh a lot in a JPEG.
The filter enlarges along the picture's own edges, which stay sharp and lose their stairs."""

PRESET = '''shaders = "1"
shader0 = "edges.glsl"
filter_linear0 = "false"
'''
# Without a #version line RetroArch asks for the one that the emulator's own OpenGL needs.
SHADER = '''// SPDX-License-Identifier: MIT
// The method is the edge-adaptive upsampling of AMD FidelityFX Super Resolution 1.0
// (Copyright (c) 2021 Advanced Micro Devices, Inc., MIT licence), written again for RetroArch's GLSL.
#if defined(VERTEX)
#if __VERSION__ >= 130
#define VARYING out
#define ATTRIBUTE in
#else
#define VARYING varying
#define ATTRIBUTE attribute
#endif
ATTRIBUTE vec4 VertexCoord;
ATTRIBUTE vec4 TexCoord;
uniform mat4 MVPMatrix;
VARYING vec2 at;
void main() {
    gl_Position = MVPMatrix * VertexCoord;
    at = TexCoord.xy;
}
#elif defined(FRAGMENT)
#if __VERSION__ >= 130
#define VARYING in
#define READ texture
out vec4 Color;
#else
#define VARYING varying
#define READ texture2D
#define Color gl_FragColor
#endif
uniform sampler2D Texture;
uniform vec2 TextureSize;
uniform vec2 InputSize;
uniform vec2 OutputSize;
VARYING vec2 at;

vec3 pixel(vec2 p) {
    return READ(Texture, (clamp(p, vec2(0.), InputSize - 1.) + .5) / TextureSize).rgb;
}

float luma(vec3 c) {
    return c.g + .5 * (c.r + c.b);
}

// How one of the four pixels around the point leans: b above it, d on its left, e itself, f on its right, h below.
void lean(inout vec2 dir, inout float edge, float w, float b, float d, float e, float f, float h) {
    vec2 g = vec2(f - d, h - b);
    vec2 most = max(max(abs(vec2(f - e, h - e)), abs(vec2(e - d, e - b))), 1. / 1024.);
    vec2 one = clamp(abs(g) / most, 0., 1.);
    dir += g * w;
    edge += dot(one * one, vec2(w));
}

// One pixel's share: a Lanczos window turned along the edge, and narrower across it.
void tap(inout vec4 sum, vec2 off, vec2 dir, vec2 len, float lob, float end, vec3 c) {
    vec2 v = vec2(dot(off, dir), dot(off, vec2(-dir.y, dir.x))) * len;
    float d = min(dot(v, v), end);
    float a = .4 * d - 1.;
    float b = lob * d - 1.;
    sum += vec4(c, 1.) * (25. / 16. * a * a - 9. / 16.) * b * b;
}

void main() {
    vec2 p = at * TextureSize - .5;
    vec2 at0 = floor(p);
    vec2 t = p - at0;
    //    b c
    //  e f g h
    //  i j k l
    //    n o
    vec3 b = pixel(at0 + vec2(0., -1.)), c = pixel(at0 + vec2(1., -1.));
    vec3 e = pixel(at0 + vec2(-1., 0.)), f = pixel(at0), g = pixel(at0 + vec2(1., 0.)), h = pixel(at0 + vec2(2., 0.));
    vec3 i = pixel(at0 + vec2(-1., 1.)), j = pixel(at0 + vec2(0., 1.)), k = pixel(at0 + vec2(1., 1.)), l = pixel(at0 + vec2(2., 1.));
    vec3 n = pixel(at0 + vec2(0., 2.)), o = pixel(at0 + vec2(1., 2.));
    if (InputSize.x > OutputSize.x) {     // an emulator that draws more than the panel shows: a plain reduction
        Color = vec4(mix(mix(f, g, t.x), mix(j, k, t.x), t.y), 1.);
        return;
    }
    float B = luma(b), C = luma(c), E = luma(e), F = luma(f), G = luma(g), H = luma(h);
    float I = luma(i), J = luma(j), K = luma(k), L = luma(l), N = luma(n), O = luma(o);
    vec2 dir = vec2(0.);
    float edge = 0.;
    lean(dir, edge, (1. - t.x) * (1. - t.y), B, E, F, G, J);
    lean(dir, edge, t.x * (1. - t.y), C, F, G, H, K);
    lean(dir, edge, (1. - t.x) * t.y, F, I, J, K, N);
    lean(dir, edge, t.x * t.y, G, J, K, L, O);
    float size = dot(dir, dir);
    dir = size < 1. / 32768. ? vec2(1., 0.) : dir * inversesqrt(size);
    edge *= .5;
    edge *= edge;
    float stretch = 1. / max(abs(dir.x), abs(dir.y));
    vec2 len = vec2(1. + (stretch - 1.) * edge, 1. - .5 * edge);
    float lob = .5 - .29 * edge;
    float end = 1. / lob;
    vec4 sum = vec4(0.);
    tap(sum, vec2(0., -1.) - t, dir, len, lob, end, b);
    tap(sum, vec2(1., -1.) - t, dir, len, lob, end, c);
    tap(sum, vec2(-1., 0.) - t, dir, len, lob, end, e);
    tap(sum, vec2(0., 0.) - t, dir, len, lob, end, f);
    tap(sum, vec2(1., 0.) - t, dir, len, lob, end, g);
    tap(sum, vec2(2., 0.) - t, dir, len, lob, end, h);
    tap(sum, vec2(-1., 1.) - t, dir, len, lob, end, i);
    tap(sum, vec2(0., 1.) - t, dir, len, lob, end, j);
    tap(sum, vec2(1., 1.) - t, dir, len, lob, end, k);
    tap(sum, vec2(2., 1.) - t, dir, len, lob, end, l);
    tap(sum, vec2(0., 2.) - t, dir, len, lob, end, n);
    tap(sum, vec2(1., 2.) - t, dir, len, lob, end, o);
    vec3 low = min(min(f, g), min(j, k)), high = max(max(f, g), max(j, k));
    Color = vec4(clamp(sum.rgb / sum.w, low, high), 1.);
}
#endif
'''


def install(folder):
    """Write the filter where RetroArch will read it; its path."""
    (folder / "edges.glsl").write_text(SHADER)
    path = folder / "edges.glslp"
    path.write_text(PRESET)
    return path
