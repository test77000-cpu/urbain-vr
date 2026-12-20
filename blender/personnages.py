# Habitants du quartier (version 2) : corps d'homme (mince ou fort) et de femme, tête détaillée (paupières, nez, narines,
# oreilles, lèvres), six coiffures, barbe, moustache, lunettes ; t-shirt, veste ouverte sur une chemise, jupe, ceinture, sac ;
# bras et jambes articulés (coude, genou), mains à doigts, chaussures à semelle.
# Chaque pièce est sculptée à partir de volumes simples fondus ensemble (remaillage en voxels), lissée puis allégée ;
# l'ombre douce des creux (occlusion ambiante) est calculée par Cycles et rangée dans les couleurs de sommets.
# Usage : python personnages.py ../personnages_v2.glb   (bpy en module ; Blender 4+/5)
# Les pièces sont nommées « piece__teinte » : la page colore chaque teinte (peau, haut, bas, cheveux…) pour chaque passant.
# Repère three.js (y en haut, face vers +z), personne de 1,75 m (la page la met à l'échelle). Origines :
#   corps, tête, coiffures… : entre les pieds ; haut du bras : épaule ; avant-bras et main : coude ;
#   cuisse : hanche ; tibia, chaussure : genou.
import bpy, bmesh, math, sys
from mathutils import Vector, Matrix

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else '../personnages_v2.glb'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

SHOULDER = (.215, 1.44, 0)     # pivot des bras (côté droit ; la page fait le gauche en miroir de position)
ELBOW = (0, -.29, .005)        # coude, depuis l'épaule
HIP = (.09, .9, 0)             # pivot des jambes
KNEE = (0, -.45, .005)         # genou, depuis la hanche

def T(x, y, z): return Vector((x, -z, y))
def ell(bm, c, h, rot=None, seg=(24, 16)):
    r = bmesh.ops.create_uvsphere(bm, u_segments=seg[0], v_segments=seg[1], radius=1)
    M = Matrix.Translation(T(*c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((h[0], h[2], h[1], 1))
    bmesh.ops.transform(bm, matrix=M, verts=r['verts'])
def cap(bm, a, b, r0, r1, seg=20):
    A, B = T(*a), T(*b); d = B - A; L = d.length
    r = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=L)
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((A + B) / 2) @ q.to_matrix().to_4x4(), verts=r['verts'])
    for p, rr in ((A, r0), (B, r1)):
        s = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=12, radius=rr)
        bmesh.ops.translate(bm, vec=p, verts=s['verts'])
def box(bm, c, h, rot=None):
    r = bmesh.ops.create_cube(bm, size=2)
    M = Matrix.Translation(T(*c)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((h[0], h[2], h[1], 1))
    bmesh.ops.transform(bm, matrix=M, verts=r['verts'])
def torus(bm, c, R, r, axis='z', seg=(20, 6)):
    vs = []
    for i in range(seg[0]):
        a = 2 * math.pi * i / seg[0]; row = []
        for j in range(seg[1]):
            b = 2 * math.pi * j / seg[1]; u = (R + r * math.cos(b)) * math.cos(a); v = (R + r * math.cos(b)) * math.sin(a); w = r * math.sin(b)
            p = (u, v, w) if axis == 'z' else (w, u, v)
            row.append(bm.verts.new(T(c[0] + p[0], c[1] + p[1], c[2] + p[2])))
        vs.append(row)
    for i in range(seg[0]):
        for j in range(seg[1]):
            bm.faces.new((vs[i][j], vs[(i + 1) % seg[0]][j], vs[(i + 1) % seg[0]][(j + 1) % seg[1]], vs[i][(j + 1) % seg[1]]))
def rotX(a): return Matrix.Rotation(-a, 4, 'X')
def rotZ(a): return Matrix.Rotation(-a, 4, 'Y')
def rotY(a): return Matrix.Rotation(a, 4, 'Z')
def sub(p, o): return (p[0] - o[0], p[1] - o[1], p[2] - o[2])

clouds = bpy.data.textures.new('meches', 'CLOUDS'); clouds.noise_scale = .018; clouds.noise_depth = 1
parts = {}
def piece(name, build, voxel=.008, smooth=4, faces=300, cut=None, remesh=True, hair=0.0, origin=(0, 0, 0)):
    """origin : point (repère du corps) qui devient l'origine de la pièce (épaule, coude, hanche, genou)"""
    bm = bmesh.new(); build(bm)
    bmesh.ops.translate(bm, vec=-T(*origin), verts=bm.verts)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); scn.collection.objects.link(ob)
    if remesh:
        m = ob.modifiers.new('r', 'REMESH'); m.mode = 'VOXEL'; m.voxel_size = voxel; m.adaptivity = 0
        if hair:
            d = ob.modifiers.new('m', 'DISPLACE'); d.texture = clouds; d.strength = hair; d.mid_level = .5; d.texture_coords = 'LOCAL'
        s = ob.modifiers.new('s', 'SMOOTH'); s.factor = .6; s.iterations = smooth
    dg = bpy.context.evaluated_depsgraph_get(); n = len(ob.evaluated_get(dg).data.polygons)
    if n > faces:
        d = ob.modifiers.new('d', 'DECIMATE'); d.ratio = faces / n; dg = bpy.context.evaluated_depsgraph_get()
    me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear(); old = ob.data; ob.data = me2; bpy.data.meshes.remove(old)
    if cut:
        bm = bmesh.new(); bm.from_mesh(ob.data)
        o = T(*origin)
        kill = [v for v in bm.verts if cut(v.co.x + o.x, v.co.z + o.z, -(v.co.y + o.y))]
        bmesh.ops.delete(bm, geom=kill, context='VERTS'); bm.to_mesh(ob.data); bm.free()
    for p in ob.data.polygons: p.use_smooth = True
    ob['origin'] = origin
    parts[name] = ob
    print(name, len(ob.data.polygons))
    return ob

# ---------- torses (h : homme, hf : homme fort, f : femme) ----------
def torse_shape(bm, k, e=0.0, low=1.01):
    f, fort = k == 'f', k == 'hf'
    sw = (.175 if f else .2 if fort else .195) + e
    ell(bm, (0, 1.33, .005 if fort else 0), ((.155 if f else .175 if fort else .17) + e, .15 + e, (.105 if not fort else .118) + e))
    ell(bm, (0, 1.435, -.005), (sw, .068 + e, .092 + e))
    ell(bm, (0, 1.14, .012 if fort else .003), ((.13 if f else .17 if fort else .148) + e, .15 + e, (.095 if not fort else .125) + e))
    ell(bm, (0, low, 0), ((.14 if f else .16 if fort else .145) + e, .07, .095 + e + (.02 if fort else 0)))
    for s in (-1, 1): ell(bm, (s * (sw - .01), 1.412, 0), (.066 + e, .064 + e, .066 + e))
    if f:
        for s in (-1, 1): ell(bm, (s * .062, 1.3, .07), (.062 + e, .058 + e, .048 + e))
    for sx in (-1, 1): ell(bm, (sx * .07, 1.47, -.01), (.07 + e, .03, .06 + e))
def torse(k):
    def b(bm):
        torse_shape(bm, k); ell(bm, (0, 1.485, -.005), (.08, .035, .065))   # encolure
    return b
for k in ('h', 'hf', 'f'): piece('torse_%s__haut' % k, torse(k), faces=300)
# veste ouverte : torse plus ample, plus long, ouvert en V sur la chemise ; revers
def veste(k):
    def b(bm):
        torse_shape(bm, k, e=.012, low=.93)
        ell(bm, (0, .9, 0), ((.15 if k == 'f' else .17 if k == 'hf' else .157), .05, .11 + (.02 if k == 'hf' else 0)))
    return b
def cut_v(x, y, z):
    if z > .02 and y > 1.02 and abs(x) < .03 + (y - 1.02) * .3 and y < 1.5: return True   # ouverture en V
    if y > 1.505 and abs(x) < .09: return True                                          # encolure
    return False
for k in ('h', 'hf', 'f'): piece('veste_%s__haut' % k, veste(k), faces=330, cut=cut_v)
def revers(k):
    def b(bm):
        zf = .118 if k != 'hf' else .13
        for s in (-1, 1):
            for i in range(6):
                y = 1.46 - i * .05; x = s * (.045 + (1.46 - y) * .25 - .03)
                ell(bm, (x * (1 + .05 * (5 - i)), y, zf - i * .002), (.03, .03, .012), rotZ(s * .35))
    return b
for k in ('h', 'hf', 'f'): piece('revers_%s__haut' % k, revers(k), faces=120, voxel=.006)
def col_chemise(bm):
    for s in (-1, 1): ell(bm, (s * .045, 1.495, .045), (.045, .022, .02), rotZ(s * .5) @ rotX(-.4))
piece('col__dessous', col_chemise, faces=80, voxel=.005)
def bassin(k):
    def b(bm):
        w = .165 if k == 'f' else .17 if k == 'hf' else .155
        ell(bm, (0, .93, 0), (w, .095, .1 + (.015 if k == 'hf' else 0)))
        for s in (-1, 1): ell(bm, (s * .085, .86, 0), (.08, .07, .085))
    return b
for k in ('h', 'hf', 'f'): piece('bassin_%s__bas' % k, bassin(k), faces=110)
def ceinture(k):
    def b(bm):
        w = .165 if k == 'f' else .172 if k == 'hf' else .158
        r = bmesh.ops.create_cone(bm, cap_ends=False, segments=28, radius1=1, radius2=1, depth=.035)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(T(0, 1.0, .0)) @ Matrix.Diagonal((w + .006, .108 + (.017 if k == 'hf' else 0), 1, 1)), verts=r['verts'])
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.006)
    return b
for k in ('h', 'hf', 'f'): piece('ceinture_%s__cuir' % k, ceinture(k), remesh=False, faces=999)
def boucle(k):
    def b(bm): box(bm, (0, 1.0, .108 + (.017 if k == 'hf' else 0) + .006), (.022, .016, .004))
    return b
for k in ('h', 'hf', 'f'): piece('boucle_%s__metal' % k, boucle(k), remesh=False, faces=999)

# ---------- tête ----------
def tete(bm):
    cap(bm, (0, 1.46, -.012), (0, 1.6, -.014), .058, .052)
    ell(bm, (0, 1.675, -.006), (.087, .106, .099))
    ell(bm, (0, 1.612, .018), (.071, .062, .077))
    ell(bm, (0, 1.574, .043), (.036, .026, .032))
    ell(bm, (0, 1.64, .092), (.014, .03, .022), rotX(-.25))
    ell(bm, (0, 1.618, .094), (.02, .009, .014))
    for s in (-1, 1):
        ell(bm, (s * .012, 1.614, .097), (.008, .006, .008))             # ailes du nez
        ell(bm, (s * .088, 1.655, -.006), (.012, .028, .021))            # oreilles
        ell(bm, (s * .094, 1.66, -.01), (.006, .022, .016))              # ourlet de l'oreille
        ell(bm, (s * .04, 1.693, .077), (.027, .009, .016))              # arcades
        ell(bm, (s * .046, 1.63, .07), (.025, .018, .016))               # pommettes
        ell(bm, (s * .033, 1.677, .083), (.019, .006, .011), rotX(.2))   # paupières
    ell(bm, (0, 1.735, .045), (.07, .04, .06))                           # front
piece('tete__peau', tete, voxel=.005, smooth=3, faces=520)
def yeux_b(bm):
    for s in (-1, 1): ell(bm, (s * .033, 1.668, .079), (.016, .0105, .008), seg=(12, 8))
def yeux_i(bm):
    for s in (-1, 1): ell(bm, (s * .033, 1.668, .0855), (.0072, .0075, .003), seg=(10, 6))
def sourcils(bm):
    for s in (-1, 1): box(bm, (s * .036, 1.694, .0915), (.017, .0035, .004), rotZ(s * -.12))
def levres(bm):
    ell(bm, (0, 1.597, .086), (.021, .0055, .007), seg=(12, 6)); ell(bm, (0, 1.589, .083), (.016, .005, .006), seg=(12, 6))
piece('yeux__blanc', yeux_b, remesh=False, faces=999)
piece('iris__iris', yeux_i, remesh=False, faces=999)
piece('sourcils__cheveux', sourcils, remesh=False, faces=999)
piece('levres__levres', levres, remesh=False, faces=999)
def lunettes(bm):
    for s in (-1, 1):
        torus(bm, (s * .034, 1.667, .1), .021, .0028, 'z', (14, 4))
        cap(bm, (s * .056, 1.672, .096), (s * .09, 1.672, .0), .0025, .0025, 6)
    cap(bm, (-.013, 1.672, .101), (.013, 1.672, .101), .0025, .0025, 6)
piece('lunettes__lunettes', lunettes, remesh=False, faces=999)

# ---------- coiffures ----------
def coque(bm, e=.0):
    ell(bm, (0, 1.69, -.012), (.095 + e, .104 + e, .107 + e))
    ell(bm, (0, 1.742, .01), (.08 + e, .05, .085))
def visage(lim, front=1.715):
    def c(x, y, z):
        if y < lim: return True
        if z > .03 and y < front: return True
        if abs(x) > .06 and y < 1.68 and z > -.035: return True
        return False
    return c
piece('cheveux_court__cheveux', lambda bm: (coque(bm), ell(bm, (0, 1.765, .045), (.06, .025, .05))), faces=260, cut=visage(1.63), hair=.012)
piece('cheveux_ras__cheveux', lambda bm: coque(bm, -.004), faces=200, cut=visage(1.645), hair=.004)
def longs(bm):
    coque(bm); ell(bm, (0, 1.57, -.06), (.1, .15, .06)); ell(bm, (0, 1.46, -.065), (.085, .06, .04))
    for s in (-1, 1): ell(bm, (s * .085, 1.6, -.02), (.03, .09, .05))
def cut_longs(x, y, z):
    if y < 1.39: return True
    if z > .03 and y < 1.715: return True
    if z > -.02 and y < 1.6: return True
    return False
piece('cheveux_long__cheveux', longs, faces=320, cut=cut_longs, hair=.016)
def carre(bm):
    coque(bm, .004)
    for s in (-1, 1): ell(bm, (s * .07, 1.6, -.0), (.045, .075, .08))
    ell(bm, (0, 1.6, -.06), (.1, .07, .06))
def cut_carre(x, y, z):
    if y < 1.53: return True
    if z > .03 and y < 1.712: return True
    if z > .0 and abs(x) < .075 and y < 1.712: return True
    return False
piece('carre__cheveux', carre, faces=300, cut=cut_carre, hair=.01)
def frange(bm):
    for i in range(7):
        x = -.06 + i * .02; ell(bm, (x, 1.725 - abs(x) * .3, .095 - abs(x) * .25), (.018, .025, .012), rotZ(x * 4))
piece('frange__cheveux', frange, faces=120, voxel=.005, hair=.003)
piece('chignon__cheveux', lambda bm: (coque(bm), ell(bm, (0, 1.72, -.118), (.045, .043, .04))), faces=260, cut=visage(1.64), hair=.008)
def queue(bm):
    coque(bm); ell(bm, (0, 1.69, -.112), (.025, .025, .022))
    cap(bm, (0, 1.68, -.13), (0, 1.5, -.15), .028, .015, 14)
piece('queue__cheveux', queue, faces=260, cut=visage(1.64), hair=.008)
def barbe(bm):
    ell(bm, (0, 1.6, .025), (.079, .058, .078)); ell(bm, (0, 1.565, .05), (.04, .03, .035))
def cut_barbe(x, y, z):
    if y > 1.655: return True
    if abs(x) < .03 and y > 1.585 and y < 1.607 and z > .06: return True   # bouche
    if z < -.02: return True
    if abs(x) < .055 and y > 1.618 and z > .04: return True                 # joues, nez
    return False
piece('barbe__cheveux', barbe, faces=200, cut=cut_barbe, hair=.006)
piece('moustache__cheveux', lambda bm: [ell(bm, (s * .014, 1.607, .093), (.017, .006, .008), rotZ(s * -.25)) for s in (-1, 1)], faces=80, voxel=.004)

# ---------- jupe, sac ----------
def jupe(bm):
    r = bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=.25, radius2=.16, depth=.46)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(T(0, .76, 0)) @ Matrix.Diagonal((1, .82, 1, 1)), verts=r['verts'])
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=.012)
piece('jupe__bas', jupe, remesh=False, faces=999)
def sac(bm):
    pts = []
    for i in range(9):   # bandoulière : de l'épaule droite à la hanche gauche, posée sur le buste
        t = i / 8; x = .12 - t * .31; y = 1.47 - t * .5; z = .03 + .115 * math.sin(min(1, t * 1.6) * math.pi / 2) - .06 * max(0, t - .7) / .3
        pts.append((x, y, z))
    for a, b in zip(pts, pts[1:]): cap(bm, a, b, .011, .011, 8)
    box(bm, (-.2, .95, .05), (.03, .1, .12), rotY(.3))
piece('sac__sac', sac, faces=160, voxel=.007)

# ---------- bras : haut (épaule), avant-bras et main (coude) ----------
E = (SHOULDER[0] + ELBOW[0], SHOULDER[1] + ELBOW[1], ELBOW[2])
S = SHOULDER
def up(y): return (S[0], S[1] + y, 0)
piece('manche_haut__haut', lambda bm: (cap(bm, up(0), up(-.29), .056, .047), ell(bm, (E[0], E[1], E[2]), (.047, .047, .047))), faces=110, origin=S)
piece('manche_haut_veste__haut', lambda bm: (cap(bm, up(0), up(-.29), .062, .053), ell(bm, (E[0], E[1], E[2]), (.053, .05, .053))), faces=110, origin=S)
piece('manche_courte__haut', lambda bm: (cap(bm, up(0), up(-.17), .058, .053), ell(bm, up(-.18), (.055, .02, .055))), faces=90, origin=S)
piece('biceps__peau', lambda bm: (cap(bm, up(-.15), up(-.29), .045, .041), ell(bm, (E[0], E[1], E[2]), (.041, .041, .041))), faces=80, origin=S)
def fa(y): return (E[0], E[1] + y, E[2] + .015 * (-y / .24))
piece('manche_bas__haut', lambda bm: (cap(bm, fa(0), fa(-.22), .046, .038), ell(bm, fa(-.225), (.04, .012, .04))), faces=90, origin=E)
piece('manche_bas_veste__haut', lambda bm: (cap(bm, fa(0), fa(-.22), .052, .044), ell(bm, fa(-.225), (.046, .012, .046))), faces=90, origin=E)
piece('avant_bras__peau', lambda bm: cap(bm, fa(0), fa(-.24), .04, .031), faces=80, origin=E)
def main(bm):
    w = fa(-.245)
    cap(bm, fa(-.22), w, .031, .028)
    ell(bm, (w[0], w[1] - .045, w[2] + .002), (.022, .045, .042))                      # paume
    for i, (z, L) in enumerate(((.028, .068), (.01, .075), (-.008, .072), (-.024, .06))):
        cap(bm, (w[0], w[1] - .075, w[2] + z), (w[0] - .004, w[1] - .075 - L * .75, w[2] + z + .004), .0105, .009, 10)
    cap(bm, (w[0] - .004, w[1] - .03, w[2] + .04), (w[0] - .012, w[1] - .07, w[2] + .062), .012, .0095, 10)   # pouce
piece('main__peau', main, voxel=.0042, faces=170, origin=E)

# ---------- jambes : cuisse (hanche), tibia et chaussure (genou) ----------
Hh = HIP; K = (HIP[0] + KNEE[0], HIP[1] + KNEE[1], KNEE[2])
def hp(y): return (Hh[0], Hh[1] + y, 0)
def kn(y, z=0): return (K[0], K[1] + y, K[2] + z)
piece('cuisse_pantalon__bas', lambda bm: (cap(bm, hp(-.02), hp(-.45), .082, .061), ell(bm, kn(0), (.061, .06, .061))), faces=110, origin=Hh)
piece('cuisse_nue__peau', lambda bm: (cap(bm, hp(-.05), hp(-.45), .071, .053), ell(bm, kn(0), (.053, .05, .053))), faces=100, origin=Hh)
piece('tibia_pantalon__bas', lambda bm: (cap(bm, kn(0), kn(-.37), .059, .053), ell(bm, kn(-.375), (.056, .02, .056))), faces=100, origin=K)
piece('tibia_nu__peau', lambda bm: (cap(bm, kn(0), kn(-.15, -.008), .052, .047), cap(bm, kn(-.15, -.008), kn(-.4), .047, .03),
                                   ell(bm, kn(-.1, -.03), (.04, .07, .03))), faces=110, origin=K)
def chaussure(bm):
    ell(bm, kn(-.415, .035), (.047, .034, .115)); cap(bm, kn(-.38, -.01), kn(-.41, -.01), .042, .045)
piece('chaussure__chaussure', chaussure, voxel=.006, faces=120, origin=K)
def semelle(bm):
    r = bmesh.ops.create_cube(bm, size=2)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(T(*kn(-.443, .035))) @ Matrix.Diagonal((.05, .12, .009, 1)), verts=r['verts'])
piece('semelle__semelle', semelle, voxel=.006, faces=80, origin=K, smooth=2)

# ---------- ombre douce des creux : occlusion ambiante dans les couleurs de sommets ----------
scn.render.engine = 'CYCLES'; scn.cycles.samples = 64; scn.cycles.device = 'CPU'
w = bpy.data.worlds.new('w'); scn.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (1, 1, 1, 1); w.light_settings.distance = .09
scn.render.bake.target = 'VERTEX_COLORS'
for o in parts.values():
    ca = o.data.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); o.data.color_attributes.active_color = ca
    o.data.color_attributes.active_color_name = 'Col'

def placed(name, side=1):
    """copie liée de la pièce, posée à sa place sur le corps (côté droit +1, gauche -1)"""
    o = parts[name]; c = bpy.data.objects.new(name + '_ctx%d' % side, o.data); scn.collection.objects.link(c)
    org = tuple(o['origin']); c.location = T(org[0] * side, org[1], org[2])
    return c
BASE = {
    'h': ['torse_h', 'bassin_h', 'tete', 'cheveux_court', 'manche_haut', 'manche_bas', 'main', 'cuisse_pantalon', 'tibia_pantalon', 'chaussure', 'semelle', 'yeux', 'levres'],
    'f': ['torse_f', 'bassin_f', 'tete', 'cheveux_long', 'manche_haut', 'manche_bas', 'main', 'cuisse_nue', 'tibia_nu', 'chaussure', 'semelle', 'yeux', 'levres'],
}
CAT = {}
for n in parts:
    b = n.split('__')[0]
    for key, cat in (('torse_', 'torse'), ('veste_', 'torse'), ('bassin_', 'bassin'), ('cheveux', 'cheveux'), ('carre', 'cheveux'), ('chignon', 'cheveux'), ('queue', 'cheveux'),
                     ('manche_haut', 'haut_bras'), ('manche_courte', 'haut_bras'), ('manche_bas', 'avant_bras'), ('avant_bras', 'avant_bras'),
                     ('cuisse', 'cuisse'), ('tibia', 'tibia')):
        if b.startswith(key): CAT[n] = cat; break
LIMB = lambda n: any(abs(v) > 0 for v in parts[n]['origin'])
full = {b.split('__')[0]: b for b in parts}
NOBAKE = ('yeux', 'iris', 'levres', 'sourcils', 'lunettes', 'boucle_h', 'boucle_hf', 'boucle_f', 'semelle')
for n, o in parts.items():
    b = n.split('__')[0]
    if b in NOBAKE:
        for d in o.data.color_attributes['Col'].data: d.color = (1, 1, 1, 1)
        continue
    grp = 'f' if b.endswith('_f') or b in ('jupe', 'cheveux_long', 'chignon', 'carre', 'queue', 'frange', 'sac', 'cuisse_nue', 'tibia_nu') else 'h'
    if b.endswith('_hf'): grp = 'h'
    ctx = [full[x] for x in BASE[grp] if CAT.get(full[x]) is None or CAT.get(full[x]) != CAT.get(n)]
    if n not in ctx: ctx.append(n)
    if b == 'biceps': ctx = [c for c in ctx if not c.startswith('manche_haut')]
    if b.startswith('revers') or b == 'col': ctx = [c for c in ctx if not c.startswith('torse')] + [full['veste_' + (b.split('_')[1] if b.startswith('revers') else 'h')], full['torse_' + (b.split('_')[1] if b.startswith('revers') else 'h')]]
    if b.startswith('veste'): ctx += [full['torse_' + b.split('_')[1]]]
    if b in ('cuisse_nue', 'bassin_f'): ctx.append(full['jupe'])
    shown = []
    for c in dict.fromkeys(ctx):
        if LIMB(c): shown += [placed(c, 1), placed(c, -1)]
        else: shown.append(placed(c, 1))
    for x in scn.objects: x.hide_render = x not in shown
    tgt = next(s for s in shown if s.data is o.data)
    bpy.ops.object.select_all(action='DESELECT'); tgt.select_set(True); bpy.context.view_layer.objects.active = tgt
    bpy.ops.object.bake(type='AO')
    for s in shown: bpy.data.objects.remove(s)
for x in scn.objects: x.hide_render = False

for o in scn.objects: o.select_set(o.name in parts)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_materials='NONE',
                          export_texcoords=False, export_normals=True, export_yup=True, export_apply=True,
                          export_vertex_color='ACTIVE')
print('ok', OUT, len(parts), 'pièces')
