# Habitacle des voitures (citadine et berline) : tableau de bord et compteurs, console, sièges, banquette,
# contre-portes, ciel de toit, montants, rétroviseur ; volant à part (il tourne quand on braque).
# Usage : python habitacle.py ../habitacle_v1.glb   (bpy en module ; Blender 4+/5)
# Repère de la voiture dans three.js : avant vers +x, y en haut, conducteur à gauche (z négatif).
import bpy, bmesh, math, sys
from mathutils import Vector, Matrix

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else '../habitacle_v1.glb'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

def T(x, y, z): return Vector((x, -z, y))
def srgb(h):
    c = [((h >> s) & 255) / 255 for s in (16, 8, 0)]
    return tuple(v / 12.92 if v < .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)
def mat(name, h, rough=.7, emit=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (*srgb(h), 1); b.inputs['Roughness'].default_value = rough
    if emit: b.inputs['Emission Color'].default_value = (*srgb(emit), 1); b.inputs['Emission Strength'].default_value = 1
    return m
DASH = mat('planche', 0x2a2d31); DASH_L = mat('planche_claire', 0x3a3e44); SEAT = mat('siege', 0x3b4048, .9); SEAT_C = mat('siege_centre', 0x5b6570, .95)
DOOR = mat('contre_porte', 0x4b5058, .85); ROOF = mat('ciel_de_toit', 0xcfc9bc, .95); FLOOR = mat('moquette', 0x1d1f22, 1)
CHROME = mat('chrome', 0xb9c0c7, .3); GAUGE = mat('cadran', 0x10161c, .4, emit=0x0b1218); NEEDLE = mat('aiguille', 0xff5a2a, .4, emit=0xff5a2a)
TICK = mat('graduation', 0xe8eef2, .4, emit=0x9fb2c0); SCREEN = mat('ecran_bord', 0x2a6f9a, .3, emit=0x2a6f9a); MIRROR = mat('miroir', 0x8fa3b3, .2)
PILLAR = mat('montant', 0x3a3f46, .8)

TYPES = {
    'citadine': dict(W=1.72, cab=[(.62, .97), (-.08, 1.4), (-1.42, 1.42), (-1.88, 1.0)], pillar=-.6),
    'berline': dict(W=1.78, cab=[(.92, .96), (.05, 1.38), (-1.0, 1.4), (-1.78, .99)], pillar=-.42),
}

def bm_box(bm, c, h, bev=.0, rot=None):
    r = bmesh.ops.create_cube(bm, size=2)
    M = Matrix.Translation(T(*c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((h[0], h[2], h[1], 1))
    bmesh.ops.transform(bm, matrix=M, verts=r['verts'])
    if bev:
        edges = list({e for v in r['verts'] for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=r['verts'] + edges, offset=bev, segments=2, affect='EDGES', profile=.5)
def rz(a): return Matrix.Rotation(-a, 4, 'Y')   # autour de l'axe z de three.js
def rx(a): return Matrix.Rotation(a, 4, 'X')

objs = []
def make(name, fill, m, smooth=True):
    bm = bmesh.new(); fill(bm)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    me.materials.append(m)
    for p in me.polygons: p.use_smooth = smooth
    o = bpy.data.objects.new(name, me); scn.collection.objects.link(o); objs.append(o); return o
def join(name, items):
    """items : [(fonction, matériau)] -> un objet à plusieurs matériaux"""
    parts = [make(name + str(i), f, m) for i, (f, m) in enumerate(items)]
    for o in scn.objects: o.select_set(o in parts)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join(); o = bpy.context.view_layer.objects.active; o.name = name
    for p in parts[1:]: objs.remove(p)
    return o

def seat(bm, x, z, w, back_h=.6, cushion=.5):
    bm_box(bm, (x, .5, z), (cushion / 2, .07, w / 2), .035)                                  # assise
    bm_box(bm, (x - cushion / 2 - .02, .55 + back_h / 2, z), (.07, back_h / 2, w / 2), .04, rz(-.2))   # dossier
def seat_c(bm, x, z, w, back_h=.6, cushion=.5):
    bm_box(bm, (x + .02, .575, z), (cushion / 2 - .05, .012, w / 2 - .07), .01)
    bm_box(bm, (x - cushion / 2 + .055, .55 + back_h / 2, z), (.012, back_h / 2 - .06, w / 2 - .07), .01, rz(-.2))

for k, t in TYPES.items():
    c = t['cab']; x0, y0 = c[0]; zc = t['W'] / 2 - .17; zb = t['W'] / 2 - .1
    roof_y = min(c[1][1], c[2][1]) - .035
    def dash(bm):
        bm_box(bm, (x0 - .22, .76, 0), (.24, .17, zb - .02), .04)                               # bloc de planche
        bm_box(bm, (x0 - .08, .93, 0), (.2, .025, zb - .04), .02, rz(-.25))                     # dessus sous le pare-brise
        bm_box(bm, (x0 - .44, .93, -.44), (.07, .045, .17), .03)                                # casquette des compteurs
        bm_box(bm, (x0 - .62, .45, 0), (.3, .1, .09), .03)                                      # console centrale
    def dash_l(bm):
        bm_box(bm, (x0 - .465, .75, 0), (.01, .08, zb - .1), .005)                              # bandeau
        for z in (-.12, .12, zb - .2): bm_box(bm, (x0 - .47, .85, z), (.01, .025, .05), .005)   # aérateurs
    def gauges(bm):
        for z in (-.5, -.38):
            r = bmesh.ops.create_circle(bm, cap_ends=True, segments=24, radius=.052)
            bmesh.ops.transform(bm, matrix=Matrix.Translation(T(x0 - .455, .885, z)) @ Matrix.Rotation(math.pi / 2, 4, 'Y') @ Matrix.Rotation(math.pi / 2, 4, 'Z'), verts=r['verts'])
    def ticks(bm):
        for z in (-.5, -.38):
            for i in range(9):
                a = math.radians(-135 + i * 33.75)
                bm_box(bm, (x0 - .458, .885 + math.cos(a) * .043, z + math.sin(a) * .043), (.002, .007, .002), 0, rx(-a))
    def needles(bm):
        for z, a in ((-.5, .7), (-.38, -.4)):
            bm_box(bm, (x0 - .46, .885 + math.cos(a) * .02, z + math.sin(a) * .02), (.002, .022, .0025), 0, rx(-a))
    def screen(bm): bm_box(bm, (x0 - .468, .86, .03), (.004, .055, .09), .004, rz(.15))
    def seats(bm):
        for z in (-.44, .44): seat(bm, -.3, z, .5, .62)
        for z in (-.44, .44): bm_box(bm, (-.66, 1.22, z), (.05, .08, .13), .04, rz(-.2))     # appuie-tête
        seat(bm, c[2][0] + .15 if k == 'berline' else -1.12, 0, 2 * zc - .1, .52, .45)          # banquette
    def seats_c(bm):
        for z in (-.44, .44): seat_c(bm, -.3, z, .5, .62)
    def doors(bm):
        xa, xb = c[3][0] + .12, x0
        for s in (-1, 1):
            bm_box(bm, ((xa + xb) / 2, .68, s * zb), ((xb - xa) / 2, .33, .025), .015)
            bm_box(bm, ((xa + xb) / 2 + .1, .74, s * (zb - .06)), (.3, .025, .04), .015)          # accoudoir
        bm_box(bm, ((c[3][0] + x0) / 2, .33, 0), ((x0 - c[3][0]) / 2, .02, zb), 0)               # plancher
    def roofl(bm):
        xa, xb = c[2][0] + .05, c[1][0] - .02
        bm_box(bm, ((xa + xb) / 2, roof_y, 0), ((xb - xa) / 2, .012, zc - .02), .01)
        for s in (-1, 1): bm_box(bm, (c[1][0] - .12, roof_y - .04, s * .4), (.1, .008, .17), .006, rz(.12))   # pare-soleil
    def pillars(bm):
        segs = [(c[0], c[1]), (c[2], c[3])]
        for (ax, ay), (bx, by) in segs:
            L = math.hypot(bx - ax, by - ay); a = math.atan2(by - ay, bx - ax)
            for s in (-1, 1): bm_box(bm, ((ax + bx) / 2, (ay + by) / 2, s * (zc + .01)), (L / 2, .022, .025), .008, rz(a))
        for s in (-1, 1):
            bm_box(bm, (t['pillar'], (.97 + roof_y) / 2, s * (zc + .01)), (.045, (roof_y - .97) / 2, .03), .01)
            bm_box(bm, ((c[3][0] + c[0][0]) / 2, roof_y, s * (zc + .01)), ((c[0][0] - c[3][0]) / 2 - .2, .025, .03), .01)
    def mirror(bm):
        bm_box(bm, (c[1][0] - .1, roof_y - .06, 0), (.01, .045, .12), .012)
        bm_box(bm, (c[1][0] - .06, roof_y - .02, 0), (.01, .03, .01), 0, rz(.6))
    def mirror_g(bm): bm_box(bm, (c[1][0] - .112, roof_y - .06, 0), (.002, .037, .11), .006)
    join('habitacle_' + k, [(dash, DASH), (dash_l, DASH_L), (gauges, GAUGE), (ticks, TICK), (needles, NEEDLE), (screen, SCREEN),
                           (seats, SEAT), (seats_c, SEAT_C), (doors, DOOR), (roofl, ROOF), (pillars, PILLAR), (mirror, DASH), (mirror_g, MIRROR)])

# volant : centré sur l'origine, axe de rotation = x de three.js (vers le conducteur : -x)
def rim(bm):
    # tore
    n, m, R, rr = 36, 10, .175, .019
    vs = []
    for i in range(n):
        a = 2 * math.pi * i / n; row = []
        for j in range(m):
            b = 2 * math.pi * j / m
            y = (R + rr * math.cos(b)) * math.cos(a); z = (R + rr * math.cos(b)) * math.sin(a); x = rr * math.sin(b)
            row.append(bm.verts.new(T(x, y, z)))
        vs.append(row)
    for i in range(n):
        for j in range(m):
            bm.faces.new((vs[i][j], vs[(i + 1) % n][j], vs[(i + 1) % n][(j + 1) % m], vs[i][(j + 1) % m]))
def hub(bm):
    bm_box(bm, (.01, 0, 0), (.03, .05, .06), .02)
    for a in (math.pi / 2, -math.pi / 2, math.pi): bm_box(bm, (.01, math.cos(a) * .09, math.sin(a) * .09), (.012, .085 if a == math.pi else .02, .02 if a == math.pi else .085), .008)
    bm_box(bm, (.16, 0, 0), (.14, .022, .022), .01)
def logo(bm): bm_box(bm, (-.022, 0, 0), (.003, .014, .02), .003)
join('volant', [(rim, DASH), (hub, DASH_L), (logo, CHROME)])

for o in scn.objects: o.select_set(o in objs)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_materials='EXPORT',
                          export_texcoords=False, export_normals=True, export_yup=True, export_apply=True)
print('ok', OUT)
