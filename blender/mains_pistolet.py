# Modélise dans Blender les deux mains (maillage + squelette 16 os calé sur les 21 points MediaPipe)
# et le pistolet, puis exporte mains_pistolet_<version>.glb pour le jeu.
#   python mains_pistolet.py sortie.glb      (module pip « bpy »)   ou   blender -b -P mains_pistolet.py -- sortie.glb
import bpy, bmesh, sys, math
from mathutils import Vector, Matrix
from mathutils.geometry import closest_point_on_tri

OUT = sys.argv[-1] if sys.argv[-1].endswith('.glb') else 'mains_pistolet.glb'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
col = scn.collection

def B(x, y, z):            # repère du jeu (Three.js : y haut, -z devant) -> repère Blender
    return Vector((x, -z, y))

def link(ob):
    col.objects.link(ob); return ob

def mat(name, rgb, metal=0.0, rough=0.5, emit=None, vcol=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; p = nt.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*rgb, 1)
    p.inputs['Metallic'].default_value = metal; p.inputs['Roughness'].default_value = rough
    if emit:
        p.inputs['Emission Color'].default_value = (*emit, 1); p.inputs['Emission Strength'].default_value = 1.0
    if vcol:
        a = nt.nodes.new('ShaderNodeVertexColor'); a.layer_name = 'Col'
        nt.links.new(a.outputs['Color'], p.inputs['Base Color'])
    return m

def evaluated_mesh(ob, name):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    me.name = name
    return me

# ---------------------------------------------------------------- MAIN
def finger(base, yaw, pitch, lengths, curl):
    d = Vector((math.sin(math.radians(yaw)), 0, -math.cos(math.radians(yaw))))
    ax = d.cross(Vector((0, 1, 0))).normalized()
    pts, p, a = [Vector(base)], Vector(base), pitch
    for L in lengths:
        dd = Matrix.Rotation(math.radians(-a), 3, ax) @ d
        p = p + dd * L; pts.append(p.copy()); a += curl
    return pts

def landmarks():  # main droite, paume vers le bas, doigts vers -z (repère du jeu)
    P = [Vector((0, 0, 0))] + [None] * 20
    th = finger((-0.021, -0.008, -0.022), -40, 12, [0.039, 0.032, 0.027], 9)
    P[1:5] = th
    for i, (base, yaw, L) in enumerate([
        ((-0.030, 0.004, -0.087), -7, [0.040, 0.024, 0.021]),
        ((-0.009, 0.006, -0.091), 0, [0.045, 0.028, 0.022]),
        ((0.012, 0.004, -0.086), 7, [0.042, 0.027, 0.021]),
        ((0.030, 0.000, -0.074), 15, [0.032, 0.019, 0.019])]):
        P[5 + 4 * i: 9 + 4 * i] = finger(base, yaw, 6, L, 9)
    return P

RAD = {1: 0.0155, 2: 0.0118, 3: 0.0105, 4: 0.0092,
       5: 0.0106, 6: 0.0093, 7: 0.0083, 8: 0.0075,
       9: 0.0110, 10: 0.0097, 11: 0.0086, 12: 0.0077,
       13: 0.0103, 14: 0.0090, 15: 0.0080, 16: 0.0072,
       17: 0.0092, 18: 0.0080, 19: 0.0072, 20: 0.0066}
CHAINS = [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16], [17, 18, 19, 20]]
BONES = [(0, 9, None), (1, 2, 0), (2, 3, 1), (3, 4, 2)]
for c in CHAINS[1:]:
    BONES += [(c[0], c[1], 0), (c[1], c[2], len(BONES)), (c[2], c[3], len(BONES) + 1)]
bname = lambda a, b: 'os_%d_%d' % (a, b)

def calib():
    """rayon réel d'un tube de métaballes rapprochées, pour un rayon d'élément de 1 cm"""
    mb = bpy.data.metaballs.new('cal'); mb.resolution = mb.render_resolution = 0.01; mb.threshold = 0.6   # Blender limite la résolution à 5 mm : on travaille à l'échelle x10
    ob = link(bpy.data.objects.new('cal', mb))
    for i in range(30):
        e = mb.elements.new(); e.co = (i * 0.03, 0, 0); e.radius = 0.1
    me = evaluated_mesh(ob, 'calm'); r = max(abs(v.co.y) for v in me.vertices if abs(v.co.x - 0.45) < 0.02) / 10
    bpy.data.objects.remove(ob); bpy.data.metaballs.remove(mb); bpy.data.meshes.remove(me)
    return r / 0.01

def hand(side, K):
    sx = 1 if side == 'D' else -1
    P = [Vector((p.x * sx, p.y, p.z)) for p in landmarks()]
    mb = bpy.data.metaballs.new('mb_' + side); mb.resolution = mb.render_resolution = 0.022; mb.threshold = 0.6   # échelle x10
    ob = link(bpy.data.objects.new('mb_' + side, mb))
    def ball(c, r, sq=1.0):
        e = mb.elements.new(); e.co = B(*c) * 10; e.radius = r / K * 10
        if sq != 1.0:
            e.type = 'ELLIPSOID'; e.size_x = e.size_y = 1.0; e.size_z = sq   # aplati dans l'épaisseur (z Blender = y jeu)
        return e
    # doigts : chapelets de sphères de rayon décroissant
    for ch in CHAINS:
        for a, b in zip(ch, ch[1:]):
            n = max(2, int((P[b] - P[a]).length / 0.0025))
            for k in range(n + (1 if b == ch[-1] else 0)):
                t = k / n; ball(P[a].lerp(P[b], t), RAD[a] * (1 - t) + RAD[b] * t)
    # paume : grille d'ellipsoïdes aplatis entre le poignet et la ligne des jointures
    wl, wr = Vector((-0.022 * sx, 0, 0.004)), Vector((0.025 * sx, -0.002, 0.004))
    for i in range(7):
        u = i / 6
        for j in range(6):
            v = j / 5
            p = (wl.lerp(wr, u)).lerp(P[5].lerp(P[17], u), v * 0.97)
            ball(p + Vector((0, 0.002, 0)), 0.0185 - 0.003 * v, 0.62)
    for t in [0.15, 0.35, 0.55, 0.75]:                       # éminence thénar (base du pouce)
        ball(Vector((0, -0.004, -0.004)).lerp(P[2], t) + Vector((0.004 * sx, -0.004, 0)), 0.014, 0.8)
    for t in [0.2, 0.5, 0.8]:                                # tranche côté auriculaire
        ball(wr.lerp(P[17], t) + Vector((-0.004 * sx, -0.002, 0)), 0.0125, 0.8)
    for z in [0.0, 0.012, 0.024, 0.036, 0.048]:               # poignet (caché par la manche)
        ball((0.001 * sx, 0.0, z), 0.021, 0.72)
    me = evaluated_mesh(ob, 'main_' + side); me.transform(Matrix.Scale(0.1, 4))
    bpy.data.objects.remove(ob); bpy.data.metaballs.remove(mb)
    hob = link(bpy.data.objects.new('main_' + side, me))
    # allègement + lissage
    dm = hob.modifiers.new('dec', 'DECIMATE'); dm.ratio = 0.35
    me2 = evaluated_mesh(hob, 'main_' + side); hob.modifiers.clear(); hob.data = me2
    bm = bmesh.new(); bm.from_mesh(me2)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=B(0, 0, 0.05), plane_no=B(0, 0, 1), clear_outer=True)
    bm.to_mesh(me2); bm.free()
    for f in me2.polygons: f.use_smooth = True
    skin = mat('peau', (0.72, 0.47, 0.34), rough=0.55, vcol=True)
    me2.materials.append(skin)
    # ongles : petites coques aplaties sur le dessus des dernières phalanges
    nails = []
    for ch in CHAINS:
        a, b = P[ch[2]], P[ch[3]]; d = (b - a).normalized()
        up = Vector((-0.75 * sx, 0.66, 0)) if ch[0] == 1 else Vector((0, 1, 0))
        up = (up - d * up.dot(d)).normalized(); s = d.cross(up)
        r = RAD[ch[3]]
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=1)
        M = Matrix.Identity(4)
        ax = [s * r * 0.82, d * r * 1.05, up * r * 0.28]
        for v in bm.verts:
            c = v.co.copy(); w = ax[0] * c.x + ax[1] * c.y + ax[2] * c.z
            v.co = B(*(a.lerp(b, 0.78) + up * (r * 0.78) + w))
        nm = bpy.data.meshes.new('ongle'); bm.to_mesh(nm); bm.free()
        for f in nm.polygons: f.use_smooth = True
        nails.append(link(bpy.data.objects.new('ongle', nm)))
    nailm = mat('ongle', (0.86, 0.66, 0.60), rough=0.3, vcol=True)
    for n in nails: n.data.materials.append(nailm)
    # manche de veste autour du poignet
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=28, radius1=0.039, radius2=0.034, depth=0.11)
    for v in bm.verts:
        x, y, z = v.co.x, v.co.y, v.co.z
        v.co = B(x * 1.02 * sx + 0.001 * sx, y * 0.86, 0.088 - z)   # cylindre le long de z (jeu), légèrement ovale
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.004)
    sm = bpy.data.meshes.new('manche'); bm.to_mesh(sm); bm.free()
    for f in sm.polygons: f.use_smooth = True
    sm.materials.append(mat('manche', (0.05, 0.07, 0.11), rough=0.85, vcol=True))
    sl = link(bpy.data.objects.new('manche', sm))
    bpy.ops.object.select_all(action='DESELECT')
    for o in nails + [sl]: o.select_set(True)
    hob.select_set(True); bpy.context.view_layer.objects.active = hob
    bpy.ops.object.join()
    if side == 'G':
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.mesh.flip_normals()
        bpy.ops.object.mode_set(mode='OBJECT')
    me = hob.data
    # couleurs : occlusion ambiante calculée par Blender (Cycles) puis teinte peau (paume plus claire)
    ca = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); me.color_attributes.active_color = ca
    return hob, P, sx

def bake_ao(obs):
    scn.render.engine = 'CYCLES'; scn.cycles.samples = 96; scn.cycles.device = 'CPU'
    w = bpy.data.worlds.new('w'); scn.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (1, 1, 1, 1)
    scn.render.bake.target = 'VERTEX_COLORS'
    for o in obs:
        bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
        for p in obs: p.hide_render = p is not o
        bpy.ops.object.bake(type='AO')
    for p in obs: p.hide_render = False

def finish_hand(hob, P, sx):
    me = hob.data; ca = me.color_attributes['Col']
    mi = {m.name.split('.')[0]: i for i, m in enumerate(me.materials)}
    vm = [None] * len(me.vertices)
    for f in me.polygons:
        for v in f.vertices: vm[v] = f.material_index
    for v in me.vertices:
        ao = ca.data[v.index].color[0]; ao = 0.35 + 0.65 * ao
        n = v.normal; palm = max(0.0, -n.z)        # dessous de la main (y jeu < 0)
        k = vm[v.index]
        if k == mi.get('peau'):        # teinte peau (linéaire), paume plus rosée et plus claire
            c = Vector((0.62, 0.36, 0.23)).lerp(Vector((0.74, 0.45, 0.32)), palm)
        elif k == mi.get('ongle'):
            c = Vector((0.78, 0.55, 0.50))
        else:                          # manche de veste
            c = Vector((0.035, 0.045, 0.075))
        ca.data[v.index].color = (c.x * ao, c.y * ao, c.z * ao, 1)
    # squelette : un os par segment entre deux points MediaPipe (nom = os_a_b)
    arm = bpy.data.armatures.new('squelette_' + hob.name[-1])
    aob = link(bpy.data.objects.new('squelette_' + hob.name[-1], arm))
    bpy.ops.object.select_all(action='DESELECT'); bpy.context.view_layer.objects.active = aob; aob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = []
    for a, b, par in BONES:
        e = arm.edit_bones.new(bname(a, b)); e.head = B(*P[a]); e.tail = B(*P[b])
        if par is not None: e.parent = eb[par]
        e.use_connect = False; eb.append(e)
    bpy.ops.object.mode_set(mode='OBJECT')
    # poids : distance à chaque os (la paume est une surface plane, pas un segment)
    pq = [Vector((-0.024 * sx, 0, 0.12)), Vector((0.026 * sx, 0, 0.12)), P[17], P[5]]
    groups = [hob.vertex_groups.new(name=bname(a, b)) for a, b, _ in BONES]
    for v in me.vertices:
        co = Vector((v.co.x, v.co.z, -v.co.y))        # repère du jeu
        ds = []
        for i, (a, b, _) in enumerate(BONES):
            if i == 0:
                c1 = closest_point_on_tri(co, pq[0], pq[1], pq[2]); c2 = closest_point_on_tri(co, pq[0], pq[2], pq[3])
                d = min((co - c1).length, (co - c2).length) + 0.004
            else:
                ab = P[b] - P[a]; t = max(0.0, min(1.0, (co - P[a]).dot(ab) / ab.length_squared))
                d = (co - (P[a] + ab * t)).length
            ds.append((d, i))
        ds.sort(); ds = ds[:3]
        ws = [(1 / max(d, 1e-4)) ** 8 for d, _ in ds]; s = sum(ws)
        for (d, i), w in zip(ds, ws):
            if w / s > 0.01: groups[i].add([v.index], w / s, 'REPLACE')
    hob.parent = aob
    m = hob.modifiers.new('squelette', 'ARMATURE'); m.object = aob
    aob['reperes'] = [c for p in P for c in p]   # 21 points de repos (repère du jeu) -> userData côté jeu
    return aob

# ---------------------------------------------------------------- PISTOLET
def box(name, x0, x1, y0, y1, z0, z1, m, bev=0.0, rx=0.0, piv=None):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    ob = link(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
    for v in bm.verts:
        v.co = Vector(((x0 + x1) / 2 + v.co.x * (x1 - x0), (y0 + y1) / 2 + v.co.y * (y1 - y0), (z0 + z1) / 2 + v.co.z * (z1 - z0)))
    if rx:
        pv = Vector(piv); R = Matrix.Rotation(rx, 3, 'X')
        for v in bm.verts: v.co = pv + R @ (v.co - pv)
    for v in bm.verts: v.co = B(*v.co)
    bm.to_mesh(ob.data); bm.free(); ob.data.materials.append(m)
    if bev:
        b = ob.modifiers.new('bev', 'BEVEL'); b.width = bev; b.segments = 3; b.limit_method = 'ANGLE'
    return ob

def cyl(name, r, x, y, z0, z1, m, seg=24, axis='Z'):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=abs(z1 - z0))
    ob = link(bpy.data.objects.new(name, bpy.data.meshes.new(name)))
    for v in bm.verts:
        c = v.co.copy()
        if axis == 'Z': v.co = B(x + c.x, y + c.y, (z0 + z1) / 2 + c.z)
        else: v.co = B((z0 + z1) / 2 + c.z, y + c.y, x + c.x)       # axe x du jeu ; x = position z
    bm.to_mesh(ob.data); bm.free(); ob.data.materials.append(m)
    for f in ob.data.polygons: f.use_smooth = len(f.vertices) == 4
    return ob

def cut(ob, cutter):
    b = ob.modifiers.new('cut', 'BOOLEAN'); b.object = cutter; b.operation = 'DIFFERENCE'; b.solver = 'EXACT'
    cutter.hide_viewport = cutter.hide_render = True

def tube(name, pts, r, m):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 3
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for p, c in zip(sp.points, pts): p.co = (*B(*c), 1)
    ob = link(bpy.data.objects.new(name, cu)); cu.materials.append(m)
    sm = ob.modifiers.new('sub', 'SUBSURF')
    return ob

def pistol():
    acier = mat('acier', (0.055, 0.058, 0.062), metal=0.9, rough=0.32)
    poly = mat('polymere', (0.028, 0.028, 0.03), rough=0.55)
    grip = mat('crosse', (0.022, 0.022, 0.024), rough=0.88)
    canon = mat('canon', (0.35, 0.33, 0.30), metal=1.0, rough=0.25)
    blanc = mat('point', (0.9, 0.9, 0.85), rough=0.4, emit=(0.6, 0.6, 0.5))
    rouge = mat('lentille', (0.8, 0.02, 0.01), rough=0.1, emit=(1.0, 0.05, 0.02))
    parts = []
    # culasse : chanfreins, fenêtre d'éjection, stries avant et arrière
    sl = box('culasse', -0.0135, 0.0135, 0.010, 0.038, -0.172, 0.022, acier, bev=0.0025); parts.append(sl)
    cut(sl, box('ejection', 0.004, 0.03, 0.023, 0.05, -0.068, -0.03, acier))
    for i in range(7):
        z = 0.016 - i * 0.0042
        for sx in (-1, 1):
            cut(sl, box('strie', sx * 0.0122 - 0.002, sx * 0.0122 + 0.002, 0.014, 0.036, z - 0.0008, z + 0.0008, acier))
    for i in range(4):
        z = -0.158 + i * 0.0042
        for sx in (-1, 1):
            cut(sl, box('strie', sx * 0.0122 - 0.002, sx * 0.0122 + 0.002, 0.016, 0.034, z - 0.0008, z + 0.0008, acier))
    cut(sl, cyl('bouche', 0.0072, 0, 0.022, -0.18, -0.165, acier))
    parts.append(cyl('canon', 0.0068, 0, 0.022, -0.171, -0.03, canon, 28))
    parts.append(box('bloc_canon', -0.0068, 0.0068, 0.016, 0.03, -0.065, -0.032, canon, bev=0.001))
    ame = cyl('ame', 0.0042, 0, 0.022, -0.1722, -0.165, mat('noir', (0.005, 0.005, 0.005), rough=0.9)); parts.append(ame)
    # carcasse, rail, pontet, détente
    fr = box('carcasse', -0.0125, 0.0125, -0.009, 0.0105, -0.158, 0.024, poly, bev=0.002); parts.append(fr)
    rail = box('rail', -0.0105, 0.0105, -0.016, -0.008, -0.156, -0.092, poly, bev=0.0008); parts.append(rail)
    for i in range(3):
        z = -0.146 + i * 0.017
        cut(rail, box('fente', -0.02, 0.02, -0.02, -0.0125, z - 0.002, z + 0.002, poly))
    parts.append(tube('pontet', [(0, -0.008, -0.088), (0, -0.03, -0.086), (0, -0.038, -0.07), (0, -0.038, -0.04), (0, -0.03, -0.022), (0, -0.016, -0.014)], 0.0034, poly))
    parts.append(tube('detente', [(0, -0.008, -0.052), (0, -0.017, -0.053), (0, -0.026, -0.049), (0, -0.031, -0.043)], 0.0028, acier))
    # crosse inclinée (vers l'arrière en descendant), queue de castor, talon de chargeur
    rk = -0.30
    g = box('crosse', -0.0148, 0.0148, -0.118, 0.0, -0.012, 0.036, grip, bev=0.0065, rx=rk, piv=(0, 0, 0.012)); parts.append(g)
    for i in range(3):   # rainures pour les doigts sur l'avant de la crosse
        y = -0.032 - i * 0.025
        cut(g, box('rainure', -0.03, 0.03, y - 0.0035, y + 0.0035, -0.02, -0.0105, grip, rx=rk, piv=(0, 0, 0.012)))
    parts.append(box('talon', -0.016, 0.016, -0.128, -0.114, -0.016, 0.040, poly, bev=0.002, rx=rk, piv=(0, 0, 0.012)))
    parts.append(box('castor', -0.012, 0.012, -0.006, 0.006, 0.020, 0.044, poly, bev=0.004))
    parts.append(box('chien', -0.0045, 0.0045, 0.014, 0.032, 0.022, 0.03, acier, bev=0.0015, rx=0.4, piv=(0, 0.014, 0.024)))
    # arrêtoir de culasse et axes sur le flanc gauche
    parts.append(box('arretoir', -0.0145, -0.0125, 0.004, 0.0105, -0.072, -0.036, acier, bev=0.0006))
    for z in (-0.06, -0.012):
        parts.append(cyl('axe', 0.0022, z, 0.0, -0.0135, 0.0135, acier, 12, axis='X'))
    # organes de visée avec points blancs
    parts.append(box('guidon', -0.0018, 0.0018, 0.038, 0.0445, -0.166, -0.158, acier, bev=0.0006))
    parts.append(cyl('point_av', 0.0011, 0, 0.0425, -0.157, -0.1565, blanc, 10))
    for sx in (-1, 1):
        parts.append(box('hausse', sx * 0.0028, sx * 0.0085, 0.038, 0.0455, 0.006, 0.013, acier, bev=0.0006))
        parts.append(cyl('point_ar', 0.001, sx * 0.0055, 0.0425, 0.0139, 0.0144, blanc, 10))
    parts.append(box('hausse_base', -0.0085, 0.0085, 0.036, 0.0395, 0.006, 0.013, acier, bev=0.0005))
    # module laser sur le rail
    lz = box('laser', -0.0115, 0.0115, -0.031, -0.0155, -0.152, -0.104, poly, bev=0.0025); parts.append(lz)
    parts.append(cyl('lentille', 0.0042, 0, -0.0232, -0.1525, -0.151, rouge, 16))
    parts.append(box('interrupteur', -0.004, 0.004, -0.033, -0.029, -0.112, -0.104, acier, bev=0.001))
    meshes = []
    for o in parts:
        me = evaluated_mesh(o, o.name); n = link(bpy.data.objects.new(o.name, me)); meshes.append(n)
    for o in list(col.objects):
        if o not in meshes and o.type in ('MESH', 'CURVE') and not o.name.startswith(('main_', 'squelette')) and o.parent is None:
            bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes: o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]; bpy.ops.object.join()
    gun = meshes[0]; gun.name = 'pistolet'; gun.data.name = 'pistolet'
    for f in gun.data.polygons: f.use_smooth = False
    me = evaluated_mesh(gun, 'pistolet'); gun.modifiers.clear(); gun.data = me
    return gun

K = calib(); print('facteur métaballes', K)
hd = hand('D', K); hg = hand('G', K)
bake_ao([hd[0], hg[0]])
arms = [finish_hand(*hd), finish_hand(*hg)]
gun = pistol()
bpy.ops.object.select_all(action='DESELECT')
for o in col.objects: o.select_set(True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=True, export_extras=True, export_skins=True,
                          export_animations=False, export_yup=True, export_apply=False, export_materials='EXPORT')
for o in [hd[0], hg[0], gun]: print(o.name, len(o.data.vertices), 'sommets', len(o.data.polygons), 'faces')
print('écrit', OUT)
