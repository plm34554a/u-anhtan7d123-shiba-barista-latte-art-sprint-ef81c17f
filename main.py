#!/usr/bin/env python3
# Pure-stdlib PNG renderer: no Pillow, no network.
"""Shiba Barista Latte Art Sprint — one original picture, pure stdlib.

A focused Shiba Inu barista (Momo) pours a milk stream into a big ceramic
cup; the latte art forming on the surface is, of course, a tiny Shiba face.
Rendered with shape primitives on a 2x supersampled canvas, box-downscaled
to 1024x1024 and written as a PNG to /output/entry.png.
"""
import math, os, struct, zlib

W = H = 1024
SS = 2                      # supersample factor for anti-aliasing
CW, CH = W * SS, H * SS
buf = bytearray(CW * CH * 3)

def C(hexs):
    return tuple(int(hexs[i:i+2], 16) for i in (0, 2, 4))

# palette
CREAM   = C("fff3dd"); WALL_T = C("f9e7c8"); WALL_B = C("eecfa3")
WOOD    = C("8a5a36"); WOOD_D = C("6e4527"); WOOD_L = C("a87348")
ORANGE  = C("e08a3c"); ORANGE_D = C("c56f27"); ORANGE_L = C("f0a856")
FUR_CRM = C("fff1dc"); PINK = C("f2a7a0"); BLUSH = C("f6b48f")
TEAL    = C("1f7a72"); TEAL_D = C("155e57"); TEAL_L = C("2f9a8f")
RED     = C("c8402e"); RED_D = C("a83224")
INK     = C("3a2a20"); WHITE = C("ffffff")
STEEL   = C("cfd6da"); STEEL_D = C("98a4ab"); STEEL_L = C("eef2f4")
COFFEE  = C("7a4a26"); COFFEE_D = C("5d3719"); FOAM = C("f7e3c2")
GOLD    = C("e9b44c"); GREEN = C("5d8f5a")

def blend(x, y, col, a=1.0):
    if 0 <= x < CW and 0 <= y < CH:
        i = (y * CW + x) * 3
        if a >= 1.0:
            buf[i], buf[i+1], buf[i+2] = col
        else:
            buf[i]   = int(buf[i]   * (1-a) + col[0] * a)
            buf[i+1] = int(buf[i+1] * (1-a) + col[1] * a)
            buf[i+2] = int(buf[i+2] * (1-a) + col[2] * a)

def bbox(x0, y0, x1, y1):
    return (max(0, int(x0*SS)), max(0, int(y0*SS)),
            min(CW-1, int(x1*SS)+1), min(CH-1, int(y1*SS)+1))

def span(px0, px1, py, col, a=1.0):
    px0 = max(0, px0); px1 = min(CW-1, px1)
    if px1 < px0 or not (0 <= py < CH):
        return
    i = (py*CW + px0) * 3
    if a >= 1.0:
        buf[i:i+(px1-px0+1)*3] = bytes(col) * (px1-px0+1)
    else:
        for px in range(px0, px1+1):
            blend(px, py, col, a)

def ellipse(cx, cy, rx, ry, col, a=1.0, rot=0.0):
    if rot == 0.0:  # scanline fast path
        y0, y1 = max(0, int((cy-ry)*SS)), min(CH-1, int((cy+ry)*SS)+1)
        for py in range(y0, y1+1):
            v = (py/SS - cy) / ry
            if abs(v) >= 1.0:
                continue
            dx = rx * math.sqrt(1 - v*v)
            span(int((cx-dx)*SS), int((cx+dx)*SS), py, col, a)
        return
    r = max(rx, ry)
    x0, y0, x1, y1 = bbox(cx-r, cy-r, cx+r, cy+r)
    cs, sn = math.cos(rot), math.sin(rot)
    for py in range(y0, y1+1):
        for px in range(x0, x1+1):
            dx, dy = px/SS - cx, py/SS - cy
            u, v = dx*cs + dy*sn, -dx*sn + dy*cs
            if (u/rx)**2 + (v/ry)**2 <= 1.0:
                blend(px, py, col, a)

def circle(cx, cy, r, col, a=1.0):
    ellipse(cx, cy, r, r, col, a)

def poly(pts, col, a=1.0):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, y0, x1, y1 = bbox(min(xs), min(ys), max(xs), max(ys))
    n = len(pts)
    for py in range(y0, y1+1):
        y = py/SS + 0.001
        nodes = []
        for i in range(n):
            xa, ya = pts[i]; xb, yb = pts[(i+1) % n]
            if (ya <= y < yb) or (yb <= y < ya):
                nodes.append(xa + (y-ya) * (xb-xa) / (yb-ya))
        nodes.sort()
        for k in range(0, len(nodes)-1, 2):
            span(max(x0, int(nodes[k]*SS)), min(x1, int(nodes[k+1]*SS)), py, col, a)

def rrect(x, y, w, h, r, col, a=1.0):
    y0, y1 = max(0, int(y*SS)), min(CH-1, int((y+h)*SS)+1)
    for py in range(y0, y1+1):
        dy = py/SS
        qy = max(y+r-dy, 0, dy-(y+h-r))
        if qy > r:
            continue
        inset = r - math.sqrt(max(0.0, r*r - qy*qy)) if qy > 0 else 0.0
        span(int((x+inset)*SS), int((x+w-inset)*SS), py, col, a)

def capsule(xa, ya, xb, yb, r, col, a=1.0):
    x0, y0, x1, y1 = bbox(min(xa, xb)-r, min(ya, yb)-r, max(xa, xb)+r, max(ya, yb)+r)
    vx, vy = xb-xa, yb-ya; L2 = vx*vx + vy*vy or 1
    for py in range(y0, y1+1):
        for px in range(x0, x1+1):
            dx, dy = px/SS, py/SS
            t = max(0.0, min(1.0, ((dx-xa)*vx + (dy-ya)*vy) / L2))
            ex, ey = dx-(xa+t*vx), dy-(ya+t*vy)
            if ex*ex + ey*ey <= r*r:
                blend(px, py, col, a)

def bezier(pts, r, col, a=1.0, r_end=None):
    # cubic bezier, radius tapers r -> r_end
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = pts
    steps = 90
    for i in range(steps+1):
        t = i/steps; u = 1-t
        x = u**3*x0 + 3*u*u*t*x1 + 3*u*t*t*x2 + t**3*x3
        y = u**3*y0 + 3*u*u*t*y1 + 3*u*t*t*y2 + t**3*y3
        rr = r if r_end is None else r + (r_end-r)*t
        circle(x, y, rr, col, a)

def arc(cx, cy, rx, ry, a0, a1, r, col, alpha=1.0):
    steps = max(24, int(abs(a1-a0) * 40))
    for i in range(steps+1):
        t = a0 + (a1-a0) * i/steps
        circle(cx + rx*math.cos(t), cy + ry*math.sin(t), r, col, alpha)

def heart(cx, cy, s, col, a=1.0):
    circle(cx-0.42*s, cy-0.25*s, 0.46*s, col, a)
    circle(cx+0.42*s, cy-0.25*s, 0.46*s, col, a)
    poly([(cx-0.85*s, cy-0.05*s), (cx+0.85*s, cy-0.05*s), (cx, cy+0.95*s)], col, a)

# ---- tiny 5x7 bitmap font (only glyphs we use) ----
FONT = {
 'A':"01110 10001 10001 11111 10001 10001 10001",'B':"11110 10001 10001 11110 10001 10001 11110",
 'C':"01110 10001 10000 10000 10000 10001 01110",'D':"11100 10010 10001 10001 10001 10010 11100",
 'E':"11111 10000 10000 11110 10000 10000 11111",'F':"11111 10000 10000 11110 10000 10000 10000",
 'H':"10001 10001 10001 11111 10001 10001 10001",'I':"01110 00100 00100 00100 00100 00100 01110",
 'L':"10000 10000 10000 10000 10000 10000 11111",'M':"10001 11011 10101 10101 10001 10001 10001",
 'N':"10001 11001 10101 10011 10001 10001 10001",'O':"01110 10001 10001 10001 10001 10001 01110",
 'P':"11110 10001 10001 11110 10000 10000 10000",'R':"11110 10001 10001 11110 10100 10010 10001",
 'S':"01111 10000 10000 01110 00001 00001 11110",'T':"11111 00100 00100 00100 00100 00100 00100",
 'U':"10001 10001 10001 10001 10001 10001 01110",'W':"10001 10001 10001 10101 10101 11011 10001",'Y':"10001 10001 01010 00100 00100 00100 00100",
 '&':"01100 10010 10100 01000 10101 10010 01101",'=':"00000 00000 11111 00000 11111 00000 00000",
 ':':"00000 00100 00100 00000 00100 00100 00000",'!':"00100 00100 00100 00100 00100 00000 00100",
 ' ':"00000 00000 00000 00000 00000 00000 00000",'-':"00000 00000 00000 11111 00000 00000 00000",
}
def text(s, cx, cy, scale, col, a=1.0):
    w = len(s) * 6 * scale - scale
    x = cx - w/2
    for ch in s:
        rows = FONT.get(ch, FONT[' ']).split()
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == '1':
                    rrect(x+rx*scale, cy+ry*scale, scale*0.92, scale*0.92, scale*0.3, col, a)
        x += 6*scale

def paw(cx, cy, s, col, a=1.0):
    ellipse(cx, cy+0.25*s, 0.55*s, 0.42*s, col, a)
    for dx, dy in ((-0.62,-0.28), (-0.22,-0.5), (0.22,-0.5), (0.62,-0.28)):
        ellipse(cx+dx*s, cy+dy*s, 0.2*s, 0.27*s, col, a)

# ================= scene =================
# wall gradient
for py in range(CH):
    t = py/CH
    col = tuple(int(WALL_T[i]*(1-t) + WALL_B[i]*t) for i in range(3))
    row = bytes(col) * CW
    buf[py*CW*3:(py+1)*CW*3] = row
# wall stripes (subtle wallpaper)
for x in range(40, 1024, 92):
    rrect(x, 0, 26, 800, 4, C("f3d9ae"), 0.55)
# polka dots on wall
for gy in range(60, 760, 118):
    for gx in range(56 + (gy//118 % 2)*52, 1000, 118):
        circle(gx, gy, 7, C("eecfa3"), 0.8)

# window arch behind shiba (soft halo)
ellipse(420, 430, 300, 330, C("fbeed2"), 0.85)
ellipse(420, 430, 272, 302, C("fdf6e3"), 0.9)

# bunting across the top
cols = [RED, GOLD, TEAL_L, PINK, ORANGE_L]
for i in range(11):
    x = 30 + i*94
    sag = 26*math.sin(math.pi*i/10)
    poly([(x, 6+sag), (x+64, 10+26*math.sin(math.pi*(i+0.7)/10)), (x+32, 66+sag)], cols[i % 5])
capsule(0, 4, 512, 34, 3, WOOD_D); capsule(512, 34, 1024, 4, 3, WOOD_D)

# hanging lamps
for lx in (118, 906):
    capsule(lx, 0, lx, 96, 4, INK)
    poly([(lx-52, 150), (lx+52, 150), (lx+24, 96), (lx-24, 96)], TEAL_D)
    ellipse(lx, 152, 52, 12, TEAL)
    circle(lx, 166, 17, C("ffd98a"))
    circle(lx, 166, 46, C("ffd98a"), 0.22)

# cafe sign
rrect(252, 46, 520, 92, 20, WOOD_D)
rrect(264, 58, 496, 68, 14, WOOD)
text("PAWS & POUR", 512, 74, 5.8, CREAM)
paw(300, 92, 18, GOLD); paw(724, 92, 18, GOLD)

# menu board (right)
rrect(792, 196, 196, 196, 14, WOOD_D)
rrect(804, 208, 172, 172, 10, C("33413c"))
text("TODAY", 890, 222, 4.6, GOLD)
text("SHIBA", 890, 262, 4.6, CREAM)
text("LATTE", 890, 296, 4.6, CREAM)
heart(890, 348, 20, PINK)

# shelf with cups (left)
rrect(36, 330, 196, 16, 6, WOOD)
for i, cc in enumerate([RED, TEAL_L, GOLD]):
    x = 62 + i*62
    rrect(x, 292, 44, 40, 7, cc)
    arc(x+50, 312, 13, 13, -1.2, 1.2, 5, cc)
    ellipse(x+22, 294, 20, 6, COFFEE)
# little plant on shelf
rrect(196, 300, 34, 32, 6, C("b56545"))
for ang in (-0.9, -0.45, 0, 0.45, 0.9):
    ellipse(213+26*math.sin(ang), 282-16*math.cos(ang), 9, 22, GREEN, rot=ang)

# ---------- SHIBA ----------
# tail curl peeking left of body
arc(196, 700, 62, 78, 2.6, 6.4, 34, ORANGE)
arc(210, 692, 40, 54, 3.4, 5.8, 22, FUR_CRM)
# body / torso
ellipse(420, 760, 215, 190, ORANGE)
ellipse(420, 790, 150, 150, FUR_CRM)
# ears (behind head)
poly([(252, 330), (286, 128), (404, 238)], ORANGE_D)
poly([(486, 238), (600, 118), (612, 340)], ORANGE_D)
poly([(278, 300), (300, 176), (372, 244)], PINK)
poly([(514, 244), (584, 168), (590, 306)], PINK)
# head
ellipse(424, 402, 212, 196, ORANGE)
ellipse(424, 402, 212, 196, ORANGE_L, 0.0)
# cheek fluff tufts
for sx, sgn in ((222, -1), (626, 1)):
    poly([(sx, 420), (sx+sgn*46, 470), (sx, 500)], ORANGE)
    poly([(sx, 500), (sx+sgn*38, 540), (sx+6, 566)], ORANGE)
# cream face mask
ellipse(424, 478, 168, 128, FUR_CRM)
ellipse(424, 330, 92, 96, FUR_CRM, 0.55)
# forehead blaze
poly([(398, 232), (450, 232), (438, 356), (410, 356)], FUR_CRM, 0.85)
# barista cap (tilted, between the ears)
ellipse(424, 238, 150, 62, TEAL, rot=-0.06)
rrect(300, 196, 248, 58, 26, TEAL)
rrect(300, 196, 248, 20, 10, TEAL_L)
ellipse(424, 262, 168, 30, TEAL_D, rot=-0.04)   # brim
paw(424, 222, 17, CREAM)
# determined eyebrows (angled down toward centre = focus!)
capsule(292, 352, 372, 372, 11, ORANGE_D)
capsule(556, 352, 476, 372, 11, ORANGE_D)
# eyes looking down-right at the cup, half-lidded with concentration
for ex in (336, 512):
    ellipse(ex, 410, 34, 38, WHITE)
    ellipse(ex+12, 426, 21, 25, INK)
    circle(ex+19, 417, 7, WHITE)
    arc(ex, 402, 36, 34, math.pi*1.08, math.pi*1.92, 9, ORANGE_D)  # lid line
# blush
ellipse(292, 492, 40, 22, BLUSH, 0.75)
ellipse(556, 492, 40, 22, BLUSH, 0.75)
# muzzle + nose
ellipse(424, 512, 88, 62, WHITE)
ellipse(424, 488, 36, 26, INK)
ellipse(412, 480, 12, 7, C("6b5546"))
capsule(424, 512, 424, 532, 5, INK)
arc(402, 528, 22, 16, 0.15*math.pi, 0.95*math.pi, 5, INK)
arc(446, 528, 22, 16, 0.05*math.pi, 0.85*math.pi, 5, INK)
# tongue tip of concentration, poking out the side
ellipse(486, 548, 20, 30, PINK, rot=0.5)
capsule(478, 530, 494, 562, 3, C("dd7f78"))
# sweat drop of effort
poly([(640, 330), (618, 376), (662, 376)], C("8fd0e8"))
circle(640, 378, 22, C("8fd0e8"))
circle(632, 372, 6, WHITE, 0.8)

# neckerchief
poly([(330, 578), (518, 578), (424, 688)], RED)
poly([(330, 578), (518, 578), (424, 640)], RED_D, 0.55)
circle(424, 592, 20, GOLD)
paw(424, 592, 11, RED_D)
# apron
poly([(306, 640), (542, 640), (576, 880), (272, 880)], TEAL)
poly([(306, 640), (360, 640), (340, 880), (272, 880)], TEAL_D, 0.6)
capsule(322, 640, 356, 566, 13, TEAL_D)   # straps
capsule(526, 640, 492, 566, 13, TEAL_D)
rrect(356, 708, 136, 88, 14, TEAL_D)      # pocket
rrect(356, 708, 136, 18, 8, TEAL_L)
paw(424, 756, 28, CREAM)
# name tag
rrect(368, 660, 96, 40, 10, CREAM)
text("MOMO", 416, 670, 3.2, TEAL_D)
# spoon + beans in pocket
capsule(478, 716, 494, 672, 6, STEEL_D); ellipse(496, 664, 13, 18, STEEL)

# left arm resting toward counter
capsule(300, 700, 196, 806, 44, ORANGE)
ellipse(188, 816, 52, 34, FUR_CRM)
for i in range(3):
    capsule(156+i*30, 838, 156+i*30, 852, 4, ORANGE_D)

# right arm reaching out holding the pitcher
capsule(540, 690, 668, 614, 42, ORANGE)
ellipse(676, 608, 46, 36, FUR_CRM, rot=-0.4)

# ---------- counter ----------
rrect(0, 826, 1024, 198, 0, WOOD)
rrect(0, 806, 1024, 34, 10, WOOD_L)
rrect(0, 806, 1024, 10, 5, C("c08b58"))
for x in range(64, 1024, 128):
    capsule(x, 852, x, 1010, 4, WOOD_D, 0.7)
capsule(0, 930, 1024, 930, 4, WOOD_D, 0.6)

# tip jar of treats (left foreground)
rrect(52, 700, 104, 112, 16, C("dceef2"), 0.85)
rrect(52, 700, 104, 112, 16, C("ffffff"), 0.25)
for bx, by in ((82, 776), (112, 788), (96, 752), (128, 762), (76, 742)):
    ellipse(bx, by, 15, 11, C("b07a45"), rot=0.6)
    capsule(bx-8, by-6, bx+8, by+6, 2.5, C("8a5a30"))
rrect(46, 684, 116, 22, 9, GOLD)
rrect(62, 716, 84, 44, 8, CREAM, 0.92)
text("TIPS =", 104, 722, 2.4, WOOD_D)
text("TREATS", 104, 740, 2.4, RED_D)

# croissant plate (mid-left)
ellipse(268, 856, 96, 26, WHITE)
ellipse(268, 850, 78, 20, C("e8e2d4"))
for i, (dx, s) in enumerate(((-52, 30), (-26, 40), (0, 46), (26, 40), (52, 30))):
    ellipse(268+dx, 830-6*math.cos(dx/40), s*0.62, s*0.5, C("d99a4e") if i % 2 else C("c9853c"), rot=dx/90)

# ---------- pitcher + pour ----------
# handle behind paw
arc(664, 584, 40, 48, math.pi*0.55, math.pi*1.5, 11, STEEL_D)
# jug body, tilted toward cup
poly([(640, 540), (762, 574), (742, 700), (648, 672)], STEEL)
poly([(640, 540), (682, 550), (676, 678), (648, 672)], STEEL_L)
poly([(726, 564), (762, 574), (742, 700), (716, 692)], STEEL_D, 0.75)
# spout lip + milk surface
poly([(742, 552), (812, 596), (752, 614)], STEEL_D)
poly([(752, 566), (800, 596), (756, 604)], STEEL)
ellipse(700, 556, 62, 18, FOAM, rot=0.24)
ellipse(700, 556, 62, 18, WHITE, 0.35, rot=0.24)
# paw gripping over the jug
ellipse(662, 614, 40, 32, FUR_CRM, rot=-0.4)
for i in range(3):
    capsule(640+i*22, 632, 636+i*22, 648, 4, ORANGE_D)
# milk stream: graceful arc into the cup
bezier([(806, 600), (802, 664), (772, 706), (752, 740)], 12, C("d9b98a"), r_end=7)
bezier([(806, 600), (802, 664), (772, 706), (752, 740)], 7, WHITE, r_end=4)
circle(752, 744, 13, FOAM, 0.95)
circle(734, 738, 6, FOAM, 0.9); circle(770, 736, 5, FOAM, 0.9)

# ---------- the cup ----------
# saucer
ellipse(758, 900, 196, 40, TEAL_D)
ellipse(758, 892, 196, 40, WHITE)
ellipse(758, 890, 140, 28, C("e8e2d4"))
# handle
arc(918, 812, 52, 58, -1.25, 1.25, 17, WHITE)
arc(918, 812, 52, 58, -1.25, 1.25, 17, C("e2d9c8"), 0.0)
# cup body
poly([(606, 748), (910, 748), (884, 884), (632, 884)], WHITE)
poly([(606, 748), (660, 748), (656, 884), (632, 884)], C("f2ead9"))
poly([(852, 748), (910, 748), (884, 884), (848, 884)], C("e2d9c8"))
# teal band + paw print on cup
poly([(618, 820), (898, 820), (890, 862), (626, 862)], TEAL)
paw(758, 842, 26, CREAM)
# coffee surface
ellipse(758, 748, 152, 46, COFFEE_D)
ellipse(758, 746, 144, 42, COFFEE)
ellipse(700, 736, 60, 16, C("96683c"), 0.7)
# latte art: a tiny Shiba face in foam, ringed by a heart-ish rosetta
heart(758, 750, 40, FOAM)
poly([(722, 730), (728, 708), (746, 724)], FOAM)   # ears
poly([(770, 724), (788, 708), (794, 730)], FOAM)
circle(740, 744, 5.5, COFFEE_D); circle(776, 744, 5.5, COFFEE_D)  # eyes
ellipse(758, 758, 8, 6, COFFEE_D)                              # nose
for ang in (2.6, 2.95, 3.3, 3.65, 4.0, 5.5, 5.85, 6.2):       # foam dots
    circle(758+118*math.cos(ang), 746+32*math.sin(ang), 6, FOAM, 0.9)

# steam curls
for sx, ph in ((858, 2.8),):
    pts = [(sx+14*math.sin(ph+t*2.6), 706-t*92) for t in
           [i/26 for i in range(27)]]
    for i in range(len(pts)-1):
        capsule(pts[i][0], pts[i][1], pts[i+1][0], pts[i+1][1], 5.5, WHITE, 0.5)

# coffee beans scattered on counter
for bx, by, rot in ((540, 872, 0.5), (578, 892, 1.2), (508, 898, 0.2), (952, 872, 0.9)):
    ellipse(bx, by, 17, 12, COFFEE_D, rot=rot)
    capsule(bx-11*math.cos(rot), by-11*math.sin(rot),
            bx+11*math.cos(rot), by+11*math.sin(rot), 3, C("3f2712"))

# sparkles of a job well done
def sparkle(cx, cy, s, col=GOLD):
    poly([(cx, cy-s), (cx+s*0.24, cy-s*0.24), (cx+s, cy), (cx+s*0.24, cy+s*0.24),
          (cx, cy+s), (cx-s*0.24, cy+s*0.24), (cx-s, cy), (cx-s*0.24, cy-s*0.24)], col)
for sx, sy, s in ((636, 300, 26), (884, 452, 20), (150, 470, 18), (958, 640, 16), (560, 150, 15)):
    sparkle(sx, sy, s)
heart(636, 380, 15, PINK)
heart(172, 560, 13, RED)

# ================= downscale + PNG =================
def downscale():
    out = bytearray(W*H*3)
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            for dy in range(SS):
                base = ((y*SS+dy)*CW + x*SS) * 3
                for dx in range(SS):
                    i = base + dx*3
                    r += buf[i]; g += buf[i+1]; b += buf[i+2]
            o = (y*W+x)*3; n = SS*SS
            r, g, b = r//n, g//n, b//n
            dx, dy = x/W-0.5, y/H-0.5
            d = dx*dx + dy*dy
            if d > 0.30:  # soft vignette
                a = min(0.20, (d-0.30)*0.55)
                r = int(r*(1-a) + 93*a); g = int(g*(1-a) + 58*a); b = int(b*(1-a) + 30*a)
            out[o], out[o+1], out[o+2] = r, g, b
    return out

def write_png(path, px):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += px[y*W*3:(y+1)*W*3]
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag+data) & 0xffffffff)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

if __name__ == "__main__":
    os.makedirs("/output", exist_ok=True)
    size = write_png("/output/entry.png", downscale())
    print(f"wrote /output/entry.png {W}x{H} {size} bytes")
