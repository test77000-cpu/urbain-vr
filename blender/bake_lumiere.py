"""Précalcul de l'éclairage du quartier avec Blender (Cycles).

Entrée : near.glb exporté par la page (window.quartier.exportNear()).
Sortie : ville.glb (géométrie + 2e jeu d'UV « lightmap ») et ville_lumiere.jpg (éclairage).

Usage :  python bake_lumiere.py near.glb ville.glb ville_lumiere.jpg [taille] [échantillons]
(avec le module bpy : pip install bpy, ou blender -b -P bake_lumiere.py -- ...)
"""
import sys, math, time
import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
src, out_glb, out_img = args[:3]
SIZE = int(args[3]) if len(args) > 3 else 4096
SAMPLES = int(args[4]) if len(args) > 4 else 128
SCALE = 0.5  # l'éclairage est stocké à moitié (la page multiplie par 2)
OUT = SIZE // 2  # filtrage puis réduction de moitié : moins de bruit, texture plus légère

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src, merge_vertices=True)
# matériau « ombre_seule » : silhouettes des arbres (modélisés à part) qui projettent leur ombre, ni dépliées ni exportées
ombres = [o for o in bpy.context.scene.objects if o.type == 'MESH' and any(m and m.name.startswith('ombre_seule') for m in o.data.materials)]
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o not in ombres]
for o in bpy.context.scene.objects:
    o.select_set(o in meshes)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.join()
ob = bpy.context.view_layer.objects.active
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# UV de lightmap
uvl = ob.data.uv_layers.new(name='lightmap')
ob.data.uv_layers.active = uvl
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=0.0005)
# supprime les faces invisibles (dessous des volumes posés au sol) pour ne pas gaspiller de place
import bmesh
bm = bmesh.from_edit_mesh(ob.data)
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < -0.9 and f.calc_center_median().z < 0.1], context='FACES')
bmesh.update_edit_mesh(ob.data)
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0, scale_to_bounds=False)
bpy.ops.uv.pack_islands(rotate=True, margin=10.0 / SIZE)
bpy.ops.object.mode_set(mode='OBJECT')
print('faces', len(ob.data.polygons), 'matériaux', len(ob.data.materials))

# Lumières : soleil (même direction que dans la page), ciel, lumière de l'épicerie
scene = bpy.context.scene
d3 = Vector((30, -50, -25)).normalized()          # direction three.js (y en haut)
d = Vector((d3.x, -d3.z, d3.y))                   # -> Blender (z en haut)
sun = bpy.data.lights.new('soleil', 'SUN'); sun.energy = 1.3 * SCALE; sun.angle = math.radians(1.5)
sun.color = (1.0, 0.95, 0.88)
so = bpy.data.objects.new('soleil', sun); scene.collection.objects.link(so)
so.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
world = bpy.data.worlds.new('ciel'); scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = (0.62, 0.74, 0.95, 1)
bg.inputs['Strength'].default_value = 1.05 * SCALE
pt = bpy.data.lights.new('epicerie', 'AREA'); pt.energy = 420 * SCALE; pt.size = 5.0; pt.color = (1.0, 0.93, 0.82)
po = bpy.data.objects.new('epicerie', pt); scene.collection.objects.link(po)
po.location = (8.5, 8.5, 3.2)                     # three (8.5, 3.2, -8.5)

# Image cible + nœud actif dans chaque matériau
img = bpy.data.images.new('lumiere', SIZE, SIZE, alpha=False, float_buffer=True)
for m in ob.data.materials:
    if m is None:
        continue
    m.use_nodes = True
    n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = img
    for k in m.node_tree.nodes:
        k.select = False
    n.select = True; m.node_tree.nodes.active = n
    # les émissions de l'export glTF sont rendues un peu plus fortes que l'ambiance
    for k in m.node_tree.nodes:
        if k.type == 'BSDF_PRINCIPLED':
            k.inputs['Emission Strength'].default_value *= 1.2 * SCALE

scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = SAMPLES
scene.cycles.max_bounces = 6
scene.cycles.diffuse_bounces = 4
scene.render.bake.use_pass_direct = True
scene.render.bake.use_pass_indirect = True
scene.render.bake.use_pass_color = False
scene.render.bake.margin = 16
ob.select_set(True); bpy.context.view_layer.objects.active = ob
t = time.time()
bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, margin=16, use_clear=True)
print('bake %.0f s' % (time.time() - t))

# Enregistrement (linéaire -> sRGB, sans « tone mapping »)
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'None'
scene.render.image_settings.file_format = 'JPEG'
scene.render.image_settings.quality = 92
# Débruitage : OpenImageDenoise (la bibliothèque livrée avec bpy, appelée directement) ; à défaut, flou gaussien limité
# aux texels calculés. Puis réduction 2×2.
import numpy as np, ctypes, os
a = np.empty(SIZE * SIZE * 4, np.float32); img.pixels.foreach_get(a)
a = a.reshape(SIZE, SIZE, 4)[:, :, :3]
np.save(out_img + '.brut.npy', a.astype(np.float16)) if os.environ.get('GARDER_BRUT') else None
m = (a.sum(2, keepdims=True) > 1e-5).astype(np.float32)
def oidn(x):
    L = os.path.dirname(os.path.realpath(bpy.__file__))   # bibliothèques de bpy : <site-packages>/bpy/lib
    while not os.path.exists(os.path.join(L, 'lib', 'libOpenImageDenoise.so.2')) and len(L) > 1: L = os.path.dirname(L)
    L = os.path.join(L, 'lib')
    ctypes.CDLL(os.path.join(L, 'libtbb.so.12'), mode=ctypes.RTLD_GLOBAL)
    o = ctypes.CDLL(os.path.join(L, 'libOpenImageDenoise.so.2'), mode=ctypes.RTLD_GLOBAL)
    P, S = ctypes.c_void_p, ctypes.c_size_t
    o.oidnNewDevice.restype = P; o.oidnNewFilter.restype = P; o.oidnNewFilter.argtypes = [P, ctypes.c_char_p]
    for f in ('oidnCommitDevice', 'oidnCommitFilter', 'oidnExecuteFilter'): getattr(o, f).argtypes = [P]
    o.oidnSetSharedFilterImage.argtypes = [P, ctypes.c_char_p, P, ctypes.c_int, S, S, S, S, S]
    o.oidnSetFilterBool.argtypes = [P, ctypes.c_char_p, ctypes.c_bool]
    o.oidnGetDeviceError.argtypes = [P, ctypes.POINTER(ctypes.c_char_p)]
    x = np.ascontiguousarray(x, np.float32); y = np.empty_like(x); h, w, _ = x.shape
    d = o.oidnNewDevice(1); o.oidnCommitDevice(d); f = o.oidnNewFilter(d, b'RT')
    o.oidnSetSharedFilterImage(f, b'color', x.ctypes.data, 3, w, h, 0, 0, 0)
    o.oidnSetSharedFilterImage(f, b'output', y.ctypes.data, 3, w, h, 0, 0, 0)
    o.oidnSetFilterBool(f, b'hdr', True); o.oidnCommitFilter(f); o.oidnExecuteFilter(f)
    e = ctypes.c_char_p()
    if o.oidnGetDeviceError(d, ctypes.byref(e)): raise RuntimeError(e.value)
    return y
try:
    t = time.time(); a = np.maximum(oidn(a), 0) * m; print('OIDN %.0f s' % (time.time() - t))
except Exception as e:
    print('OIDN indisponible :', e)
    k = np.array([1, 4, 6, 4, 1], np.float32) / 16
    def blur(x):
        for ax in (0, 1):
            x = sum(w * np.roll(x, i - 2, axis=ax) for i, w in enumerate(k))
        return x
    a = blur(a * m) / np.maximum(blur(m), 1e-4) * m
a = a.reshape(OUT, 2, OUT, 2, 3).sum((1, 3)) / np.maximum(m.reshape(OUT, 2, OUT, 2, 1).sum((1, 3)), 1)
o = bpy.data.images.new('lumiere_finale', OUT, OUT, alpha=False, float_buffer=True)
o.pixels.foreach_set(np.concatenate([a, np.ones((OUT, OUT, 1), np.float32)], 2).ravel())
o.save_render(out_img, scene=scene)

# Export : géométrie seule, UV d'origine (TEXCOORD_0) + lightmap (TEXCOORD_1)
ob.data.uv_layers.active = ob.data.uv_layers[0]
ob.data.uv_layers[0].active_render = True
for m in ob.data.materials:
    if m:
        for k in list(m.node_tree.nodes):
            if k.type == 'TEX_IMAGE':
                m.node_tree.nodes.remove(k)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', use_selection=True,
                          export_image_format='NONE', export_materials='EXPORT',
                          export_texcoords=True, export_normals=True, export_yup=True)
print('ok')
