# Mobilier urbain : potelet en fonte, arceau à vélos, vélo (cadre, roues à rayons, selle, guidon, pédalier, garde-boue),
# panneaux sur poteau (passage piéton, zone 30, stationnement interdit), borne à incendie.
# Pictogrammes modélisés (pas de texture) ; ombre des creux calculée par Cycles dans les couleurs de sommets.
# Usage : python mobilier.py ../mobilier_v1.glb
# Repère three.js : y en haut ; chaque objet est posé à l'origine (le vélo dans l'axe x, le panneau face à +z).
import bpy, bmesh, math, sys, os, time
from mathutils import Vector, Matrix

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else '../mobilier_v1.glb'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

def T(x, y, z): return Vector((x, -z, y))
def srgb(h):
    c = [((h >> s) & 255) / 255 for s in (16, 8, 0)]
    return tuple(v / 12.92 if v < .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)
MATS = {}
def mat(name, h, rough=.6, metal=0.):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*srgb(h), 1); b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    MATS[name] = m; return m
FONTE = mat('fonte_verte', 0x2c3a31, .6); ACIER = mat('acier', 0x8d949b, .35, .6); NOIR = mat('noir', 0x1a1a1b, .8)
CADRE = mat('cadre', 0xb0302a, .35)        # la page change cette teinte d'un vélo à l'autre
CHROME = mat('chrome', 0xc9cfd5, .2, .8); PNEU = mat('pneu', 0x161616, .9); SELLE = mat('selle', 0x2a1e16, .7)
BLANC = mat('blanc', 0xf4f4f0, .5); BLEU = mat('bleu', 0x1f5fb5, .5); ROUGE = mat('rouge', 0xc8202a, .5); GRIS = mat('gris_poteau', 0x8a9096, .5, .3)
ROUGE_B = mat('rouge_borne', 0xb3241f, .45); JAUNE = mat('jaune', 0xe7b416, .5)

parts = {}
def put(obj, bm, m):
    me = bpy.data.meshes.new('t'); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.material_index = 0
    parts.setdefault(obj, []).append((me, m))
def cyl(obj, a, b, r, m, n=12, caps=True):
    a, b = Vector(a), Vector(b); d = b - a; L = d.length
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=caps, segments=n, radius1=r, radius2=r, depth=L)
    q = Vector((0, 0, 1)).rotation_difference(T(*d).normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation(T(*((a + b) / 2))) @ q.to_matrix().to_4x4(), verts=bm.verts)
    put(obj, bm, m)
def box(obj, c, h, m, bev=0., rot=None):
    bm = bmesh.new(); r = bmesh.ops.create_cube(bm, size=2)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(T(*c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((h[0], h[2], h[1], 1)), verts=r['verts'])
    if bev: bmesh.ops.bevel(bm, geom=bm.verts[:] + bm.edges[:], offset=bev, segments=2, affect='EDGES')
    put(obj, bm, m)
def lathe(obj, prof, m, n=20, y0=0.):
    bm = bmesh.new(); rings = []
    for r, y in prof:
        rings.append([bm.verts.new(T(r * math.cos(2 * math.pi * i / n), y + y0, r * math.sin(2 * math.pi * i / n))) for i in range(n)])
    for a, b in zip(rings, rings[1:]):
        for i in range(n): bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    top = rings[-1]; bm.faces.new(top[::-1] if False else top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); put(obj, bm, m)
def disk(obj, c, r, m, n=32, normal=(0, 0, 1), thick=.006):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r, depth=thick)
    q = Vector((0, 0, 1)).rotation_difference(T(*normal).normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation(T(*c)) @ q.to_matrix().to_4x4(), verts=bm.verts); put(obj, bm, m)
def torus(obj, c, R, r, m, axis='z', n=36, k=8):
    bm = bmesh.new(); vs = []
    for i in range(n):
        a = 2 * math.pi * i / n; ring = []
        for j in range(k):
            b = 2 * math.pi * j / k; rr = R + r * math.cos(b)
            p = (rr * math.cos(a), rr * math.sin(a), r * math.sin(b))   # dans le plan x-y, axe z
            ring.append(p)
        vs.append(ring)
    V = [[bm.verts.new(T(c[0] + p[0], c[1] + p[1], c[2] + p[2]) if axis == 'z' else T(c[0] + p[2], c[1] + p[1], c[2] + p[0])) for p in ring] for ring in vs]
    for i in range(n):
        for j in range(k): bm.faces.new((V[i][j], V[(i + 1) % n][j], V[(i + 1) % n][(j + 1) % k], V[i][(j + 1) % k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); put(obj, bm, m)

# --- potelet (type parisien) : fût tourné, bague, tête ronde
lathe('potelet', [(.055, 0), (.06, .03), (.05, .06), (.045, .5), (.05, .52), (.05, .56), (.042, .58), (.042, .8), (.05, .82), (.04, .87), (.02, .9), (.0, .905)], FONTE)
torus('potelet', (0, .68, 0), .046, .008, CHROME, 'y', 24, 6)
# --- arceau à vélos : tube cintré en U renversé, platines
pts = [(-.35, 0), (-.35, .6)] + [(-.35 + .35 * (1 - math.cos(a)), .6 + .2 * math.sin(a)) for a in [i * math.pi / 8 for i in range(1, 8)]] + [(.35, .6), (.35, 0)]
for (x0, y0), (x1, y1) in zip(pts, pts[1:]): cyl('arceau', (x0, y0, 0), (x1, y1, 0), .024, ACIER, 10)
for x in (-.35, .35): box('arceau', (x, .005, 0), (.06, .005, .06), ACIER)
# --- vélo de ville (dans l'axe x, avant vers +x) : roues de 0,66 m
R = .33
for wx in (-.52, .52):
    torus('velo', (wx, R, 0), R - .018, .018, PNEU, 'z', 40, 6)
    torus('velo', (wx, R, 0), R - .04, .007, CHROME, 'z', 40, 5)
    cyl('velo', (wx, R, -.04), (wx, R, .04), .02, CHROME, 8)
    for i in range(16):   # rayons
        a = 2 * math.pi * i / 16; s = -1 if i % 2 else 1
        cyl('velo', (wx, R, .03 * s), (wx + math.cos(a) * (R - .045), R + math.sin(a) * (R - .045), .006 * s), .0018, CHROME, 4, False)
    # garde-boue
    for i in range(10):
        a0, a1 = math.pi * (.15 + .07 * i), math.pi * (.15 + .07 * (i + 1))
        if wx > 0: a0, a1 = math.pi - a0, math.pi - a1
        cyl('velo', (wx + math.cos(a0) * (R + .03), R + math.sin(a0) * (R + .03), 0), (wx + math.cos(a1) * (R + .03), R + math.sin(a1) * (R + .03), 0), .022, CADRE, 8)
# cadre (col de cygne de vélo de ville) : tube de direction, tube oblique, tube de selle, haubans, bases
H, Sx, BB = (.38, .82), (-.16, .8), (-.05, .3)
cyl('velo', (H[0] - .02, H[1] - .14, 0), (H[0] + .02, H[1] + .06, 0), .022, CADRE)
cyl('velo', (H[0] - .01, H[1] - .1, 0), (BB[0], BB[1], 0), .022, CADRE)
cyl('velo', (H[0] - .01, H[1] - .02, 0), (Sx[0] + .03, Sx[1] - .15, 0), .018, CADRE)
cyl('velo', (BB[0], BB[1], 0), (Sx[0], Sx[1], 0), .02, CADRE)
for s in (-1, 1):
    cyl('velo', (Sx[0] + .01, Sx[1] - .1, 0), (-.52, R, s * .045), .011, CADRE, 8)
    cyl('velo', (BB[0], BB[1], s * .03), (-.52, R, s * .045), .012, CADRE, 8)
    cyl('velo', (H[0] - .02, H[1] - .14, s * .02), (.52, R, s * .045), .013, CADRE, 8)    # fourche
# selle, tige, guidon, potence, pédalier, pédales, porte-bagages
cyl('velo', (Sx[0], Sx[1], 0), (Sx[0] - .03, Sx[1] + .16, 0), .013, CHROME, 8)
box('velo', (Sx[0] - .04, Sx[1] + .19, 0), (.13, .025, .075), SELLE, .02)
cyl('velo', (H[0] + .02, H[1] + .06, 0), (H[0] - .02, H[1] + .15, 0), .014, CHROME, 8)
cyl('velo', (H[0] - .06, H[1] + .15, -.28), (H[0] - .06, H[1] + .15, .28), .012, CHROME, 8)
for s in (-1, 1): cyl('velo', (H[0] - .06, H[1] + .15, s * .24), (H[0] - .16, H[1] + .14, s * .3), .017, NOIR, 8)
disk('velo', (BB[0], BB[1], .05), .1, ACIER, 24, (0, 0, 1), .008)
for s in (-1, 1):
    cyl('velo', (BB[0], BB[1], s * .05), (BB[0] + s * .1, BB[1] - s * .1, s * .07), .01, ACIER, 6)
    box('velo', (BB[0] + s * .1, BB[1] - s * .1, s * .11), (.045, .01, .04), NOIR)
cyl('velo', (BB[0], BB[1], .05), (-.52, R, .05), .004, NOIR, 4)                         # chaîne
cyl('velo', (BB[0] + .1, BB[1] + .1, .05), (-.52, R + .03, .05), .004, NOIR, 4)
for s in (-1, 1): cyl('velo', (-.25, .7, s * .08), (-.75, .7, s * .08), .008, NOIR, 6)   # porte-bagages
for x in (-.3, -.45, -.6): cyl('velo', (x, .7, -.08), (x, .7, .08), .006, NOIR, 6)
cyl('velo', (-.7, .7, 0), (-.52, R, 0), .008, NOIR, 6)
# --- panneaux : poteau gris, plaque (face vers +z), pictogrammes en relief léger
def poteau(name, h=2.6):
    cyl(name, (0, 0, 0), (0, h, 0), .03, GRIS, 12); disk(name, (0, h, 0), .03, GRIS, 12, (0, 1, 0), .004)
def bride(name, y):
    box(name, (0, y, -.035), (.045, .025, .012), GRIS)
# passage piéton : carré bleu, triangle blanc, piéton noir, bandes
poteau('panneau_pieton'); bride('panneau_pieton', 2.2)
box('panneau_pieton', (0, 2.25, -.008), (.25, .25, .006), BLEU, .01); box('panneau_pieton', (0, 2.25, -.016), (.245, .245, .003), GRIS)
bm = bmesh.new()
tri = [bm.verts.new(T(x, 2.25 + y, .0)) for x, y in [(-.2, -.17), (.2, -.17), (0, .2)]]; bm.faces.new(tri); put('panneau_pieton', bm, BLANC)
for i in range(4): box('panneau_pieton', (-.12 + i * .08, 2.1, .002), (.025, .012, .002), NOIR)
disk('panneau_pieton', (.0, 2.36, .003), .022, NOIR, 16)
box('panneau_pieton', (.0, 2.27, .003), (.017, .055, .002), NOIR, 0, Matrix.Rotation(.15, 4, 'Y'))
box('panneau_pieton', (-.025, 2.17, .003), (.012, .05, .002), NOIR, 0, Matrix.Rotation(-.4, 4, 'Y'))
box('panneau_pieton', (.03, 2.17, .003), (.012, .05, .002), NOIR, 0, Matrix.Rotation(.45, 4, 'Y'))
box('panneau_pieton', (-.03, 2.27, .003), (.01, .04, .002), NOIR, 0, Matrix.Rotation(.6, 4, 'Y'))
box('panneau_pieton', (.035, 2.27, .003), (.01, .04, .002), NOIR, 0, Matrix.Rotation(-.6, 4, 'Y'))
# zone 30 : disque blanc cerclé de rouge, « 30 »
poteau('panneau_30'); bride('panneau_30', 2.2)
disk('panneau_30', (0, 2.25, -.008), .3, ROUGE, 40, (0, 0, 1), .008); disk('panneau_30', (0, 2.25, -.0135), .297, GRIS, 40, (0, 0, 1), .003); disk('panneau_30', (0, 2.25, -.002), .24, BLANC, 40, (0, 0, 1), .006)
cu = bpy.data.curves.new('t30', 'FONT'); cu.body = '30'; cu.align_x = 'CENTER'; cu.align_y = 'CENTER'; cu.size = .3; cu.extrude = .002
to = bpy.data.objects.new('t30', cu); scn.collection.objects.link(to); to.location = T(0, 2.25, .004); to.rotation_euler = (math.pi / 2, 0, 0)
bpy.context.view_layer.objects.active = to; to.select_set(True); bpy.ops.object.convert(target='MESH'); to = bpy.context.active_object
bm = bmesh.new(); bm.from_mesh(to.data); bmesh.ops.transform(bm, matrix=to.matrix_world, verts=bm.verts); put('panneau_30', bm, NOIR)
bpy.data.objects.remove(to, do_unlink=True)
# stationnement interdit : disque bleu, bord et barre rouges
poteau('panneau_stat'); bride('panneau_stat', 2.2)
disk('panneau_stat', (0, 2.25, -.008), .3, ROUGE, 40, (0, 0, 1), .008); disk('panneau_stat', (0, 2.25, -.0135), .297, GRIS, 40, (0, 0, 1), .003); disk('panneau_stat', (0, 2.25, -.002), .24, BLEU, 40, (0, 0, 1), .006)
box('panneau_stat', (0, 2.25, .003), (.26, .035, .002), ROUGE, 0, Matrix.Rotation(-math.pi / 4, 4, 'Y'))
# borne à incendie (rouge, chapeau, bouchons)
lathe('borne', [(.1, 0), (.1, .04), (.085, .06), (.085, .62), (.1, .64), (.1, .7), (.07, .74), (.04, .78), (.0, .79)], ROUGE_B)
for s in (-1, 1): cyl('borne', (s * .08, .48, 0), (s * .14, .48, 0), .035, ROUGE_B, 12); disk('borne', (s * .145, .48, 0), .03, JAUNE, 12, (s, 0, 0), .012)
cyl('borne', (0, .48, .08), (0, .48, .13), .04, ROUGE_B, 12)

# --- objets, occlusion ambiante (sol + l'objet lui-même), export
objs = []
for name, lst in parts.items():
    bm = bmesh.new(); mats = []
    for me, m in lst:
        if m not in mats: mats.append(m)
        for p in me.polygons: p.material_index = mats.index(m)
        bm.from_mesh(me); bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); scn.collection.objects.link(o); objs.append(o)
    bpy.context.view_layer.objects.active = o
    try: bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    except Exception: pass
scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = 256
w = bpy.data.worlds.new('ciel'); scn.world = w; w.node_tree.nodes['Background'].inputs['Color'].default_value = (1, 1, 1, 1); w.light_settings.distance = .5
bpy.ops.mesh.primitive_plane_add(size=6); gnd = bpy.context.active_object
for i, o in enumerate(objs):
    o.location = (0, 0, 0)
    for ob in scn.objects: ob.hide_render = not (ob is o or ob is gnd)
    ca = o.data.color_attributes.new('ao', 'BYTE_COLOR', 'CORNER'); o.data.color_attributes.active_color = ca
    for ob in scn.objects: ob.select_set(ob is o)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type='AO', target='VERTEX_COLORS', use_clear=True)
bpy.data.objects.remove(gnd, do_unlink=True)
for ob in scn.objects: ob.hide_render = False; ob.select_set(ob.type == 'MESH')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_materials='EXPORT', export_vertex_color='ACTIVE',
                          export_texcoords=False, export_normals=True, export_yup=True, export_apply=True)
print('faces :', {o.name: len(o.data.polygons) for o in objs})
print('fichier', OUT, os.path.getsize(OUT), 'octets')
