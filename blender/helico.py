# Hélicoptère vert de la tour Horizon : modélisé, déplié (UV) et ombré (occlusion ambiante précalculée) dans Blender.
# Usage : python helico.py ../helico_v2.glb   (bpy en module ; Blender 4+/5)
# Repère : origine = sous les patins, à l'aplomb de la tête du pilote ; nez vers -Z dans three.js (+Y dans Blender).
import bpy, bmesh, math, sys
from mathutils import Vector, Matrix

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else '../helico_v2.glb'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

def T(x, y, z):            # coordonnées three.js -> Blender
    return Vector((x, -z, y))

def mat(name, rgb, rough=.5, metal=0., emit=None, alpha=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*rgb, 1); b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if emit: b.inputs['Emission Color'].default_value = (*emit, 1); b.inputs['Emission Strength'].default_value = 2
    if alpha is not None: b.inputs['Alpha'].default_value = alpha
    m['rgb'] = rgb
    return m

def srgb(h):
    c = [((h >> s) & 255) / 255 for s in (16, 8, 0)]
    return tuple(v / 12.92 if v < .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)

GREEN = mat('vert', srgb(0x2f8f3e), .35)
GREEN_D = mat('vert_fonce', srgb(0x1f6a2c), .45)
WHITE = mat('blanc', srgb(0xf1f1ec), .4)
DARK = mat('gris_fonce', srgb(0x2a2e33), .6)
METAL = mat('metal', srgb(0x9aa1a8), .35, .6)
BLACK = mat('noir', srgb(0x151719), .7)
SCREEN = mat('ecran', srgb(0x47d47c), .3, emit=srgb(0x47d47c))
RED_L = mat('feu_rouge', srgb(0xff3030), .3, emit=srgb(0xff3030))
GRN_L = mat('feu_vert', srgb(0x30ff60), .3, emit=srgb(0x30ff60))
YEL = mat('jaune', srgb(0xf2c230), .4)
GLASS = mat('verriere', srgb(0x86c3ea), .05, alpha=.25)

def obj_from_bm(bm, name, m):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); scn.collection.objects.link(o)
    o.data.materials.append(m)
    return o

def ellipsoid(c, r, seg=48, ring=32):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=ring, radius=1)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((*r, 1)), verts=bm.verts)
    bmesh.ops.translate(bm, vec=c, verts=bm.verts)
    return bm

def cut(bm, co, no, keep_pos):
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, clear_inner=keep_pos, clear_outer=not keep_pos)
    return bm

def smooth(o):
    for p in o.data.polygons: p.use_smooth = True

# --- cabine : un œuf (0,85 × 1,15 × 1,5 m) coupé en coque basse, verrière avant et capot arrière
C, R = T(0, 1.2, -.05), Vector((.86, 1.5, 1.15))      # (Blender : x, y = longueur, z = hauteur)
YCUT, ZCUT = T(0, .9, 0).z, T(0, 0, .42).y              # plan horizontal (h = 0,9 m) et plan vertical (0,42 m derrière la tête)
up, back = Vector((0, 0, 1)), Vector((0, -1, 0))
hull = obj_from_bm(cut(ellipsoid(C, R), Vector((0, 0, YCUT)), up, False), 'coque', GREEN)
canopy = obj_from_bm(cut(cut(ellipsoid(C, R), Vector((0, 0, YCUT)), up, True), Vector((0, ZCUT, 0)), back, False), 'verriere', GLASS)
rear = obj_from_bm(cut(cut(ellipsoid(C, R), Vector((0, 0, YCUT)), up, True), Vector((0, ZCUT, 0)), back, True), 'capot', GREEN)
for o in (hull, canopy, rear): smooth(o)
# épaisseur de la coque (vue de l'intérieur) et plancher
for o in (hull, rear):
    s = o.modifiers.new('ep', 'SOLIDIFY'); s.thickness = .04; s.offset = -1
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
bmesh.ops.transform(bm, matrix=Matrix.Diagonal((1.3, 2.0, .06, 1)), verts=bm.verts); bmesh.ops.translate(bm, vec=T(0, .2, -.1), verts=bm.verts)
obj_from_bm(bm, 'plancher', DARK)

def ell_section(h):   # demi-axes de la section horizontale de l'œuf à la hauteur h (Blender z)
    k = max(0., 1 - ((h - C.z) / R.z) ** 2) ** .5
    return R.x * k, R.y * k
def tube_curve(name, pts, rad, m, closed=False, res=4):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = rad; cu.bevel_resolution = res; cu.use_fill_caps = True
    sp = cu.splines.new('NURBS' if not closed else 'NURBS'); sp.points.add(len(pts) - 1)
    for p, v in zip(sp.points, pts): p.co = (*v, 1)
    sp.use_cyclic_u = closed; sp.use_endpoint_u = not closed; sp.order_u = min(4, len(pts))
    o = bpy.data.objects.new(name, cu); scn.collection.objects.link(o); o.data.materials.append(m)
    return o

# armature de verrière : cadre bas et arceau arrière
def ell_pt(theta, h):          # point sur l'œuf à la hauteur h, angle theta (0 = avant)
    ax, ay = ell_section(h); return Vector((C.x + ax * math.sin(theta), C.y + ay * math.cos(theta), h))
zc = YCUT + .01
frame = []
n = 40
for i in range(n + 1):
    th = -math.pi + 2 * math.pi * i / n
    p = ell_pt(th, zc)
    if p.y <= ZCUT + .01: frame.append(p)
tube_curve('cadre_bas', frame, .035, DARK)
# arceau arrière (dans le plan de coupe vertical)
ky = max(0., 1 - ((ZCUT - C.y) / R.y) ** 2) ** .5
arc = [Vector((C.x + R.x * ky * math.cos(a), ZCUT, C.z + R.z * ky * math.sin(a))) for a in (math.pi * j / 40 for j in range(41))]
arc = [p for p in arc if p.z >= YCUT - .005]
tube_curve('arceau', arc, .045, DARK)
# (pas de montant central : il serait en plein milieu du regard du pilote)


# --- tableau de bord (devant le pilote, sous le regard) et écrans
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
bmesh.ops.transform(bm, matrix=Matrix.Diagonal((1.15, .32, .22, 1)), verts=bm.verts)
bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(math.radians(-25), 4, 'X'))
bmesh.ops.translate(bm, vec=T(0, .98, -1.02), verts=bm.verts)
dash = obj_from_bm(bm, 'tableau', DARK)
bev = dash.modifiers.new('b', 'BEVEL'); bev.width = .03; bev.segments = 3
for sx in (-.3, 0, .3):
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=.5)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((.2 if sx else .14, .13, 1, 1)), verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(math.radians(90 - 25 - 40), 4, 'X'))
    bmesh.ops.translate(bm, vec=T(sx, 1.1, -.89), verts=bm.verts)
    obj_from_bm(bm, 'ecran', SCREEN)
# manche (cyclique) et siège derrière
tube_curve('manche', [T(0, .1, -.45), T(0, .45, -.5), T(0, .75, -.55)], .025, BLACK)
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
bmesh.ops.transform(bm, matrix=Matrix.Diagonal((.6, .5, .45, 1)), verts=bm.verts); bmesh.ops.translate(bm, vec=T(.0, .35, .55), verts=bm.verts)
seat = obj_from_bm(bm, 'siege', BLACK); b2 = seat.modifiers.new('b', 'BEVEL'); b2.width = .05; b2.segments = 3

# --- poutre de queue (cône), dérive, empennage
def cone(p0, p1, r0, r1, m, name, seg=24):
    d = p1 - p0; L = d.length
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=L)
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=q.to_matrix().to_4x4())
    bmesh.ops.translate(bm, vec=(p0 + p1) / 2, verts=bm.verts)
    o = obj_from_bm(bm, name, m); smooth(o); return o
cone(T(0, 1.42, 1.1), T(0, 1.62, 3.55), .26, .085, GREEN, 'poutre')
cone(T(0, 1.42, 2.0), T(0, 1.5, 2.6), .2, .17, WHITE, 'bande_poutre')
def fin(pts, th, m, name, x=0.):
    bm = bmesh.new(); vs = [bm.verts.new(T(x - th / 2, y, z)) for (y, z) in pts]; f = bm.faces.new(vs)
    r = bmesh.ops.extrude_face_region(bm, geom=[f]); ex = [e for e in r['geom'] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=Vector((th, 0, 0)), verts=ex); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = obj_from_bm(bm, name, m); bv = o.modifiers.new('b', 'BEVEL'); bv.width = .015; bv.segments = 2; return o
fin([(1.55, 3.2), (2.3, 3.55), (2.3, 3.78), (1.45, 3.7), (1.35, 3.45)], .05, GREEN, 'derive')
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
bmesh.ops.transform(bm, matrix=Matrix.Diagonal((1.05, .28, .04, 1)), verts=bm.verts); bmesh.ops.translate(bm, vec=T(0, 1.55, 3.1), verts=bm.verts)
stab = obj_from_bm(bm, 'empennage', GREEN); b3 = stab.modifiers.new('b', 'BEVEL'); b3.width = .015
for sx in (-.53, .53):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((.04, .3, .18, 1)), verts=bm.verts); bmesh.ops.translate(bm, vec=T(sx, 1.6, 3.12), verts=bm.verts)
    obj_from_bm(bm, 'winglet', WHITE)

# --- capot moteur, sortie d'échappement, mât
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
bmesh.ops.transform(bm, matrix=Matrix.Diagonal((.72, 1.15, .36, 1)), verts=bm.verts); bmesh.ops.translate(bm, vec=T(0, 2.28, .55), verts=bm.verts)
eng = obj_from_bm(bm, 'moteur', GREEN_D); b4 = eng.modifiers.new('b', 'BEVEL'); b4.width = .12; b4.segments = 4
for sx in (-.37, .37):
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=.5)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((1, .5, .16, 1)), verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(math.pi / 2, 4, 'Y'))
    bmesh.ops.translate(bm, vec=T(sx * 1.003, 2.3, .45), verts=bm.verts)
    obj_from_bm(bm, 'grille', BLACK)
cone(T(0, 2.25, 1.1), T(0, 2.2, 1.35), .1, .12, BLACK, 'echappement')
cone(T(0, 2.4, .32), T(0, 2.72, .32), .08, .06, METAL, 'mat')
# feux de position
for sx, mm in ((-.86, RED_L), (.86, GRN_L)):
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=.05); bmesh.ops.translate(bm, vec=T(sx, .92, -.2), verts=bm.verts)
    obj_from_bm(bm, 'feu', mm)
bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=.045); bmesh.ops.translate(bm, vec=T(0, 2.33, 3.72), verts=bm.verts)
obj_from_bm(bm, 'feu_queue', RED_L)

# --- patins (tubes recourbés à l'avant) et traverses arquées
for sx in (-.88, .88):
    tube_curve('patin', [T(sx, .05, 1.15), T(sx, .05, .3), T(sx, .05, -.9), T(sx, .07, -1.25), T(sx, .25, -1.45)], .04, METAL)
    for z in (-.62, .55):
        tube_curve('traverse', [T(sx, .05, z), T(sx * .95, .35, z), T(sx * .72, .62, z), T(sx * .45, .72, z)], .033, METAL)
# immatriculation sur la poutre
for side in (-1, 1):
    cu = bpy.data.curves.new('immat', 'FONT'); cu.body = 'F-VRHL'; cu.size = .2; cu.extrude = .004; cu.align_x = 'CENTER'
    t = bpy.data.objects.new('immat', cu); scn.collection.objects.link(t); t.data.materials.append(WHITE)
    t.rotation_euler = (math.pi / 2, 0, -math.pi / 2 if side > 0 else math.pi / 2)
    t.location = T(side * .2, 1.42, 1.9 if side > 0 else 1.9)

# --- rotor principal (objet à part, tourne autour de l'axe vertical) : moyeu + 2 pales vrillées et effilées
def blade(length, c0, c1, twist, ang, name):
    bm = bmesh.new(); n = 10; prev = None; rows = []
    for i in range(n + 1):
        t = i / n; r = .16 + t * (length - .16); c = c0 + (c1 - c0) * t; tw = math.radians(twist * (1 - t))
        prof = [(-c / 2, 0), (-c / 4, .018), (c / 2, 0), (-c / 4, -.012)]
        row = []
        for (u, v) in prof:
            y = u * math.cos(tw) - v * math.sin(tw); z = u * math.sin(tw) + v * math.cos(tw)
            row.append(bm.verts.new((r, y, z)))
        rows.append(row)
    for a, b in zip(rows, rows[1:]):
        for k in range(4): bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
    bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(ang, 4, 'Z'))
    return obj_from_bm(bm, name, DARK)
rot = [blade(2.35, .24, .17, 8, a, 'pale') for a in (0, math.pi)]
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=.16, radius2=.1, depth=.14)
hub = obj_from_bm(bm, 'moyeu', METAL); smooth(hub)
for a in (0, math.pi):   # embouts jaunes
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.transform(bm, matrix=Matrix.Diagonal((.25, .2, .035, 1)), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector((2.22, 0, 0)), verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(a, 4, 'Z'))
    rot.append(obj_from_bm(bm, 'embout', YEL))
rot.append(hub)
# rotor de queue (tourne autour de l'axe latéral)
trot = []
for a in (0, math.pi):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.transform(bm, matrix=Matrix.Diagonal((.03, .1, .42, 1)), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector((0, 0, .23)), verts=bm.verts)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(a, 4, 'X'))
    trot.append(obj_from_bm(bm, 'pale_queue', DARK))
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=.05, radius2=.03, depth=.08)
bmesh.ops.rotate(bm, verts=bm.verts, cent=Vector((0, 0, 0)), matrix=Matrix.Rotation(math.pi / 2, 4, 'Y'))
trot.append(obj_from_bm(bm, 'moyeu_queue', METAL))

# --- assemblage : convertir (courbes, texte, modificateurs) puis joindre
def join(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join(); o = bpy.context.view_layer.objects.active; o.name = name
    return o
rotor = join(rot, 'rotor'); rotor.location = T(0, 2.76, .32)
tail = join(trot, 'rotor_queue'); tail.location = T(.13, 1.62, 3.55)
body_objs = [o for o in scn.objects if o not in (rotor, tail, canopy)]
body = join(body_objs, 'carlingue')

# --- dépliage UV et précalcul : couleur × occlusion ambiante → une texture par pièce
scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'; scn.cycles.samples = 96
scn.world = bpy.data.worlds.new('w'); scn.world.color = (1, 1, 1)
def uv(o):
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=.006); bpy.ops.object.mode_set(mode='OBJECT')
def bake(o, size, name):
    uv(o)
    img = bpy.data.images.new(name, size, size); img.colorspace_settings.name = 'sRGB'
    for m in o.data.materials:   # émission = couleur × AO (pour le précalcul), image cible active
        nt = m.node_tree; nodes = nt.nodes; out = nodes['Material Output']
        ao = nodes.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = .5; ao.samples = 16
        ao.inputs['Color'].default_value = (*m['rgb'], 1)
        em = nodes.new('ShaderNodeEmission'); nt.links.new(ao.outputs['Color'], em.inputs['Color'])
        mix = nodes.new('ShaderNodeMath');
        nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
        tex = nodes.new('ShaderNodeTexImage'); tex.image = img; nodes.active = tex
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    scn.render.bake.margin = 6
    bpy.ops.object.bake(type='EMIT')
    # matériau final : la texture précalculée
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']; tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img
    nt.links.new(tex.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = .5
    img.pack()
    o.data.materials.clear(); o.data.materials.append(m)
for o in (body, rotor, tail):   # matériaux distincts par objet (les nœuds de précalcul visent leur image)
    for i, m in enumerate(o.data.materials): o.data.materials[i] = m.copy()
bake(body, 2048, 'helico_carlingue'); bake(rotor, 512, 'helico_rotor'); bake(tail, 256, 'helico_queue')
canopy.name = 'verriere'

for o in scn.objects: o.select_set(o.type == 'MESH')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_apply=True, export_image_format='JPEG', export_jpeg_quality=88)
print('ok', OUT)
