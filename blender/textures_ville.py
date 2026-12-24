# Textures de la ville dessinées dans Blender : asphalte rapiécé (gravillons, fissures, rustines, taches d'huile),
# trottoir en dalles usées (taches, chewing-gums, dalles fendues), bordures en granit, salissures des façades
# (coulures sous les appuis de fenêtres, pied de mur éclaboussé), tags, plaques d'égout, regard et avaloir ;
# pour le parc : pelouse (brins, trèfle, herbe sèche, pâquerettes), allée en gravier, touffes d'herbe (brins modélisés).
# Les motifs sont des nœuds de matériaux (bruits et cellules en 4D, pour qu'ils se raccordent bord à bord),
# « cuits » dans une image par Cycles ; tags et plaques sont modélisés puis rendus vus de face.
# Usage : python textures_ville.py ..    (écrit les fichiers tex_*_v1.* dans le dossier donné)
import bpy, bmesh, math, os, sys, random
from mathutils import Vector

DST = sys.argv[-1] if len(sys.argv) > 1 and os.path.isdir(sys.argv[-1]) else '..'
V = 'v1'
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.engine = 'CYCLES'; scn.cycles.device = 'CPU'
scn.view_settings.view_transform = 'Standard'; scn.view_settings.look = 'None'
TAU = 2 * math.pi

class G:
    """petit constructeur de graphes de nœuds"""
    def __init__(self, mat):
        self.nt = mat.node_tree; self.N = self.nt.nodes; self.L = self.nt.links
        for n in list(self.N): self.N.remove(n)
        tc = self.N.new('ShaderNodeTexCoord'); sp = self.N.new('ShaderNodeSeparateXYZ'); self.L.new(tc.outputs['UV'], sp.inputs[0])
        self.u, self.v, self.uv = sp.outputs[0], sp.outputs[1], tc.outputs['UV']
    def link(self, sock, val):
        if hasattr(val, 'is_linked') or hasattr(val, 'links'): self.L.new(val, sock)
        elif isinstance(val, (tuple, list)): sock.default_value = val
        else: sock.default_value = val
    def m(self, op, a, b=0., c=None, clamp=False):
        n = self.N.new('ShaderNodeMath'); n.operation = op; n.use_clamp = clamp
        self.link(n.inputs[0], a); self.link(n.inputs[1], b)
        if c is not None: self.link(n.inputs[2], c)
        return n.outputs[0]
    def add(self, a, b): return self.m('ADD', a, b)
    def sub(self, a, b): return self.m('SUBTRACT', a, b)
    def mul(self, a, b): return self.m('MULTIPLY', a, b)
    def lt(self, a, b): return self.m('LESS_THAN', a, b)
    def gt(self, a, b): return self.m('GREATER_THAN', a, b)
    def clamp(self, a): return self.m('ADD', a, 0., clamp=True)
    def mad(self, a, b, c): return self.m('MULTIPLY_ADD', a, b, c)
    def sstep(self, a, b, x):
        n = self.N.new('ShaderNodeMapRange'); n.interpolation_type = 'SMOOTHSTEP'
        self.link(n.inputs['Value'], x); n.inputs['From Min'].default_value = a; n.inputs['From Max'].default_value = b
        return n.outputs['Result']
    def per(self, rx, ry, ox=0., oy=0.):
        """coordonnées périodiques (4D) : le motif se raccorde en u et en v ; rx, ry règlent la fréquence"""
        a = self.mul(self.add(self.u, ox), TAU); b = self.mul(self.add(self.v, oy), TAU)
        cx = self.N.new('ShaderNodeCombineXYZ')
        self.link(cx.inputs[0], self.mul(self.m('COSINE', a), rx)); self.link(cx.inputs[1], self.mul(self.m('SINE', a), rx))
        self.link(cx.inputs[2], self.mul(self.m('COSINE', b), ry))
        return cx.outputs[0], self.mul(self.m('SINE', b), ry)
    def noise(self, P, scale, detail=2., rough=.5, dist=0., out='Fac'):
        n = self.N.new('ShaderNodeTexNoise'); n.noise_dimensions = '4D'
        self.link(n.inputs['Vector'], P[0]); self.link(n.inputs['W'], P[1])
        n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough
        n.inputs['Distortion'].default_value = dist
        return n.outputs[out]
    def vor(self, P, scale, feature='F1', rnd=1., out='Distance'):
        n = self.N.new('ShaderNodeTexVoronoi'); n.voronoi_dimensions = '4D'; n.feature = feature
        self.link(n.inputs['Vector'], P[0]); self.link(n.inputs['W'], P[1])
        n.inputs['Scale'].default_value = scale; n.inputs['Randomness'].default_value = rnd
        return n.outputs[out]
    def brick(self, nx, ny, mortar, smooth=0., vec=None):
        """grille régulière (sans décalage) de nx × ny pavés sur la tuile : (Fac du joint, valeur au hasard par pavé)"""
        n = self.N.new('ShaderNodeTexBrick'); n.offset = 0; n.squash = 1
        if vec is not None: self.link(n.inputs['Vector'], vec)
        else: self.L.new(self.uv, n.inputs['Vector'])
        n.inputs['Scale'].default_value = 1; n.inputs['Brick Width'].default_value = 1 / nx; n.inputs['Row Height'].default_value = 1 / ny
        n.inputs['Mortar Size'].default_value = mortar; n.inputs['Mortar Smooth'].default_value = smooth; n.inputs['Bias'].default_value = 0
        n.inputs['Color1'].default_value = (0, 0, 0, 1); n.inputs['Color2'].default_value = (1, 1, 1, 1)
        sep = self.N.new('ShaderNodeSeparateColor'); self.L.new(n.outputs['Color'], sep.inputs[0])
        return n.outputs['Fac'], sep.outputs[0]
    def rgb(self, val, stops):
        """rampe de couleurs : [(position, (r, g, b))] -> couleur"""
        n = self.N.new('ShaderNodeValToRGB'); r = n.color_ramp
        while len(r.elements) > 1: r.elements.remove(r.elements[-1])
        r.elements[0].position = stops[0][0]; r.elements[0].color = (*stops[0][1], 1)
        for p, c in stops[1:]: e = r.elements.new(p); e.color = (*c, 1)
        self.link(n.inputs[0], val); return n.outputs[0]
    def vmix(self, a, b, f):
        """a + (b − a)·f sur des couleurs"""
        s = self.N.new('ShaderNodeVectorMath'); s.operation = 'SUBTRACT'; self.link(s.inputs[0], b); self.link(s.inputs[1], a)
        k = self.N.new('ShaderNodeVectorMath'); k.operation = 'SCALE'; self.L.new(s.outputs[0], k.inputs[0]); self.link(k.inputs['Scale'], f)
        d = self.N.new('ShaderNodeVectorMath'); d.operation = 'ADD'; self.link(d.inputs[0], a); self.L.new(k.outputs[0], d.inputs[1])
        return d.outputs[0]
    def vscale(self, a, f):
        k = self.N.new('ShaderNodeVectorMath'); k.operation = 'SCALE'; self.link(k.inputs[0], a); self.link(k.inputs['Scale'], f); return k.outputs[0]
    def out(self, col):
        e = self.N.new('ShaderNodeEmission'); self.link(e.inputs['Color'], col); e.inputs['Strength'].default_value = 1
        o = self.N.new('ShaderNodeOutputMaterial'); self.L.new(e.outputs[0], o.inputs['Surface'])

def save_float(img, path, fmt='JPEG', q=90):
    scn.render.image_settings.file_format = fmt
    if fmt == 'JPEG': scn.render.image_settings.quality = q
    scn.render.image_settings.color_mode = 'RGB'
    img.save_render(path, scene=scn)

def bake(name, w, h, build, fmt='JPEG'):
    """plan UV 0..1, matériau construit par build(G), cuisson de l'émission dans une image w × h"""
    for o in list(scn.objects): bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.mesh.primitive_plane_add(size=2); pl = bpy.context.active_object
    m = bpy.data.materials.new(name); m.use_nodes = True; pl.data.materials.append(m)
    g = G(m); build(g)
    img = bpy.data.images.new(name, w, h, alpha=False, float_buffer=True)
    tn = g.N.new('ShaderNodeTexImage'); tn.image = img; g.N.active = tn
    scn.cycles.samples = 4
    pl.select_set(True); bpy.context.view_layer.objects.active = pl
    bpy.ops.object.bake(type='EMIT', margin=0, use_clear=True)
    path = os.path.join(DST, name + '.' + ('jpg' if fmt == 'JPEG' else 'png'))
    save_float(img, path, fmt); print(name, os.path.getsize(path), 'octets')

# ---------- asphalte : tuile de 8 m (2048 px) ----------
def asphalte(g):
    P = g.per(1, 1)
    grain = g.noise(P, 260, 3, .6)
    st = g.vor(P, 220, 'F1', 1, 'Distance'); stc = g.vor(P, 220, 'F1', 1, 'Color')
    sc = g.N.new('ShaderNodeSeparateColor'); g.link(sc.inputs[0], stc); srnd = sc.outputs[0]
    stone = g.mul(g.lt(st, .32), g.sub(srnd, .45))                       # gravillons clairs ou sombres
    low = g.noise(g.per(1, 1, .3, .7), 2.2, 4, .55)
    oil = g.sstep(.6, .72, g.noise(g.per(1, 1, .61, .2), 4.5, 3, .6, .6))  # taches d'huile
    # rustines : grilles alignées sur la tuile, quelques cases choisies, retrait du bord, joint de goudron autour
    fa, ra = g.brick(3, 5, .045); fb, rb = g.brick(3, 5, .036)
    pa = g.mul(g.gt(ra, .78), g.lt(fa, .5)); pb = g.mul(g.gt(rb, .78), g.lt(fb, .5))
    fc, rc = g.brick(7, 3, .05); fd, rd = g.brick(7, 3, .042)
    pc = g.mul(g.gt(rc, .86), g.lt(fc, .5)); pd = g.mul(g.gt(rd, .86), g.lt(fd, .5))
    patch = g.clamp(g.add(pa, pc)); seam = g.clamp(g.add(g.sub(pb, pa), g.sub(pd, pc)))
    # fissures : bords de cellules déformés, seulement par endroits
    Pd = g.per(1, 1, .17, .43)
    cr = g.vor(Pd, 1.6, 'DISTANCE_TO_EDGE'); crw = g.noise(g.per(1, 1, .8, .1), 2.5, 2)
    crack = g.mul(g.lt(cr, .006), g.sstep(.6, .66, crw))
    base = g.add(.075, g.mul(g.sub(grain, .5), .05))
    base = g.add(base, g.mul(stone, g.sub(.1, g.mul(patch, .07))))
    base = g.mul(base, g.add(.86, g.mul(low, .28)))
    base = g.mul(base, g.sub(1, g.mul(patch, .28)))                     # rustine plus sombre (enrobé plus récent)
    base = g.mul(base, g.sub(1, g.mul(seam, .55)))
    base = g.mul(base, g.sub(1, g.mul(oil, .3)))
    base = g.mul(base, g.sub(1, g.mul(crack, g.sub(1, patch), )))
    col = g.vscale(g.vmix((.92, .95, 1.0), (1.0, .97, .92), low), base)
    g.out(col)

# ---------- trottoir : dalles de 50 cm, tuile de 8 m (2048 px) ----------
def trottoir(g):
    P = g.per(1, 1)
    joint, r = g.brick(16, 16, .0011, .3)
    wide, _ = g.brick(16, 16, .0045, 1.0)                                # bords usés, plus sombres
    grain = g.noise(P, 380, 3, .65); fine = g.vor(P, 700, 'F1', 1, 'Distance')
    low = g.noise(g.per(1, 1, .4, .1), 3, 4, .6)
    stain = g.sstep(.58, .75, g.noise(g.per(1, 1, .9, .3), 7, 3, .6, .4))
    # chewing-gums : petits disques gris foncé, plus clairs au bord
    gd = g.vor(g.per(1, 1, .21, .77), 150, 'F1', 1, 'Distance'); gc = g.vor(g.per(1, 1, .21, .77), 150, 'F1', 1, 'Color')
    sc = g.N.new('ShaderNodeSeparateColor'); g.link(sc.inputs[0], gc)
    gum = g.mul(g.lt(sc.outputs[0], .12), g.lt(gd, g.add(.16, g.mul(sc.outputs[1], .14))))
    rim = g.mul(gum, g.gt(gd, g.add(.12, g.mul(sc.outputs[1], .12))))
    # dalles fendues : quelques-unes, fissure dans la dalle
    cr = g.vor(g.per(1, 1, .5, .5), 3, 'DISTANCE_TO_EDGE'); broken = g.gt(r, .95)
    crack = g.mul(broken, g.lt(cr, .005))
    tone = g.add(.9, g.mul(g.m('FRACT', g.mul(r, 7.13)), .1))
    v = g.mul(tone, g.add(.9, g.mul(g.sub(grain, .5), .22)))
    v = g.mul(v, g.add(.97, g.mul(fine, .05)))
    v = g.mul(v, g.add(.88, g.mul(low, .2)))
    v = g.mul(v, g.sub(1, g.mul(stain, .16)))
    v = g.mul(v, g.sub(1, g.mul(wide, .1)))
    v = g.mul(v, g.sub(1, g.mul(joint, .35)))
    v = g.mul(v, g.sub(1, g.mul(crack, .5)))
    col = g.vscale((.47, .44, .39), v)
    col = g.vmix(col, (.07, .07, .075), g.mul(gum, .8)); col = g.vmix(col, (.2, .2, .2), g.mul(rim, .6))
    g.out(col)

# ---------- bordure en granit : 2 m de long (1024 px) ; v = 0 au pied de la face latérale, v = 1 à l'arête du dessus ----------
def bordure(g):
    P = g.per(4, 1)
    _, r = g.brick(2, 1, .004, .3)
    j = g.gt(g.m('ABSOLUTE', g.sub(g.m('FRACT', g.mul(g.u, 2)), .5)), .496)          # joint tous les mètres
    sp = g.vor(P, 220, 'F1', 1, 'Color'); sc = g.N.new('ShaderNodeSeparateColor'); g.link(sc.inputs[0], sp)
    grain = g.noise(P, 90, 3, .6)
    dirt = g.mul(g.sstep(.45, 0, g.v), g.add(.5, g.mul(g.noise(g.per(4, 1, .3, 0), 8, 3), .6)))       # pied sale
    wear = g.mul(g.sstep(.8, .95, g.v), g.sstep(.5, .7, g.noise(g.per(4, 1, .1, .6), 14, 3)))          # arête épaufrée
    v = g.add(.62, g.mul(g.sub(sc.outputs[0], .5), .22)); v = g.mul(v, g.add(.9, g.mul(grain, .2))); v = g.add(v, g.mul(r, .05))
    v = g.mul(v, g.sub(1, g.mul(dirt, .4))); v = g.mul(v, g.sub(1, g.mul(wear, .3))); v = g.mul(v, g.sub(1, g.mul(j, .55)))
    g.out(g.vscale((.86, .85, .83), v))

# ---------- salissures des étages (multiplication) : une travée de 3 m, fenêtre et appui comme dans la page ----------
def salete_etage(g):
    x0, x1, sill = 154 / 512, 358 / 512, 1 - 418 / 512
    streak = g.noise(g.per(9, .6), 3, 4, .55)
    inx = g.mul(g.sstep(x0, x0 + .035, g.u), g.sstep(x1, x1 - .035, g.u))
    # sous l'appui : du bas de la tuile jusqu'à l'appui, puis la suite en haut de la tuile (sous la fenêtre de l'étage du dessus)
    span = g.add(g.mul(g.sstep(sill + .004, sill - .012, g.v), g.add(g.mul(g.sstep(-.02, sill, g.v), .45), .55)), g.mul(g.sstep(.78, 1.0, g.v), .55))
    drip = g.mul(g.mul(inx, span), g.sstep(.42, .72, streak))
    corner = g.mul(g.mul(g.lt(g.v, sill), g.sstep(-.02, sill, g.v)), g.clamp(g.add(g.sstep(.06, 0, g.m('ABSOLUTE', g.sub(g.u, x0 + .03))), g.sstep(.06, 0, g.m('ABSOLUTE', g.sub(g.u, x1 - .03))))))
    low = g.noise(g.per(1, 1, .2, .4), 1.3, 5, .55)
    general = g.mul(g.sstep(.45, .85, low), .45)
    band = g.mul(g.sstep(.05, 0, g.v), .35)                               # sous la corniche de l'étage du dessous
    top = g.mul(g.sstep(.9, 1, g.v), g.mul(g.sstep(.4, .8, g.noise(g.per(20, 2), 3, 3)), .5))
    d = g.clamp(g.add(g.add(g.mul(drip, .9), g.mul(corner, .5)), g.add(general, g.add(band, top))))
    k = g.mul(d, .8)
    g.out(g.vmix((1, 1, 1), (.3, .25, .19), k))

# ---------- salissures du rez-de-chaussée : 16 m × 3,6 m (2048 × 461) ----------
def salete_rdc(g):
    low = g.noise(g.per(4, 1, .3, .1), 3, 4, .6)
    splash = g.mul(g.sstep(.13, 0, g.v), g.add(.55, g.mul(g.noise(g.per(40, 3), 3, 3, .65), .7)))   # pied de mur éclaboussé
    moss = g.mul(g.sstep(.05, 0, g.v), g.sstep(.55, .7, g.noise(g.per(12, 1, .5, .2), 4, 3)))
    streak = g.mul(g.sstep(.98, .55, g.v), g.sstep(.55, .78, g.noise(g.per(90, 1.2), 3, 3, .6)))      # coulures depuis le bandeau
    general = g.mul(g.sstep(.5, .85, low), .3)
    d = g.clamp(g.add(g.add(g.mul(splash, .55), g.mul(streak, .4)), general))
    c = g.vmix((1, 1, 1), (.3, .26, .2), g.mul(d, .75))
    g.out(g.vmix(c, (.62, .66, .5), g.mul(moss, .35)))

# ---------- rendus vus de face (tags, plaques) : fond transparent ----------
def ortho_scene(w, h, sx):
    for o in list(scn.objects): bpy.data.objects.remove(o, do_unlink=True)
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); scn.collection.objects.link(cam); scn.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = sx; cam.location = (0, 0, 10)
    scn.render.resolution_x, scn.render.resolution_y = w, h; scn.render.resolution_percentage = 100
    scn.render.film_transparent = True
    scn.render.image_settings.file_format = 'PNG'; scn.render.image_settings.color_mode = 'RGBA'
def emis(name, rgb, alpha=1.):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    e = nt.nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value = (*rgb, 1); o = nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(e.outputs[0], o.inputs['Surface']); return m

def tags():
    """quatre tags à la bombe (contour, remplissage, reflet, coulures), atlas 2 × 2 de 512 × 256"""
    W, H = 1024, 512
    ortho_scene(W, H, 4.0)          # 4 × 2 unités : une case = 2 × 1
    rnd = random.Random(7)
    words = ['KRAZ', 'NEKO', 'ZONE 93', 'SKYE']
    pal = [((.95, .2, .5), (.1, .05, .2), (1, .9, .3)), ((.2, .8, .95), (.05, .05, .1), (1, 1, 1)),
           ((1, .75, .1), (.2, .08, .02), (.95, .3, .1)), ((.4, .95, .35), (.03, .12, .05), (1, 1, 1))]
    for i, wd in enumerate(words):
        cx, cy = -1 + (i % 2) * 2, .5 - (i // 2) * 1
        fill, line, hi = pal[i]
        for layer, (col, off, z) in enumerate([(line, .055, 0), (fill, 0, .01)]):
            cu = bpy.data.curves.new('t%d%d' % (i, layer), 'FONT'); cu.body = wd; cu.align_x = 'CENTER'; cu.align_y = 'CENTER'
            cu.size = .62 if len(wd) < 5 else .42; cu.shear = .32; cu.offset = off; cu.space_character = .92
            ob = bpy.data.objects.new('t', cu); scn.collection.objects.link(ob)
            ob.location = (cx, cy, z); ob.rotation_euler = (0, 0, rnd.uniform(-.12, .16))
            if layer == 2:   # reflet : seulement le haut des lettres
                ob.scale = (1, .25, 1); ob.location.y += .07; cu.offset = -.012
            ob.data.materials.append(emis('m%d%d' % (i, layer), col))
            # ondulation façon tracé à main levée
            bpy.context.view_layer.objects.active = ob; ob.select_set(True)
            bpy.ops.object.convert(target='MESH'); ob = bpy.context.active_object
            for v in ob.data.vertices:
                v.co.y += .03 * math.sin(v.co.x * 5.1 + i) ; v.co.x += .015 * math.sin(v.co.y * 9 + i)
            ob.select_set(False)
        for k in range(rnd.randint(3, 6)):    # coulures de peinture
            bpy.ops.mesh.primitive_plane_add(size=1); d = bpy.context.active_object
            L = rnd.uniform(.08, .3); d.scale = (.012, L, 1); d.location = (cx + rnd.uniform(-.7, .7), cy - .12 - L / 2, .005)
            d.data.materials.append(emis('d%d%d' % (i, k), fill))
    scn.cycles.samples = 16
    path = os.path.join(DST, 'tex_tags_%s.png' % V); scn.render.filepath = path; bpy.ops.render.render(write_still=True); print('tags', os.path.getsize(path))

def plaques():
    """atlas 1024 × 512 : plaque d'égout ronde (gauche), regard rectangulaire (en haut à droite), grille d'avaloir (en bas à droite)"""
    W, H = 1024, 512
    ortho_scene(W, H, 2.0)   # 2 × 1 m
    scn.render.engine = 'CYCLES'; scn.cycles.samples = 64
    def noisy(name, c0, c1, a, b_, scale, rough, metal=0.):
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']
        n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = 8; n.inputs['Roughness'].default_value = .62
        r = nt.nodes.new('ShaderNodeValToRGB'); r.color_ramp.elements[0].position = a; r.color_ramp.elements[0].color = (*c0, 1); r.color_ramp.elements[1].position = b_; r.color_ramp.elements[1].color = (*c1, 1)
        nt.links.new(n.outputs['Fac'], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs['Base Color'])
        b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
        return m
    iron = noisy('fonte', (.05, .045, .04), (.13, .065, .03), .55, .8, 9, .6, .5)
    rust = bpy.data.materials.new('rouille'); rust.use_nodes = True
    b = rust.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (.16, .07, .03, 1); b.inputs['Roughness'].default_value = .9
    conc = noisy('beton', (.16, .155, .145), (.3, .29, .27), .3, .7, 30, .95)
    dark = bpy.data.materials.new('trou'); dark.use_nodes = True
    b = dark.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (.005, .005, .005, 1)
    def box(x, y, z, sx, sy, sz, m, bev=0.):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z)); o = bpy.context.active_object; o.scale = (sx, sy, sz)
        o.data.materials.append(m)
        if bev: md = o.modifiers.new('b', 'BEVEL'); md.width = bev; md.segments = 2
        return o
    def cylinder(x, y, z, r, h, m, n=64):
        bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=(x, y, z)); o = bpy.context.active_object; o.data.materials.append(m); return o
    # plaque ronde (Ø 0,62 m dans la case gauche de 1 × 1 m) : cadre, couvercle à motif de losanges, deux trous de levage
    cx = -.5
    cylinder(cx, 0, -.02, .38, .04, conc)
    cylinder(cx, 0, 0, .335, .04, iron)
    cylinder(cx, 0, .005, .305, .04, iron)
    for i in range(-9, 10):
        for j in range(-9, 10):
            x, y = i * .032, j * .032
            if x * x + y * y < .26 ** 2 and (i + j) % 2 == 0:
                o = box(cx + x, y, .03, .018, .018, .01, iron); o.rotation_euler.z = math.pi / 4
    for r in (.27, .285):
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=.005, location=(cx, 0, .028)); bpy.context.active_object.data.materials.append(iron)
    for s in (-1, 1): cylinder(cx + s * .2, 0, .03, .018, .02, dark, 16)
    # regard rectangulaire (télécom) : cadre fonte, remplissage béton
    box(.5, .25, 0, .8, .38, .03, iron, .005); box(.5, .25, .012, .74, .32, .03, conc)
    for s in (-1, 1): box(.5 + s * .25, .25, .03, .06, .02, .01, dark)
    # grille d'avaloir : cadre et barreaux
    box(.5, -.25, 0, .8, .36, .03, iron, .004)
    box(.5, -.25, .005, .72, .28, .03, dark)
    for k in range(-8, 9): box(.5 + k * .042, -.25, .02, .018, .28, .02, iron)
    box(.5, -.25, .025, .72, .02, .015, iron)
    # lumière douce du ciel + soleil rasant faible (relief lisible)
    w = bpy.data.worlds.new('ciel'); scn.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (1, 1, 1, 1); w.node_tree.nodes['Background'].inputs['Strength'].default_value = 1.1
    sun = bpy.data.lights.new('s', 'SUN'); sun.energy = 1.2; so = bpy.data.objects.new('s', sun); scn.collection.objects.link(so); so.rotation_euler = (.7, .3, .8)
    path = os.path.join(DST, 'tex_plaques_%s.png' % V); scn.render.filepath = path; bpy.ops.render.render(write_still=True); print('plaques', os.path.getsize(path))

# ---------- pelouse : tuile de 4 m (1024 px) ----------
def herbe(g):
    P = g.per(1, 1)
    # brins : bruits très étirés dans deux directions, mêlés
    b1 = g.noise(g.per(1, .18, .1, .3), 420, 2, .6); b2 = g.noise(g.per(.18, 1, .6, .2), 420, 2, .6)
    b3 = g.noise(g.per(.6, .12, .35, .8), 700, 1, .5)
    blade = g.m('MAXIMUM', b1, b2); blade = g.add(g.mul(blade, .7), g.mul(b3, .3))
    low = g.noise(g.per(1, 1, .2, .6), 2.6, 4, .55)                     # zones plus ou moins vertes
    dry = g.sstep(.6, .74, g.noise(g.per(1, 1, .7, .1), 4.5, 3, .6))    # herbe sèche
    clov = g.sstep(.5, .68, g.noise(g.per(1, 1, .45, .9), 11, 3, .6))  # touffes de trèfle, plus sombres
    soil = g.mul(g.sstep(.72, .8, g.noise(g.per(1, 1, .05, .45), 9, 3, .6)), g.sstep(.5, .7, low))   # terre à nu par endroits
    # pâquerettes : petites taches blanches à cœur jaune, rares
    dd = g.vor(g.per(1, 1, .33, .91), 140, 'F1', 1, 'Distance'); dc = g.vor(g.per(1, 1, .33, .91), 140, 'F1', 1, 'Color')
    sc = g.N.new('ShaderNodeSeparateColor'); g.link(sc.inputs[0], dc)
    daisy = g.mul(g.lt(sc.outputs[0], .05), g.lt(dd, .075)); heart = g.mul(daisy, g.lt(dd, .03))
    col = g.vmix((.075, .16, .03), (.16, .3, .05), low)                    # vert foncé → vert tendre
    col = g.vmix(col, (.3, .27, .08), g.mul(dry, .75))
    col = g.vmix(col, (.06, .15, .035), g.mul(clov, .3))
    col = g.vmix(col, (.11, .075, .035), g.mul(soil, .7))
    col = g.vscale(col, g.add(.5, g.mul(blade, 1.0)))
    col = g.vmix(col, (.85, .85, .8), g.mul(daisy, .9)); col = g.vmix(col, (.9, .65, .05), heart)
    g.out(col)

# ---------- allée en gravier stabilisé : tuile de 4 m (1024 px) ----------
def gravier(g):
    P = g.per(1, 1)
    d = g.vor(P, 110, 'F1', 1, 'Distance'); c = g.vor(P, 110, 'F1', 1, 'Color')
    sc = g.N.new('ShaderNodeSeparateColor'); g.link(sc.inputs[0], c)
    d2 = g.vor(g.per(1, 1, .4, .2), 240, 'F1', 1, 'Distance')
    fine = g.noise(P, 700, 2, .6); low = g.noise(g.per(1, 1, .3, .7), 3, 4, .55)
    damp = g.sstep(.6, .75, g.noise(g.per(1, 1, .8, .4), 5, 3, .6))
    pebble = g.sub(1, g.sstep(.2, .55, d))                              # cailloux : bombés au centre
    v = g.add(.8, g.mul(g.sub(sc.outputs[0], .5), .55))
    v = g.mul(v, g.add(.55, g.mul(pebble, .55))); v = g.mul(v, g.add(.9, g.mul(d2, .15)))
    v = g.mul(v, g.add(.85, g.mul(fine, .25))); v = g.mul(v, g.add(.88, g.mul(low, .2))); v = g.mul(v, g.sub(1, g.mul(damp, .2)))
    col = g.vmix((.5, .42, .29), (.42, .4, .36), sc.outputs[1])
    g.out(g.vscale(col, v))

# ---------- touffes d'herbe vues de côté (brins modélisés), fond transparent : atlas de 4 touffes 256 × 256 ----------
def touffes():
    W, H = 1024, 256
    ortho_scene(W, H, 4.0)   # 4 × 1 unités : une touffe par carré de 1 × 1
    cam = scn.camera; cam.location = (0, -10, .5); cam.rotation_euler = (math.pi / 2, 0, 0)
    rnd = random.Random(11)
    mats = [emis('h%d' % i, c) for i, c in enumerate([(.05, .13, .025), (.09, .2, .035), (.14, .28, .05), (.22, .3, .07), (.3, .3, .1)])]
    flw = [emis('f0', (.9, .88, .82)), emis('f1', (.95, .75, .1)), emis('f2', (.55, .35, .8))]
    for t in range(4):
        cx = -1.5 + t; bm = bmesh.new(); n = 70 + t * 15
        for k in range(n):
            x0 = cx + rnd.gauss(0, .14); h = rnd.uniform(.35, .95) * (1 - abs(x0 - cx) * 1.6); lean = rnd.uniform(-.35, .35) + (x0 - cx) * 1.2
            w = rnd.uniform(.012, .022); seg = 5; pts = []
            for j in range(seg + 1):
                s_ = j / seg; pts.append((x0 + lean * s_ * s_ * h, rnd.uniform(-.2, .2), h * s_, w * (1 - s_)))
            vs = []
            for (x, y, z, ww) in pts: vs.append((bm.verts.new((x - ww, y, z)), bm.verts.new((x + ww, y, z))))
            for j in range(seg):
                f = bm.faces.new((vs[j][0], vs[j][1], vs[j + 1][1], vs[j + 1][0])); f.material_index = min(4, int(rnd.random() * 2 + 3 * (pts[j][2] / max(h, .01))))
        me = bpy.data.meshes.new('t%d' % t); bm.to_mesh(me); ob = bpy.data.objects.new('t%d' % t, me); scn.collection.objects.link(ob)
        for m in mats: me.materials.append(m)
        if t >= 2:   # fleurs des champs sur deux touffes
            for k in range(5 if t == 2 else 3):
                bpy.ops.mesh.primitive_circle_add(vertices=10, radius=.035, fill_type='TRIFAN', location=(cx + rnd.uniform(-.25, .25), -.3, rnd.uniform(.45, .7)), rotation=(math.pi / 2, 0, 0))
                fo = bpy.context.active_object; fo.data.materials.append(flw[(t + k) % 3])
                bpy.ops.mesh.primitive_circle_add(vertices=8, radius=.012, fill_type='TRIFAN', location=(fo.location.x, -.32, fo.location.z), rotation=(math.pi / 2, 0, 0))
                bpy.context.active_object.data.materials.append(flw[1] if (t + k) % 3 != 1 else flw[0])
    scn.cycles.samples = 16
    path = os.path.join(DST, 'tex_touffes_%s.png' % V); scn.render.filepath = path; bpy.ops.render.render(write_still=True); print('touffes', os.path.getsize(path))

ONLY = os.environ.get('ONLY', '')
def want(n): return not ONLY or n in ONLY.split(',')
if want('asphalte'): bake('tex_asphalte_' + V, 2048, 2048, asphalte)
if want('trottoir'): bake('tex_trottoir_' + V, 2048, 2048, trottoir)
if want('bordure'): bake('tex_bordure_' + V, 1024, 256, bordure)
if want('salete'): bake('tex_salete_etage_' + V, 512, 512, salete_etage); bake('tex_salete_rdc_' + V, 2048, 461, salete_rdc)
if want('tags'): tags()
if want('plaques'): plaques()
if want('herbe'): bake('tex_herbe_' + V, 1024, 1024, herbe)
if want('gravier'): bake('tex_gravier_' + V, 1024, 1024, gravier)
if want('touffes'): touffes()
