# Habitants du quartier : corps d'homme et de femme, tête (nez, oreilles, yeux, bouche), coiffures, bras, mains, jambes, chaussures.
# Chaque pièce est sculptée à partir de volumes simples fondus ensemble (remaillage en voxels), lissée puis allégée.
# Usage : python personnages.py ../personnages_v1.glb   (bpy en module ; Blender 4+/5)
# Les pièces sont nommées « piece__teinte » : la page colore chaque teinte (peau, haut, bas, cheveux, chaussures…) par personne.
# Repère three.js (y en haut, face vers +z), personne de 1,75 m (la page la met à l'échelle) ;
# bras : origine à l'épaule ; jambes : origine à la hanche ; le reste : origine entre les pieds.
import bpy, bmesh, math, sys
from mathutils import Vector, Matrix, Quaternion

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else '../personnages_v1.glb'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

def T(x, y, z):
    return Vector((x, -z, y))

def ell(bm, c, h, rot=None):
    """ellipsoïde de centre c et demi-axes h (repère three.js)"""
    r = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=1)
    M = Matrix.Translation(T(*c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((h[0], h[2], h[1], 1))
    bmesh.ops.transform(bm, matrix=M, verts=r['verts'])

def cap(bm, a, b, r0, r1):
    """tronc de cône arrondi entre a et b (rayons r0, r1)"""
    A, B = T(*a), T(*b); d = B - A; L = d.length
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=20, radius1=r0, radius2=r1, depth=L)
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((A + B) / 2) @ q.to_matrix().to_4x4(), verts=r['verts'])
    for p, rr in ((A, r0), (B, r1)):
        s = bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=12, radius=rr)
        bmesh.ops.translate(bm, vec=p, verts=s['verts'])

def box(bm, c, h, rot=None):
    r = bmesh.ops.create_cube(bm, size=2)
    M = Matrix.Translation(T(*c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((h[0], h[2], h[1], 1))
    bmesh.ops.transform(bm, matrix=M, verts=r['verts'])

def rotX(a):   # rotation autour de l'axe x de three.js (= x de Blender, sens inverse pour y/z échangés)
    return Matrix.Rotation(-a, 4, 'X')
def rotZ(a):   # autour de z three.js (= -y Blender)
    return Matrix.Rotation(-a, 4, 'Y')

parts = []
def piece(name, build, voxel=.008, smooth=4, faces=300, cut=None, remesh=True):
    bm = bmesh.new(); build(bm)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scn.collection.objects.link(ob)
    if remesh:
        m = ob.modifiers.new('r', 'REMESH'); m.mode = 'VOXEL'; m.voxel_size = voxel; m.adaptivity = 0
        s = ob.modifiers.new('s', 'SMOOTH'); s.factor = .6; s.iterations = smooth
    dg = bpy.context.evaluated_depsgraph_get()
    n = len(ob.evaluated_get(dg).data.polygons)
    if n > faces:
        d = ob.modifiers.new('d', 'DECIMATE'); d.ratio = faces / n
        dg = bpy.context.evaluated_depsgraph_get()
    me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear(); old = ob.data; ob.data = me2; bpy.data.meshes.remove(old)
    if cut:
        bm = bmesh.new(); bm.from_mesh(ob.data)
        kill = [v for v in bm.verts if cut(v.co.x, v.co.z, -v.co.y)]
        bmesh.ops.delete(bm, geom=kill, context='VERTS'); bm.to_mesh(ob.data); bm.free()
    for p in ob.data.polygons: p.use_smooth = True
    parts.append(ob)
    print(name, len(ob.data.polygons))
    return ob

# ---------- corps ----------
def torse(f):
    def b(bm):
        sw = .175 if f else .195
        ell(bm, (0, 1.33, 0), (.155 if f else .17, .15, .105))
        ell(bm, (0, 1.435, -.005), (sw, .068, .092))
        ell(bm, (0, 1.14, .003), (.13 if f else .148, .15, .095))
        ell(bm, (0, 1.01, 0), (.14 if f else .145, .07, .095))
        for s in (-1, 1): ell(bm, (s * (sw - .01), 1.412, 0), (.066, .064, .066))
        if f:
            for s in (-1, 1): ell(bm, (s * .062, 1.3, .07), (.062, .058, .048))
        ell(bm, (0, 1.485, -.005), (.08, .035, .065))   # col
        for sx in (-1, 1): ell(bm, (sx * .07, 1.47, -.01), (.07, .03, .06))   # trapèzes
    return b
def bassin(f):
    def b(bm):
        ell(bm, (0, .93, 0), (.165 if f else .155, .095, .1))
        for s in (-1, 1): ell(bm, (s * .085, .86, 0), (.08, .07, .085))
    return b
piece('torse_h__haut', torse(False), faces=280)
piece('torse_f__haut', torse(True), faces=300)
piece('bassin_h__bas', bassin(False), faces=110)
piece('bassin_f__bas', bassin(True), faces=110)

# ---------- tête ----------
def tete(bm):
    cap(bm, (0, 1.46, -.012), (0, 1.6, -.014), .058, .052)       # cou
    ell(bm, (0, 1.675, -.006), (.087, .106, .099))              # crâne
    ell(bm, (0, 1.612, .018), (.071, .062, .077))               # joues, mâchoire
    ell(bm, (0, 1.574, .043), (.036, .026, .032))               # menton
    ell(bm, (0, 1.64, .092), (.015, .03, .022), rotX(-.25))     # nez
    ell(bm, (0, 1.619, .095), (.019, .008, .012))               # bout du nez, narines
    for s in (-1, 1):
        ell(bm, (s * .088, 1.655, -.004), (.013, .027, .02))    # oreilles
        ell(bm, (s * .04, 1.692, .078), (.026, .009, .016))     # arcades
        ell(bm, (s * .045, 1.63, .07), (.024, .018, .016))      # pommettes
piece('tete__peau', tete, voxel=.0055, smooth=3, faces=420)
def yeux_b(bm):
    for s in (-1, 1): ell(bm, (s * .033, 1.67, .079), (.016, .0105, .008))
def yeux_i(bm):
    for s in (-1, 1): ell(bm, (s * .033, 1.67, .0855), (.0072, .0075, .003))
def sourcils(bm):
    for s in (-1, 1): box(bm, (s * .036, 1.692, .0905), (.016, .0035, .004), rotZ(s * -.12))
def levres(bm):
    ell(bm, (0, 1.597, .086), (.021, .0055, .007)); ell(bm, (0, 1.589, .083), (.016, .005, .006))
piece('yeux__blanc', yeux_b, remesh=False, faces=999)
piece('iris__iris', yeux_i, remesh=False, faces=999)
piece('sourcils__cheveux', sourcils, remesh=False, faces=999)
piece('levres__levres', levres, remesh=False, faces=999)

# ---------- coiffures (coque autour du crâne, dégagée sur le visage et les oreilles) ----------
def coque(bm, e=.0):
    ell(bm, (0, 1.69, -.012), (.095 + e, .104 + e, .107 + e))
    ell(bm, (0, 1.742, .01), (.08 + e, .05, .085))
def visage(lim):
    def c(x, y, z):
        if y < lim: return True
        if z > .03 and y < 1.715: return True                      # front, visage
        if abs(x) > .06 and y < 1.68 and z > -.035: return True    # oreilles
        return False
    return c
piece('cheveux_court__cheveux', lambda bm: coque(bm), faces=200, cut=visage(1.63))
piece('cheveux_ras__cheveux', lambda bm: coque(bm, -.004), faces=170, cut=visage(1.645))
def longs(bm):
    coque(bm); ell(bm, (0, 1.57, -.06), (.1, .15, .06)); ell(bm, (0, 1.47, -.065), (.085, .06, .04))
    for s in (-1, 1): ell(bm, (s * .085, 1.6, -.02), (.03, .09, .05))
def cut_longs(x, y, z):
    if y < 1.4: return True
    if z > .03 and y < 1.715: return True
    if z > -.02 and y < 1.6: return True
    return False
piece('cheveux_long__cheveux', longs, faces=260, cut=cut_longs)
def chignon(bm):
    coque(bm); ell(bm, (0, 1.72, -.118), (.045, .043, .04))
piece('chignon__cheveux', chignon, faces=230, cut=visage(1.64))

# ---------- jupe ----------
def jupe(bm):
    r = bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=.25, radius2=.16, depth=.46)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(T(0, .76, 0)) @ Matrix.Diagonal((1, .82, 1, 1)), verts=r['verts'])
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.012)
piece('jupe__bas', jupe, remesh=False, faces=999)

# ---------- bras (origine à l'épaule) ----------
def manche(fin):
    def b(bm):
        cap(bm, (0, 0, 0), (0, -.29, .005), .056, .045)
        if fin < -.3: cap(bm, (0, -.29, .005), (0, fin, .02), .045, .037)
        else: ell(bm, (0, fin + .01, .003), (.054, .02, .054))
    return b
piece('manche_longue__haut', manche(-.52), faces=130)
piece('manche_courte__haut', manche(-.2), faces=90)
piece('avant_bras__peau', lambda bm: (cap(bm, (0, -.17, 0), (0, -.29, .005), .042, .04), cap(bm, (0, -.29, .005), (0, -.53, .02), .04, .031)), faces=90)
def main(bm):
    ell(bm, (0, -.585, .02), (.023, .05, .043))                     # paume
    ell(bm, (0, -.648, .022), (.018, .04, .038), rotX(.12))         # doigts
    ell(bm, (0, -.57, .062), (.016, .033, .014), rotX(-.5))         # pouce
    cap(bm, (0, -.52, .02), (0, -.555, .02), .031, .028)            # poignet
piece('main__peau', main, voxel=.005, faces=110)

# ---------- jambes (origine à la hanche) ----------
def jambe(nue):
    def b(bm):
        if nue:
            cap(bm, (0, -.05, 0), (0, -.45, .005), .07, .052); cap(bm, (0, -.45, .005), (0, -.6, -.005), .052, .047)
            cap(bm, (0, -.6, -.005), (0, -.85, 0), .047, .03)
            ell(bm, (0, -.55, -.03), (.04, .07, .03))                    # mollet
        else:
            cap(bm, (0, -.02, 0), (0, -.45, .005), .08, .06); cap(bm, (0, -.45, .005), (0, -.82, 0), .058, .052)
            ell(bm, (0, -.82, 0), (.056, .02, .056))
    return b
piece('jambe_pantalon__bas', jambe(False), faces=130)
piece('jambe_nue__peau', jambe(True), faces=130)
def chaussure(bm):
    ell(bm, (0, -.865, .035), (.047, .036, .115))
    box(bm, (0, -.893, .035), (.045, .008, .11))
    cap(bm, (0, -.83, -.01), (0, -.86, -.01), .042, .045)
piece('chaussure__chaussure', chaussure, voxel=.006, faces=110)

for o in scn.objects: o.select_set(o in parts)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_materials='NONE',
                          export_texcoords=False, export_normals=True, export_yup=True, export_apply=True)
print('ok', OUT)
