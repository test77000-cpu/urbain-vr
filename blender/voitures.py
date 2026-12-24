# Voitures de la circulation (citadine et berline) : carrosserie lissée (capot, pare-brise, pavillon, hayon ou coffre),
# passages de roue creusés, vitres, joints de portes, montants noirs, pare-chocs, calandre, phares, feux arrière,
# clignotants (avant, arrière et répétiteurs sur les ailes), rétroviseurs, poignées, plaques, essuie-glaces, antenne ;
# roue détaillée à part (pneu à flancs arrondis, jante à 5 branches, disque de frein) qui tourne dans la page.
# Ombre des creux (occlusion ambiante) calculée par Cycles dans les couleurs de sommets.
# Usage : python voitures.py ../voitures_v1.glb   (bpy en module ; Blender 4+/5)
# Repère three.js : avant vers +x, y en haut, conducteur à gauche (z négatif). Mêmes cotes que CAR_TYPES dans index.html
# (le profil de l'habitacle est le même : la vue de l'intérieur découpe la carrosserie au même endroit).
import bpy, bmesh, math, sys, time
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else '../voitures_v1.glb'
SAMPLES = 512
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

def T(x, y, z): return Vector((x, -z, y))          # three.js -> Blender
def srgb(h):
    c = [((h >> s) & 255) / 255 for s in (16, 8, 0)]
    return tuple(v / 12.92 if v < .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)
MATS = {}
def mat(name, h, rough=.5):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (*srgb(h), 1); b.inputs['Roughness'].default_value = rough
    MATS[name] = m; return m
PAINT = mat('peinture', 0xc8c8c8, .35); GLASS = mat('vitre', 0x1b2630, .1); BLACK = mat('plastique', 0x1c1e20, .7)
JOINT = mat('joint', 0x0b0c0d, .9); CHROME = mat('chrome', 0xc4cbd2, .2); WELL = mat('passage', 0x101112, .95)
PLATE = mat('plaque', 0xf2f2ec, .6); EUBLUE = mat('plaque_bleu', 0x1f3f9a, .6); GRILLE = mat('calandre', 0x16181a, .8)
TIRE = mat('pneu', 0x1a1a1b, .9); RIM = mat('jante', 0xa9b0b7, .3); DISC = mat('disque', 0x6d6f72, .5); HUB = mat('moyeu', 0x2a2c2e, .6)
LENS = mat('optique', 0xe9eef2, .1); LAMP_IN = mat('reflecteur', 0x9aa2a8, .2)

TYPES = {
    'citadine': dict(L=3.9, W=1.72, wx=1.25, cab=[(.62, .97), (-.08, 1.4), (-1.42, 1.42), (-1.88, 1.0)], pillar=-.6,
                     top=[(1.98, .60), (1.96, .70), (1.88, .79), (1.6, .86), (1.1, .92), (.62, .97), (-.08, 1.40), (-.35, 1.435), (-1.1, 1.44), (-1.42, 1.42),
                          (-1.88, 1.02), (-1.94, .96), (-1.97, .86), (-1.98, .62)],
                     doors=[(.55, -.95)], hatch=True),
    'berline': dict(L=4.5, W=1.78, wx=1.42, cab=[(.92, .96), (.05, 1.38), (-1.0, 1.4), (-1.78, .99)], pillar=-.42,
                    top=[(2.28, .58), (2.26, .68), (2.17, .77), (1.85, .84), (1.4, .9), (.92, .96), (.05, 1.38), (-.25, 1.41), (-.8, 1.41), (-1.0, 1.4),
                         (-1.78, .99), (-1.95, .98), (-2.2, .95), (-2.27, .84), (-2.28, .62)],
                    doors=[(.85, -.4), (-.44, -1.3)], hatch=False),
}

def interp(pts, x):
    """ordonnée de la ligne brisée pts (x décroissants) en x"""
    if x >= pts[0][0]: return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x1 <= x <= x0: return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x0 != x1 else y0
    return pts[-1][1]

def smooth_top(pts, n=3):
    """adoucit la ligne de toit (coupe d'angles), sans toucher au profil de l'habitacle au-delà de quelques cm"""
    for _ in range(n):
        q = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            q += [(a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25), (a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75)]
        q.append(pts[-1]); pts = q
    return pts

objs = []
def new_obj(name, bm, mats, smooth=True):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = smooth
    o = bpy.data.objects.new(name, me); scn.collection.objects.link(o); objs.append(o); return o

def body(name, t):
    L, W, wx, cab = t['L'], t['W'], t['wx'], t['cab']
    top = smooth_top(t['top'], 2)
    xf, xr = t['top'][0][0], t['top'][-1][0]
    hw0, rc = W / 2 - .01, .42
    def hwb(x):   # demi-largeur en plan, angles arrondis
        d = max(x - (xf - rc), (xr + rc) - x, 0)
        return hw0 - rc + math.sqrt(max(rc * rc - d * d, 0)) * .9 + rc * .1 if d > 0 else hw0
    def topy(x): return interp(top, x)
    def belt(x):
        b = interp([(cab[0][0], cab[0][1] + .005), (cab[3][0] - .05, cab[3][1] + .01)], x) if cab[3][0] - .05 <= x <= cab[0][0] else 9
        return min(topy(x), b)
    def bot(x):
        d = max(x - (xf - .35), (xr + .35) - x, 0) / .35
        return .3 + .1 * d * d
    # stations le long de x (plus serrées aux extrémités) + paires pour les joints de portes, capot et hayon
    xs = set()
    n = 90
    for i in range(n + 1):
        u = i / n; s = .5 - .5 * math.cos(math.pi * u)        # plus dense aux bouts
        xs.add(round(xr + (xf - xr) * (u * .55 + s * .45), 4))
    seams = []
    for a, b in t['doors']: seams += [a, b]
    hood = cab[0][0] + .05; seams.append(hood)
    tail = cab[3][0] - (.02 if t['hatch'] else .12); seams.append(tail)
    for s in seams: xs |= {round(s, 4), round(s - .012, 4)}
    for c in cab: xs.add(round(c[0], 4))
    xs |= {round(t['pillar'] + d, 4) for d in (-.06, .06)}
    xs = sorted(x for x in xs if xr <= x <= xf)
    K = 12
    def section(x):
        hw, b, tp, y0 = hwb(x), belt(x), topy(x), bot(x)
        roof = cab[3][0] - .05 <= x <= cab[0][0] + .02 and tp > b + .02
        hwr = min(hw - .05, W / 2 - .2) if roof else hw - .12
        pts = [(0, y0 - .02), (hw * .82, y0 - .01), (hw - .04, y0 + .015), (hw - .005, y0 + .1), (hw + .012, (y0 + b) * .5),
               (hw + .006, b - .12), (hw - .01, b - .03), (hw - .035, b)]
        gh = tp - b
        for k in (1, 2, 3):
            f = k / 3
            pts.append((hw - .035 + (hwr - (hw - .035)) * f, b + gh * f + (0 if roof else .012 * math.sin(f * math.pi / 2))))
        pts.append((hwr * .8, tp + (.015 if roof else .02)))
        pts.append((0, tp + (.02 if roof else .028)))
        return pts
    assert len(section(0)) == K + 2 - 1
    bm = bmesh.new()
    rings = []
    for x in xs:
        half = section(x)
        ring = [(z, y) for z, y in half] + [(-z, y) for z, y in reversed(half[1:-1])]
        rings.append([bm.verts.new(T(x, y, z)) for z, y in ring])
    NH = len(section(0)); NR = len(rings[0])
    def kind(j):   # rang de la face dans la demi-section : 0..NH-2
        return j if j < NH - 1 else NR - 1 - j
    dn = lambda x: any(abs(x - (s - .006)) < .0065 for s in seams)
    for i in range(len(rings) - 1):
        xa, xb = xs[i], xs[i + 1]; xm = (xa + xb) / 2
        for j in range(NR):
            jj = (j + 1) % NR
            f = bm.faces.new((rings[i][j], rings[i + 1][j], rings[i + 1][jj], rings[i][jj]))
            k = kind(j); m = 0
            seam = xb - xa < .013 and dn(xm)
            if k in (2, 3, 4, 5, 6) and seam and cab[3][0] - .3 < xm < cab[0][0] + .1: m = 3   # joints de portes
            if k in (7, 8, 9, 10, 11) and seam and (abs(xm - hood) < .02 or abs(xm - tail) < .02): m = 3   # capot, hayon/coffre
            inroof = cab[3][0] + .015 < xm < cab[0][0] - .015
            if inroof and k in (8, 9):                    # vitres latérales (sauf montants)
                if abs(xm - t['pillar']) < .06: m = 2
                elif t['hatch'] and xm < cab[3][0] + .32: m = 0
                elif xm > cab[0][0] - .08: m = 0
                else: m = 1
            if k == 7 and inroof: m = 2                       # lèche-vitre noir
            if k == 11 and cab[1][0] + .03 < xm < cab[0][0] - .02: m = 1   # pare-brise
            if k == 11 and cab[3][0] + .03 < xm < cab[2][0] - .04: m = 1   # lunette arrière
            f.material_index = m
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    o = new_obj(name, bm, [PAINT, GLASS, BLACK, JOINT, WELL])
    # passages de roue : creusés de chaque côté (le creux prend le matériau « passage »)
    for sx in (-1, 1):
        for sz in (-1, 1):
            bpy.ops.mesh.primitive_cylinder_add(vertices=40, radius=.395, depth=.5, location=T(sx * wx, .34, sz * (W / 2 + .05)), rotation=(math.pi / 2, 0, 0))
            c = bpy.context.active_object; c.data.materials.append(WELL)
            md = o.modifiers.new('arche', 'BOOLEAN'); md.object = c; md.operation = 'DIFFERENCE'; md.solver = 'EXACT'; md.material_mode = 'TRANSFER'
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_apply(modifier=md.name)
            bpy.data.objects.remove(c, do_unlink=True)
    for p in o.data.polygons: p.use_smooth = True
    md = o.modifiers.new('lisse', 'WEIGHTED_NORMAL'); md.keep_sharp = True
    bpy.context.view_layer.objects.active = o
    try: bpy.ops.object.shade_auto_smooth(angle=math.radians(40))
    except Exception: pass
    return o, hwb, topy, belt, xf, xr

def rbox(c, h, bev=.02, segs=2, rot=None):
    bm = bmesh.new(); r = bmesh.ops.create_cube(bm, size=2)
    M = Matrix.Translation(T(*c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((h[0], h[2], h[1], 1))
    bmesh.ops.transform(bm, matrix=M, verts=r['verts'])
    if bev: bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=bev, segments=segs, affect='EDGES', profile=.5)
    return bm
def ry3(a): return Matrix.Rotation(-a, 4, 'Z')    # autour de l'axe y de three.js
def rz3(a): return Matrix.Rotation(a, 4, 'Y') if False else Matrix.Rotation(-a, 4, 'Y')
def merge(name, parts, smooth=True):
    """parts : [(bmesh, matériau)] -> un objet"""
    bm = bmesh.new(); mats = []
    for b, m in parts:
        if m not in mats: mats.append(m)
        me = bpy.data.meshes.new('tmp'); b.to_mesh(me); b.free()
        for p in me.polygons: p.material_index = mats.index(m)
        bm.from_mesh(me); bpy.data.meshes.remove(me)
    return new_obj(name, bm, mats, smooth)

def car(name, t):
    L, W, wx = t['L'], t['W'], t['wx']
    o, hwb, topy, belt, xf, xr = body('caisse_' + name, t)
    bvh = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    def surf(y, z, front=True):
        """point de la surface avant (ou arrière) à la hauteur y, en z"""
        x0 = xf + 1 if front else xr - 1
        loc, n, i, d = bvh.ray_cast(T(x0, y, z), Vector((-1 if front else 1, 0, 0)), 3)
        return (loc.x, n) if loc else (xf if front else xr, Vector((1 if front else -1, 0, 0)))
    def side(x, y, sgn):
        loc, n, i, d = bvh.ray_cast(T(x, y, sgn * 2), Vector((0, sgn, 0)) * 1, 3)   # vers l'intérieur (z three = -y blender)
        return (abs(loc.y) if loc else W / 2)
    def onface(y, z, h, front=True, inset=0., bev=.02, segs=2):
        """bloc posé sur la face avant/arrière en (y, z), tourné selon la courbure de la carrosserie"""
        x0 = xf + 1 if front else xr - 1
        loc, n, i, d = bvh.ray_cast(T(x0, y, z), Vector((-1 if front else 1, 0, 0)), 3)
        if not loc: loc, n = T(xf if front else xr, y, z), Vector((1 if front else -1, 0, 0))
        nx, nz = n.x, -n.y
        a = math.atan2(-nz, nx) if front else math.atan2(nz, -nx)
        c = (loc.x - nx * inset, loc.z, -loc.y - nz * inset)
        return rbox(c, h, bev, segs, Matrix.Rotation(a, 4, 'Z'))
    hw = W / 2
    parts, lights = [], {'phare': [], 'arriere': [], 'stop': [], 'cligno_g': [], 'cligno_d': [], 'recul': []}
    # pare-chocs avant et arrière : bandeau couleur caisse, bas noir avec prise d'air, plaque
    for s, xe in ((1, xf), (-1, xr)):
        xb = xe - s * .07
        b = rbox((xb, .44, 0), (.1, .13, hw - .08), .05, 3)
        # cintrage en plan
        for v in b.verts:
            z = -v.co.y; v.co.x -= s * .16 * (z / hw) ** 2
        parts.append((b, PAINT))
        parts.append((rbox((xe - s * .02, .35, 0), (.05, .045, hw - .22), .02), BLACK))
        parts.append((rbox((xe + s * .01, .45 if s > 0 else .5, 0), (.012, .058, .26), .005), PLATE))
        parts.append((rbox((xe + s * .016, .45 if s > 0 else .5, s * .215), (.006, .05, .028), .002), EUBLUE))
    # calandre (grille sombre, cadre chromé) et prise d'air basse
    gx, gn = surf(.66, 0)
    parts.append((rbox((gx - .02, .66, 0), (.03, .07, .36), .025), GRILLE))
    parts.append((rbox((gx - .005, .735, 0), (.02, .008, .37), .004), CHROME))
    for k in range(5): parts.append((rbox((gx + .008, .61 + k * .025, 0), (.006, .004, .33), .002), BLACK))
    parts.append((rbox((xf + .005, .36, 0), (.02, .04, .4), .012), GRILLE))
    # phares : bloc en amande sur la face avant, réflecteur et lentille
    for sz in (-1, 1):
        z = sz * (hw - .27); px, pn = surf(.7, z)
        lights['phare'].append(onface(.705, z, (.03, .055, .16), True, .012, .025, 3))
        parts.append((onface(.705, z, (.03, .066, .178), True, .022, .025), LAMP_IN))
        lights['cligno_g' if sz < 0 else 'cligno_d'].append(onface(.705, sz * (hw - .095), (.025, .03, .04), True, .01, .01))
        lights['cligno_g' if sz < 0 else 'cligno_d'].append(rbox((xf - .55, .68, sz * (side(xf - .55, .68, sz) + .004)), (.04, .012, .006), .004))   # répétiteur
        # antibrouillard
        lights['phare'].append(rbox((xf - .02, .37, sz * (hw - .3)), (.015, .03, .05), .01))
    # feux arrière : grand bloc rouge sur l'aile, partie stop, clignotant ambre, feu de recul
    for sz in (-1, 1):
        z = sz * (hw - .17); rx, rn = surf(.8, z, front=False)
        lights['arriere'].append(onface(.8, z, (.03, .065, .15), False, .014, .022, 3))
        lights['stop'].append(onface(.82, z, (.026, .03, .09), False, .006, .01))
        lights['cligno_g' if sz < 0 else 'cligno_d'].append(onface(.755, sz * (hw - .26), (.022, .02, .045), False, .006, .008))
        lights['recul'].append(onface(.755, sz * (hw - .1), (.022, .02, .032), False, .006, .008))
    # troisième feu stop en haut de la lunette
    lights['stop'].append(rbox((t['cab'][2][0] - .02, t['cab'][2][1] - .02, 0), (.02, .012, .14), .006))
    # rétroviseurs : pied noir, coque couleur caisse, miroir
    cab = t['cab']; mx = cab[0][0] - .12
    for sz in (-1, 1):
        sw = side(mx, .99, sz)
        parts.append((rbox((mx, .99, sz * (sw + .05)), (.04, .025, .06), .012), BLACK))
        parts.append((rbox((mx - .02, 1.04, sz * (sw + .14)), (.07, .06, .1), .035, 3), PAINT))
        parts.append((rbox((mx - .085, 1.04, sz * (sw + .14)), (.006, .045, .08), .01), GLASS))
    # poignées de porte
    for a, b in t['doors']:
        hx = b + .12
        for sz in (-1, 1):
            parts.append((rbox((hx, belt(hx) - .09, sz * (side(hx, belt(hx) - .09, sz) + .012)), (.065, .014, .012), .008), CHROME))
    # essuie-glaces, antenne, échappement, bas de caisse
    for dz in (-.32, .2):
        parts.append((rbox((cab[0][0] - .06, cab[0][1] + .02, dz), (.012, .008, .26), .004, 1, ry3(.15 * (1 if dz < 0 else -1))), BLACK))
    parts.append((rbox((cab[2][0] + .12, cab[2][1] + .1, 0), (.008, .1, .008), .004, 1, Matrix.Rotation(-.5, 4, 'Y')), BLACK))
    parts.append((rbox((xr + .1, .3, .45), (.1, .03, .03), .02), CHROME))
    for sz in (-1, 1):
        parts.append((rbox(((t['doors'][0][0] + t['doors'][-1][1]) / 2, .33, sz * (hw - .02)), ((t['doors'][0][0] - t['doors'][-1][1]) / 2, .03, .02), .015), BLACK))
    acc = merge('accessoires_' + name, parts)
    lt = []
    for k, bl in lights.items():
        if not bl: continue
        lt.append(merge('feux_%s__%s' % (name, k), [(b, LENS) for b in bl]))
    return o, acc, lt

def wheel():
    """roue posée à l'origine, axe selon z (three.js) : pneu à flancs arrondis, jante 5 branches, disque"""
    bm = bmesh.new()
    prof = []   # (rayon, z) du pneu
    R, w = .34, .105
    for k in range(13):
        a = -math.pi / 2 + math.pi * k / 12
        prof.append((R - .05 + .05 * math.cos(a), w * math.sin(a) * 1.0))
    prof = [(.235, -w * .8)] + prof + [(.235, w * .8)]
    N = 40
    rings = [[bm.verts.new(T(r * math.cos(2 * math.pi * i / N), r * math.sin(2 * math.pi * i / N), z)) for i in range(N)] for r, z in prof]
    for a, b in zip(rings, rings[1:]):
        for i in range(N): bm.faces.new((a[i], a[(i + 1) % N], b[(i + 1) % N], b[i]))
    me = bpy.data.meshes.new('t'); bm.to_mesh(me); bm.free()
    bm2 = bmesh.new(); bm2.from_mesh(me); bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces[:]); bm2.to_mesh(me); bm2.free()
    tire = bpy.data.objects.new('t', me); scn.collection.objects.link(tire); me.materials.append(TIRE)
    for p in me.polygons: p.use_smooth = True
    parts = []
    # jante : cuvette, bord, moyeu et 5 branches
    def disk(r0, r1, z, n=40):
        b = bmesh.new()
        bmesh.ops.create_cone(b, cap_ends=True, segments=n, radius1=r1, radius2=r0, depth=.01, matrix=Matrix.Translation(T(0, 0, z)) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
        return b
    def ring(r, wdt, z, h=.02):
        b = bmesh.new(); bmesh.ops.create_cone(b, cap_ends=False, segments=40, radius1=r, radius2=r, depth=wdt, matrix=Matrix.Translation(T(0, 0, z)) @ Matrix.Rotation(math.pi / 2, 4, 'X'))
        return b
    parts.append((ring(.235, .17, 0), RIM))
    parts.append((disk(.0, .228, -.03), DISC))
    parts.append((disk(.0, .06, .085), HUB))
    for k in range(5):
        a = 2 * math.pi * k / 5
        M = Matrix.Rotation(a, 4, 'Y') if False else None
        b = rbox((0, 0, .07), (.105, .022, .012), .01)
        bmesh.ops.transform(b, matrix=Matrix.Translation(T(0, 0, 0)) @ Matrix.Rotation(-a, 4, 'Y') @ Matrix.Translation(T(.125, 0, 0)), verts=b.verts)
        parts.append((b, RIM))
    parts.append((ring(.068, .03, .075), RIM))
    for k in range(5):
        a = 2 * math.pi * (k + .5) / 5
        b = rbox((0, 0, .08), (.008, .008, .006), .003)
        bmesh.ops.transform(b, matrix=Matrix.Rotation(-a, 4, 'Y') @ Matrix.Translation(T(.04, 0, 0)), verts=b.verts)
        parts.append((b, CHROME))
    rim = merge('jante', parts)
    # étrier de frein (fixe, mais petit : il tourne avec la roue sans que cela se voie)
    for ob in scn.objects: ob.select_set(ob in (tire, rim))
    bpy.context.view_layer.objects.active = tire
    bpy.ops.object.join(); o = bpy.context.view_layer.objects.active; o.name = 'roue'
    return o

t0 = time.time()
cars = {}
for i, (n, t) in enumerate(TYPES.items()):
    cars[n] = car(n, t)
whl = wheel()

# --- occlusion ambiante dans les couleurs de sommets : chaque voiture posée sur un sol, avec ses quatre roues ---
scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = SAMPLES
world = bpy.data.worlds.new('ciel'); scn.world = world
world.node_tree.nodes['Background'].inputs['Color'].default_value = (1, 1, 1, 1)
scn.world.light_settings.distance = .6
def bake_ao(target, occluders):
    for ob in scn.objects: ob.hide_render = not (ob is target or ob in occluders)
    ca = target.data.color_attributes.new('ao', 'BYTE_COLOR', 'CORNER'); target.data.color_attributes.active_color = ca
    for ob in scn.objects: ob.select_set(ob is target)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.bake(type='AO', target='VERTEX_COLORS', use_clear=True)
SPREAD = 8
for i, (n, (o, acc, lt)) in enumerate(cars.items()):
    off = Vector((i * SPREAD, 0, 0))
    for ob in [o, acc] + lt: ob.location = off
    t = TYPES[n]
    ws = []
    for sx in (-1, 1):
        for sz in (-1, 1):
            w = whl.copy(); w.data = whl.data; scn.collection.objects.link(w)
            w.location = off + T(sx * t['wx'], .34, sz * (t['W'] / 2 - .13)); w.rotation_euler = (0, 0, math.pi if sz < 0 else 0); ws.append(w)
    bpy.ops.mesh.primitive_plane_add(size=20, location=off); gnd = bpy.context.active_object
    tt = time.time()
    bake_ao(o, ws + [gnd, acc]); bake_ao(acc, ws + [gnd, o])
    print(n, 'occlusion %.0f s' % (time.time() - tt))
    for w in ws: bpy.data.objects.remove(w, do_unlink=True)
    bpy.data.objects.remove(gnd, do_unlink=True)
    for ob in [o, acc] + lt: ob.location = (0, 0, 0)
# roue seule (le flanc intérieur est sombre de toute façon)
bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, -.34)); gnd = bpy.context.active_object
bake_ao(whl, [gnd]); bpy.data.objects.remove(gnd, do_unlink=True)
for ob in scn.objects: ob.hide_render = False

# export : caisses, accessoires, feux (blancs : la page les colore), roue
for ob in scn.objects: ob.select_set(ob.type == 'MESH')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_materials='EXPORT', export_vertex_color='ACTIVE',
                          export_texcoords=False, export_normals=True, export_yup=True, export_apply=True)
import os
print('faces :', {o.name: len(o.data.polygons) for o in scn.objects if o.type == 'MESH'})
print('fichier', OUT, os.path.getsize(OUT), 'octets ; total %.0f s' % (time.time() - t0))
