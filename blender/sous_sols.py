"""Sous-sols de la tour Horizon, modélisés et éclairés dans Blender (Cycles).

  m1 : parking (−1)          m2 : sous-sol glauque (−2), même plan que le quartier du dessus

Usage :  python sous_sols.py m1|m2 sortie.glb sortie_lumiere.jpg [taille] [échantillons]
         (module bpy : pip install bpy, ou blender -b -P sous_sols.py -- arguments)

Le .glb contient la géométrie (coordonnées du jeu, plancher du niveau à y = 0), ses textures, un 2e jeu d'UV
« lightmap » et, dans les « extras » de la scène, les obstacles (collisions), les voitures garées et les feux animés.
L'image d'éclairage (irradiance : lumière directe + rebonds, sans la couleur des surfaces) est lue par la page
comme « lightMap » de matériaux non éclairés : le téléphone n'a aucun calcul de lumière à faire.

Catégories d'objets :
  - « bake »  : surfaces qui reçoivent l'éclairage (dépliées dans l'image) ;
  - « vbake » : petits objets et accessoires : éclairage calculé par sommet (couleurs de sommets), sans place dans l'image ;
  - « deco »  : marquages, tags, flaques, taches, détritus : posés sur une surface, ils prennent les UV d'éclairage
                de la surface en dessous (ils ne projettent pas d'ombre) ;
  - « emit »  : néons, panneaux lumineux, braises : affichés tels quels ;
  - « proxy » : volumes qui projettent leur ombre pendant le calcul mais ne sont pas exportés (voitures garées,
                cabine d'ascenseur : la page les dessine elle-même).
"""
import sys, os, math, json, time, random, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc
import sous_sols_textures as T

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
NIV, OUT_GLB, OUT_IMG = args[:3]
SIZE = int(args[3]) if len(args) > 3 else 4096
SAMPLES = int(args[4]) if len(args) > 4 else 128
OUT = SIZE // 2
TEXDIR = tempfile.mkdtemp(prefix='sous_sols_')
G = T.Gen(11 if NIV == 'm1' else 23)
R = random.Random(5 if NIV == 'm1' else 9)

# ---------- plan (identique à index.html) ----------
H, SW, AL, E, HC = 12.5, 4.5, (7.4, 9.6), 14.7, 2.85
SH = dict(x0=-9.6, x1=-7.4, z0=-9.6, z1=-7.4, door0=-9.0, door1=-8.0)

# coordonnées du jeu (x est, y haut, z sud) -> Blender (z haut)
def P(x, y, z): return Vector((x, -z, y))
def Q(v): return (v.x, v.z, -v.y)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- matériaux ----------
MATS = {}
def img_file(name, im, alpha=False, q=86):
    path = os.path.join(TEXDIR, name + ('.png' if alpha else '.jpg'))
    T.save(im, path, q)
    return bpy.data.images.load(path)

def material(name, im=None, color=(.8, .8, .8), emit=None, strength=1.0, alpha=False):
    """name : 'emit_…' (lumineux), 'deco_…' (transparent, posé sur une surface) ou autre (reçoit l'éclairage)"""
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    nt = m.node_tree; b = nt.nodes.get('Principled BSDF')
    b.inputs['Roughness'].default_value = 1.0
    b.inputs['Metallic'].default_value = 0.0
    if im is not None:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = im if isinstance(im, bpy.types.Image) else img_file(name, im, alpha)
        uv = nt.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UVMap'
        nt.links.new(uv.outputs['UV'], t.inputs['Vector'])
        nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
        if alpha:
            nt.links.new(t.outputs['Alpha'], b.inputs['Alpha'])
        if emit:
            nt.links.new(t.outputs['Color'], b.inputs['Emission Color'])
    else:
        b.inputs['Base Color'].default_value = (*color, 1)
        if emit:
            b.inputs['Emission Color'].default_value = (*emit, 1)
    if emit:
        b.inputs['Emission Strength'].default_value = strength
    m['tex'] = 1 if im is not None else 0
    MATS[name] = m
    return m

def srgb(c):   # couleur 0..255 -> linéaire
    return tuple(((v / 255) ** 2.2) for v in c)

# ---------- construction : maillages par catégorie ----------
def boxuv(pts, ts):
    a, b, c = Vector(pts[0]), Vector(pts[1]), Vector(pts[2])
    n = (b - a).cross(c - a)
    ax = max(range(3), key=lambda i: abs(n[i]))
    out = []
    for p in pts:
        x, y, z = p
        if ax == 1: out.append((x / ts, -z / ts))
        elif ax == 0: out.append(((-z if n[0] > 0 else z) / ts, y / ts))
        else: out.append(((x if n[2] > 0 else -x) / ts, y / ts))
    return out

class Acc:
    def __init__(self, cat):
        self.cat = cat; self.bm = bmesh.new(); self.uv = self.bm.loops.layers.uv.new('UVMap'); self.mats = []
    def mi(self, m):
        if m not in self.mats: self.mats.append(m)
        return self.mats.index(m)
    def face(self, pts, mat, uvs=None, ts=1.0, smooth=False):
        vs = [self.bm.verts.new(P(*p)) for p in pts]
        f = self.bm.faces.new(vs); f.material_index = self.mi(mat); f.smooth = smooth
        for l, u in zip(f.loops, uvs or boxuv(pts, ts)): l[self.uv].uv = u
        return f
    def mesh(self, V, F, mat, M=None, ts=1.0, uvs=None, smooth=False, mats=None):
        """V : sommets (coordonnées du jeu, repère de l'objet) ; M : Matrix 4×4 de placement ; uvs : par face, ou None (projection)"""
        W = [tuple(M @ Vector(v)) if M is not None else tuple(v) for v in V]
        vs = [self.bm.verts.new(P(*w)) for w in W]
        for i, f in enumerate(F):
            try: fa = self.bm.faces.new([vs[k] for k in f])
            except ValueError: continue
            fa.material_index = self.mi(mats[i] if mats else mat); fa.smooth = smooth
            uv = uvs[i] if uvs else boxuv([W[k] for k in f], ts)
            for l, u in zip(fa.loops, uv): l[self.uv].uv = u
    def obj(self, name):
        me = bpy.data.meshes.new(name); self.bm.to_mesh(me); self.bm.free()
        for m in self.mats: me.materials.append(m)
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o); o['cat'] = self.cat
        return o

A = {c: Acc(c) for c in ('bake', 'vbake', 'deco', 'emit', 'proxy')}
SOLIDS = []          # obstacles [x0, x1, z0, z1]
def solid(x0, x1, z0, z1): SOLIDS.append([round(min(x0, x1), 3), round(max(x0, x1), 3), round(min(z0, z1), 3), round(max(z0, z1), 3)])

def TR(x=0, y=0, z=0, ry=0, rx=0, rz=0, s=(1, 1, 1)):
    """placement dans le repère du jeu (rotation autour de y en premier)"""
    from mathutils import Euler
    return Matrix.Translation((x, y, z)) @ Matrix.Rotation(ry, 4, 'Y') @ Matrix.Rotation(rx, 4, 'X') @ Matrix.Rotation(rz, 4, 'Z') @ Matrix.Diagonal((*s, 1))

def box(x0, x1, y0, y1, z0, z1, mat, cat='bake', ts=1.0, skip=(), M=None, smooth=False):
    F = {'+y': [(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)], '-y': [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
         '+z': [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], '-z': [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)],
         '+x': [(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)], '-x': [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)]}
    for k, pts in F.items():
        if k in skip: continue
        if M is not None: pts = [tuple(M @ Vector(p)) for p in pts]
        A[cat].face(pts, mat, ts=ts, smooth=smooth)

def quad_v(ax, az, bx, bz, y0, y1, mat, cat='bake', tile=None, ts=1.0):
    """mur vertical de (ax,az) à (bx,bz) ; tile : largeur d'une tuile pour les textures « hauteur » (v = y / HC)"""
    pts = [(ax, y0, az), (bx, y0, bz), (bx, y1, bz), (ax, y1, az)]
    uvs = None
    if tile:
        L = math.hypot(bx - ax, bz - az); u0 = (ax + az) / tile
        uvs = [(u0, y0 / HC), (u0 + L / tile, y0 / HC), (u0 + L / tile, y1 / HC), (u0, y1 / HC)]
    A[cat].face(pts, mat, uvs, ts)

def floor_q(x0, x1, z0, z1, y, mat, cat='bake', ts=1.0, down=False, uvs=None):
    pts = [(x0, y, z1), (x1, y, z1), (x1, y, z0), (x0, y, z0)]
    if down: pts = pts[::-1]
    A[cat].face(pts, mat, uvs, ts)

def holed(x0, x1, z0, z1, fn, m=0.0):
    """rectangle percé à l'emplacement de la gaine d'ascenseur"""
    fn(x0, x1, z0, SH['z0'] - m); fn(x0, x1, SH['z1'] + m, z1); fn(x0, SH['x0'] - m, SH['z0'] - m, SH['z1'] + m); fn(SH['x1'] + m, x1, SH['z0'] - m, SH['z1'] + m)

def orient(V, F, c=None):
    """oriente les faces vers l'extérieur (formes convexes ou presque)"""
    if c is None: c = Vector(np.mean(V, 0))
    out = []
    for f in F:
        a, b, d = Vector(V[f[0]]), Vector(V[f[1]]), Vector(V[f[2]])
        n = (b - a).cross(d - a); m = Vector(np.mean([V[k] for k in f], 0))
        out.append(f if n.dot(m - c) >= 0 else f[::-1])
    return out

def sphere(nu=16, nv=10, top=1.0):
    """sphère unité ; top < 1 : calotte ouverte (de y = 1 jusqu'à l'angle top·π)"""
    V = [(0, 1, 0)]; F = []
    rings = max(1, round(nv * top)) if top < 1 else nv - 1
    for j in range(1, rings + 1):
        th = math.pi * j / nv
        for i in range(nu):
            ph = 2 * math.pi * i / nu
            V.append((math.sin(th) * math.cos(ph), math.cos(th), math.sin(th) * math.sin(ph)))
    for i in range(nu): F.append([0, 1 + (i + 1) % nu, 1 + i])
    for j in range(rings - 1):
        for i in range(nu):
            a = 1 + j * nu + i; b = 1 + j * nu + (i + 1) % nu
            F.append([a, b, b + nu, a + nu])
    if top >= 1:
        V.append((0, -1, 0)); last = len(V) - 1; base = 1 + (rings - 1) * nu
        for i in range(nu): F.append([base + i, base + (i + 1) % nu, last])
    return V, orient(V, F, Vector((0, 0, 0)))

def cylinder(p0, p1, r, seg=10, caps=True, r1=None):
    p0, p1 = Vector(p0), Vector(p1); ax = (p1 - p0).normalized()
    t = Vector((1, 0, 0)) if abs(ax.x) < .9 else Vector((0, 0, 1)); u = ax.cross(t).normalized(); w = ax.cross(u)
    r1 = r if r1 is None else r1
    V = []
    for p, rr in ((p0, r), (p1, r1)):
        for i in range(seg):
            a = 2 * math.pi * i / seg; V.append(tuple(p + (u * math.cos(a) + w * math.sin(a)) * rr))
    F = [[i, (i + 1) % seg, seg + (i + 1) % seg, seg + i] for i in range(seg)]
    if caps:
        F.append(list(range(seg))); F.append(list(range(seg, 2 * seg)))
    c = (p0 + p1) / 2
    out = []
    for f in F:
        a, b, d = Vector(V[f[0]]), Vector(V[f[1]]), Vector(V[f[2]]); n = (b - a).cross(d - a); m = Vector(np.mean([V[k] for k in f], 0))
        ref = m - c if len(f) == 4 else (m - c).project(ax)
        out.append(f if n.dot(ref) >= 0 else f[::-1])
    return V, out

def cyl(p0, p1, r, mat, cat='vbake', seg=10, caps=True, r1=None, ts=1.0, smooth=True):
    V, F = cylinder(p0, p1, r, seg, caps, r1); A[cat].mesh(V, F, mat, ts=ts, smooth=smooth)

def grid(w, d, nx, nz):
    V = [(-w / 2 + w * i / nx, 0, -d / 2 + d * j / nz) for j in range(nz + 1) for i in range(nx + 1)]
    F = [[j * (nx + 1) + i, (j + 1) * (nx + 1) + i, (j + 1) * (nx + 1) + i + 1, j * (nx + 1) + i + 1] for j in range(nz) for i in range(nx)]
    return V, F

def displace(V, fn):
    return [fn(Vector(v)) for v in V]

def vnoise(p, s=1.0, seed=0):
    """bruit lisse cheap (somme de sinus) pour les déformations"""
    x, y, z = p.x * s + seed, p.y * s + seed * 1.7, p.z * s - seed
    return (math.sin(x * 1.7 + math.sin(z * 1.3)) + math.sin(z * 2.1 + math.sin(y * 1.9 + x)) + math.sin(y * 2.7 + z * .7)) / 3

# ---------- lumières (pour le calcul seulement) ----------
LIGHTS = []
def area(x, y, z, sx, sz, power, color=(1, 1, 1), name='neon'):
    L = bpy.data.lights.new(name, 'AREA'); L.shape = 'RECTANGLE'; L.size = sx; L.size_y = sz; L.energy = power; L.color = color
    o = bpy.data.objects.new(name, L); scene.collection.objects.link(o); o.location = P(x, y, z); LIGHTS.append(o)
    return o

def point(x, y, z, power, color, radius=.1, name='lampe'):
    L = bpy.data.lights.new(name, 'POINT'); L.energy = power; L.color = color; L.shadow_soft_size = radius
    o = bpy.data.objects.new(name, L); scene.collection.objects.link(o); o.location = P(x, y, z); LIGHTS.append(o)
    return o

EXTRA = {'niveau': NIV}

# ---------- tissus (simulation Cloth) ----------
def drape(V, F, pins, colliders, frames=45, mass=.25, stiff=8, cat='bake', mat=None, seed=0, ts=1.0, shrink=0):
    """laisse tomber une toile (sommets V dans le repère du jeu) sur des volumes ; pins : sommets accrochés"""
    me = bpy.data.meshes.new('toile'); me.from_pydata([P(*v) for v in V], [], F); me.update()
    ob = bpy.data.objects.new('toile', me); scene.collection.objects.link(ob)
    if pins:
        vg = ob.vertex_groups.new(name='pin'); vg.add(pins, 1.0, 'REPLACE')
    cols = []
    for (CV, CF) in colliders:
        cm = bpy.data.meshes.new('obstacle'); cm.from_pydata([P(*v) for v in CV], [], CF); cm.update()
        co = bpy.data.objects.new('obstacle', cm); scene.collection.objects.link(co)
        mod = co.modifiers.new('col', 'COLLISION'); co.collision.thickness_outer = .012; co.collision.cloth_friction = 8
        cols.append(co)
    mod = ob.modifiers.new('tissu', 'CLOTH'); s = mod.settings
    s.quality = 6; s.mass = mass; s.tension_stiffness = stiff; s.compression_stiffness = stiff; s.bending_stiffness = .2
    s.air_damping = 2; s.shrink_min = shrink
    if pins: s.vertex_group_mass = 'pin'
    mod.collision_settings.distance_min = .008; mod.collision_settings.use_self_collision = False
    mod.point_cache.frame_start = 1; mod.point_cache.frame_end = frames
    scene.frame_start = 1; scene.frame_end = frames
    for f in range(1, frames + 1): scene.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); ev = ob.evaluated_get(dg); m2 = ev.to_mesh()
    out = [Q(v.co) for v in m2.vertices]
    ev.to_mesh_clear()
    for o in [ob] + cols: bpy.data.objects.remove(o, do_unlink=True)
    scene.frame_set(1)
    return out

def box_mesh(x0, x1, y0, y1, z0, z1):
    V = [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)]
    F = [[0, 1, 2, 3], [4, 7, 6, 5], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]]
    return V, orient(V, F)

def apply_M(V, M): return [tuple(M @ Vector(v)) for v in V]

# =====================================================================
#  PIÈCES COMMUNES
# =====================================================================
def neon_fixture(x, z, along, mat_body, mat_tube, y=HC, on=True, power=30, color=(1, 1, 1), broken=False, drop=.06):
    """réglette de néon (boîtier + diffuseur) accrochée au plafond, et sa lumière pour le calcul"""
    lx, lz = (1.3, .16) if along == 'x' else (.16, 1.3)
    yb = y - drop
    box(x - lx / 2, x + lx / 2, yb - .07, yb, z - lz / 2, z + lz / 2, mat_body, skip=('+y',))
    for s in (-1, 1):   # tiges
        px, pz = (x + s * lx * .35, z) if along == 'x' else (x, z + s * lz * .35)
        cyl((px, yb, pz), (px, y, pz), .006, mat_body, seg=4, caps=False)
    dx, dz = (lx / 2 - .04, lz / 2 - .03) if along == 'x' else (lx / 2 - .03, lz / 2 - .04)
    floor_q(x - dx, x + dx, z - dz, z + dz, yb - .071, mat_tube, cat='emit' if on else 'bake', down=True, uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])
    if on:
        area(x, yb - .08, z, lx - .1 if along == 'x' else .1, .1 if along == 'x' else lz - .1, power, color)
        o = LIGHTS[-1]
        if along == 'z': o.rotation_euler = (0, 0, math.pi / 2); o.data.size, o.data.size_y = lz - .1, .1

def hazard_post(x, z, w, mat_conc, mat_haz, top=HC):
    box(x - w / 2, x + w / 2, .9, top, z - w / 2, z + w / 2, mat_conc, skip=('+y', '-y'), ts=1.5)
    box(x - w / 2 - .005, x + w / 2 + .005, 0, .9, z - w / 2 - .005, z + w / 2 + .005, mat_haz, skip=('+y', '-y'), ts=.9)

def decal_quad(pts, mat, uv=(0, 0, 1, 1)):
    u0, v0, u1, v1 = uv
    A['deco'].face(pts, mat, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

def floor_decal(cx, cz, w, d, ry, mat, uv=(0, 0, 1, 1), y=.004):
    c, s = math.cos(ry), math.sin(ry)
    pts = []
    for (a, b) in ((-w / 2, d / 2), (w / 2, d / 2), (w / 2, -d / 2), (-w / 2, -d / 2)):
        pts.append((cx + a * c + b * s, y, cz - a * s + b * c))
    decal_quad(pts, mat, uv)

def wall_decal(cx, cy, cz, w, h, nx, nz, mat, uv=(0, 0, 1, 1), off=.006, cat='deco'):
    """panneau plaqué contre un mur de normale (nx, nz)"""
    rx, rz = nz, -nx   # vers la droite pour qui regarde le mur
    x, z = cx + nx * off, cz + nz * off
    pts = [(x - rx * w / 2, cy - h / 2, z - rz * w / 2), (x + rx * w / 2, cy - h / 2, z + rz * w / 2),
           (x + rx * w / 2, cy + h / 2, z + rz * w / 2), (x - rx * w / 2, cy + h / 2, z - rz * w / 2)]
    a, b, c = Vector(pts[0]), Vector(pts[1]), Vector(pts[2]); n = (b - a).cross(c - a)
    if n.x * nx + n.z * nz < 0:   # mauvais sens : on retourne et on garde l'image à l'endroit
        pts = [pts[1], pts[0], pts[3], pts[2]]
    u0, v0, u1, v1 = uv
    A[cat].face(pts, mat, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])

# =====================================================================
#  −1 : PARKING
# =====================================================================
def build_m1():
    m_floor = material('sol_parking', T.sol_parking(G))
    m_ceil = material('plafond_parking', T.plafond_parking(G))
    m_wall = material('mur_parking', T.mur_parking(G))
    m_conc = material('beton_poteau', T.beton(G, 512, (176, 175, 168)))
    m_beam = material('beton_poutre', T.beton(G, 512, (168, 166, 158), .4))
    m_haz = material('rayures', T.rayures())
    m_galva = material('galva', T.metal_galva(G))
    m_red = material('peinture_rouge', T.peinture(G, (178, 34, 30)))
    m_grey = material('peinture_grise', T.peinture(G, (92, 98, 104)))
    m_white = material('peinture_blanche', T.peinture(G, (225, 225, 218), k=.08))
    m_dark = material('metal_sombre', T.peinture(G, (44, 46, 50)))
    m_tube = material('emit_neon', color=(1, 1, 1), emit=(1, 1, 1), strength=4)
    m_door = material('porte_grise', T.peinture(G, (120, 126, 130)))
    m_rubber = material('butee', T.beton(G, 256, (70, 70, 72)))
    m_paint = material('deco_marquages', T.peinture_sol(), alpha=True)
    m_white_line = material('deco_ligne', T.peinture(G, (236, 236, 226), k=.15))
    m_yel_line = material('deco_ligne_jaune', T.peinture(G, (236, 190, 50), k=.15))
    m_oil = material('deco_huile', T.tache_huile(G), alpha=True)
    m_hatch = material('deco_hachures', hatch_img(), alpha=True)
    m_proxy = material('proxy', color=(.3, .3, .3))
    m_plaq = material('plaques_poteaux', plaques_img())

    # sol, plafond (percés à la gaine), murs ; ouverture de la rampe à l'est (z ∈ [-2.6, 2.6])
    holed(-E, E, -E, E, lambda a, b, c, d: floor_q(a, b, c, d, 0, m_floor, ts=4))
    holed(-E, E, -E, E, lambda a, b, c, d: floor_q(a, b, c, d, HC, m_ceil, ts=5, down=True))
    RZ = 2.6
    quad_v(-E, -E, E, -E, 0, HC, m_wall, tile=4)            # nord (normale +z)
    quad_v(E, E, -E, E, 0, HC, m_wall, tile=4)              # sud
    quad_v(-E, E, -E, -E, 0, HC, m_wall, tile=4)            # ouest
    quad_v(E, -E, E, -RZ, 0, HC, m_wall, tile=4); quad_v(E, RZ, E, E, 0, HC, m_wall, tile=4)   # est, de part et d'autre de la rampe
    # rampe vers la sortie : monte vers l'est, fermée par un rideau métallique
    X0, X1, X2 = E, 16.0, 22.0; ry = lambda x: 0 if x <= X1 else (x - X1) / (X2 - X1) * 1.25
    xs = [X0, X1] + [X1 + (X2 - X1) * k / 6 for k in range(1, 7)]
    for a, b in zip(xs[:-1], xs[1:]):
        A['bake'].face([(a, ry(a), RZ), (b, ry(b), RZ), (b, ry(b), -RZ), (a, ry(a), -RZ)], m_floor, ts=4)
        A['bake'].face([(a, max(HC, ry(a) + 2.6), -RZ), (b, max(HC, ry(b) + 2.6), -RZ), (b, max(HC, ry(b) + 2.6), RZ), (a, max(HC, ry(a) + 2.6), RZ)], m_ceil, ts=5)
        for s in (-1, 1):
            pts = [(a, ry(a), s * RZ), (b, ry(b), s * RZ), (b, max(HC, ry(b) + 2.6), s * RZ), (a, max(HC, ry(a) + 2.6), s * RZ)]
            if s > 0: pts = [pts[1], pts[0], pts[3], pts[2]]
            A['bake'].face(pts, m_wall, ts=4)
    # rideau métallique (ondulé) et son cadre jaune et noir
    yb = ry(X2); m_shut = material('rideau', rideau_img())
    A['bake'].face([(X2, yb, -RZ), (X2, yb, RZ), (X2, yb + 2.6, RZ), (X2, yb + 2.6, -RZ)], m_shut, [(0, 0), (1, 0), (1, 1), (0, 1)])
    for s in (-1, 1): box(X2 - .25, X2, yb, yb + 2.6, s * RZ - .2 if s > 0 else -RZ, s * RZ if s > 0 else -RZ + .2, m_haz, ts=.6)
    box(X2 - .3, X2, yb + 2.3, yb + 2.6, -RZ, RZ, m_dark)
    # bordures de la rampe et marquage
    for s in (-1, 1): box(E, X2, 0, .15, s * RZ - (.25 if s > 0 else 0), s * RZ + (0 if s > 0 else .25), m_haz, ts=.6)
    # barrière levante à l'entrée de la rampe
    bx = E - .6
    box(bx - .2, bx + .2, 0, 1.05, -RZ + .05, -RZ + .45, m_grey); box(bx - .21, bx + .21, 1.05, 1.1, -RZ + .04, -RZ + .46, m_dark)
    box(bx - .04, bx + .04, .93, 1.0, -RZ + .45, RZ - .2, material('barriere', barrier_img()), ts=1)
    solid(bx - .2, bx + .2, -RZ + .05, -RZ + .45)
    # gaine d'ascenseur : habillage (la page dessine la cabine et les portes)
    sx0, sx1, sz0, sz1 = SH['x0'] - .02, SH['x1'] + .002, SH['z0'] - .02, SH['z1'] + .02
    m_clad = material('habillage_gaine', T.peinture(G, (196, 200, 204), k=.1))
    quad_v(sx0, sz1, sx1, sz1, 0, HC, m_clad, ts=1)                  # sud
    quad_v(sx1, sz0, sx0, sz0, 0, HC, m_clad, ts=1)                  # nord
    quad_v(sx0, sz0, sx0, sz1, 0, HC, m_clad, ts=1)                  # ouest
    d0, d1 = SH['door0'] - .09, SH['door1'] + .09
    quad_v(sx1, sz1, sx1, d1, 0, HC, m_clad, ts=1); quad_v(sx1, d0, sx1, sz0, 0, HC, m_clad, ts=1); quad_v(sx1, d1, sx1, d0, 2.34, HC, m_clad, ts=1)
    wall_decal(sx1, 2.6, (d0 + d1) / 2, .9, .22, 1, 0, material('emit_ascenseur', T.panneau('ASCENSEUR', (24, 60, 120), taille=120), emit=True, strength=1.4), off=.05, cat='emit')
    # zone piétonne hachurée devant l'ascenseur et passage piéton jusqu'à l'allée
    floor_decal(SH['x1'] + 1.05, -8.5, 2.1, 2.2, 0, m_hatch)
    for k in range(6): floor_decal(-4.9 + k * .45, -8.6, .28, 1.6, 0, m_white_line)
    # poteaux, poutres, butées, numéros
    PX = [-12.1, -7.3, -2.5, 2.5, 7.3, 12.1]; PZ = [-12.3, -7.3, 7.3, 12.3]
    near_shaft = lambda x, z, m=1.0: SH['x0'] - m < x < SH['x1'] + m and SH['z0'] - m < z < SH['z1'] + m
    for px in PX:
        for pz in PZ:
            if near_shaft(px, pz): continue
            hazard_post(px, pz, .5, m_conc, m_haz, top=HC - .42); solid(px - .27, px + .27, pz - .27, pz + .27)
            cell = (pz > 0) * 6 + PX.index(px); u0, v0 = (cell % 4) * .25, 1 - (cell // 4 + 1) * .25
            for nx, nz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                wall_decal(px + nx * .25, 1.55, pz + nz * .25, .36, .36, nx, nz, m_plaq, (u0, v0, u0 + .25, v0 + .25), off=.004)
            if R.random() < .35:   # extincteur
                ex, ez = px + .32, pz
                cyl((ex, .62, ez), (ex, 1.05, ez), .075, m_red, seg=12); cyl((ex, 1.05, ez), (ex, 1.13, ez), .03, m_dark, seg=8)
                box(ex - .02, ex + .02, 1.05, 1.15, ez - .02, ez + .08, m_dark)
    # poutres (deux directions) sous la dalle
    for px in PX:
        for z0, z1 in ((-E, SH['z0'] - .05), (SH['z1'] + .05, E)) if abs(px - -7.3) < .01 else ((-E, E),):
            box(px - .22, px + .22, HC - .42, HC, z0, z1, m_beam, skip=('+y',), ts=1.5)
    for pz in PZ:
        for x0, x1 in ((-E, SH['x0'] - .05), (SH['x1'] + .05, E)) if abs(pz - -7.3) < .01 else ((-E, E),):
            box(x0, x1, HC - .42, HC, pz - .2, pz + .2, m_beam, skip=('+y',), ts=1.5)
    # gaine de ventilation (galva) le long de l'allée, avec suspentes ; tuyaux rouges de sprinklers
    box(-E, E, 2.05, 2.38, 1.3, 2.05, m_galva, skip=(), ts=1.0)
    for x in np.arange(-13.5, 14, 2.4):
        for s in (1.32, 2.03): cyl((x, 2.38, s), (x, HC - .42, s), .008, m_dark, seg=4, caps=False)
    for z in (-11.0, -6.0, 6.0, 11.0):
        cyl((-E, 2.5, z), (E, 2.5, z), .03, m_red, seg=8, caps=False)
        for x in np.arange(-13.2, 14, 3.0):
            cyl((x, 2.5, z), (x, 2.38, z), .012, m_red, seg=6); cyl((x, 2.38, z), (x, 2.36, z), .025, material('laiton', color=srgb((180, 150, 80))), seg=8)
    # chemins de câbles le long des murs nord et sud
    for s in (-1, 1):
        z = s * (E - .25)
        box(-E, E, 2.3, 2.34, z - .15, z + .15, m_galva, ts=1)
    # places : lignes, butées, numéros, taches d'huile
    XS = [2.5, 4.9, 7.3, 9.7, 12.1, 14.5]; ROWS = [(2.5, 7.3), (9.9, 14.7)]
    bays = []; num = 0
    for sz in (-1, 1):
        for za, zb in ROWS:
            for sx in (-1, 1):
                for i, xl in enumerate(XS):
                    x = sx * xl
                    floor_decal(x, sz * (za + zb) / 2, .12, zb - za, 0, m_white_line)
                    if i < len(XS) - 1:
                        cx, cz = sx * (xl + 1.2), sz * (za + zb) / 2
                        inner = za == 2.5
                        back = sz * (zb - .55) if inner else sz * (za + .55)
                        front = sz * za if inner else sz * zb
                        if near_shaft(cx, back, .6): continue
                        bays.append((cx, cz, sz, inner))
                        box(cx - .6, cx + .6, 0, .12, back - .08, back + .08, m_rubber, ts=.5)
                        u = (num % 4) * .25; v = 1 - .5 - ((num // 4) % 4) * .125
                        floor_decal(cx, front - sz * .55, .9, .45, 0 if sz < 0 else math.pi, m_paint, (u, v - .125, u + .25, v)); num += 1
                        if R.random() < .4: floor_decal(cx + R.uniform(-.4, .4), cz + R.uniform(-1, 1), R.uniform(.6, 1.3), R.uniform(.6, 1.3), R.random() * 6, m_oil)
            zl = sz * (7.3 if za == 2.5 else 9.9)
            for sx in (-1, 1): floor_decal(sx * (E + 2.5) / 2, zl, E - 2.5, .12, 0, m_white_line)
    # flèches et STOP au sol
    for x, z, r in [(-9, 1.2, -math.pi / 2), (-3.5, 1.2, -math.pi / 2), (3.5, 1.2, -math.pi / 2), (9, 1.2, -math.pi / 2), (-9, -1.2, math.pi / 2), (3.5, -1.2, math.pi / 2), (9, -1.2, math.pi / 2),
                    (1.2, 9, 0), (-1.2, -9, math.pi), (1.2, -11, 0), (-1.2, 11, math.pi), (-11.5, -8.6, -math.pi / 2), (11.5, 8.6, math.pi / 2)]:
        floor_decal(x, z, .9, 1.8, r, m_paint, (0, .5, .5, 1))
    floor_decal(-2.9, 0, 1.6, .8, -math.pi / 2, m_paint, (.5, .75, 1, 1)); floor_decal(2.9, 0, 1.6, .8, math.pi / 2, m_paint, (.5, .75, 1, 1))
    floor_decal(-4.3, -8.6, 1.5, .5, -math.pi / 2, m_paint, (.5, .5, 1, .75))
    # néons (blanc froid), en lignes au-dessus des allées
    for x in (-13.4, -9.7, -4.9, 0, 4.9, 9.7, 13.4):   # entre les poutres
        for z in (0, -8.6, 8.6):
            if near_shaft(x, z, .9): continue
            neon_fixture(x, z, 'x', m_white, m_tube, on=True, power=26, color=(.92, .97, 1.0))
    for z in (-9.8, -4.9, 4.9, 9.8):
        neon_fixture(0, z, 'z', m_white, m_tube, power=26, color=(.92, .97, 1.0))
    # panneaux suspendus, sorties de secours
    hang = lambda txt, bg, x, z, ry, arrow=None: hanging_sign(txt, bg, x, z, ry, m_dark, arrow)
    hang('SORTIE', (22, 120, 60), 0, -3.2, 0, '→'); hang('SORTIE', (22, 120, 60), 6, 3.2, math.pi, '→')
    hang('ASCENSEUR', (24, 60, 120), -3.0, -5.0, math.pi / 2, '←'); hang('NIVEAU  −1', (24, 60, 120), 9.0, -3.2, 0)
    hang('ASCENSEUR', (24, 60, 120), -3.0, 5.0, math.pi / 2, '↑')
    for (x, z, nx, nz) in [(-E, 0, 1, 0), (0, E, 0, -1), (0, -E, 0, 1)]:
        emergency_door(x, z, nx, nz, m_door, m_dark)
    # grand « −1 » peint au pochoir sur les murs
    m_big = material('deco_niveau', big_level_img('−1', (240, 196, 50)), alpha=True)
    for (x, z, nx, nz) in [(-E, -5, 1, 0), (E, 8, -1, 0), (6, -E, 0, 1), (-6, E, 0, -1)]:
        wall_decal(x, 1.7, z, 1.4, 1.4, nx, nz, m_big, off=.006)
    # robinets d'incendie (coffret rouge) et caisse automatique près de l'ascenseur
    for (x, z, nx, nz) in [(-E, 8, 1, 0), (E, -8, -1, 0), (8, E, 0, -1)]:
        wall_box(x, 1.2, z, .7, .8, .25, nx, nz, m_red); wall_decal(x + nx * .25, 1.2, z + nz * .25, .5, .18, nx, nz, sign_mat('ria', 'R.I.A', (178, 34, 30)), off=.003)
    kx, kz = -5.6, -10.4
    box(kx - .35, kx + .35, 0, 1.6, kz - .3, kz + .3, m_grey); box(kx - .37, kx + .37, 1.6, 1.68, kz - .32, kz + .32, m_dark)
    wall_decal(kx, 1.25, kz + .3, .4, .3, 0, 1, material('emit_ecran', T.panneau('PAYER ICI', (20, 40, 70), (180, 230, 255), 512, 384, 70), emit=True, strength=1.2), off=.004, cat='emit')
    wall_decal(kx, .8, kz + .3, .5, .25, 0, 1, sign_mat('caisse', 'CAISSE', (40, 46, 52)), off=.004)
    solid(kx - .35, kx + .35, kz - .3, kz + .3)
    # voitures garées (dessinées par la page) : volumes d'ombre pour le calcul
    COLS = ['b8322a', 'e8e4da', '3a7bd5', '2f2f33', '6b8f71', '8a2f5a', 'd9d4c4', '9aa1a8', '1f3f6b', 'f2b33d', '5a5f66', 'f4f4f0']
    cars = []
    for (cx, cz, sz, inner) in bays:
        if R.random() > .45: continue
        typ = 'citadine' if R.random() < .5 else 'berline'; L = 3.9 if typ == 'citadine' else 4.5
        ry = (math.pi / 2 if R.random() < .5 else -math.pi / 2) + R.uniform(-.04, .04); cx2 = cx + R.uniform(-.12, .12); cz2 = cz + R.uniform(-.2, .2)
        cars.append([round(cx2, 3), round(cz2, 3), round(ry, 4), typ, '#' + R.choice(COLS)])
        M = TR(cx2, 0, cz2, ry)
        V, F = box_mesh(-L / 2, L / 2, .18, .85, -.86, .86); A['proxy'].mesh(V, F, m_proxy, M=M)
        V, F = box_mesh(-L / 2 + 1.0, L / 2 - 1.2, .85, 1.38, -.74, .74); A['proxy'].mesh(V, F, m_proxy, M=M)
        solid(cx2 - .95, cx2 + .95, cz2 - L / 2 - .1, cz2 + L / 2 + .1)
    EXTRA['voitures'] = cars
    # lumières d'ambiance : un peu de lumière vient de la rampe
    area(17.5, 2.4, 0, 3, 4, 60, (1, .97, .9), 'rampe')
    return dict(world=(.55, .58, .62), world_k=.04)

def plaques_img(n=1024):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (n, n), (250, 250, 246)); d = ImageDraw.Draw(im); c = n // 4
    for i in range(12):
        x, y = (i % 4) * c, (i // 4) * c; col = (24, 60, 120) if i < 6 else (150, 30, 30)
        d.rectangle([x + 10, y + 10, x + c - 10, y + c - 10], fill=col)
        d.rectangle([x + 22, y + 22, x + c - 22, y + c - 22], outline=(250, 250, 246), width=6)
        d.text((x + c / 2, y + c / 2), 'AB'[i >= 6] + str(i % 6 + 1), font=T.font(120, 'black'), fill=(255, 255, 255), anchor='mm')
    return im

def hatch_img(n=512):
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for k in range(-n, 2 * n, 64): d.line([(k, n), (k + n, 0)], fill=(240, 196, 50, 230), width=22)
    d.rectangle([6, 6, n - 7, n - 7], outline=(240, 196, 50, 240), width=14)
    return im

def rideau_img(w=512, h=512):
    from PIL import Image, ImageDraw
    im = Image.fromarray(T.rgb(T.metal_galva(G, 512))); d = ImageDraw.Draw(im)
    for y in range(0, h, 16): d.line([(0, y), (w, y)], fill=(90, 94, 98), width=4); d.line([(0, y + 6), (w, y + 6)], fill=(210, 214, 216), width=2)
    d.rectangle([w * .3, h * .35, w * .7, h * .5], fill=(200, 30, 30)); d.text((w / 2, h * .425), 'FERMÉ', font=T.font(52, 'black'), fill=(255, 255, 255), anchor='mm')
    return im

def barrier_img(n=256):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (n, n), (240, 240, 236)); d = ImageDraw.Draw(im)
    for k in range(0, n, 64): d.rectangle([k, 0, k + 32, n], fill=(200, 30, 30))
    return im

def big_level_img(txt, col, n=512):
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.ellipse([20, 20, n - 20, n - 20], outline=col + (230,), width=26)
    d.text((n / 2, n / 2 + 10), txt, font=T.font(300, 'black'), fill=col + (235,), anchor='mm')
    a = np.array(im); a[..., 3] = (a[..., 3] * np.clip(G.noise(n, 2) * .2 + .9, 0, 1)).astype(np.uint8)
    return T.Image.fromarray(a)

SIGNS = {}
def sign_mat(key, txt, bg=(250, 250, 246), fg=None):
    if key in SIGNS: return SIGNS[key]
    fg = fg or ((30, 30, 30) if sum(bg) > 400 else (255, 255, 255))
    m = material('panneau_' + key, T.panneau(txt, bg, fg, 512, 512 if len(txt) <= 3 else 192, 300 if len(txt) <= 3 else 110, bord=fg if len(txt) <= 3 else None))
    SIGNS[key] = m
    return m

def hanging_sign(txt, bg, x, z, ry, m_dark, arrow=None):
    m = material('emit_pan_' + txt.replace(' ', '').replace('−', 'm') + (arrow or ''), T.panneau(txt, bg, fleche=arrow), emit=True, strength=1.2)
    c, s = math.cos(ry), math.sin(ry); w, h, y = 1.5, .38, HC - .78
    for side in (1, -1):
        nx, nz = s * side, c * side
        wall_decal(x + nx * .03, y, z + nz * .03, w, h, nx, nz, m, off=0, cat='emit')
    M = TR(x, 0, z, ry); V, F = box_mesh(-w / 2 - .02, w / 2 + .02, y - h / 2 - .02, y + h / 2 + .02, -.028, .028); A['bake'].mesh(V, F, m_dark, M=M)
    for k in (-1, 1): cyl(tuple(M @ Vector((k * w * .4, y + h / 2, 0))), tuple(M @ Vector((k * w * .4, HC, 0))), .006, m_dark, seg=4, caps=False)

def emergency_door(x, z, nx, nz, m_door, m_dark):
    rx, rz = -nz, nx
    w, h = 1.0, 2.1
    M = Matrix(((rx, 0, nx, x), (0, 1, 0, 0), (rz, 0, nz, z), (0, 0, 0, 1)))
    V, F = box_mesh(-w / 2 - .08, w / 2 + .08, 0, h + .08, -.02, .05); A['bake'].mesh(V, F, m_dark, M=M)
    V, F = box_mesh(-w / 2, w / 2, 0, h, -.02, .07); A['bake'].mesh(V, F, m_door, M=M)
    V, F = box_mesh(-w / 2 + .1, w / 2 - .1, .95, 1.0, .07, .13); A['bake'].mesh(V, F, material('barre_antipanique', color=srgb((40, 120, 60))), M=M)
    m = material('emit_issue', T.panneau('ISSUE DE SECOURS', (20, 140, 60), taille=80, w=1024, h=256), emit=True, strength=1.6)
    wall_decal(x, h + .3, z, .9, .22, nx, nz, m, off=.03, cat='emit')
    area(x + nx * .2, h + .3, z + nz * .2, .3, .3, 3, (.3, 1, .45), 'issue')

def wall_box(x, y, z, w, h, d, nx, nz, mat):
    rx, rz = nz, -nx
    M = Matrix(((rx, 0, nx, x), (0, 1, 0, 0), (rz, 0, nz, z), (0, 0, 0, 1)))
    V, F = box_mesh(-w / 2, w / 2, y - h / 2, y + h / 2, 0, d); A['bake'].mesh(V, F, mat, M=M)

# =====================================================================
#  −2 : SOUS-SOL GLAUQUE
# =====================================================================
def build_m2():
    m_floor = material('sol_sale', T.sol_sale(G))
    m_ceil = material('plafond_sale', T.plafond_sale(G))
    m_wall = material('mur_parpaing', T.mur_parpaing(G))
    m_wall2 = material('mur_parpaing_nu', T.mur_parpaing(G, peint=False))
    m_rust = material('rouille', T.rouille(G))
    m_pipe = material('tuyau_gris', T.peinture(G, (78, 82, 84), k=.35))
    m_dark = material('metal_sombre', T.peinture(G, (40, 40, 42)))
    m_tube = material('emit_neon_jaune', color=(1, .95, .75), emit=(1, .93, .7), strength=3)
    m_dead = material('neon_mort', color=srgb((150, 150, 140)))
    m_body = material('reglette_sale', T.peinture(G, (150, 146, 130), k=.4))
    m_tags = material('deco_tags', T.atlas_tags(G), alpha=True)
    m_mural = material('deco_fresque', T.fresque(G), alpha=True)
    m_puddle = material('deco_flaque', T.flaque(G), alpha=True)
    m_stain = material('deco_aureole', T.coulure_sol(G), alpha=True)
    m_paper = material('deco_papiers', T.papier(G), alpha=True)
    m_grate = material('grille', T.grille())
    m_proxy = material('proxy', color=(.3, .3, .3))
    m_wood = material('bois', T.bois_palette(G))
    m_cart = material('carton', T.carton(G)); m_cart2 = material('carton_sale', T.carton(G, scotch=False, texte=False))

    BLOCKS = [(-H, -SW, -H, SH['z0']), (-H, -SW, SH['z1'], -SW), (-H, SH['x0'], SH['z0'], SH['z1']), (SW, H, -H, -SW),
              (-H, -SW, SW, AL[0]), (-H, -SW, AL[1], H), (SW, AL[0], SW, H), (AL[1], H, SW, H)]
    # sol et plafond seulement dans les passages (rien sous les îlots ni dans la gaine)
    xs = sorted({-E, E, SH['x0'], SH['x1']} | {v for bk in BLOCKS for v in bk[:2]}); zs = sorted({-E, E, SH['z0'], SH['z1']} | {v for bk in BLOCKS for v in bk[2:]})
    inside = lambda x, z: any(bk[0] < x < bk[1] and bk[2] < z < bk[3] for bk in BLOCKS) or (SH['x0'] < x < SH['x1'] and SH['z0'] < z < SH['z1'])
    for z0, z1 in zip(zs[:-1], zs[1:]):
        run = None
        for i in range(len(xs)):
            ok = i < len(xs) - 1 and not inside((xs[i] + xs[i + 1]) / 2, (z0 + z1) / 2)
            if ok and run is None: run = xs[i]
            if not ok and run is not None:
                floor_q(run, xs[i], z0, z1, 0, m_floor, ts=3); floor_q(run, xs[i], z0, z1, HC, m_ceil, ts=3, down=True); run = None
    faces = []   # murs visibles (pour les tags) : (ax, az, bx, bz, nx, nz)
    for k, (ax, az, bx, bz, nx, nz) in enumerate([(-E, -E, E, -E, 0, 1), (E, E, -E, E, 0, -1), (-E, E, -E, -E, 1, 0), (E, -E, E, E, -1, 0)]):
        quad_v(ax, az, bx, bz, 0, HC, m_wall if k % 2 else m_wall2, tile=3); faces.append((ax, az, bx, bz, nx, nz))
    def open_at(x, z):
        return -E < x < E and -E < z < E and not any(b[0] < x < b[1] and b[2] < z < b[3] for b in BLOCKS) \
            and not (SH['x0'] < x < SH['x1'] and SH['z0'] < z < SH['z1'])
    for (x0, x1, z0, z1) in BLOCKS:
        for (ax, az, bx, bz, nx, nz) in [(x0, z1, x1, z1, 0, 1), (x1, z1, x1, z0, 1, 0), (x1, z0, x0, z0, 0, -1), (x0, z0, x0, z1, -1, 0)]:
            L = math.hypot(bx - ax, bz - az); n = max(1, round(L / .1)); run = None
            for k in range(n + 1):   # tronçons de 10 cm : on ne garde que ceux qui donnent sur un passage
                vis = k < n and open_at(ax + (bx - ax) * (k + .5) / n + nx * .2, az + (bz - az) * (k + .5) / n + nz * .2)
                if vis and run is None: run = k
                if not vis and run is not None:
                    a, b = run / n, k / n; p0 = (ax + (bx - ax) * a, az + (bz - az) * a); p1 = (ax + (bx - ax) * b, az + (bz - az) * b)
                    quad_v(p0[0], p0[1], p1[0], p1[1], 0, HC, m_wall if (x0 + z0) % 2 < 1 else m_wall2, tile=3); faces.append((p0[0], p0[1], p1[0], p1[1], nx, nz)); run = None
        solid(x0, x1, z0, z1)
    # gaine : habillage en parpaings nus côté couloir
    quad_v(SH['x1'] + .002, SH['z1'], SH['x1'] + .002, SH['door1'] + .09, 0, HC, m_wall2, tile=3)
    quad_v(SH['x1'] + .002, SH['door0'] - .09, SH['x1'] + .002, SH['z0'], 0, HC, m_wall2, tile=3)
    quad_v(SH['x1'] + .002, SH['door1'] + .09, SH['x1'] + .002, SH['door0'] - .09, 2.34, HC, m_wall2, tile=3)
    # tags : beaucoup, à hauteur d'homme, de tailles variées
    for (ax, az, bx, bz, nx, nz) in faces:
        L = math.hypot(bx - ax, bz - az)
        if L < 1.2: continue
        n = max(1, int(L / 2.2 * R.uniform(.7, 1.2)))
        for k in range(n):
            t = (k + R.uniform(.15, .85)) / n; w = R.uniform(1.0, 2.2); h = w / 2
            cell = R.randrange(16); u0, v0 = (cell % 4) * .25, 1 - (cell // 4 + 1) * .25
            wall_decal(ax + (bx - ax) * t, R.uniform(.45, 1.1) + h / 2, az + (bz - az) * t, w, h, nx, nz, m_tags, (u0, v0, u0 + .25, v0 + .25), off=.006 + k * .0005)
    # la fresque, en face du couloir de l'ascenseur
    wall_decal(SW, 1.45, -9.0, 5.6, 1.4, -1, 0, m_mural, off=.008)
    # tuyaux rouillés et gaines au plafond, le long des rues, avec colliers ; câbles qui pendent
    def pipe_run(p0, p1, r, mat, y):
        cyl((p0[0], y, p0[1]), (p1[0], y, p1[1]), r, mat, seg=10, caps=False)
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1]); n = int(L / 2)
        for k in range(n + 1):
            t = k / max(n, 1); x, z = p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t
            cyl((x, y + r, z), (x, HC, z), .01, m_dark, seg=4, caps=False)
    pipe_run((-E, -1.8), (E, -1.8), .11, m_rust, HC - .3); pipe_run((-E, -2.2), (E, -2.2), .05, m_pipe, HC - .2)
    pipe_run((1.8, -E), (1.8, E), .11, m_rust, HC - .3); pipe_run((2.15, -E), (2.15, E), .04, m_pipe, HC - .18)
    pipe_run((-E, 13.6), (E, 13.6), .07, m_pipe, HC - .25); pipe_run((-13.6, -E), (-13.6, E), .07, m_rust, HC - .25)
    pipe_run((13.6, -E), (13.6, E), .06, m_pipe, HC - .22); pipe_run((-E, -13.6), (E, -13.6), .06, m_rust, HC - .22)
    m_cable = material('cable', color=srgb((20, 20, 20)))
    for (x0, z0, x1, z1, sag) in [(-6, -1, -2, -3.5, .7), (3, 1, 6, 3.6, .9), (-2.5, 6, -3.8, 9.5, .6), (8, -3.8, 11, -1, .8), (12.5, 8, 14.2, 11, .5), (-12, -13.2, -9, -14.3, .6)]:
        pts = [(x0 + (x1 - x0) * t, HC - .05 - sag * 4 * t * (1 - t), z0 + (z1 - z0) * t) for t in np.linspace(0, 1, 12)]
        for a, b in zip(pts[:-1], pts[1:]): cyl(a, b, .012, m_cable, seg=5, caps=False)
    # bouches d'égout
    for (x, z) in [(0, 0), (0, -9), (-9, 0), (9, 0), (0, 9), (13.6, 13.6)]:
        box(x - .3, x + .3, 0, .006, z - .3, z + .3, m_grate, ts=.6)
    # néons : une partie marche (lumière jaunâtre), d'autres sont morts, un clignote (animé par la page), un pend
    NEONS = [(-12.2, 0, 'x', 1), (-6.6, 0, 'x', 1), (-1.2, 0, 'x', 0), (6.4, 0, 'x', 1), (11.8, 0, 'x', 0),
             (0, -12.4, 'z', 1), (0, -8.4, 'z', 1), (0, -4.4, 'z', 'c'), (0, 5.6, 'z', 1), (0, 11.6, 'z', 0),
             (-6.0, -8.5, 'x', 1), (-8.5, 8.5, 'x', 1), (8.5, 8.5, 'z', 1), (8.5, 13.6, 'x', 0), (-8, 13.6, 'x', 1), (4, 13.6, 'x', 1),
             (13.6, -8, 'z', 1), (13.6, 6, 'z', 0), (-13.6, -7, 'z', 1), (-13.6, 6, 'z', 0), (6, -13.6, 'x', 1), (-6, -13.6, 'x', 0), (13.6, -13.6, 'x', 1), (-13.6, 13.6, 'z', 1)]
    COLN = (1.0, .87, .55)
    flick = []
    for (x, z, a, s) in NEONS:
        if s == 'c':
            neon_fixture(x, z, a, m_body, m_dead, on=False); flick.append([x, z, a])
        else:
            neon_fixture(x, z, a, m_body, m_tube if s else m_dead, on=bool(s), power=22, color=COLN)
    EXTRA['clignote'] = flick
    # néon décroché qui pend d'un côté
    M = TR(9.2, HC - .55, -1.1, .4, 0, .62); V, F = box_mesh(-.65, .65, -.035, .035, -.08, .08); A['vbake'].mesh(V, F, m_body, M=M)
    cyl((9.75, HC - .19, -1.05), (9.75, HC, -1.05), .004, m_dark, seg=4, caps=False)
    # --- le campement ---
    fires = []
    TENTS = [(-11.2, -3.2, 0, (60, 92, 120)), (-8.3, -3.3, .25, (92, 108, 58)), (8.6, 3.2, math.pi, (150, 80, 40)), (11.3, 3.4, math.pi + .2, (110, 64, 96)),
             (-3.3, 10.9, math.pi / 2, (70, 110, 110)), (3.3, -10.6, -math.pi / 2, (130, 120, 60)), (-3.3, -11.0, math.pi / 2, (60, 70, 110))]
    tent_mats = {}
    for i, (x, z, ry, col) in enumerate(TENTS):
        tent(x, z, ry, col, i, tent_mats)
    # matelas avec couverture tombée dessus (simulation de tissu), duvets
    m_mat = material('matelas', T.matelas(G))
    BED = [(-6.0, -3.6, .08, (150, 40, 40), (60, 60, 70)), (12.9, 3.7, math.pi - .1, (60, 90, 60), (200, 180, 120)), (-3.6, 7.8, math.pi / 2 + .1, (40, 60, 120), (170, 170, 160))]
    for i, (x, z, ry, c1, c2) in enumerate(BED):
        mattress(x, z, ry, m_mat, material('couverture_%d' % i, T.couverture(G, c1, c2)), i)
    # abris de bâche contre les murs
    m_tarp = material('bache', T.bache(G))
    shelter(3.35, 8.0, -math.pi / 2, m_tarp)    # contre le mur est de la rue sud
    shelter(5.95, 3.35, math.pi, m_tarp)        # contre le mur de l'îlot sud-est
    # chariots de supermarché remplis
    m_chrome = material('chariot', color=srgb((150, 154, 158)))
    for (x, z, ry) in [(-1.6, -3.1, .3), (10.2, -3.4, -.2), (-3.0, 13.2, 1.4)]:
        cart(x, z, ry, m_chrome); solid(x - .6, x + .6, z - .6, z + .6)
    # fût où brûle un feu, avec caisses autour ; lanternes et bougies
    bx, bz = 1.4, -1.1
    barrel(bx, bz, m_rust); fires.append([bx, .95, bz, .26]); solid(bx - .4, bx + .4, bz - .4, bz + .4)
    point(bx, 1.05, bz, 260, (1.0, .52, .2), .3, 'feu'); point(bx, .7, bz, 40, (1.0, .45, .15), .2, 'braises')
    for (x, z, ry) in [(2.5, -1.6, .4), (.4, -2.0, -.3), (1.9, .1, 1.1)]:
        crate(x, z, ry, m_wood)
    pallet_stack(-12.2, 3.6, .1, m_wood, 4); solid(-12.9, -11.5, 3.0, 4.2)
    pallet_stack(12.0, -3.7, 1.57, m_wood, 2); solid(11.5, 12.5, -4.4, -3.0)
    m_lant = material('emit_lanterne', color=(1, .7, .35), emit=(1, .65, .3), strength=6)
    for (x, y, z) in [(-9.7, .02, -2.4), (9.9, .02, 2.2), (-2.3, .02, 10.2), (12.3, .02, 3.1)]:
        lantern(x, y, z, m_lant, m_dark)
    # cartons, couchages en carton, poubelles, sacs, détritus
    for (x, z, ry) in [(-13.3, -3.3, .4), (-12.7, -1.4, 0), (8.2, 3.9, 1.2), (1.2, -14.2, 0), (-11.0, 9.25, .5), (14.25, -6.4, .3), (-3.9, 5.6, .9), (4.0, 6.4, .2)]:
        cardbox(x, z, ry, m_cart if R.random() < .5 else m_cart2)
    for (x, z, ry) in [(-7.4, -2.6, .1), (10.0, 1.8, 1.3), (-2.4, 8.9, .2), (4.0, -9.0, 1.57)]:
        box(-.5, .5, 0, .012, -.7, .7, m_cart2, M=TR(x, 0, z, ry), ts=1)
    m_bag = [material('sac_noir', T.plastique_noir(G)), material('sac_gris', T.plastique_noir(G, col=(70, 72, 74))), material('sac_vert', T.plastique_noir(G, col=(36, 58, 34)))]
    for (x, z, n, sp) in [(-5.1, -3.9, 4, .5), (-2.6, 13.9, 6, .6), (2.8, -13.9, 6, .6), (-14.0, 14.0, 5, .4), (14.2, -5.0, 4, .35), (-8.0, 7.75, 3, .3), (9.2, 11.8, 3, .25),
                          (-4.0, 5.0, 4, .4), (4.1, -5.7, 3, .4), (-6.0, 9.3, 3, .3), (12.0, 14.2, 4, .5), (-1.0, 14.0, 4, .6)]:
        bag_pile(x, z, n, sp, m_bag)
    m_binG = material('poubelle_verte', T.peinture(G, (44, 90, 66), k=.35)); m_binY = material('poubelle_jaune', T.peinture(G, (196, 160, 50), k=.35))
    for (x, z, ry, m, down) in [(-4.0, 6.3, math.pi / 2, m_binG, False), (4.0, -4.9, -math.pi / 2, m_binY, False), (-12.0, 7.9, 0, m_binG, False), (13.9, 1.8, -math.pi / 2, m_binG, False),
                                (4.0, 13.9, math.pi, m_binY, False), (-1.6, -3.9, .3, m_binG, True), (6.5, -3.9, 0, m_binG, True)]:
        wheelie(x, z, ry, m, m_dark, down, m_bag)
    # flaques (sous les fuites), auréoles, papiers et canettes
    for (x, z, r) in [(-2, 3, 1.3), (2.5, -7, .9), (9, -1.5, 1.6), (-10, 1, 1.1), (1, 11, 1.2), (13.5, -3, .8), (-8.5, 9, .9), (-1.2, -10.5, .8), (-13.6, -10, .9), (6, 13.5, .9)]:
        floor_decal(x, z, r * 2 * R.uniform(1, 1.5), r * 2, R.random() * 6, m_puddle, y=.003)
    for k in range(18):
        floor_decal(R.uniform(-14, 14), R.choice([R.uniform(-4, 4), R.uniform(12.6, 14.5), R.uniform(-14.5, -12.6)]), R.uniform(.8, 2), R.uniform(.8, 2), R.random() * 6, m_stain, y=.002)
    for k in range(70):
        x, z = R.uniform(-14.5, 14.5), R.uniform(-14.5, 14.5)
        if not (abs(x) < SW or abs(z) < SW or abs(x) > H or abs(z) > H): continue
        cell = R.randrange(16); u0, v0 = (cell % 4) * .25, 1 - (cell // 4 + 1) * .25
        floor_decal(x, z, R.uniform(.15, .35), R.uniform(.15, .3), R.random() * 6, m_paper, (u0, v0, u0 + .25, v0 + .25), y=.005)
    m_can = [material('canette_rouge', color=srgb((170, 30, 30))), material('canette_verte', color=srgb((40, 120, 60))), material('canette_alu', color=srgb((170, 172, 176)))]
    m_glass = material('bouteille', color=srgb((40, 80, 40)))
    for k in range(40):
        x, z = R.uniform(-14.5, 14.5), R.uniform(-14.5, 14.5)
        if not (abs(x) < SW or abs(z) < SW or abs(x) > H or abs(z) > H): continue
        a = R.random() * 6
        if R.random() < .7:
            cyl((x, .033, z), (x + .12 * math.cos(a), .033, z + .12 * math.sin(a)), .033, R.choice(m_can), seg=8)
        else:
            cyl((x, .035, z), (x + .2 * math.cos(a), .035, z + .2 * math.sin(a)), .035, m_glass, seg=8, r1=.014)
    # gravats dans un coin, morceaux de mur tombés
    m_conc = material('beton_casse', T.beton(G, 512, (120, 116, 108)))
    for k in range(26):
        x, z = -6.25 + R.uniform(-.9, .9), 4.05 + R.uniform(-.35, .35)
        s = R.uniform(.08, .3)
        box(-s, s, 0, s * R.uniform(.5, 1.2), -s * .8, s * .8, m_conc, M=TR(x, 0, z, R.random() * 6, R.uniform(-.3, .3), R.uniform(-.3, .3)), ts=.5, cat='vbake')
    solid(-7.4, -5.1, 3.4, 4.5)
    # portes rouillées, sortie de secours
    doors = [(5.4, -SW, 0, 1, 'LOCAL TECHNIQUE'), (-E, -1.5, 1, 0, 'DANGER'), (-8.0, SW, 0, -1, 'CAVE 12'), (H, 9.0, 1, 0, 'ÉLECTRICITÉ')]
    for (x, z, nx, nz, txt) in doors:
        m = material('porte_' + txt.split()[0].lower(), T.porte_rouillee(G, texte=txt))
        rx, rz = nz, -nx; M = Matrix(((rx, 0, nx, x), (0, 1, 0, 0), (rz, 0, nz, z), (0, 0, 0, 1)))
        V, F = box_mesh(-.5, .5, 0, 2.1, 0, .04); A['bake'].mesh(V, F, m, M=M, uvs=None, ts=1)
        wall_decal(x, 1.05, z, 1.0, 2.1, nx, nz, m, off=.045, cat='bake')
    ex, ez = 0, E
    m_issue = material('emit_issue', T.panneau('SORTIE DE SECOURS', (20, 140, 60), taille=70, w=1024, h=256), emit=True, strength=1.2)
    wall_decal(ex, 2.45, ez, .9, .22, 0, -1, m_issue, off=.03, cat='emit'); area(ex, 2.45, ez - .2, .3, .3, 4, (.3, 1, .45), 'issue')
    M = Matrix(((-1, 0, 0, ex), (0, 1, 0, 0), (0, 0, -1, ez), (0, 0, 0, 1)))
    V, F = box_mesh(-.55, .55, 0, 2.15, -.02, .05); A['bake'].mesh(V, F, material('porte_secours', T.peinture(G, (60, 90, 70), k=.5)), M=M)
    # vêtements sur une corde à linge
    clothesline(6.4, 10.6, -SW + .35, 1.95)
    # rats
    m_rat = material('rat', color=srgb((70, 62, 56)))
    for (x, z, ry) in [(-4.6, -3.6, 1.0), (-3.2, 13.0, 2.5), (4.2, -12.9, -1.0), (-13.0, 12.9, .3), (13.0, -5.4, 2.0), (-1.2, -4.0, -.6)]:
        rat(x, z, ry, m_rat)
    EXTRA['feux'] = fires
    return dict(world=(.42, .40, .34), world_k=.035)

# ---------- accessoires du −2 ----------
def tent(x, z, ry, col, idx, cache):
    """tente igloo : dôme tendu sur deux arceaux en croix, toile qui s'affaisse entre eux, porte entrouverte"""
    key = col
    if key not in cache:
        cache[key] = (material('tente_%d' % len(cache), T.tissu(G, col)), material('tente_int_%d' % len(cache), color=srgb((16, 15, 14))))
    m, mi = cache[key]
    w, h, d = 1.15, 1.0, .95
    V, F = sphere(28, 16, top=.5)
    def deform(v):
        dx, dy, dz = v.x, v.y, v.z
        pole = min(abs(dx - dz), abs(dx + dz)) / math.sqrt(2)           # distance aux arceaux (plans diagonaux)
        sag = .1 * min(1, pole / .3) * math.sin(math.acos(max(-1, min(1, dy)))) ** 1.3
        r = 1 - sag + .025 * vnoise(v, 7, idx)
        return Vector((dx * r * w, max(0, dy * r * h), dz * r * d))
    V = [tuple(deform(Vector(v))) for v in V]
    Mt = TR(x, 0, z, ry)
    mats = []
    for f in F:
        c = Vector(np.mean([V[k] for k in f], 0))
        door = c.z > .45 and abs(c.x) < .38 and c.y < .78
        mats.append(mi if door else m)
    # la porte : on enfonce la toile (ouverture sombre) ; rabat roulé au-dessus
    V2 = [(v[0], v[1], v[2] - (.18 if (v[2] > .45 and abs(v[0]) < .38 and v[1] < .78) else 0)) for v in V]
    A['vbake'].mesh(V2, F, m, M=Mt, mats=mats, smooth=True, ts=1.2)
    cyl(tuple(Mt @ Vector((-.36, .8, .62))), tuple(Mt @ Vector((.36, .8, .62))), .05, m, seg=8)
    # arceaux visibles et sol de tente qui dépasse
    for s in (1, -1):
        pts = [Vector((math.cos(t) * w * .99 / math.sqrt(2) * s, math.sin(t) * h * .99, math.cos(t) * d * .99 / math.sqrt(2))) for t in np.linspace(0, math.pi, 12)]
        for a, b in zip(pts[:-1], pts[1:]): cyl(tuple(Mt @ a), tuple(Mt @ b), .012, material('arceau', color=srgb((30, 30, 32))), seg=5, caps=False)
    V, F = box_mesh(-w - .05, w + .05, 0, .02, -d - .05, d + .05); A['vbake'].mesh(V, F, mi, M=Mt)
    for s in (-1, 1):   # haubans vers des piquets
        a = Mt @ Vector((s * w * .7, .55, -d * .6)); b = Mt @ Vector((s * (w + .45), 0, -d - .3))
        cyl(tuple(a), tuple(b), .003, material('corde', color=srgb((200, 190, 160))), seg=3, caps=False)
    solid(x - 1.2, x + 1.2, z - 1.2, z + 1.2)

def mattress(x, z, ry, m_mat, m_blank, i):
    Mt = TR(x, 0, z, ry)
    V, F = box_mesh(-.95, .95, 0, .17, -.45, .45); A['vbake'].mesh(V, F, m_mat, M=Mt, ts=1)
    # un oreiller et une forme sous la couverture, puis la couverture qui tombe
    V1, F1 = sphere(10, 6); body = [(v[0] * .55 + .1, v[1] * .14 + .26, v[2] * .22) for v in V1]
    V2, F2 = sphere(10, 6); pillow = [(v[0] * .2 - .72, v[1] * .07 + .24, v[2] * .3) for v in V2]
    A['vbake'].mesh(pillow, F2, material('oreiller', color=srgb((190, 186, 170))), M=Mt, smooth=True)
    Vg, Fg = grid(1.7, 1.5, 22, 20)
    Vg = [(v[0] + .15, .75, v[2] + R.uniform(-.01, .01)) for v in Vg]
    col = [box_mesh(-.95, .95, -.2, .17, -.45, .45), (body, F1), (pillow, F2), box_mesh(-4, 4, -1, 0, -4, 4)]
    out = drape(apply_M(Vg, Mt), Fg, [], [(apply_M(c[0], Mt), c[1]) for c in col], frames=40)
    A['vbake'].mesh(out, Fg, m_blank, smooth=True, ts=.8)

def shelter(x, z, ry, m_tarp):
    """bâche accrochée au mur (deux coins), qui retombe sur une corde tendue et des caisses"""
    Mt = TR(x, 0, z, ry)
    Vg, Fg = grid(2.6, 2.2, 26, 22)
    V0 = [(v[0], 1.65, v[2] - .1) for v in Vg]
    pins = [i for i, v in enumerate(Vg) if v[2] < -1.05 and abs(abs(v[0]) - 1.3) < .2] + [i for i, v in enumerate(Vg) if v[2] < -1.05 and abs(v[0]) < .12]
    ropeV, ropeF = cylinder((-1.6, 1.15, .25), (1.6, 1.15, .25), .02, 6)
    colliders = [box_mesh(-4, 4, -1, 0, -4, 4), (ropeV, ropeF), box_mesh(-1.0, -.4, 0, .75, .2, .8), box_mesh(.5, 1.0, 0, .55, .3, .9)]
    # la toile tombe ; les bords avant touchent le sol
    out = drape(apply_M(V0, Mt), Fg, pins, [(apply_M(c[0], Mt), c[1]) for c in colliders], frames=55, mass=.4)
    A['vbake'].mesh(out, Fg, m_tarp, smooth=True, ts=1.5)
    for c in colliders[2:]:
        A['vbake'].mesh(apply_M(c[0], Mt), c[1], MATS['bois'], ts=1)
    cyl(tuple(Mt @ Vector((-1.4, 1.15, .25))), tuple(Mt @ Vector((1.4, 1.15, .25))), .008, material('corde', color=srgb((200, 190, 160))), seg=4, caps=False)
    for s in (-1, 1): cyl(tuple(Mt @ Vector((s * 1.4, 0, .25))), tuple(Mt @ Vector((s * 1.4, 1.2, .25))), .02, MATS['metal_sombre'], seg=6)
    # couchage en carton dessous
    box(-.9, .9, 0, .015, -.8, .2, MATS['carton_sale'], M=Mt, cat='vbake')
    solid(*bbox_xz(out, .05))

def bbox_xz(pts, m=0):
    xs = [p[0] for p in pts]; zs = [p[2] for p in pts]
    return min(xs) - m, max(xs) + m, min(zs) - m, max(zs) + m

def cart(x, z, ry, m):
    """chariot de supermarché : panier en fil, poignée, roulettes ; rempli de sacs et de couvertures"""
    Mt = TR(x, 0, z, ry)
    def rod(a, b, r=.006): cyl(tuple(Mt @ Vector(a)), tuple(Mt @ Vector(b)), r, m, seg=4, caps=False)
    L, W, y0, y1 = .9, .55, .42, .95
    for k in range(13):   # côtés (fils verticaux)
        t = k / 12; xx = -L / 2 + L * t; yb = y0 + .05 * (1 - t)
        for s in (-1, 1): rod((xx, yb, s * W / 2), (xx - .04 * (1 - t), y1, s * W / 2 * (1 + .1 * (1 - t))))
    for j in range(8):
        t = j / 7; zz = -W / 2 + W * t
        rod((-L / 2, y0 + .05, zz), (-L / 2 - .04, y1, zz * 1.1)); rod((L / 2, y0, zz), (L / 2, y1, zz))
        rod((-L / 2, y0 + .05, zz), (L / 2, y0, zz))
    for yy in (y0 + .02, (y0 + y1) / 2, y1):
        for s in (-1, 1): rod((-L / 2, yy, s * W / 2), (L / 2, yy, s * W / 2), .008)
        rod((-L / 2, yy, -W / 2), (-L / 2, yy, W / 2), .008); rod((L / 2, yy, -W / 2), (L / 2, yy, W / 2), .008)
    rod((L / 2, y1, -W / 2), (L / 2 + .12, y1 + .08, -W / 2), .012); rod((L / 2, y1, W / 2), (L / 2 + .12, y1 + .08, W / 2), .012)
    cyl(tuple(Mt @ Vector((L / 2 + .12, y1 + .08, -W / 2))), tuple(Mt @ Vector((L / 2 + .12, y1 + .08, W / 2))), .018, material('poignee', color=srgb((190, 30, 30))), seg=8)
    for (xx, s) in ((-L / 2 + .05, 1), (-L / 2 + .05, -1), (L / 2 - .05, 1), (L / 2 - .05, -1)):
        rod((xx, y0, s * W * .4), (xx, .1, s * W * .4), .012)
        cyl(tuple(Mt @ Vector((xx, .06, s * W * .4 - .02))), tuple(Mt @ Vector((xx, .06, s * W * .4 + .02))), .06, material('roue', color=srgb((30, 30, 30))), seg=10)
    rod((-L / 2, .12, -W * .4), (L / 2, .12, -W * .4), .01); rod((-L / 2, .12, W * .4), (L / 2, .12, W * .4), .01)
    # contenu : sacs et couverture roulée
    for k in range(4):
        r = R.uniform(.16, .22); bag(Mt @ Vector((R.uniform(-.25, .25), y0 + r * .8 + k * .05, R.uniform(-.12, .12))), r, ry + R.random(), MATS['sac_noir'] if 'sac_noir' in MATS else material('sac_noir', T.plastique_noir(G)))
    cyl(tuple(Mt @ Vector((-.3, y1 - .02, -.25))), tuple(Mt @ Vector((-.3, y1 + .05, .25))), .13, material('couverture_roulee', color=srgb((130, 50, 50))), seg=12)

def bag(c, r, ry, m, idx=None):
    """sac-poubelle plein : bosses, fond aplati, col noué"""
    V, F = sphere(14, 9)
    seed = R.random() * 10
    def deform(v):
        y = v.y; k = 1 + .16 * vnoise(v, 3.1, seed) + .08 * vnoise(v, 7, seed + 3)
        p = Vector((v.x * k, y * k * .85, v.z * k))
        if y > .55:   # col
            t = (y - .55) / .45; p.x *= 1 - .8 * t; p.z *= 1 - .8 * t; p.y += .35 * t
        if p.y < -.6: p.y = -.6 + (p.y + .6) * .2
        return p
    V = [tuple(deform(Vector(v)) * r) for v in V]
    M = TR(c[0], c[1], c[2], ry, R.uniform(-.2, .2), R.uniform(-.2, .2))
    A['vbake'].mesh(V, F, m, M=M, smooth=True, ts=.5)
    knot = M @ Vector((0, .95 * r * .85 + .3 * r, 0))
    for a in (0, 2.1, 4.2):
        cyl(tuple(knot), tuple(knot + Vector((math.cos(a) * .06, .05, math.sin(a) * .06))), .015, m, seg=5)

def bag_pile(x, z, n, sp, mats):
    for k in range(n):
        r = R.uniform(.2, .32)
        bag((x + R.uniform(-sp, sp), r * .55 + (.15 if k > n * .6 else 0), z + R.uniform(-sp * .6, sp * .6)), r, R.random() * 6, R.choice(mats))
    solid(x - sp - .2, x + sp + .2, z - sp * .6 - .2, z + sp * .6 + .2)

def wheelie(x, z, ry, m, m_dark, down, m_bags):
    """poubelle à roulettes (couvercle entrouvert) ; renversée : couchée, sacs répandus"""
    Mt = TR(x, .34 if down else 0, z, ry, 0, math.pi / 2 if down else 0)
    V = []; F = []
    w0, w1, d0, d1, h = .5, .58, .56, .66, 1.0
    for y, w, d in ((.06, w0, d0), (h, w1, d1)):
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)): V.append((sx * w / 2, y, sz * d / 2))
    F = [[0, 1, 2, 3], [0, 4, 5, 1], [1, 5, 6, 2], [2, 6, 7, 3], [3, 7, 4, 0]]
    F = orient(V, F, Vector((0, .5, 0)))
    A['vbake'].mesh(V, F, m, M=Mt, ts=.6)
    V2 = [(v[0] * .93, v[1] - .02, v[2] * .93) for v in V]   # intérieur (on voit dedans)
    A['vbake'].mesh(V2, [f[::-1] for f in F], m_dark, M=Mt, ts=.6)
    lid = TR(0, h + .02, -d1 / 2) @ Matrix.Rotation(-.5 if not down else -1.2, 4, 'X')
    Vl, Fl = box_mesh(-w1 / 2 - .03, w1 / 2 + .03, 0, .05, 0, d1 + .06)
    A['vbake'].mesh(apply_M(Vl, Mt @ lid), Fl, m, ts=.6)
    for s in (-1, 1):
        cyl(tuple(Mt @ Vector((s * .25, .1, -d0 / 2 - .02))), tuple(Mt @ Vector((s * .25 + s * .07, .1, -d0 / 2 - .02))), .1, material('roue', color=srgb((30, 30, 30))), seg=12)
    cyl(tuple(Mt @ Vector((-.3, .9, -d1 / 2 - .05))), tuple(Mt @ Vector((.3, .9, -d1 / 2 - .05))), .02, m_dark, seg=6)
    if not down:
        for k in range(2): bag(Mt @ Vector((R.uniform(-.12, .12), h + .15 + k * .12, R.uniform(-.1, .1))), .2, R.random() * 6, R.choice(m_bags))
        solid(x - .4, x + .4, z - .45, z + .45)
    else:
        c = Mt @ Vector((0, h + .3, 0)); bag_pile(c.x, c.z, 3, .4, m_bags); solid(x - .7, x + .7, z - .7, z + .7)

def barrel(x, z, m):
    cyl((x, 0, z), (x, .88, z), .29, m, seg=20, caps=False)
    V, F = cylinder((x, .88, z), (x, 0, z), .285, 20, caps=False); A['vbake'].mesh(V, [f[::-1] for f in F], MATS['metal_sombre'], smooth=True)
    for y in (.3, .6, .87): cyl((x, y - .015, z), (x, y + .015, z), .3, m, seg=20)
    # trous d'aération (taches sombres), braises
    for k in range(10):
        a = k / 10 * 6.28; y = .15 + .1 * (k % 2)
        cyl((x + .292 * math.cos(a), y, z + .292 * math.sin(a)), (x + .3 * math.cos(a), y, z + .3 * math.sin(a)), .03, material('emit_trou_feu', color=(1, .45, .1), emit=(1, .4, .08), strength=2), cat='emit', seg=6)
    V, F = sphere(14, 6, .5); A['emit'].mesh([(x + v[0] * .26, .78 + v[1] * .1, z + v[2] * .26) for v in V], F, material('emit_braises', color=(1, .45, .12), emit=(1, .38, .08), strength=4), smooth=True)
    for k in range(5):   # bouts de bois qui dépassent
        a = R.random() * 6.28
        cyl((x + .1 * math.cos(a), .8, z + .1 * math.sin(a)), (x + .3 * math.cos(a), 1.0, z + .3 * math.sin(a)), .03, material('bois_brule', color=srgb((40, 30, 24))), seg=6)

def crate(x, z, ry, m):
    Mt = TR(x, 0, z, ry)
    for (y0, y1) in ((0, .04), (.28, .32)):
        V, F = box_mesh(-.3, .3, y0, y1, -.22, .22); A['vbake'].mesh(V, F, m, M=Mt, ts=.6)
    for s in (-1, 1):
        for t in (-1, 1):
            V, F = box_mesh(s * .3 - .03 * (s > 0), s * .3 + .03 * (s < 0), 0, .3, t * .22 - .03 * (t > 0), t * .22 + .03 * (t < 0)); A['vbake'].mesh(V, F, m, M=Mt, ts=.6)
    for k in range(3):
        V, F = box_mesh(-.3, .3, .07 + k * .07, .12 + k * .07, -.22, -.2); A['vbake'].mesh(V, F, m, M=Mt, ts=.6)
        V, F = box_mesh(-.3, .3, .07 + k * .07, .12 + k * .07, .2, .22); A['vbake'].mesh(V, F, m, M=Mt, ts=.6)
    if R.random() < .6:   # une bougie dessus
        cx, cz = (Mt @ Vector((.1, 0, .05))).x, (Mt @ Vector((.1, 0, .05))).z
        cyl((cx, .32, cz), (cx, .42, cz), .02, material('bougie', color=srgb((230, 225, 200))), seg=8)
        cyl((cx, .42, cz), (cx, .45, cz), .008, material('emit_flamme', color=(1, .8, .4), emit=(1, .75, .35), strength=8), cat='emit', seg=5)
        point(cx, .47, cz, 3, (1, .7, .35), .02, 'bougie')
    solid(x - .35, x + .35, z - .35, z + .35)

def pallet_stack(x, z, ry, m, n):
    Mt = TR(x, 0, z, ry)
    for k in range(n):
        y = k * .145; off = R.uniform(-.05, .05)
        for j in range(5):
            V, F = box_mesh(-.6, .6, y + .12, y + .142, -.4 + j * .19 + off, -.4 + j * .19 + .1 + off); A['vbake'].mesh(V, F, m, M=Mt @ TR(0, 0, 0, R.uniform(-.03, .03)), ts=1)
        for xx in (-.55, 0, .55):
            V, F = box_mesh(xx - .05, xx + .05, y, y + .12, -.4 + off, .4 + off); A['vbake'].mesh(V, F, m, M=Mt, ts=1)

def lantern(x, y, z, m_light, m_dark):
    cyl((x, y, z), (x, y + .05, z), .07, m_dark, seg=10)
    cyl((x, y + .05, z), (x, y + .2, z), .055, m_light, cat='emit', seg=10, caps=False)
    cyl((x, y + .2, z), (x, y + .25, z), .065, m_dark, seg=10, r1=.02)
    point(x, y + .14, z, 9, (1, .68, .35), .05, 'lanterne')

def cardbox(x, z, ry, m):
    Mt = TR(x, 0, z, ry, 0, 0)
    w, h, d = R.uniform(.4, .65), R.uniform(.3, .5), R.uniform(.35, .5)
    V, F = box_mesh(-w / 2, w / 2, 0, h, -d / 2, d / 2); A['vbake'].mesh(V, [f for f in F if f != F[1]], m, M=Mt, ts=.7)
    for s in (-1, 1):   # rabats ouverts
        fl = TR(0, h, s * d / 2) @ Matrix.Rotation(s * R.uniform(.5, 1.3), 4, 'X')
        V2, F2 = box_mesh(-w / 2, w / 2, 0, .006, 0 if s > 0 else -d / 2, d / 2 if s > 0 else 0); A['vbake'].mesh(apply_M(V2, Mt @ fl), F2, m, ts=.7)
    solid(x - .35, x + .35, z - .35, z + .35)

def clothesline(x0, x1, z, y):
    m_r = material('corde', color=srgb((200, 190, 160)))
    cyl((x0, y, z), (x1, y, z), .005, m_r, seg=4, caps=False)
    for x in (x0, x1): cyl((x, y, z), (x, y, z - .3), .01, MATS['metal_sombre'], seg=4)
    cols = [(180, 40, 40), (40, 70, 140), (220, 210, 190), (60, 110, 60), (200, 150, 50)]
    xx = x0 + .25
    for k, c in enumerate(cols):
        w = R.uniform(.35, .6); hgt = R.uniform(.45, .75)
        Vg, Fg = grid(w, hgt, 6, 8)
        V = [(xx + v[0] + w / 2, y - (v[2] + hgt / 2), z + .03 * math.sin(v[0] * 9 + k) + .05 * ((v[2] + hgt / 2) / hgt) ** 2) for v in Vg]
        m = material('linge_%d' % k, T.Image.fromarray(T.rgb(T.peinture(G, c, k=.25))))
        A['vbake'].mesh(V, Fg, m, smooth=True, ts=.5)
        A['vbake'].mesh(V, [f[::-1] for f in Fg], m, smooth=True, ts=.5)
        xx += w + .12
        if xx > x1 - .3: break

def rat(x, z, ry, m):
    Mt = TR(x, 0, z, ry)
    V, F = sphere(10, 7); A['vbake'].mesh([(v[0] * .1, .055 + v[1] * .05, v[2] * .05) for v in V], F, m, M=Mt, smooth=True)
    V, F = sphere(8, 6); A['vbake'].mesh([(.11 + v[0] * .05 + max(0, v[0]) * .02, .065 + v[1] * .03, v[2] * .03) for v in V], F, m, M=Mt, smooth=True)
    for s in (-1, 1): cyl(tuple(Mt @ Vector((.1, .09, s * .02))), tuple(Mt @ Vector((.1, .105, s * .03))), .012, material('rat_oreille', color=srgb((150, 110, 110))), seg=6, r1=.016)
    pts = [Mt @ Vector((-.09 - .03 * k, .02 + .01 * math.sin(k * .8), .03 * math.sin(k * .7))) for k in range(8)]
    for a, b in zip(pts[:-1], pts[1:]): cyl(tuple(a), tuple(b), .006, material('rat_queue', color=srgb((150, 110, 110))), seg=4, caps=False)

# =====================================================================
#  CONSTRUCTION, CALCUL DE L'ÉCLAIRAGE, EXPORT
# =====================================================================
t0 = time.time()
cfg = build_m1() if NIV == 'm1' else build_m2()
EXTRA['solides'] = SOLIDS
print('construction %.0f s' % (time.time() - t0))
objs = {c: A[c].obj('ug_' + c) for c in A}
main = objs['bake']

# nettoyage et UV d'éclairage de l'objet principal
bpy.context.view_layer.objects.active = main
for o in scene.objects: o.select_set(o is main)
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=0.0004)
bpy.ops.mesh.delete_loose()
bpy.ops.object.mode_set(mode='OBJECT')
uvl = main.data.uv_layers.new(name='lightmap'); main.data.uv_layers.active = uvl
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(55), island_margin=0.0, area_weight=0.0, scale_to_bounds=False)
bpy.ops.uv.pack_islands(rotate=True, margin=6.0 / SIZE)
bpy.ops.object.mode_set(mode='OBJECT')
print('faces', len(main.data.polygons), 'matériaux', len(main.data.materials), 'déco', len(objs['deco'].data.polygons), 'lumineux', len(objs['emit'].data.polygons))

# ambiance : monde très sombre (rebonds faibles en plus) ; les déco et lumineux ne participent pas
world = bpy.data.worlds.new('ambiance'); scene.world = world
bg = world.node_tree.nodes.get('Background')
bg.inputs['Color'].default_value = (*cfg['world'], 1); bg.inputs['Strength'].default_value = cfg['world_k']
for c in ('deco', 'emit'):
    objs[c].hide_render = True
vb = objs['vbake']
if vb.data.polygons:
    vb.data.color_attributes.new('lumiere', 'FLOAT_COLOR', 'CORNER')
    vb.data.color_attributes.active_color = vb.data.color_attributes['lumiere']

img = bpy.data.images.new('lumiere', SIZE, SIZE, alpha=False, float_buffer=True)
for m in main.data.materials:
    nt = m.node_tree; n = nt.nodes.new('ShaderNodeTexImage'); n.image = img
    for k in nt.nodes: k.select = False
    n.select = True; nt.nodes.active = n
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = SAMPLES
scene.cycles.max_bounces = 5
scene.cycles.diffuse_bounces = 4
scene.render.bake.margin = 12
for o in scene.objects: o.select_set(o is main)
bpy.context.view_layer.objects.active = main
t = time.time()
bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=12, use_clear=True)
print('calcul de l\'éclairage %.0f s' % (time.time() - t))
vcols = None
if vb.data.polygons:
    for o in scene.objects: o.select_set(o is vb)
    bpy.context.view_layer.objects.active = vb
    t = time.time()
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, target='VERTEX_COLORS', use_clear=True)
    print('éclairage des accessoires %.0f s' % (time.time() - t))

# débruitage (flou limité aux texels calculés, qui ne franchit pas les bords d'îlots), réduction 2×2,
# puis mise à l'échelle : la page multiplie par lm_k
a = np.empty(SIZE * SIZE * 4, np.float32); img.pixels.foreach_get(a)
a = a.reshape(SIZE, SIZE, 4)[:, :, :3]
msk = (a.sum(2, keepdims=True) > 1e-6).astype(np.float32)
k5 = np.array([1, 4, 6, 4, 1], np.float32) / 16
def blur(x):
    for ax in (0, 1):
        x = sum(w * np.roll(x, i - 2, axis=ax) for i, w in enumerate(k5))
    return x
for _ in range(2):
    a = blur(a * msk) / np.maximum(blur(msk), 1e-4) * msk + a * (1 - msk)
a = a.reshape(OUT, 2, OUT, 2, 3).sum((1, 3)) / np.maximum(msk.reshape(OUT, 2, OUT, 2, 1).sum((1, 3)), 1)
# compression douce (comme une pellicule) : la médiane des surfaces tombe vers 0,25, les abords des lampes ne saturent
# pas ; la page multiplie ensuite par une exposition réglée par niveau. On garde un minimum pour que rien ne soit noir.
lum = a.mean(2); vals = lum[lum > 1e-5]
med = float(np.median(vals)) if vals.size else 1.0
K = 3 * max(med, 1e-4)
x = a / K + .06
a = np.clip(x / (1 + x), 0, 1)
EXTRA['lm_k'] = round(K, 5)
if vb.data.polygons:
    ca = vb.data.color_attributes['lumiere']; c = np.empty(len(ca.data) * 4, np.float32); ca.data.foreach_get('color', c); c = c.reshape(-1, 4)
    x = c[:, :3] / K + .06; c[:, :3] = np.clip(x / (1 + x), 0, 1); c[:, 3] = 1
    ca.data.foreach_set('color', c.ravel())
print('éclairage : médiane %.4f, 99,7 %% %.4f' % (med, float(np.percentile(vals, 99.7))))
o = bpy.data.images.new('lumiere_finale', OUT, OUT, alpha=False, float_buffer=True)
o.pixels.foreach_set(np.concatenate([a, np.ones((OUT, OUT, 1), np.float32)], 2).ravel())
scene.view_settings.view_transform = 'Standard'; scene.view_settings.look = 'None'
scene.render.image_settings.file_format = 'JPEG'; scene.render.image_settings.quality = 90
o.save_render(OUT_IMG, scene=scene)
for m in main.data.materials:
    nt = m.node_tree
    for k in list(nt.nodes):
        if k.type == 'TEX_IMAGE' and k.image == img: nt.nodes.remove(k)

# déco : UV d'éclairage reprises de la surface en dessous (lancer de rayon vers l'arrière, sinon point le plus proche)
bm = bmesh.new(); bm.from_mesh(main.data); bmesh.ops.triangulate(bm, faces=bm.faces[:])
bm.faces.ensure_lookup_table(); luv = bm.loops.layers.uv['lightmap']
bvh = BVHTree.FromBMesh(bm)
def lm_at(co, nrm):
    hit = None
    if nrm is not None and nrm.length > 0:
        loc, n, i, d = bvh.ray_cast(co + nrm * .03, -nrm, .2)
        if i is not None: hit = (loc, i)
    if hit is None:
        loc, n, i, d = bvh.find_nearest(co)
        if i is None: return (0, 0)
        hit = (loc, i)
    loc, i = hit; f = bm.faces[i]
    w = poly_3d_calc([l.vert.co for l in f.loops], loc)
    u = sum(wi * l[luv].uv.x for wi, l in zip(w, f.loops)); v = sum(wi * l[luv].uv.y for wi, l in zip(w, f.loops))
    return (u, v)
for c in ('deco',):
    ob = objs[c]; me = ob.data
    if not me.polygons: continue
    lay = me.uv_layers.new(name='lightmap')
    for p in me.polygons:
        n = p.normal.copy()
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            lay.data[li].uv = lm_at(co.copy(), n)
bm.free()

# export : principal + déco + lumineux ; pas les volumes d'ombre ni les lumières
for o in list(scene.objects):
    if o.type == 'LIGHT' or o.get('cat') == 'proxy': bpy.data.objects.remove(o, do_unlink=True)
for c in ('deco', 'emit'): objs[c].hide_render = False
for o in scene.objects: o.select_set(o.type == 'MESH' and len(o.data.polygons) > 0)
main.data.uv_layers.active = main.data.uv_layers['UVMap']; main.data.uv_layers['UVMap'].active_render = True
scene['ug'] = json.dumps(EXTRA, ensure_ascii=False)
bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', use_selection=True, export_extras=True, export_vertex_color='ACTIVE',
                          export_image_format='AUTO', export_materials='EXPORT', export_texcoords=True, export_normals=False,
                          export_yup=True, export_apply=False)
print('fichiers :', OUT_GLB, os.path.getsize(OUT_GLB), OUT_IMG, os.path.getsize(OUT_IMG))
print('total %.0f s' % (time.time() - t0))
