# Platanes des rues : tronc à écorce tachetée, charpentières et rameaux, feuillage en touffes de feuilles découpées.
# Usage : python arbres.py ../arbres_v1.glb   (bpy en module ; Blender 4+/5)
# Trois variantes « platane_0..2 », origine au pied du tronc, hauteur ~5,6 m (la page les tourne et les met à l'échelle).
# Textures générées ici : écorce de platane (plaques claires et grises) et touffe de feuilles palmées (transparence découpée).
import bpy, bmesh, math, sys, random
import numpy as np
from mathutils import Vector, Matrix

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else '../arbres_v1.glb'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
def T(x, y, z): return Vector((x, -z, y))

# ---------- textures ----------
rng = np.random.default_rng(7)
def smooth_noise(h, w, cells, rng):
    g = rng.random((cells[0] + 1, cells[1] + 1))
    ys = np.linspace(0, cells[0], h, endpoint=False); xs = np.linspace(0, cells[1], w, endpoint=False)
    y0 = ys.astype(int); x0 = xs.astype(int); fy = (ys - y0)[:, None]; fx = (xs - x0)[None, :]
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = g[y0][:, x0]; b = g[y0][:, (x0 + 1) % (cells[1] + 1)]; c = g[(y0 + 1)][:, x0]; d = g[(y0 + 1)][:, (x0 + 1) % (cells[1] + 1)]
    return a * (1 - fx) * (1 - fy) + b * fx * (1 - fy) + c * (1 - fx) * fy + d * fx * fy

def bark():
    H, W = 512, 256
    n = smooth_noise(H, W, (10, 5), rng) * .6 + smooth_noise(H, W, (24, 12), rng) * .3 + smooth_noise(H, W, (64, 32), rng) * .1
    m = smooth_noise(H, W, (14, 7), rng)
    base = np.array([.47, .45, .37]); light = np.array([.78, .75, .6]); green = np.array([.55, .58, .42]); dark = np.array([.33, .32, .27])
    col = np.where((n > .55)[..., None], light, base)
    col = np.where(((n > .42) & (n <= .47))[..., None], dark, col)
    col = col * (1 - .35 * (m > .6)[..., None]) + green * .35 * (m > .6)[..., None]
    col *= (.85 + .3 * smooth_noise(H, W, (128, 64), rng))[..., None]
    return np.clip(col, 0, 1)

def leaves():
    S = 512; img = np.zeros((S, S, 4), np.float32)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    def leaf_poly(cx, cy, size, rot):
        pts = []
        for i in range(60):
            a = i / 60 * 2 * math.pi
            lobes = .55 + .45 * abs(math.cos(2.5 * (a - math.pi / 2)))      # 5 lobes pointus (feuille palmée)
            r = size * lobes * (.75 if math.sin(a) < -.6 else 1)
            pts.append((cx + r * math.cos(a + rot), cy + r * math.sin(a + rot)))
        return pts
    def fill(poly, rgb, shade):
        P = np.array(poly); x0, y0 = np.floor(P.min(0)).astype(int); x1, y1 = np.ceil(P.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, S - 1), min(y1, S - 1)
        if x1 <= x0 or y1 <= y0: return
        X = xx[y0:y1, x0:x1]; Y = yy[y0:y1, x0:x1]; inside = np.zeros(X.shape, bool)
        j = len(P) - 1
        for i in range(len(P)):
            xi, yi = P[i]; xj, yj = P[j]
            c = ((yi > Y) != (yj > Y)) & (X < (xj - xi) * (Y - yi) / (yj - yi + 1e-9) + xi)
            inside ^= c; j = i
        cx, cy = P.mean(0)
        d = np.hypot(X - cx, Y - cy) / (np.ptp(P[:, 0]) / 2 + 1e-6)
        c = np.array(rgb)[None, None, :] * (shade * (1.05 - .25 * d))[..., None]
        reg = img[y0:y1, x0:x1]
        reg[inside, :3] = c[inside]; reg[inside, 3] = 1
    # rameaux
    for k in range(7):
        a = rng.random() * math.pi * 2; L = 120 + rng.random() * 100
        for t in np.linspace(0, 1, 80):
            x = S / 2 + math.cos(a) * L * t; y = S / 2 + math.sin(a) * L * t
            r = 2.5 * (1 - t) + 1
            m = (xx - x) ** 2 + (yy - y) ** 2 < r * r
            img[m] = (.3, .24, .17, 1)
    greens = [(.25, .42, .16), (.31, .5, .2), (.36, .55, .22), (.22, .37, .15), (.42, .58, .26)]
    for k in range(55):
        a = rng.random() * math.pi * 2; r = math.sqrt(rng.random()) * 185
        cx, cy = S / 2 + math.cos(a) * r, S / 2 + math.sin(a) * r
        size = 38 + rng.random() * 26
        fill(leaf_poly(cx, cy, size, rng.random() * 6.3), greens[k % len(greens)], .8 + .35 * rng.random())
    return img

def to_image(name, arr):
    h, w = arr.shape[:2]
    if arr.shape[2] == 3: arr = np.concatenate([arr, np.ones((h, w, 1), np.float32)], 2)
    im = bpy.data.images.new(name, w, h, alpha=True)
    im.pixels.foreach_set(arr[::-1].astype(np.float32).ravel())   # Blender : origine en bas
    im.pack(); return im

def material(name, im, clip=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']; t = nt.nodes.new('ShaderNodeTexImage'); t.image = im
    nt.links.new(t.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = .9
    if clip:
        nt.links.new(t.outputs['Alpha'], b.inputs['Alpha'])
        try: m.blend_method = 'CLIP'
        except Exception: pass
        m.use_backface_culling = False
    return m

BARK = material('ecorce', to_image('ecorce', bark()))
LEAF = material('feuillage', to_image('feuillage', leaves()), clip=True)

# ---------- arbre ----------
def make_tree(idx, seed):
    R = random.Random(seed)
    verts, edges, radii, tips = [], [], [], []
    def add(p, r):
        verts.append(p); radii.append(r); return len(verts) - 1
    base = add(Vector((0, 0, 0)), .2)
    v1 = add(Vector((0, .0, 1.0)), .14); edges.append((base, v1))
    top = add(Vector((R.uniform(-.1, .1), R.uniform(-.1, .1), 2.35)), .12); edges.append((v1, top))
    def grow(i, d, depth, length, r):
        p = verts[i]; e = add(p + d * length, r * .7); edges.append((i, e))
        if depth == 0: tips.append(verts[e]); return
        n = 2 if depth < 2 else R.choice((2, 3))
        for k in range(n):
            ax = d.orthogonal().normalized(); ax.rotate(Matrix.Rotation(R.uniform(0, 6.28), 3, d))
            nd = d.copy(); nd.rotate(Matrix.Rotation(R.uniform(.35, .7), 3, ax))
            nd.z = max(nd.z, .15); nd.normalize()
            grow(e, nd, depth - 1, length * R.uniform(.62, .78), r * .7)
    for k in range(4):   # charpentières
        a = k * math.pi / 2 + R.uniform(-.4, .4); tilt = R.uniform(.5, .8)
        d = Vector((math.sin(tilt) * math.cos(a), math.sin(tilt) * math.sin(a), math.cos(tilt)))
        grow(top, d, 3, R.uniform(1.0, 1.25), .1)
    grow(top, Vector((0, 0, 1)), 2, 1.1, .09)
    me = bpy.data.meshes.new('tronc'); me.from_pydata([tuple(v) for v in verts], edges, [])
    ob = bpy.data.objects.new('platane_%d' % idx, me); scn.collection.objects.link(ob)
    sk = ob.modifiers.new('skin', 'SKIN'); sk.use_smooth_shade = True
    for i, sv in enumerate(me.skin_vertices[0].data): sv.radius = (radii[i], radii[i])
    me.skin_vertices[0].data[0].use_root = True
    ob.modifiers.new('sub', 'SUBSURF').levels = 1
    dc = ob.modifiers.new('dec', 'DECIMATE'); dc.ratio = .22
    dg = bpy.context.evaluated_depsgraph_get(); m2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear(); ob.data = m2; m2.materials.append(BARK)
    # UV d'écorce : projection cylindrique (s'enroule autour du tronc et des branches)
    bm = bmesh.new(); bm.from_mesh(m2); uv = bm.loops.layers.uv.new('UVMap')
    for f in bm.faces:
        us = []
        for l in f.loops:
            co = l.vert.co; us.append(math.atan2(co.y, co.x) / (2 * math.pi) + .5)
        fix = max(us) - min(us) > .5
        for l, u in zip(f.loops, us):
            if fix and u < .5: u += 1
            l[uv].uv = (u * 2, l.vert.co.z / 1.6)
    bm.to_mesh(m2); bm.free()
    for p in m2.polygons: p.use_smooth = True
    # feuillage : touffes de cartes croisées autour des rameaux
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap')
    pts = tips[:]
    for t in tips:   # et quelques touffes plus à l'intérieur
        pts.append(t * .82 + Vector((0, 0, 2.35)) * .18)
    for p in pts:
        for k in range(5):
            c = p + Vector((R.uniform(-.45, .45), R.uniform(-.45, .45), R.uniform(-.3, .35)))
            s = R.uniform(.75, 1.05)
            M = Matrix.Translation(c) @ Matrix.Rotation(R.uniform(0, 6.28), 4, 'Z') @ Matrix.Rotation(R.uniform(-.9, .9), 4, 'X') @ Matrix.Rotation(R.uniform(-.5, .5), 4, 'Y')
            q = [bm.verts.new(M @ Vector((x * s, 0, z * s))) for x, z in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
            f = bm.faces.new(q)
            for l, (u, v) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))): l[uv].uv = (u, v)
    me = bpy.data.meshes.new('feuilles'); bm.to_mesh(me); bm.free(); me.materials.append(LEAF)
    lf = bpy.data.objects.new('platane_%d_feuilles' % idx, me); scn.collection.objects.link(lf); lf.parent = ob
    top_z = max(v.co.z for v in me.vertices)
    print('platane', idx, 'faces', len(m2.polygons), len(me.polygons), 'haut %.2f' % top_z)
    return ob, lf

objs = []
for i, sd in enumerate((11, 23, 37)):
    objs += make_tree(i, sd)
# mise à l'échelle commune : sommet à ~5,6 m
hmax = max(max((o.matrix_world @ v.co).z for v in o.data.vertices) for o in objs)
for o in objs:
    if o.parent is None: o.scale = (5.6 / hmax,) * 3
for o in scn.objects: o.select_set(o in objs)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_materials='EXPORT',
                          export_texcoords=True, export_normals=True, export_yup=True, export_apply=True, export_image_format='AUTO')
print('ok', OUT, 'échelle %.2f' % (5.6 / hmax))
