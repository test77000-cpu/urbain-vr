"""Textures des sous-sols (parking −1, sous-sol −2), dessinées par programme (numpy + Pillow).

Les textures « tuiles » se raccordent sur leurs bords (bruit périodique calculé par FFT).
Utilisé par sous_sols.py ; peut aussi être lancé seul pour voir une planche : python sous_sols_textures.py planche.jpg
"""
import math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

FONTS = '/usr/share/fonts'
def font(size, kind='black'):
    cands = {
        'black': ['opentype/inter/Inter-ExtraBold.otf', 'opentype/inter/Inter-Bold.otf', 'truetype/dejavu/DejaVuSans-Bold.ttf'],
        'bold': ['opentype/inter/Inter-Bold.otf', 'truetype/dejavu/DejaVuSans-Bold.ttf'],
        'serif': ['truetype/dejavu/DejaVuSerif-Bold.ttf'],
        'italic': ['opentype/inter/Inter-BoldItalic.otf', 'truetype/freefont/FreeSansBoldOblique.ttf', 'truetype/dejavu/DejaVuSans-Bold.ttf'],
        'mono': ['truetype/jetbrains-mono/JetBrainsMono-ExtraBoldItalic.ttf', 'truetype/dejavu/DejaVuSansMono-Bold.ttf'],
    }[kind]
    for c in cands:
        p = os.path.join(FONTS, c)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


class Gen:
    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        self.R = random.Random(seed)

    # --- bruit périodique (se raccorde sur les bords) ---
    def noise(self, n, sigma):
        """champ gaussien lissé, période n, écart-type ~1 ; sigma : taille des taches en pixels"""
        w = self.rng.standard_normal((n, n))
        f = np.fft.fftfreq(n)
        g = np.exp(-2 * (math.pi * sigma) ** 2 * (f[:, None] ** 2 + f[None, :] ** 2))
        a = np.real(np.fft.ifft2(np.fft.fft2(w) * g))
        return (a - a.mean()) / (a.std() + 1e-9)

    def fbm(self, n, sigmas=(64, 24, 8, 3, 1), gains=(1, .55, .3, .18, .1)):
        a = sum(g * self.noise(n, s) for s, g in zip(sigmas, gains))
        return a / a.std()

    def spots(self, n, count, r0, r1, soft=.6):
        """taches rondes floues (périodiques), valeurs 0..1"""
        a = np.zeros((n, n), np.float32)
        yy, xx = np.mgrid[0:n, 0:n]
        for _ in range(count):
            cx, cy, r = self.R.random() * n, self.R.random() * n, r0 + self.R.random() * (r1 - r0)
            dx = np.minimum(abs(xx - cx), n - abs(xx - cx)); dy = np.minimum(abs(yy - cy), n - abs(yy - cy))
            d = np.sqrt(dx * dx + dy * dy) / r
            a = np.maximum(a, np.clip((1 - d) / soft, 0, 1) * (.5 + .5 * self.R.random()))
        return a


def rgb(a):
    return np.clip(a, 0, 255).astype(np.uint8)


def shade(base, *layers):
    """base : couleur (r,g,b) ; layers : (champ 0..1 ou centré, couleur, force)"""
    n = layers[0][0].shape[0]
    img = np.ones((n, n, 3), np.float32) * np.array(base, np.float32)
    for f, col, k in layers:
        img = img * (1 - k * f[..., None]) + np.array(col, np.float32) * (k * f[..., None])
    return img


def wrap_draw(img, fn):
    """dessine fn(draw, dx, dy) avec les 9 décalages pour que le motif se raccorde"""
    n = img.size[0]
    d = ImageDraw.Draw(img)
    for dx in (-n, 0, n):
        for dy in (-n, 0, n):
            fn(d, dx, dy)


def cracks(G, n, count, width=2, col=(30, 28, 25, 200)):
    lay = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    paths = []
    for _ in range(count):
        x, y, a = G.R.random() * n, G.R.random() * n, G.R.random() * 6.28
        pts = [(x, y)]
        for _ in range(G.R.randint(12, 40)):
            a += G.R.uniform(-.6, .6); x += math.cos(a) * 9; y += math.sin(a) * 9; pts.append((x, y))
            if G.R.random() < .08:
                b = a + G.R.choice([-1, 1]) * G.R.uniform(.6, 1.2); bx, by = x, y; br = [(bx, by)]
                for _ in range(G.R.randint(4, 12)):
                    b += G.R.uniform(-.5, .5); bx += math.cos(b) * 7; by += math.sin(b) * 7; br.append((bx, by))
                paths.append((br, max(1, width - 1)))
        paths.append((pts, width))
    wrap_draw(lay, lambda d, dx, dy: [d.line([(p[0] + dx, p[1] + dy) for p in pts], fill=col, width=w) for pts, w in paths])
    return lay


def save(img, path, q=88):
    if isinstance(img, np.ndarray):
        img = Image.fromarray(rgb(img))
    if path.endswith('.png'):
        img.save(path)
    else:
        img.convert('RGB').save(path, quality=q, optimize=True)
    return path


# ======================= Parking (−1) =======================
def sol_parking(G, n=1024):
    """sol béton lissé (résine grise) : 4 m par tuile ; traces de pneus et taches d'huile"""
    b = G.fbm(n); fine = G.noise(n, .8)
    img = shade((132, 134, 133), ((b + 2) / 4, (100, 102, 104), .5), ((fine + 2) / 4, (160, 160, 156), .25))
    oil = G.spots(n, 9, 30, 90, .9)
    img = img * (1 - .45 * oil[..., None]) + np.array((48, 45, 40)) * (.45 * oil[..., None])
    im = Image.fromarray(rgb(img)).convert('RGBA')
    tr = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    def tracks(d, dx, dy):
        for k in range(7):
            x = (k * 151 + 40) % n
            d.line([(x + dx, dy), (x + dx + 40, n + dy)], fill=(40, 40, 40, 34), width=26)
    wrap_draw(tr, tracks)
    im = Image.alpha_composite(im, tr.filter(ImageFilter.GaussianBlur(6)))
    im = Image.alpha_composite(im, cracks(G, n, 3, 2, (70, 70, 68, 120)))
    return im


def plafond_parking(G, n=1024):
    """dalle de béton brut, joints de coffrage tous les 1,25 m (tuile 5 m)"""
    b = G.fbm(n); img = shade((182, 181, 175), ((b + 2) / 4, (150, 148, 142), .5))
    im = Image.fromarray(rgb(img))
    d = ImageDraw.Draw(im)
    for k in range(4):
        x = k * n // 4
        d.line([(x, 0), (x, n)], fill=(120, 118, 112), width=3)
    for k in range(8):
        for j in range(8):
            d.ellipse([k * n / 8 + 40 - 4, j * n / 8 + 30 - 4, k * n / 8 + 40 + 4, j * n / 8 + 30 + 4], fill=(110, 108, 100))
    return im.filter(ImageFilter.GaussianBlur(.6))


def mur_parking(G, w=1024, h=512):
    """mur peint : bande basse bleue (1 m), filet jaune ; tuile de 4 m × hauteur 2,85 m (v = hauteur)"""
    b = G.fbm(w)[:h]; fine = G.noise(w, 1)[:h]
    img = np.ones((h, w, 3), np.float32) * np.array((214, 212, 204), np.float32)
    img *= (1 + .05 * b[..., None] + .03 * fine[..., None])
    yb = int(h * (1 - 1.0 / 2.85))
    img[yb:] = np.array((52, 98, 136), np.float32) * (1 + .06 * b[yb:, :, None])
    yl = int(h * (1 - 1.06 / 2.85)); img[yl:yl + 8] = (236, 190, 48)
    # salissures en bas, éraflures de pare-chocs à 50 cm
    y = np.arange(h)[:, None, None] / h
    img *= 1 - .35 * np.clip((y - .9) / .1, 0, 1)
    im = Image.fromarray(rgb(img)).convert('RGBA')
    sc = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(sc)
    yy = int(h * (1 - .5 / 2.85))
    for _ in range(14):
        x = G.R.random() * w; l = 40 + G.R.random() * 160
        d.line([(x, yy + G.R.uniform(-14, 14)), (x + l, yy + G.R.uniform(-14, 14))], fill=(30, 30, 30, 90), width=G.R.randint(2, 5))
    return Image.alpha_composite(im, sc.filter(ImageFilter.GaussianBlur(1)))


def beton(G, n=512, base=(168, 166, 160), k=.5):
    b = G.fbm(n); f = G.noise(n, .8)
    return shade(base, ((b + 2) / 4, tuple(c * .75 for c in base), k), ((f + 2) / 4, tuple(min(255, c * 1.15) for c in base), .25))


def rayures(n=256, c1=(236, 186, 40), c2=(26, 26, 26)):
    im = Image.new('RGB', (n, n), c2); d = ImageDraw.Draw(im)
    for k in range(-2, 6):
        x = k * n // 2
        d.polygon([(x, 0), (x + n // 4, 0), (x + n // 4 - n, n), (x - n, n)], fill=c1)
    return im


def metal_galva(G, n=512):
    b = G.fbm(n, (40, 12, 4, 1), (1, .5, .3, .2)); f = G.noise(n, .6)
    img = shade((170, 175, 178), ((b + 2) / 4, (130, 136, 140), .6), ((f + 2) / 4, (205, 208, 210), .3))
    a = np.zeros((n, n)); a[:, ::64] = 1; a[:, 1::64] = 1
    img *= 1 - .25 * a[..., None]
    return img


def peinture(G, col, n=256, k=.18):
    b = G.fbm(n, (30, 8, 2), (1, .5, .3))
    return shade(col, ((b + 2) / 4, tuple(c * .7 for c in col), k))


def panneau(texte, fond, encre=(255, 255, 255), w=1024, h=256, taille=150, kind='black', bord=None, fleche=None):
    im = Image.new('RGB', (w, h), fond); d = ImageDraw.Draw(im)
    if bord:
        d.rectangle([8, 8, w - 9, h - 9], outline=bord, width=10)
    f = font(taille, kind)
    x0 = w / 2
    if fleche:
        fx = 70 if fleche in ('←', '↑') else w - 150
        d.polygon(arrow_pts(fx + 40, h / 2, 60, fleche), fill=encre)
        x0 = w / 2 + (50 if fleche in ('←', '↑') else -50)
    d.text((x0, h / 2), texte, font=f, fill=encre, anchor='mm')
    return im


def arrow_pts(cx, cy, s, kind):
    pts = [(0, -1), (.8, -.1), (.32, -.1), (.32, 1), (-.32, 1), (-.32, -.1), (-.8, -.1)]
    rot = {'↑': 0, '→': math.pi / 2, '↓': math.pi, '←': -math.pi / 2}[kind]
    c, s_ = math.cos(rot), math.sin(rot)
    return [(cx + s * (x * c - y * s_), cy + s * (x * s_ + y * c)) for x, y in pts]


def peinture_sol(n=1024):
    """atlas des marquages au sol (blanc / jaune sur transparent) : flèche, « STOP », numéros, passage piéton, logo piéton"""
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    W = (240, 240, 232, 235); Y = (240, 196, 50, 235)
    # cellule 0 (0..512, 0..512) : grande flèche
    d.polygon(arrow_pts(256, 256, 230, '↑'), fill=W)
    # cellule 1 (512..1024, 0..256) : STOP ; (512..1024, 256..512) : PIÉTONS
    d.text((768, 128), 'STOP', font=font(170, 'black'), fill=W, anchor='mm')
    d.text((768, 384), 'PIÉTONS', font=font(110, 'black'), fill=Y, anchor='mm')
    # cellules 2 (0..1024, 512..1024) : numéros de places 4 × 4
    for i in range(16):
        x, y = (i % 4) * 256 + 128, 512 + (i // 4) * 128 + 64
        d.text((x, y), '%s%02d' % ('AB'[i // 8], i % 8 + 1), font=font(84, 'bold'), fill=W, anchor='mm')
    # usure : on efface des grains
    G = Gen(3); a = np.array(im); m = (G.noise(n, 1.2) > 1.1) | (G.noise(n, 3) > 1.4)
    a[..., 3] = np.where(m, a[..., 3] * .25, a[..., 3]).astype(np.uint8)
    return Image.fromarray(a)


def tache_huile(G, n=256):
    a = G.spots(n, 1, 70, 110, 1.0) * 0
    yy, xx = np.mgrid[0:n, 0:n]; d = np.sqrt((xx - n / 2) ** 2 + (yy - n / 2) ** 2) / (n * .45)
    f = np.clip(1 - d + .25 * G.noise(n, 10), 0, 1) ** 1.5
    im = np.zeros((n, n, 4), np.uint8); im[..., 0] = 25; im[..., 1] = 23; im[..., 2] = 20; im[..., 3] = (f * 170).astype(np.uint8)
    return Image.fromarray(im)


# ======================= Sous-sol (−2) =======================
def sol_sale(G, n=1024):
    """béton sale et humide (tuile 3 m) : taches, flaques séchées, fissures, gravillons"""
    b = G.fbm(n); f = G.noise(n, .7); m = G.fbm(n, (90, 30), (1, .5))
    img = shade((92, 88, 80), ((b + 2) / 4, (60, 57, 52), .7), ((f + 2) / 4, (128, 122, 110), .35))
    wet = np.clip((m - .4) * 1.5, 0, 1)
    img = img * (1 - .45 * wet[..., None]) + np.array((38, 38, 36)) * (.45 * wet[..., None])
    st = G.spots(n, 22, 15, 70, .9)
    img = img * (1 - .3 * st[..., None]) + np.array((55, 45, 30)) * (.3 * st[..., None])
    im = Image.fromarray(rgb(img)).convert('RGBA')
    im = Image.alpha_composite(im, cracks(G, n, 9, 3, (22, 20, 18, 220)))
    gr = Image.new('RGBA', (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(gr)
    for _ in range(900):
        x, y, r = G.R.random() * n, G.R.random() * n, G.R.uniform(1, 3.5); c = G.R.randint(40, 150)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(c, c - 4, c - 10, 200))
    return Image.alpha_composite(im, gr)


def mur_parpaing(G, w=1024, h=1024, peint=True):
    """parpaings (50 × 20 cm) : tuile 3 m de large × toute la hauteur (2,85 m) ; ancienne peinture écaillée,
    coulures, moisissure en bas"""
    rows = 14; bw = w / 6; rh = h / rows
    b = G.fbm(w); f = G.noise(w, .8)
    img = np.ones((h, w, 3), np.float32) * np.array((118, 114, 104), np.float32)
    img *= (1 + .1 * b[..., None] + .08 * f[..., None])
    yy, xx = np.mgrid[0:h, 0:w]
    row = (yy // rh).astype(int); off = (row % 2) * bw / 2
    jx = ((xx + off) % bw) < 5; jy = (yy % rh) < 5
    blockv = np.zeros((h, w))
    for r in range(rows):
        for c in range(7):
            blockv[(row == r) & (((xx + off) // bw).astype(int) == c)] = G.R.uniform(-.08, .08)
    img *= (1 + blockv[..., None])
    img[jx | jy] *= .62
    if peint:   # vieille peinture vert d'eau au-dessus de 0,9 m, écaillée par plaques
        p = G.fbm(w, (50, 16, 5), (1, .5, .3))
        keep = (p > -.35) & (yy < h * (1 - .9 / 2.85))
        pc = np.array((150, 170, 150), np.float32) * (1 + .05 * f[..., None])
        img[keep] = img[keep] * .25 + pc[keep] * .75
        edge = (p > -.45) & (p < -.35) & (yy < h * (1 - .9 / 2.85))
        img[edge] *= .7
    for _ in range(55):   # coulures
        x = int(G.R.random() * w); y0 = int(G.R.random() * h * .5); L = int(h * G.R.uniform(.2, .8)); ww = G.R.randint(3, 14)
        for dx in range(-ww, ww):
            xx_ = (x + dx) % w; k = (1 - abs(dx) / ww) * .3
            seg = slice(y0, min(h, y0 + L)); fade = np.linspace(1, 0, min(h, y0 + L) - y0)[:, None]
            img[seg, xx_] = img[seg, xx_] * (1 - k * fade) + np.array((40, 36, 26)) * (k * fade)
    y = (np.arange(h) / h)[:, None, None]
    mold = np.clip((y - .72) / .28, 0, 1) * (1 + .5 * b[..., None] * .5)
    img = img * (1 - .65 * mold) + np.array((34, 42, 26)) * (.65 * mold)
    top = np.clip((.06 - y) / .06, 0, 1); img *= 1 - .4 * top
    return Image.fromarray(rgb(img))


def plafond_sale(G, n=1024):
    b = G.fbm(n); st = G.spots(n, 26, 20, 110, 1.0); f = G.noise(n, .8)
    img = shade((98, 94, 86), ((b + 2) / 4, (66, 62, 56), .6), ((f + 2) / 4, (130, 124, 112), .25))
    img = img * (1 - .55 * st[..., None]) + np.array((48, 38, 24)) * (.55 * st[..., None])
    ring = np.clip(st * 3 - 2.2, 0, 1) - np.clip(st * 3 - 2.6, 0, 1)
    img = img * (1 - .5 * ring[..., None]) + np.array((90, 62, 30)) * (.5 * ring[..., None])
    return Image.fromarray(rgb(img))


def rouille(G, n=512):
    b = G.fbm(n); f = G.noise(n, .7); s = G.fbm(n, (20, 6, 2), (1, .5, .3))
    img = shade((122, 70, 40), ((b + 2) / 4, (70, 38, 20), .6), ((f + 2) / 4, (170, 100, 55), .3))
    paint = s > .2
    img[paint] = img[paint] * .3 + np.array((70, 84, 92)) * .7
    return img


def tissu(G, col, n=512, sale=.5):
    """nylon de tente (ripstop) d'une couleur, délavé et sali"""
    img = np.ones((n, n, 3), np.float32) * np.array(col, np.float32)
    b = G.fbm(n, (60, 20, 6), (1, .5, .3)); img *= (1 + .08 * b[..., None])
    yy, xx = np.mgrid[0:n, 0:n]; grid = ((xx % 24) < 2) | ((yy % 24) < 2); img[grid] *= .86
    seam = (xx % 256) < 6; img[seam] *= .75
    st = G.spots(n, 14, 10, 50, .9) * sale
    img = img * (1 - .5 * st[..., None]) + np.array((60, 50, 36)) * (.5 * st[..., None])
    wash = np.clip(G.noise(n, 40), 0, 2) * .12; img = img * (1 - wash[..., None]) + 200 * wash[..., None]
    return img


def bache(G, n=512):
    img = tissu(G, (38, 82, 150), n, .4)
    yy, xx = np.mgrid[0:n, 0:n]; weave = ((xx + yy) % 6 < 2); img[weave] *= .93
    d = Image.fromarray(rgb(img)); dr = ImageDraw.Draw(d)
    for x, y in [(20, 20), (n - 40, 20), (20, n - 40), (n - 40, n - 40)]:
        dr.ellipse([x, y, x + 20, y + 20], fill=(180, 180, 170), outline=(90, 90, 80), width=4)
    return d


def carton(G, n=512, scotch=True, texte=True):
    b = G.fbm(n, (60, 20, 6, 2), (1, .5, .3, .2)); f = G.noise(n, .7)
    img = shade((176, 136, 88), ((b + 2) / 4, (140, 100, 60), .5), ((f + 2) / 4, (200, 162, 112), .2))
    yy, xx = np.mgrid[0:n, 0:n]; img[(xx % 9) < 1] *= .96
    st = G.spots(n, 6, 20, 70, .8); img = img * (1 - .4 * st[..., None]) + np.array((90, 66, 40)) * (.4 * st[..., None])
    im = Image.fromarray(rgb(img)); d = ImageDraw.Draw(im)
    if scotch:
        d.rectangle([0, n * .46, n, n * .54], fill=(196, 160, 104))
    if texte:
        d.text((n * .3, n * .25), 'FRAGILE', font=font(54, 'black'), fill=(150, 40, 30), anchor='mm')
        d.text((n * .72, n * .78), '↑ ↑', font=font(70, 'black'), fill=(60, 50, 40), anchor='mm')
    return im


def matelas(G, n=512):
    yy, xx = np.mgrid[0:n, 0:n]
    img = np.ones((n, n, 3), np.float32) * np.array((214, 206, 186), np.float32)
    stripe = ((xx // 18) % 3 == 0); img[stripe] = (120, 140, 170)
    q = (((xx % 64) - 32) ** 2 + ((yy % 64) - 32) ** 2) < 9; img[q] *= .7
    b = G.fbm(n); img *= (1 + .06 * b[..., None])
    st = G.spots(n, 10, 25, 110, 1.0)
    img = img * (1 - .55 * st[..., None]) + np.array((140, 110, 60)) * (.55 * st[..., None])
    dk = G.spots(n, 5, 15, 50, .9); img = img * (1 - .5 * dk[..., None]) + np.array((60, 48, 36)) * (.5 * dk[..., None])
    return img


def couverture(G, col1, col2, n=512):
    yy, xx = np.mgrid[0:n, 0:n]
    a = ((xx // 64) % 2) ^ ((yy // 64) % 2)
    img = np.where(a[..., None] == 1, np.array(col1, np.float32), np.array(col2, np.float32))
    l = ((xx % 64) < 6) | ((yy % 64) < 6); img[l] = img[l] * .6 + np.array((220, 200, 150)) * .4
    f = G.noise(n, .8); img *= (1 + .1 * f[..., None])
    st = G.spots(n, 8, 20, 60, .8); img = img * (1 - .4 * st[..., None]) + np.array((60, 50, 40)) * (.4 * st[..., None])
    return img


def plastique_noir(G, n=256, col=(30, 31, 33)):
    b = G.fbm(n, (20, 6, 2), (1, .5, .3))
    img = np.ones((n, n, 3), np.float32) * np.array(col, np.float32)
    hl = np.clip(G.noise(n, 6) - .9, 0, 2) * 60; img += hl[..., None] * np.array((1, 1, 1.05))
    img *= (1 + .1 * b[..., None])
    return img


def bois_palette(G, n=512):
    yy, xx = np.mgrid[0:n, 0:n]
    g = np.sin(xx / 6 + 3 * G.fbm(n, (60, 20), (1, .4))) * .5 + .5
    img = shade((176, 146, 104), (g, (130, 100, 64), .5))
    st = G.spots(n, 10, 10, 60, .8); img = img * (1 - .5 * st[..., None]) + np.array((70, 60, 50)) * (.5 * st[..., None])
    return img


def papier(G, n=512):
    """atlas de détritus plats : journaux, emballages, gobelets aplatis (4 × 4 cases, fond transparent)"""
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = n // 4
    for i in range(16):
        x, y = (i % 4) * c, (i // 4) * c
        col = G.R.choice([(224, 220, 206), (200, 196, 182), (190, 40, 40), (40, 90, 170), (230, 200, 60), (240, 240, 236)])
        pts = [(x + c * .15 + G.R.uniform(-8, 8), y + c * .15 + G.R.uniform(-8, 8)), (x + c * .85 + G.R.uniform(-8, 8), y + c * .2 + G.R.uniform(-8, 8)),
               (x + c * .8 + G.R.uniform(-8, 8), y + c * .85 + G.R.uniform(-8, 8)), (x + c * .2 + G.R.uniform(-8, 8), y + c * .8 + G.R.uniform(-8, 8))]
        d.polygon(pts, fill=col + (255,))
        for k in range(5):
            yy = y + c * (.3 + k * .1); d.line([(x + c * .25, yy), (x + c * .75, yy)], fill=(80, 80, 80, 200), width=3)
    return im.filter(ImageFilter.GaussianBlur(.8))


# --- tags ---
WORDS = ['ZONE', 'KAOS', 'NOX', 'RATS', 'SKUM', 'NO FUTUR', 'VANDAL', 'LOST', 'DOOM', 'RIP', 'GHOST', 'ZBK', 'TOXIK', 'CRASH', 'SOS', 'REKT', 'NUIT', 'FAKE', 'BLAST', 'X-RAY', 'HAINE', 'OUBLIÉS']
TAGCOLS = [(230, 57, 70), (46, 196, 182), (244, 211, 94), (255, 107, 214), (123, 209, 58), (250, 250, 250), (58, 134, 255), (255, 140, 26), (170, 90, 255), (255, 60, 40)]


# --- tags écrits à la main : chaque lettre est un tracé (squelette) repris à main levée avec une bombe ou un marqueur ---
_O = [(.5 + .5 * math.cos(a / 12 * 2 * math.pi - math.pi / 2), .5 + .5 * math.sin(a / 12 * 2 * math.pi - math.pi / 2)) for a in range(13)]
LETTRES = {   # traits dans une case 0..1 (x vers la droite, y vers le bas), largeur relative
    'A': (.85, [[(0, 1), (.5, 0), (1, 1)], [(.18, .62), (.82, .62)]]),
    'B': (.75, [[(0, 1), (0, 0), (.65, 0), (.9, .14), (.8, .38), (0, .48)], [(0, .48), (.75, .5), (1, .72), (.8, .97), (0, 1)]]),
    'C': (.78, [[(.98, .16), (.62, 0), (.22, .06), (0, .5), (.2, .94), (.62, 1), (.98, .84)]]),
    'D': (.8, [[(0, 0), (0, 1), (.55, 1), (.95, .7), (1, .35), (.6, 0), (0, 0)]]),
    'E': (.7, [[(1, 0), (0, 0), (0, 1), (1, 1)], [(0, .5), (.75, .5)]]),
    'F': (.68, [[(1, 0), (0, 0), (0, 1)], [(0, .48), (.72, .48)]]),
    'G': (.82, [[(.98, .16), (.62, 0), (.22, .06), (0, .5), (.2, .94), (.62, 1), (1, .8), (1, .56), (.55, .56)]]),
    'H': (.8, [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, .5), (1, .5)]]),
    'I': (.4, [[(.5, 0), (.5, 1)]]),
    'J': (.65, [[(.95, 0), (.95, .72), (.62, 1), (.25, .96), (0, .74)]]),
    'K': (.78, [[(0, 0), (0, 1)], [(1, 0), (0, .56)], [(.3, .38), (1, 1)]]),
    'L': (.62, [[(0, 0), (0, 1), (.95, 1)]]),
    'M': (1.05, [[(0, 1), (.05, 0), (.5, .62), (.95, 0), (1, 1)]]),
    'N': (.82, [[(0, 1), (0, 0), (1, 1), (1, 0)]]),
    'O': (.85, [_O]),
    'P': (.72, [[(0, 1), (0, 0), (.7, 0), (1, .25), (.7, .5), (0, .5)]]),
    'R': (.76, [[(0, 1), (0, 0), (.7, 0), (1, .25), (.7, .5), (0, .5)], [(.38, .5), (1, 1)]]),
    'S': (.72, [[(.98, .12), (.6, 0), (.15, .06), (.05, .3), (.5, .5), (.95, .7), (.86, .95), (.4, 1), (0, .86)]]),
    'T': (.8, [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]]),
    'U': (.8, [[(0, 0), (0, .7), (.3, 1), (.7, 1), (1, .7), (1, 0)]]),
    'V': (.82, [[(0, 0), (.5, 1), (1, 0)]]),
    'W': (1.1, [[(0, 0), (.25, 1), (.5, .38), (.75, 1), (1, 0)]]),
    'X': (.8, [[(0, 0), (1, 1)], [(1, 0), (0, 1)]]),
    'Y': (.8, [[(0, 0), (.5, .5), (1, 0)], [(.5, .5), (.5, 1)]]),
    'Z': (.78, [[(0, 0), (1, 0), (0, 1), (1, 1)]]),
    '-': (.5, [[(.05, .52), (.95, .5)]]),
    "'": (.15, [[(.5, 0), (.4, .25)]]),
}
LETTRES['É'] = (LETTRES['E'][0], LETTRES['E'][1] + [[(.35, -.12), (.7, -.3)]])


def _lisse(P, n=10):
    """courbe de Catmull-Rom passant par les points (trait de main, sans angle vif)"""
    if len(P) < 3: return [(P[0][0] + (P[1][0] - P[0][0]) * t / n, P[0][1] + (P[1][1] - P[0][1]) * t / n) for t in range(n + 1)]
    Q = [P[0]] + P + [P[-1]]; out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1], Q[i], Q[i + 1], Q[i + 2]
        for k in range(n):
            t = k / n; t2, t3 = t * t, t * t * t
            out.append(tuple(.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(P[-1]); return out


def traits_main(R, mot, x0, y0, hauteur, penche=.25, jeu=1.0, lie=False, maladroit=0., point_i=False):
    """lettres d'un mot écrit à la main : chaque lettre penchée, tournée, décalée et de taille un peu différente ;
    renvoie des traits (listes de points) en pixels et la largeur totale. lie=True : lettres attachées (signature)"""
    traits, x = [], x0
    for c in mot.upper():
        if c == ' ': x += hauteur * .45; continue
        lw, S = LETTRES.get(c, LETTRES['X'])
        h = hauteur * R.uniform(.86, 1.14) * jeu + hauteur * (1 - jeu); w = h * lw * R.uniform(.85, 1.1)
        rot = R.uniform(-.14, .14) * jeu; by = y0 + R.uniform(-.09, .09) * hauteur * jeu; cr, sr = math.cos(rot), math.sin(rot)
        for s in S:
            pts = []
            for (u, v) in s:
                u += R.uniform(-.06, .06) * jeu; v += R.uniform(-.05, .05) * jeu
                px, py = (u - .5) * w, (v - .5) * h
                px += -py * penche   # penché vers la droite
                pts.append((x + w / 2 + px * cr - py * sr, by + px * sr + py * cr))
            if lie and traits and s is S[0]: pts = [traits[-1][-1]] + pts   # la plume ne se lève pas
            if maladroit: pts = _maladroit(R, pts, h * maladroit, traits)
            traits.append(pts)
        if c == 'I' and point_i:   # point sur le i : une petite tache ronde au-dessus (tirages à part : les autres lettres ne changent pas)
            r2 = random.Random(int(x)); tx, ty = min(traits[-1], key=lambda p: p[1])
            px, py = tx + h * (penche * .25 + r2.uniform(-.04, .08)), ty - h * r2.uniform(.26, .34)
            traits.append([(px, py), (px + h * r2.uniform(.02, .05), py + h * r2.uniform(-.02, .03))])
        x += w + hauteur * R.uniform(.08, .2)
    return traits, x - x0


def _maladroit(R, pts, a, traits):
    """trait d'une main peu sûre : il ondule et hésite, dépasse ou s'arrête trop tôt, et parfois est repassé une 2e fois à côté"""
    out = [pts[0]]
    for p, q in zip(pts[:-1], pts[1:]):
        L = math.hypot(q[0] - p[0], q[1] - p[1]); n = max(2, int(L / (a * .9)))
        nx, ny = -(q[1] - p[1]) / max(L, 1e-6), (q[0] - p[0]) / max(L, 1e-6); bend = R.uniform(-.5, .5) * a   # segment un peu bombé
        for k in range(1, n + 1):
            t = k / n; o = bend * math.sin(math.pi * t) + (R.uniform(-.22, .22) * a if k < n else 0)
            out.append((p[0] + (q[0] - p[0]) * t + nx * o, p[1] + (q[1] - p[1]) * t + ny * o))
    for i in (0, -1):   # bouts : dépasse (la bombe continue) ou s'arrête court
        j = 1 if i == 0 else -2; dx, dy = out[i][0] - out[j][0], out[i][1] - out[j][1]; L = math.hypot(dx, dy) or 1
        e = R.uniform(-.25, .9) * a
        out[i] = (out[i][0] + dx / L * e, out[i][1] + dy / L * e)
    if R.random() < .35:   # repassé : une 2e couche décalée, pas tout à fait au même endroit
        d = R.uniform(.15, .35) * a; ang = R.uniform(0, 6.3)
        traits.append([(x + math.cos(ang) * d + R.uniform(-.1, .1) * a, y + math.sin(ang) * d + R.uniform(-.1, .1) * a) for (x, y) in out[:max(2, int(len(out) * R.uniform(.5, 1)))]])
    return out


def peindre(im, traits, couleur, epaisseur, R, bombe=True, coulures=0, pression=.25):
    """passe les traits au pinceau rond (épaisseur qui varie avec la pression) ; bombe : halo de peinture pulvérisée"""
    w, h = im.size; lay = Image.new('L', (w, h), 0); d = ImageDraw.Draw(lay)
    bas = []
    for t in traits:
        P0 = _lisse(t, 12); ph = R.uniform(0, 6); P = [P0[0]]
        for q in P0[1:]:   # points rapprochés (pas plus d'un tiers d'épaisseur) : trait continu
            dx, dy = q[0] - P[-1][0], q[1] - P[-1][1]; n = max(1, int(math.hypot(dx, dy) / max(1., epaisseur * .15)))
            P += [(P[-1][0] + dx * k / n, P[-1][1] + dy * k / n) for k in range(1, n + 1)]
        for i, (x, y) in enumerate(P):
            f = i / max(1, len(P) - 1); r = epaisseur / 2 * (1 + pression * math.sin(f * 7 + ph)) * (1 - .35 * pression * max(0, 1 - min(f, 1 - f) * 12))
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
        bas.append(max(P, key=lambda p: p[1]))
        bas += R.sample(P, min(len(P), 2))
    a = np.asarray(lay).astype(np.float32) / 255
    if bombe:   # bord flou et brume de peinture autour du trait, quelques gouttelettes
        halo = np.asarray(lay.filter(ImageFilter.GaussianBlur(epaisseur * .45))).astype(np.float32) / 255
        a = np.maximum(np.asarray(lay.filter(ImageFilter.GaussianBlur(max(.8, epaisseur * .06)))).astype(np.float32) / 255, halo * .35)
        sp = (np.random.default_rng(R.randrange(1 << 30)).random((h, w)) < .012 * halo) * .8
        a = np.maximum(a, sp)
    drip = Image.new('L', (w, h), 0); dd = ImageDraw.Draw(drip)
    for (x, y) in R.sample(bas, min(coulures, len(bas))):   # coulures : la peinture en trop descend
        L = R.uniform(.5, 3.5) * epaisseur; ww = max(1.5, epaisseur * R.uniform(.12, .22))
        dd.line([(x, y), (x + R.uniform(-1, 1), y + L)], fill=255, width=int(ww)); dd.ellipse([x - ww * .8, y + L - ww * .8, x + ww * .8, y + L + ww * .8], fill=255)
    a = np.maximum(a, np.asarray(drip.filter(ImageFilter.GaussianBlur(.7))).astype(np.float32) / 255)
    col = Image.new('RGBA', (w, h), tuple(couleur[:3]) + (255,)); col.putalpha(Image.fromarray((np.clip(a, 0, 1) * (couleur[3] if len(couleur) > 3 else 255)).astype(np.uint8)))
    return Image.alpha_composite(im, col)


def _cadre(traits, w, h, marge):
    """met les traits à l'échelle et au centre de l'image"""
    xs = [p[0] for t in traits for p in t]; ys = [p[1] for t in traits for p in t]
    k = min((w - 2 * marge) / max(1, max(xs) - min(xs)), (h - 2 * marge) / max(1, max(ys) - min(ys)), 1.0)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return [[((x - cx) * k + w / 2, (y - cy) * k + h / 2) for (x, y) in t] for t in traits], k


def tag(G, w=512, h=256, style=None):
    """un tag écrit à la main sur fond transparent :
    bulle (lettres gonflées, contour et reflet), trait (bombe, coulures), signature (lettres liées, soulignées), marqueur (phrase au feutre)"""
    R = G.R; style = style if style is not None else R.choice(['bulle', 'bulle', 'trait', 'gribouille', 'pochoir'])
    S = 2; W, H = w * S, h * S   # dessin en double taille, réduit à la fin (trait plus doux)
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    col = R.choice(TAGCOLS); col2 = R.choice([(15, 15, 18), (25, 20, 60), (70, 15, 15), (15, 50, 25), (250, 250, 250)])
    word = R.choice(WORDS)
    if style == 'bulle':
        tr, _ = traits_main(R, word, 0, 0, 200, penche=R.uniform(.05, .3)); tr, k = _cadre(tr, W, H, 80)
        e = 58 * k
        im = peindre(im, tr, col2, e + 34 * k, R, coulures=0, pression=.15)          # contour
        im = peindre(im, tr, col, e, R, coulures=R.randint(3, 7), pression=.2)       # remplissage
        hl = [[(x - e * .18, y - e * .2) for (x, y) in t[:max(2, len(t) * 2 // 3)]] for t in tr]
        im = peindre(im, hl, (255, 255, 255, 170), e * .18, R, bombe=False, pression=.4)   # reflet
    elif style == 'trait':
        tr, _ = traits_main(R, word, 0, 0, 200, penche=R.uniform(.25, .5)); tr, k = _cadre(tr, W, H, 50)
        im = peindre(im, tr, col, 26 * k * R.uniform(.8, 1.3), R, coulures=R.randint(5, 10), pression=.3)
    elif style == 'gribouille':
        tr, _ = traits_main(R, word.lower(), 0, 0, 200, penche=R.uniform(.4, .65), lie=True)
        xs = [p[0] for t in tr for p in t]; y1 = max(p[1] for t in tr for p in t)
        tr.append([(min(xs) - 20, y1 + 40), ((min(xs) + max(xs)) / 2, y1 + 70), (max(xs) + 60, y1 + 25), (max(xs) + 20, y1 + 5)])   # souligné d'un geste
        tr, k = _cadre(tr, W, H, 40)
        im = peindre(im, tr, col, 14 * k * R.uniform(.8, 1.3), R, coulures=R.randint(0, 3), pression=.35)
    else:   # phrase au marqueur noir, sur deux lignes, petite écriture tremblée
        a, b = R.sample(WORDS, 2)
        t1, w1 = traits_main(R, a, 0, 0, 120, penche=R.uniform(.1, .3), jeu=1.3); t2, w2 = traits_main(R, b, 40, 170, 120, penche=R.uniform(.1, .3), jeu=1.3)
        tr, k = _cadre(t1 + t2, W, H, 40)
        im = peindre(im, tr, (20, 20, 22, 235), 9 * k * 1.5, R, bombe=False, coulures=R.randint(1, 4), pression=.2)
    im = im.resize((w, h), Image.LANCZOS)
    a = np.array(im).astype(np.float32)
    grain = np.clip(G.noise(w, .7)[:h, :w] * .15 + 1, .7, 1.1); a[..., 3] *= np.clip(grain, 0, 1)   # mur rugueux : peinture inégale
    return Image.fromarray(rgb(a))


def atlas_tags(G, cols=4, rows=4, w=512, h=256):
    im = Image.new('RGBA', (cols * w, rows * h), (0, 0, 0, 0))
    styles = ['bulle', 'bulle', 'trait', 'gribouille', 'bulle', 'trait', 'pochoir', 'bulle', 'gribouille', 'bulle', 'trait', 'bulle', 'bulle', 'gribouille', 'trait', 'bulle']
    for i in range(cols * rows):
        im.paste(tag(G, w, h, styles[i % len(styles)]), ((i % cols) * w, (i // cols) * h))
    return im


def fresque(G, w=2048, h=512):
    """grande inscription de 6 m « LES OUBLIÉS », peinte à la main directement sur le mur (sans fond)"""
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    for _ in range(40): G.R.uniform(0, 1); G.R.uniform(0, 1); G.R.uniform(0, 1); G.R.choice(TAGCOLS)   # (tirages de l'ancien fond : mêmes lettres)
    # lettrage « LES OUBLIÉS » peint à la main : ombre portée en volume, contour, remplissage, reflets
    R = G.R; tr, _ = traits_main(R, 'LES OUBLIÉS', 0, 0, 300, penche=.12, jeu=1.35, maladroit=.13, point_i=True); tr, k = _cadre(tr, w, h, 70)
    e = 46 * k
    # contour mal tenu (épaisseur qui varie beaucoup, ombre décalée d'un geste), remplissage inégal, quelques reflets seulement
    im = peindre(im, [[(x + 12 * k, y + 10 * k) for (x, y) in t] for t in tr], (20, 10, 30, 200), e + 18 * k, R, pression=.5)
    im = peindre(im, tr, (20, 10, 30), e + 22 * k, R, pression=.55)
    im = peindre(im, tr, (255, 200, 40), e, R, coulures=10, pression=.45)
    im = peindre(im, [[(x - e * .2, y - e * .22) for (x, y) in t[:max(2, len(t) // 2)]] for t in R.sample(tr, len(tr) // 3)], (255, 255, 255, 140), e * .15, R, bombe=False, pression=.5)
    # vieillie : couleurs passées, poussière déposée, coulures de crasse, peinture écaillée par endroits
    a = np.array(im).astype(np.float32); c = a[..., :3]
    lum = c @ np.array([.3, .59, .11], np.float32)
    c[:] = c * .68 + lum[..., None] * .32                                             # couleurs délavées
    big = G.noise(w, 40)[:h, :w]; fin = G.noise(w, 3)[:h, :w]
    dust = np.clip(.3 + .12 * big + .06 * fin, .12, .55)[..., None]                   # voile de poussière grise
    c[:] = c * (1 - dust) + np.array([128, 120, 104], np.float32) * dust
    st = np.array(Image.fromarray(((G.noise(w, 10)[:h // 6, :w] * .5 + .5).clip(0, 1) * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR)) / 255.
    c[:] *= (1 - .18 * np.clip(st - .5, 0, 1) * 2)[..., None]                        # traînées de crasse qui descendent
    c[:] *= (.82 + .1 * fin)[..., None]
    a[..., 3] *= np.clip(1 - np.clip(G.noise(w, 6)[:h, :w] - 1.7, 0, 1) * 2, .15, 1)   # écailles : le mur réapparaît
    im = Image.fromarray(rgb(a))
    a = np.array(im).astype(np.float32)
    edge = np.ones((h, w)); edge[:, :40] = np.linspace(0, 1, 40); edge[:, -40:] = np.linspace(1, 0, 40)
    a[..., 3] *= edge * np.clip(G.noise(w, 4)[:h, :w] * .1 + .97, 0, 1)
    return Image.fromarray(rgb(a)).filter(ImageFilter.GaussianBlur(.8))


def flaque(G, n=256):
    yy, xx = np.mgrid[0:n, 0:n]; d = np.sqrt((xx - n / 2) ** 2 + (yy - n / 2) ** 2) / (n * .42)
    f = np.clip((1 - d + .35 * G.noise(n, 12)) * 3, 0, 1)
    im = np.zeros((n, n, 4), np.uint8); im[..., 0] = 14; im[..., 1] = 17; im[..., 2] = 19; im[..., 3] = (f * 215).astype(np.uint8)
    hl = np.clip(G.noise(n, 3) - 1.3, 0, 1) * f; im[..., :3] += (hl[..., None] * 70).astype(np.uint8)
    return Image.fromarray(im)


def coulure_sol(G, n=256):
    """auréole sombre (fuite d'eau, urine…)"""
    yy, xx = np.mgrid[0:n, 0:n]; d = np.sqrt((xx - n / 2) ** 2 + (yy - n / 2) ** 2) / (n * .45)
    f = np.clip((1 - d + .3 * G.noise(n, 10)) * 2, 0, 1)
    ring = np.clip(1 - abs(f - .15) * 8, 0, 1)
    im = np.zeros((n, n, 4), np.uint8); im[..., 0] = 40; im[..., 1] = 34; im[..., 2] = 22; im[..., 3] = np.clip(f * 120 + ring * 90, 0, 255).astype(np.uint8)
    return Image.fromarray(im)


def grille(n=256):
    im = Image.new('RGB', (n, n), (44, 42, 40)); d = ImageDraw.Draw(im)
    for k in range(0, n, 22):
        d.rectangle([k, 0, k + 12, n], fill=(10, 10, 10))
    d.rectangle([0, 0, n - 1, n - 1], outline=(70, 66, 60), width=10)
    return im


def porte_rouillee(G, w=512, h=1024, texte='LOCAL TECHNIQUE'):
    img = rouille(G, 1024)[:h, :w]
    im = Image.fromarray(rgb(img)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, h - 1], outline=(40, 30, 24), width=18)
    d.rectangle([w * .12, h * .1, w * .88, h * .42], outline=(60, 44, 34), width=8)
    d.rectangle([w * .12, h * .5, w * .88, h * .9], outline=(60, 44, 34), width=8)
    d.rectangle([w * .2, h * .2, w * .8, h * .3], fill=(230, 200, 40)); d.text((w / 2, h * .25), texte, font=font(38, 'black'), fill=(20, 20, 20), anchor='mm')
    d.ellipse([w * .78, h * .52, w * .86, h * .56], fill=(140, 140, 130))
    return im


def feu_sprite(n=256):
    """flamme (pour l'animation dans le jeu) : dégradé chaud, bords transparents"""
    yy, xx = np.mgrid[0:n, 0:n] / n
    G = Gen(5); nz = G.noise(n, 10) * .12
    w = .32 * (1 - yy) ** .5 + nz
    dx = abs(xx - .5) / np.maximum(w, 1e-3)
    a = np.clip(1 - dx, 0, 1) * np.clip((1 - yy) * 3, 0, 1) * np.clip(yy * 1.4, 0, 1) ** .3
    t = np.clip(yy * 1.2, 0, 1)
    r = 255 * np.ones_like(a); g = 80 + 170 * t * np.clip(1 - dx, 0, 1); b = 20 + 120 * np.clip(t - .7, 0, 1) * 3
    im = np.stack([r, g, b, a * 255], -1)
    return Image.fromarray(rgb(im)).transpose(Image.FLIP_TOP_BOTTOM)


if __name__ == '__main__':
    import sys
    G = Gen(1)
    tiles = [sol_parking(G), plafond_parking(G), mur_parking(G), sol_sale(G), mur_parpaing(G), plafond_sale(G),
             Image.fromarray(rgb(rouille(G))), Image.fromarray(rgb(tissu(G, (40, 90, 140)))), bache(G), carton(G), Image.fromarray(rgb(matelas(G))),
             Image.fromarray(rgb(couverture(G, (150, 40, 40), (60, 60, 70)))), atlas_tags(G), fresque(G), peinture_sol(), porte_rouillee(G)]
    W = 256; sheet = Image.new('RGB', (W * 4, W * 4), (60, 60, 60))
    for i, t in enumerate(tiles):
        t = t.convert('RGBA'); bg = Image.new('RGBA', t.size, (90, 90, 90, 255)); t = Image.alpha_composite(bg, t).convert('RGB')
        sheet.paste(t.resize((W, W)), ((i % 4) * W, (i // 4) * W))
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else 'planche.jpg', quality=90)
