#!/usr/bin/env python3
"""Cutest Cat Photo Contest entry.

Draws an adorable front-facing kitten portrait (1024x1024 PNG) with pure
Python stdlib only -- no network, no assets, no third-party libraries, so
the program runs identically in the grading sandbox. The kitten fills the
frame: huge amber eyes, pink nose, whiskers, a yarn ball at its paws, warm
cream background. Deterministic output.

Usage: python3 main.py [output_path]   (default: /output/entry.png)
"""
import math
import os
import struct
import sys
import zlib

W = H = 1024


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)

    def blend(self, x, y, color, cov):
        if cov <= 0.0:
            return
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        if cov >= 1.0:
            self.px[i] = color[0]
            self.px[i + 1] = color[1]
            self.px[i + 2] = color[2]
        else:
            a = cov
            self.px[i] = int(color[0] * a + self.px[i] * (1.0 - a) + 0.5)
            self.px[i + 1] = int(color[1] * a + self.px[i + 1] * (1.0 - a) + 0.5)
            self.px[i + 2] = int(color[2] * a + self.px[i + 2] * (1.0 - a) + 0.5)


def circle(cv, cx, cy, r, color, alpha=1.0):
    x0 = max(0, int(cx - r - 2))
    x1 = min(cv.w - 1, int(cx + r + 2))
    y0 = max(0, int(cy - r - 2))
    y1 = min(cv.h - 1, int(cy + r + 2))
    r_in = r - 0.5
    r_out = r + 0.5
    r_in2 = r_in * r_in
    r_out2 = r_out * r_out
    for y in range(y0, y1 + 1):
        dy = y - cy
        for x in range(x0, x1 + 1):
            dx = x - cx
            d2 = dx * dx + dy * dy
            if d2 <= r_in2:
                cv.blend(x, y, color, alpha)
            elif d2 < r_out2:
                d = math.sqrt(d2) - r
                cv.blend(x, y, color, clamp(0.5 - d) * alpha)


def ellipse(cv, cx, cy, rx, ry, color, alpha=1.0):
    x0 = max(0, int(cx - rx - 2))
    x1 = min(cv.w - 1, int(cx + rx + 2))
    y0 = max(0, int(cy - ry - 2))
    y1 = min(cv.h - 1, int(cy + ry + 2))
    m = min(rx, ry)
    for y in range(y0, y1 + 1):
        ny = (y - cy) / ry
        for x in range(x0, x1 + 1):
            nx = (x - cx) / rx
            q = math.sqrt(nx * nx + ny * ny)
            d = (q - 1.0) * m
            cov = clamp(0.5 - d) * alpha
            if cov > 0.0:
                cv.blend(x, y, color, cov)


def triangle(cv, p1, p2, p3, color, alpha=1.0):
    x0 = max(0, int(min(p1[0], p2[0], p3[0]) - 2))
    x1 = min(cv.w - 1, int(max(p1[0], p2[0], p3[0]) + 2))
    y0 = max(0, int(min(p1[1], p2[1], p3[1]) - 2))
    y1 = min(cv.h - 1, int(max(p1[1], p2[1], p3[1]) + 2))
    # signed area (x2 in y-down coords); inside points have crosses of the
    # same sign as area2, so the inside distance is -cross when area2 > 0.
    area2 = (p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0])
    sign = -1.0 if area2 > 0 else 1.0
    edges = ((p1, p2), (p2, p3), (p3, p1))
    lens = []
    for a, b in edges:
        lens.append(math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            d = -1e9
            for (a, b), ln in zip(edges, lens):
                s = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / ln
                s *= sign
                if s > d:
                    d = s
            cov = clamp(0.5 - d) * alpha
            if cov > 0.0:
                cv.blend(x, y, color, cov)


def seg(cv, x1, y1, x2, y2, w, color, alpha=1.0):
    """Thick line segment with round caps."""
    r = w / 2.0
    x0 = max(0, int(min(x1, x2) - r - 2))
    x1i = min(cv.w - 1, int(max(x1, x2) + r + 2))
    y0 = max(0, int(min(y1, y2) - r - 2))
    y1i = min(cv.h - 1, int(max(y1, y2) + r + 2))
    dx = x2 - x1
    dy = y2 - y1
    L2 = dx * dx + dy * dy or 1.0
    for y in range(y0, y1i + 1):
        for x in range(x0, x1i + 1):
            t = ((x - x1) * dx + (y - y1) * dy) / L2
            t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
            px = x1 + t * dx
            py = y1 + t * dy
            d = math.hypot(x - px, y - py) - r
            cov = clamp(0.5 - d) * alpha
            if cov > 0.0:
                cv.blend(x, y, color, cov)


def polyline(cv, pts, w, color, alpha=1.0):
    for a, b in zip(pts, pts[1:]):
        seg(cv, a[0], a[1], b[0], b[1], w, color, alpha)


# ---- palette -------------------------------------------------------------
CREAM = (255, 240, 214)
WHITE = (255, 252, 246)
ORANGE = (245, 166, 88)
ORANGE_DARK = (222, 128, 50)
ORANGE_DEEP = (205, 108, 38)
PINK = (255, 170, 180)
PINK_NOSE = (238, 118, 128)
BROWN = (120, 90, 70)
EYE_IRIS = (146, 88, 38)
EYE_PUPIL = (28, 18, 12)
YARN = (220, 80, 90)
YARN_DARK = (178, 50, 64)
BLUSH = (255, 150, 150)


def draw():
    cv = Canvas(W, H)
    # Warm vertical gradient background.
    top = (255, 233, 201)
    bot = (255, 212, 166)
    for y in range(H):
        t = y / (H - 1)
        r = int(top[0] + (bot[0] - top[0]) * t + 0.5)
        g = int(top[1] + (bot[1] - top[1]) * t + 0.5)
        b = int(top[2] + (bot[2] - top[2]) * t + 0.5)
        base = y * W * 3
        for x in range(W):
            i = base + x * 3
            cv.px[i] = r
            cv.px[i + 1] = g
            cv.px[i + 2] = b
    # Soft sun glow, top right.
    circle(cv, 830, 150, 150, (255, 246, 214), 0.55)
    circle(cv, 830, 150, 95, (255, 250, 230), 0.6)
    # Gentle bokeh dots.
    for (x, y, r, a) in [(150, 200, 34, 0.16), (900, 480, 26, 0.14),
                         (120, 700, 30, 0.12), (930, 820, 22, 0.12),
                         (220, 880, 20, 0.12), (700, 90, 24, 0.14)]:
        circle(cv, x, y, r, (255, 255, 255), a)
    # Ground shadow.
    ellipse(cv, 512, 905, 340, 52, (120, 70, 40), 0.14)

    # Tail curling up on the right, drawn before the body.
    polyline(cv, [(740, 880), (835, 855), (885, 785), (870, 700),
                  (815, 655)], 44, ORANGE)
    circle(cv, 812, 652, 22, ORANGE)

    # Body.
    ellipse(cv, 512, 820, 255, 182, ORANGE)
    # Cream belly.
    ellipse(cv, 512, 855, 150, 122, CREAM)
    # Orange side patches.
    ellipse(cv, 330, 780, 62, 84, ORANGE_DARK, 0.55)
    ellipse(cv, 694, 790, 56, 76, ORANGE_DARK, 0.5)

    # Ears (behind the head circle; tall enough to stick out).
    triangle(cv, (352, 130), (280, 350), (452, 310), ORANGE)
    triangle(cv, (672, 130), (572, 310), (744, 350), ORANGE)

    # Head.
    circle(cv, 512, 430, 225, ORANGE)
    # Forehead tabby stripes.
    seg(cv, 470, 232, 462, 285, 16, ORANGE_DARK, 0.85)
    seg(cv, 512, 222, 512, 278, 16, ORANGE_DARK, 0.85)
    seg(cv, 554, 232, 562, 285, 16, ORANGE_DARK, 0.85)
    # Inner ears.
    triangle(cv, (362, 165), (322, 320), (418, 298), PINK)
    triangle(cv, (662, 165), (606, 298), (702, 320), PINK)

    # Cream muzzle.
    ellipse(cv, 512, 545, 112, 72, CREAM)
    # Blush.
    ellipse(cv, 368, 522, 36, 21, BLUSH, 0.45)
    ellipse(cv, 656, 522, 36, 21, BLUSH, 0.45)

    # Eyes: big amber irises, dark pupils, bright highlights.
    for ex in (425, 599):
        circle(cv, ex, 420, 54, EYE_IRIS)
        circle(cv, ex, 420, 26, EYE_PUPIL)
        circle(cv, ex - 16, 402, 15, WHITE)
        circle(cv, ex + 13, 436, 7, WHITE, 0.9)

    # Nose: small pink rounded triangle.
    triangle(cv, (490, 500), (534, 500), (512, 530), PINK_NOSE)
    circle(cv, 512, 512, 11, PINK_NOSE)
    # Mouth: little "w" under the nose.
    polyline(cv, [(512, 530), (488, 550), (462, 532)], 7, BROWN, 0.9)
    polyline(cv, [(512, 530), (536, 550), (562, 532)], 7, BROWN, 0.9)

    # Whiskers.
    for sx in (-1, 1):
        polyline(cv, [(512 + sx * 108, 505), (512 + sx * 205, 468)], 5, BROWN, 0.75)
        polyline(cv, [(512 + sx * 110, 528), (512 + sx * 212, 522)], 5, BROWN, 0.75)
        polyline(cv, [(512 + sx * 106, 550), (512 + sx * 200, 578)], 5, BROWN, 0.75)

    # Front paws.
    ellipse(cv, 428, 952, 72, 46, CREAM)
    ellipse(cv, 596, 952, 72, 46, CREAM)
    for px in (408, 448, 576, 616):
        seg(cv, px, 928, px, 962, 5, (220, 180, 140), 0.8)

    # Yarn ball by the right paw + loose string.
    circle(cv, 838, 928, 56, YARN)
    polyline(cv, [(792, 900), (830, 928), (872, 900)], 7, YARN_DARK, 0.8)
    polyline(cv, [(788, 948), (838, 922), (884, 950)], 7, YARN_DARK, 0.8)
    polyline(cv, [(800, 972), (850, 950), (886, 922)], 7, YARN_DARK, 0.8)
    polyline(cv, [(790, 940), (700, 958), (640, 940)], 6, YARN_DARK, 0.7)

    return cv


def write_png(path, w, h, px):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += px[y * stride:(y + 1) * stride]

    def chunk(typ, data):
        out = struct.pack(">I", len(data)) + typ + data
        out += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    cv = draw()
    size = write_png(out, W, H, cv.px)
    print(f"wrote {out} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
