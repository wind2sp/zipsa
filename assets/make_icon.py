"""Zipsa app icon:  python make_icon.py

Symbol: a zip case seen slightly from above. The lid carries the zipper (= compression),
the case is the container that keeps files together. Green tile, cream case, ink slider.
The word "zipsa", cut from matte brass as one piece (letters joined by a thin bar), is fixed level at the
centre of the front panel (128px and up; 64px and below have none).
LETTERS = "emblem" / "horizontal" / None give the flat emblem / hanging word / plate tag.
Three levels of detail: large (128px+: teeth, stitches, bevels), mid (48-64px: tape only, no teeth),
small (40px and below: tile fills the frame, zipper is one bar plus a big pull tab).
Everything is drawn at 4096px from Bezier polygons and reduced with LANCZOS.
Output (next to this file): app.ico (16-256px), app.png (256), app_small.png (32), app_1024.png, icon_preview.png
"""
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

S = 1024
K = 4
N = S * K


def new():
    return Image.new("RGBA", (N, N), (0, 0, 0, 0))


def finish(im):
    return im.resize((S, S), Image.LANCZOS)


# ---------- geometry ----------
def bez3(p0, p1, p2, p3, n=40):
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def bez2(p0, p1, p2, n=30):
    out = []
    for i in range(1, n + 1):
        t = i / n
        u = 1 - t
        out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return out


def path(cmds):
    """cmds: ('M',p) ('L',p) ('Q',c,p) ('C',c1,c2,p)"""
    pts, cur = [], None
    for c in cmds:
        if c[0] in "ML":
            cur = c[1]
            pts.append(cur)
        elif c[0] == "Q":
            pts += bez2(cur, c[1], c[2])
            cur = c[2]
        elif c[0] == "C":
            pts += bez3(cur, c[1], c[2], c[3])
            cur = c[3]
    return pts


def squircle(cx, cy, hw, hh, n=5.0, steps=720):
    pts = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        c, s = math.cos(a), math.sin(a)
        pts.append((cx + hw * math.copysign(abs(c) ** (2 / n), c),
                    cy + hh * math.copysign(abs(s) ** (2 / n), s)))
    return pts


def rrect(x0, y0, x1, y1, r, steps=12):
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(steps + 1):
            a = math.radians(a0 + 90 * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def ellipse(cx, cy, rx, ry, steps=180):
    return [(cx + rx * math.cos(2 * math.pi * i / steps), cy + ry * math.sin(2 * math.pi * i / steps))
            for i in range(steps)]


def rotate(pts, ang_deg, ox, oy):
    a = math.radians(ang_deg)
    c, s = math.cos(a), math.sin(a)
    return [(ox + (x - ox) * c - (y - oy) * s, oy + (x - ox) * s + (y - oy) * c) for x, y in pts]


def offset(pts, dx, dy):
    return [(x + dx, y + dy) for x, y in pts]


# ---------- painting ----------
def _bbox(pts, pad=0):
    xs = [x * K for x, _ in pts]
    ys = [y * K for _, y in pts]
    x0 = max(0, int(min(xs) - pad) - 2)
    y0 = max(0, int(min(ys) - pad) - 2)
    x1 = min(N, int(max(xs) + pad) + 3)
    y1 = min(N, int(max(ys) + pad) + 3)
    return x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)


def mask(pts):
    m = Image.new("L", (N, N), 0)
    ImageDraw.Draw(m).polygon([(x * K, y * K) for x, y in pts], fill=255)
    return m


def _comp(base, m, box, color, clip):
    if clip is not None:
        m = ImageChops.multiply(m, clip.crop(box))
    if len(color) == 4 and color[3] != 255:
        m = m.point(lambda v: v * color[3] // 255)
    layer = Image.new("RGBA", m.size, tuple(color[:3]) + (0,))
    layer.putalpha(m)
    base.alpha_composite(layer, (box[0], box[1]))


def paint(base, m, color, clip=None):
    _comp(base, m, (0, 0, N, N), color, clip)


def fill(base, pts, color, clip=None):
    box = _bbox(pts)
    m = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
    ImageDraw.Draw(m).polygon([(x * K - box[0], y * K - box[1]) for x, y in pts], fill=255)
    _comp(base, m, box, color, clip)


def fill_grad(base, pts, c_top, c_bot, y0, y1, clip=None):
    m = mask(pts)
    if clip is not None:
        m = ImageChops.multiply(m, clip)
    col = Image.new("RGBA", (1, N))
    for y in range(N):
        t = min(1, max(0, (y / K - y0) / (y1 - y0)))
        col.putpixel((0, y), tuple(int(round(c_top[i] + (c_bot[i] - c_top[i]) * t)) for i in range(3)) + (255,))
    layer = col.resize((N, N))
    layer.putalpha(m)
    base.alpha_composite(layer)


def shadow(base, pts, color, blur, clip=None):
    box = _bbox(pts, pad=blur * K * 3)
    m = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
    ImageDraw.Draw(m).polygon([(x * K - box[0], y * K - box[1]) for x, y in pts], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(blur * K))
    _comp(base, m, box, color, clip)


def strokes(base, segs, width, color, clip=None):
    """segs: list of point lists (each an open polyline)."""
    allp = [p for s in segs for p in s]
    box = _bbox(allp, pad=width * K)
    m = Image.new("L", (box[2] - box[0], box[3] - box[1]), 0)
    d = ImageDraw.Draw(m)
    r = width * K / 2
    for s in segs:
        p = [(x * K - box[0], y * K - box[1]) for x, y in s]
        d.line(p, fill=255, width=int(width * K), joint="curve")
        for x, y in (p[0], p[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    _comp(base, m, box, color, clip)


def stroke(base, pts, width, color, closed=False, clip=None):
    if closed:
        pts = list(pts) + [pts[0]]
    strokes(base, [pts], width, color, clip)


def mask_union(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = ImageChops.lighter(out, m)
    return out


def mask_sub(a, b):
    return ImageChops.subtract(a, b)


def rect_mask(x0, y0, x1, y1):
    return mask([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


# =====================================================================
# Zipsa icon: a zip case seen slightly from above (lid + front face).
# =====================================================================
HERE = Path(__file__).resolve().parent
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

G_TOP, G_BOT = (54, 118, 88), (40, 94, 69)   # tile: #367658 -> #285E45 (base #2F6B4F)
G_DEEP = (27, 66, 48)                        # zipper tape #1B4230
LID = (248, 244, 233)                        # #F8F4E9
FRONT = (238, 232, 217)                      # #EEE8D9
CREAM_2 = (225, 217, 196)                    # #E1D9C4 stitches, teeth, soft shade
CREAM_3 = (203, 194, 170)                    # #CBC2AA bottom rim, seam
STITCH = (214, 205, 182)                     # #D6CDB6
INK = (30, 35, 32)                           # #1E2320 slider, pull tab
INK_2 = (62, 70, 65)                         # #3E4641 bevel on slider and tab
SHADOW = (12, 38, 26, 120)

# matte metal for the name tag: face / side (thickness) / ring / engraved letters / light lip under letters
METALS = {
    "nickel": dict(face=(170, 174, 169), side=(124, 129, 125), ring=(142, 147, 143),
                   engrave=(116, 121, 117), lip=(204, 207, 201)),
    "brass": dict(face=(186, 154, 96), side=(140, 111, 60), ring=(160, 129, 74),
                  engrave=(130, 101, 54), lip=(216, 190, 136)),
}
METAL = "brass"
LETTERS = "centered"                          # "centered" (cut-metal word fixed on the front), "emblem", "horizontal"/"vertical" (hanging), None
MID_TAG = False                               # 48-64px: plate without letters, or nothing
TAG_TEXT = "zipsa"
FONT_FILES = (r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\bahnschrift.ttf", "arialbd.ttf")


def _even(pts, step):
    out, acc = [pts[0]], 0.0
    for p, q in zip(pts, pts[1:]):
        seg = math.dist(p, q)
        while acc + seg >= step:
            t = (step - acc) / seg
            p = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
            out.append(p)
            seg = math.dist(p, q)
            acc = 0.0
        acc += seg
    return out


def draw(level, metal=METAL, mid_tag=False, tag_text=True, letters=LETTERS):
    """level: 'large' (128px+), 'mid' (48-64px), 'small' (40px and below)."""
    im = new()
    small = level == "small"
    if small:
        tile = squircle(512, 512, 490, 490, 4.6)
        sc, dy = 1.24, 18
    else:
        tile = squircle(512, 512, 440, 440, 5.0)
        sc, dy = (1.08, -6) if level == "large" else (1.16, -8)
    fill_grad(im, tile, G_TOP, G_BOT, 72, 952)
    clip = mask(tile)

    def T(pts):
        return [(512 + (x - 512) * sc, 560 + (y - 560) * sc + dy) for x, y in pts]

    lid = T(rrect(230, 312, 794, 450, 52))
    front = T(path([("M", (258, 400)), ("L", (766, 400)), ("Q", (802, 400), (803, 436)),
                    ("L", (808, 676)), ("C", (810, 768), (770, 800), (690, 800)),
                    ("L", (334, 800)), ("C", (254, 800), (214, 768), (216, 676)),
                    ("L", (221, 436)), ("Q", (222, 400), (258, 400))]))

    # cast shadow on the tile, bottom rim, front face, lid
    shadow(im, T(ellipse(512, 812, 300, 24)), SHADOW, 14, clip)
    fill(im, offset(front, 0, 26 * sc), CREAM_3)
    fill(im, lid, LID)
    fill(im, front, FRONT)
    m_front = mask(front)
    if not small:
        # soft lower belly: the front turns away from the light near the bottom
        belly = mask_sub(m_front, mask(offset(front, 0, -30)))
        paint(im, belly, CREAM_2 + (255,))
        # shadow of the lid lip on the front face
        fill(im, T(rrect(200, 380, 824, 418, 10)), CREAM_2 + (150,), m_front)

    if small:
        fill(im, T(rrect(258, 326, 766, 394, 34)), INK)              # zipper as one bar
        fill(im, T(rrect(548, 312, 660, 412, 28)), INK)              # slider
        fill(im, T(rrect(562, 380, 646, 630, 42)), INK)              # pull tab
        fill(im, T(rrect(589, 520, 619, 598, 15)), FRONT)            # hole
        return finish(im)

    # seam between lid and front
    strokes(im, [T([(236, 402), (788, 402)])], 4, CREAM_3 + (255,))
    if level == "large":
        st = T(path([("M", (258, 448)), ("L", (766, 448)), ("L", (770, 676)),
                     ("C", (772, 740), (742, 762), (686, 762)), ("L", (338, 762)),
                     ("C", (282, 762), (252, 740), (254, 676)), ("L", (258, 448))]))
        ev = _even(st, 10.0)
        strokes(im, [[ev[k], ev[k + 1]] for k in range(0, len(ev) - 1, 3)], 5, STITCH + (255,))

    # zipper on the lid: meshed (closed) left of the slider, opening to the right of it
    yc, sx, xe = 356, (530 if (letters == "horizontal" and metal) else 584 if letters in ("emblem", "centered") else 562), 760
    gmax = 12
    zclip = mask(T(rrect(264, 300, xe, 412, 24)))

    def g(x):
        return 0 if (x <= sx or level != "large") else gmax * ((x - sx) / (xe - sx)) ** 1.2

    xs = [sx + (xe - sx) * k / 40 for k in range(41)]
    fill(im, T(rrect(264, yc - 20, sx + 10, yc + 20, 20)), G_DEEP)
    fill(im, T([(x, yc - 20 - g(x)) for x in xs] + [(x, yc + 20 + g(x)) for x in reversed(xs)]), G_DEEP, zclip)
    fill(im, T([(x, yc - g(x)) for x in xs] + [(x, yc + g(x)) for x in reversed(xs)]), (16, 38, 28), zclip)
    if level == "large":
        tw, th, step, off = 13, 28, 18, 6
    else:
        tw, th, step, off = 22, 34, 34, 0
    x, i = 284, 0
    while level == "large" and x + tw <= xe - 18:
        d = (-off if i % 2 == 0 else off)
        cx = x + tw / 2
        if cx < sx:
            y0, y1 = yc + d - th / 2, yc + d + th / 2
        elif i % 2 == 0:              # upper row, pulled up with its tape
            y1 = yc - g(cx) + (off if off else 2)
            y0 = y1 - th + (off if off else 6)
        else:                         # lower row
            y0 = yc + g(cx) - (off if off else 2)
            y1 = y0 + th - (off if off else 6)
        fill(im, T(rrect(x, y0, x + tw, y1, tw * 0.32)), CREAM_2)
        x += step
        i += 1
    slider = path([("M", (sx - 38, yc - 28)), ("L", (sx + 38, yc - 28)), ("Q", (sx + 49, yc - 28), (sx + 45, yc - 16)),
                   ("L", (sx + 32, yc + 24)), ("Q", (sx + 28, yc + 36), (sx + 15, yc + 36)),
                   ("L", (sx - 15, yc + 36)), ("Q", (sx - 28, yc + 36), (sx - 32, yc + 24)),
                   ("L", (sx - 45, yc - 16)), ("Q", (sx - 49, yc - 28), (sx - 38, yc - 28))])
    fill(im, T(slider), INK)
    ang = -5
    piv = (sx, yc + 20)
    fixed = metal is not None and letters in ("emblem", "centered") and level == "large"
    if fixed and tag_text:
        (add_emblem if letters == "emblem" else add_centered)(im, T, sc, METALS[metal], m_front)
    tagged = metal is not None and letters not in ("emblem", "centered") and (level == "large" or mid_tag)
    hw = 25 if level == "large" else 34
    if tagged and letters:
        tab_end, hole = yc + 128, (yc + 80, yc + 114)
    elif tagged:
        tab_end, hole = yc + 162, (yc + 112, yc + 146)
    else:
        tab_end, hole = yc + 204, (yc + 118, yc + 182)
    tab = rotate(rrect(sx - hw, yc + 12, sx + hw, tab_end, hw), ang, *piv)
    fill(im, T(offset(tab, 7, 9)), CREAM_3 + (150,), m_front)       # flat shadow of the tab
    fill(im, T(tab), INK)
    if level == "large":
        fill(im, T(rrect(sx - 24, yc - 18, sx + 24, yc - 9, 4.5)), INK_2)     # slider top plate
        inner = rotate(rrect(sx - 15, yc + 40, sx + 15, tab_end - 12, 15), ang, *piv)
        fill(im, T(inner), INK_2)
        fill(im, T(rotate(rrect(sx - 10, yc + 46, sx + 10, tab_end - 18, 10), ang, *piv)), INK)
    hh = 9 if level == "large" else 13
    hole_pts = rotate(rrect(sx - hh, hole[0], sx + hh, hole[1], hh), ang, *piv)
    fill(im, T(hole_pts), FRONT)
    if tagged and letters:
        if tag_text:
            add_letters(im, T, sc, sx, hole[1] - 8, ang, piv, METALS[metal], m_front, letters)
    elif tagged:
        add_tag(im, T, sc, sx, hole[1] - 8, ang, piv, METALS[metal], m_front, level == "large" and tag_text, mid=level != "large")
    return finish(im)


def _font(px):
    for f in FONT_FILES:
        try:
            return ImageFont.truetype(f, px)
        except OSError:
            continue
    return ImageFont.load_default(px)


def add_tag(im, T, sc, sx, ring_y, ang, piv, M, m_front, text, mid=False):
    """Split ring through the pull-tab hole, and a pill-shaped matte metal plate hanging from it."""
    rx, ry = rotate([(sx, ring_y)], ang, *piv)[0]          # ring centre follows the tab
    rr = 17 if not mid else 22                              # ring radius
    rw = 7.5 if not mid else 10                             # ring wire
    tang = ang * 0.45                                       # gravity: the plate hangs a little straighter
    w, L = (80, 214) if not mid else (92, 150)
    top = ry + rr - 6                                        # plate top sits inside the ring
    plate = rotate(rrect(rx - w / 2, top, rx + w / 2, top + L, w / 2), tang, rx, ry)
    hole_c = rotate([(rx, top + w / 2 - 6)], tang, rx, ry)[0]
    # shadows on the pouch, plate thickness, plate face
    fill(im, T(offset(plate, 8, 10)), CREAM_3 + (150,), m_front)
    fill(im, T(offset(plate, 2.5, 4)), M["side"])
    fill(im, T(plate), M["face"])
    # punched hole for the ring
    fill(im, T(ellipse(hole_c[0], hole_c[1], 9.5, 9.5, 48)), M["side"])
    fill(im, T(ellipse(hole_c[0] + 1, hole_c[1] + 1.5, 7, 7, 48)), INK)
    # ring: an ellipse seen slightly from the side, passing through the tab hole and the plate hole
    ring = ellipse(rx + 1, (ry + hole_c[1]) / 2 - 2, rr * 0.62, (hole_c[1] - ry) / 2 + rr * 0.55, 90)
    strokes(im, [T(ring + [ring[0]])], rw * 1.0, M["side"])
    strokes(im, [T(offset(ring, -0.8, -1.2) + [offset(ring, -0.8, -1.2)[0]])], rw * 0.62, M["ring"])
    if not text:
        return
    # engraved name, rotated along the plate's long axis, reading top to bottom
    px = int(52 * sc * K)
    f = _font(px)
    bb = f.getbbox(TAG_TEXT)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pad = 8 * K

    def text_layer(color):
        t = Image.new("L", (tw + 2 * pad, th + 2 * pad), 0)
        ImageDraw.Draw(t).text((pad - bb[0], pad - bb[1]), TAG_TEXT, font=f, fill=255)
        t = t.rotate(-90 - tang, resample=Image.BICUBIC, expand=True)
        return t

    t = text_layer(None)
    # centre of the lettering: below the punched hole, centred in the rest of the plate
    cx, cy = rotate([(rx, top + w * 0.72 + (L - w * 0.72) / 2)], tang, rx, ry)[0]
    (Cx, Cy), = T([(cx, cy)])
    ox, oy = int(Cx * K - t.width / 2), int(Cy * K - t.height / 2)
    for (dx, dy), col in (((0, 1.6), M["lip"]), ((0, 0), M["engrave"])):
        m = Image.new("L", (N, N), 0)
        m.paste(t, (ox + int(dx * K), oy + int(dy * K)))
        paint(im, m, col, mask(T(plate)))


def word_mask(px, mode):
    """Cut-metal lettering 'zipsa' as one connected piece with an eyelet. Returns (L mask, eyelet centre, hole r)."""
    f = _font(px)
    track = -0.01 * px
    xh = -f.getbbox("x", anchor="ls")[1]
    widths = [f.getlength(ch) for ch in TAG_TEXT]
    W = sum(widths) + track * (len(TAG_TEXT) - 1)
    pad = int(px * 0.6)
    base = pad + int(px * 0.95)
    img = Image.new("L", (int(W) + 2 * pad, base + int(px * 0.4) + pad), 0)
    d = ImageDraw.Draw(img)
    x = pad
    for ch, w in zip(TAG_TEXT, widths):
        d.text((x, base), ch, font=f, fill=255, anchor="ls")
        x += w + track
    # thin joining bar along the baseline so the letters hang as one piece
    bh = 0.06 * px
    d.rectangle([pad + 0.12 * px, base - bh, pad + W - 0.12 * px, base], fill=255)
    er, hr = 0.15 * px, 0.068 * px
    if mode == "vertical":
        ec = (pad - er * 0.55, base - xh / 2)
    else:
        ec = (pad + W * 0.5, base - xh - er * 1.05)
    if mode != "centered":
        d.ellipse([ec[0] - er, ec[1] - er, ec[0] + er, ec[1] + er], fill=255)
    if mode == "horizontal":                       # short neck down to the letters
        d.rectangle([ec[0] - er * 0.45, ec[1], ec[0] + er * 0.45, base - xh + 0.05 * px], fill=255)
    # heavier stroke, then soften the corners like cut and tumbled metal
    if mode == "centered":
        # same weight as the square dilation, but round: blur then a soft ramp keeps edges smooth
        img = img.filter(ImageFilter.GaussianBlur(px * 0.016)).point(lambda v: max(0, min(255, (v - 58) * 3)))
    else:
        k = max(3, int(px * 0.012) | 1)
        img = img.filter(ImageFilter.MaxFilter(k))
        img = img.filter(ImageFilter.GaussianBlur(px * 0.014)).point(lambda v: 255 if v > 118 else 0)
        img = img.filter(ImageFilter.GaussianBlur(1.2))
    if mode == "centered":
        return img, (pad + W * 0.5, base - xh / 2), er
    hole = Image.new("L", img.size, 0)
    ImageDraw.Draw(hole).ellipse([ec[0] - hr, ec[1] - hr, ec[0] + hr, ec[1] + hr], fill=255)
    img = ImageChops.subtract(img, hole)
    return img, ec, er


def add_letters(im, T, sc, sx, ring_y, ang, piv, M, m_front, mode):
    """'zipsa' cut from matte brass, hanging from the pull tab on a small ring."""
    rx, ry = rotate([(sx, ring_y)], ang, *piv)[0]
    if mode == "vertical":
        px_u, tang, drop = 118, ang * 0.45, 38
        rot = -90 - tang
    else:
        px_u, tang, drop = 150, 0.0, 36
        rot = -1.0
    m0, ec, er = word_mask(int(px_u * sc * K), mode)
    # put the eyelet at the image centre so rotation keeps it in place
    R = int(max(math.hypot(max(ec[0], m0.width - ec[0]), max(ec[1], m0.height - ec[1])), 1)) + 4
    big = Image.new("L", (2 * R, 2 * R), 0)
    big.paste(m0, (int(R - ec[0]), int(R - ec[1])))
    big = big.rotate(rot, resample=Image.BICUBIC)
    ex, ey = rotate([(rx, ry + drop)], tang, rx, ry)[0]          # eyelet centre (1024 units)
    (Ex, Ey), = T([(ex, ey)])

    def place(dx=0.0, dy=0.0):
        m = Image.new("L", (N, N), 0)
        m.paste(big, (int(Ex * K - R + dx * K), int(Ey * K - R + dy * K)))
        return m

    face = place()
    # flat shadow on the pouch, a little away from the letters, edge softened slightly
    sh = place(9, 12).filter(ImageFilter.GaussianBlur(1.6 * K))
    paint(im, sh, CREAM_3 + (170,), m_front)
    # side thickness: a solid extrusion toward the lower right
    for t in (1.0, 2.0, 3.0, 4.0):
        paint(im, place(t * 0.7, t * 1.1), M["side"] + (255,))
    paint(im, face, M["face"] + (255,))
    # faint matte grain, hardly visible
    import random
    rnd = random.Random(7)
    g = Image.new("L", (N // 8, N // 8))
    g.putdata([rnd.randint(0, 255) for _ in range(g.width * g.height)])
    g = g.resize((N, N), Image.BICUBIC).filter(ImageFilter.GaussianBlur(K * 0.6))
    grain_dark = ImageChops.multiply(face, g.point(lambda v: 7 if v < 110 else 0))
    grain_lite = ImageChops.multiply(face, g.point(lambda v: 6 if v > 150 else 0))
    paint(im, grain_dark.point(lambda v: v * 255 // 255), M["side"] + (255,))
    paint(im, grain_lite, M["lip"] + (255,))
    # light top edge: about 1px at 256
    lip = ImageChops.subtract(face, place(0, 2.2))
    paint(im, lip, M["lip"] + (255,))
    # ring from the tab hole to the eyelet
    ring = ellipse(rx + (ex - rx) / 2, (ry + ey) / 2 - 1, 11 if mode == "vertical" else 12, (ey - ry) / 2 + 12, 90)
    strokes(im, [T(ring + [ring[0]])], 7.5, M["side"])
    strokes(im, [T(offset(ring, -0.8, -1.2) + [offset(ring, -0.8, -1.2)[0]])], 4.6, M["ring"])


def add_emblem(im, T, sc, M, m_front):
    """'zipsa' in matte brass letters fixed to the centre of the front panel, like a metal badge."""
    px = int(132 * sc * K)
    f = _font(px)
    xh = -f.getbbox("x", anchor="ls")[1]
    asc = -f.getbbox("i", anchor="ls")[1]
    desc = f.getbbox("p", anchor="ls")[3]
    W = f.getlength(TAG_TEXT) + px * 0.02 * (len(TAG_TEXT) - 1)
    pad = int(px * 0.3)
    img = Image.new("L", (int(W) + 2 * pad, int(asc + desc) + 2 * pad), 0)
    d = ImageDraw.Draw(img)
    x = pad
    for ch in TAG_TEXT:
        d.text((x, pad + asc), ch, font=f, fill=255, anchor="ls")
        x += f.getlength(ch) + px * 0.02
    # smooth, slightly heavier outline: blur, then a soft ramp (no square dilation)
    img = img.filter(ImageFilter.GaussianBlur(px * 0.012)).point(lambda v: max(0, min(255, (v - 70) * 3)))
    # optical centre of the lettering = middle of the x-height band, placed at the centre of the stitched panel
    cx_u, cy_u = 508, 624
    (Cx, Cy), = T([(cx_u, cy_u)])
    ox = int(Cx * K - img.width / 2)
    oy = int(Cy * K - (pad + asc - xh / 2))

    def place(dx=0.0, dy=0.0):
        m = Image.new("L", (N, N), 0)
        m.paste(img, (ox + int(round(dx * K)), oy + int(round(dy * K))))
        return m

    face = place()
    sh = place(4, 6).filter(ImageFilter.GaussianBlur(1.4 * K))
    paint(im, sh, CREAM_3 + (190,), m_front)
    for t in range(1, 9):                                     # side thickness toward the lower right
        paint(im, place(t * 0.35, t * 0.5), M["side"] + (255,))
    paint(im, face, M["face"] + (255,))
    import random
    rnd = random.Random(7)
    g = Image.new("L", (N // 8, N // 8))
    g.putdata([rnd.randint(0, 255) for _ in range(g.width * g.height)])
    g = g.resize((N, N), Image.BICUBIC).filter(ImageFilter.GaussianBlur(K * 0.6))
    paint(im, ImageChops.multiply(face, g.point(lambda v: 7 if v < 110 else 0)), M["side"] + (255,))
    paint(im, ImageChops.multiply(face, g.point(lambda v: 6 if v > 150 else 0)), M["lip"] + (255,))
    paint(im, ImageChops.subtract(face, place(0, 2.2)), M["lip"] + (255,))     # light top edge


def add_centered(im, T, sc, M, m_front):
    """The hanging 'zipsa' piece (same font, weight, size, joining bar), fixed level on the front panel."""
    m0, c, _ = word_mask(int(150 * sc * K), "centered")       # c = centre of the x-height band
    (Cx, Cy), = T([(508, 630)])
    ox, oy = int(Cx * K - c[0]), int(Cy * K - c[1])

    def place(dx=0.0, dy=0.0):
        m = Image.new("L", (N, N), 0)
        m.paste(m0, (ox + int(round(dx * K)), oy + int(round(dy * K))))
        return m

    face = place()
    sh = place(7, 10).filter(ImageFilter.GaussianBlur(1.8 * K))
    paint(im, sh, CREAM_3 + (175,), m_front)
    for t in range(1, 9):                                     # side thickness, finer steps = smooth edge
        paint(im, place(t * 0.35, t * 0.55), M["side"] + (255,))
    paint(im, face, M["face"] + (255,))
    import random
    rnd = random.Random(7)
    g = Image.new("L", (N // 8, N // 8))
    g.putdata([rnd.randint(0, 255) for _ in range(g.width * g.height)])
    g = g.resize((N, N), Image.BICUBIC).filter(ImageFilter.GaussianBlur(K * 0.6))
    paint(im, ImageChops.multiply(face, g.point(lambda v: 7 if v < 110 else 0)), M["side"] + (255,))
    paint(im, ImageChops.multiply(face, g.point(lambda v: 6 if v > 150 else 0)), M["lip"] + (255,))
    paint(im, ImageChops.subtract(face, place(0, 2.2)), M["lip"] + (255,))     # light top edge


def draw_px(n):
    """16-40px: every edge on a whole pixel, so the small sizes stay sharp."""
    Q = 8
    im = Image.new("RGBA", (n * Q, n * Q), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def R(x0, y0, x1, y1, color, r=0):
        box = [x0 * Q, y0 * Q, x1 * Q - 1, y1 * Q - 1]
        if r:
            d.rounded_rectangle(box, radius=r * Q, fill=color)
        else:
            d.rectangle(box, fill=color)

    t = squircle(n * Q / 2, n * Q / 2, n * Q / 2 - Q * 0.25, n * Q / 2 - Q * 0.25, 4.6)
    grad = Image.new("RGBA", (1, n * Q))
    for y in range(n * Q):
        k = y / (n * Q - 1)
        grad.putpixel((0, y), tuple(int(G_TOP[i] + (G_BOT[i] - G_TOP[i]) * k) for i in range(3)) + (255,))
    tm = Image.new("L", im.size, 0)
    ImageDraw.Draw(tm).polygon(t, fill=255)
    layer = grad.resize(im.size)
    layer.putalpha(tm)
    im.alpha_composite(layer)
    L = {16: dict(x0=3, x1=13, lid=4, top=6, bot=12, bar=(5, 7), tab=(8, 10, 10), rim=0, hole=None),
         20: dict(x0=3, x1=17, lid=5, top=7, bot=15, bar=(6, 8), tab=(11, 13, 13), rim=1, hole=None),
         24: dict(x0=4, x1=20, lid=5, top=8, bot=18, bar=(6, 8), tab=(13, 15, 15), rim=1, hole=None),
         32: dict(x0=5, x1=27, lid=7, top=11, bot=24, bar=(8, 11), tab=(18, 21, 20), rim=1, hole=(15, 18)),
         40: dict(x0=6, x1=34, lid=9, top=14, bot=30, bar=(11, 14), tab=(22, 25, 25), rim=2, hole=(19, 23))}[n]
    x0, x1 = L["x0"], L["x1"]
    if L["rim"]:
        R(x0, L["bot"] - 2, x1, L["bot"] + L["rim"], CREAM_3 + (255,), r=1.5)
    R(x0 + 1 if n >= 24 else x0, L["lid"], x1 - 1 if n >= 24 else x1, L["top"] + 1, LID + (255,), r=1 if n < 24 else 1.5)
    R(x0, L["top"], x1, L["bot"], FRONT + (255,), r=1 if n < 24 else 2)
    by0, by1 = L["bar"]
    R(x0 + 2 if n >= 24 else x0 + 1, by0, x1 - 2 if n >= 24 else x1 - 1, by1,
      G_DEEP + (255,) if n >= 32 else INK + (255,))
    tx0, tx1, ty1 = L["tab"]
    if n >= 24:
        R(tx0 - 1, by0 - 1, tx1 + 1, by1 + 1, INK + (255,))      # slider, wider than the tab
    R(tx0, by1, tx1, ty1, INK + (255,))                          # pull tab
    if L["hole"]:
        hy0, hy1 = L["hole"]
        hx = tx0 + (tx1 - tx0 - 1) // 2
        R(hx, hy0, hx + 1, hy1, FRONT + (255,))
    return im.resize((n, n), Image.BOX)


def frame(size, large, mid, small, large_plain=None):
    if size == 128 and large_plain is not None:      # letters are unreadable at 128px: plate only
        return large_plain.resize((size, size), Image.LANCZOS)
    if size >= 128:
        return large.resize((size, size), Image.LANCZOS)
    if size > 40:
        return mid.resize((size, size), Image.LANCZOS)
    return draw_px(size)


def preview(frames, large):
    gap = 24
    w = sum(SIZES) + gap * (len(SIZES) + 1) + 512 + gap
    row_h = 256 + 2 * gap
    zoom = (16, 24, 32)
    zoom_h = 32 * 4 + 2 * gap
    h = max(2 * row_h + 2 * zoom_h, 2 * (512 + 2 * gap))
    prev = Image.new("RGBA", (w, h), (250, 248, 242, 255))
    dd = ImageDraw.Draw(prev)
    half = h // 2
    dd.rectangle([0, half, w, h], fill=(32, 34, 33, 255))
    bx = w - 512 - gap
    for row in range(2):
        y = row * half
        x = gap
        for s in SIZES:
            prev.alpha_composite(frames[s], (x, y + gap + (256 - s)))
            x += s + gap
        x = gap
        for s in zoom:
            big = frames[s].resize((s * 4, s * 4), Image.NEAREST)
            prev.alpha_composite(big, (x, y + row_h + (128 - s * 4)))
            x += s * 4 + gap
        prev.alpha_composite(large.resize((512, 512), Image.LANCZOS), (bx, y + (half - 512) // 2))
    return prev


def main():
    large, mid, small = draw("large"), draw("mid", mid_tag=MID_TAG), draw("small")
    plain = None if LETTERS else draw("large", tag_text=False)   # letters stay readable at 128px
    frames = {s: frame(s, large, mid, small, plain) for s in SIZES}
    frames[256].save(HERE / "app.png")
    frames[32].save(HERE / "app_small.png")
    large.save(HERE / "app_1024.png")
    frames[256].save(HERE / "app.ico", format="ICO", sizes=[(s, s) for s in SIZES],
                     append_images=[frames[s] for s in SIZES if s != 256])
    preview(frames, large).convert("RGB").save(HERE / "icon_preview.png")
    print("icons written")


if __name__ == "__main__":
    main()
