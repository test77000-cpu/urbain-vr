# Habitants réalistes faits avec l'extension MPFB (MakeHuman pour Blender) : corps, peau, yeux, sourcils, cheveux,
# vêtements et chaussures de la bibliothèque MakeHuman (licence CC0), squelette « game_engine » pour l'animation.
#
#   python personnages_mpfb.py ../personnages_mpfb_v1.glb
#
# Il faut : bpy (pip install bpy), l'extension MPFB installée dans ce Blender, et les « makehuman system assets »
# copiés dans le dossier de données de MPFB (voir README.md).
# Chaque personnage est une armature « mpfb_<nom> » (propriétés : hauteur, femme) avec ses maillages « mpfb_<nom>__<rôle> ».
import bpy, addon_utils, sys, os, math

OUT = os.path.abspath(sys.argv[-1] if sys.argv[-1].endswith('.glb') else 'personnages_mpfb_v1.glb')
addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
from bl_ext.user_default.mpfb.services.humanservice import HumanService

H, F = 1.0, 0.0
# nom, sexe, âge (0,5 = 25 ans, 0,7 ≈ 45 ans, 0,9 ≈ 70 ans), corpulence, muscles, taille, origine, peau, vêtements, cheveux, sourcils
VARIANTES = [
    ('h1', H, .50, .50, .55, .55, 'caucasian', 'young_caucasian_male', ['male_casualsuit01', 'shoes01'], 'short02', 'eyebrow001', 'brown'),
    ('h2', H, .72, .68, .50, .50, 'african', 'middleage_african_male', ['male_casualsuit04', 'shoes02'], 'short04', 'eyebrow002', 'brown'),
    ('h3', H, .92, .60, .40, .40, 'caucasian', 'old_caucasian_male', ['male_elegantsuit01', 'shoes03'], 'short01', 'eyebrow003', 'grey'),
    ('h4', H, .45, .40, .50, .45, 'asian', 'young_asian_male', ['male_casualsuit03', 'shoes04'], 'short03', 'eyebrow004', 'brownlight'),
    ('h5', H, .70, .80, .55, .60, 'caucasian', 'middleage_caucasian_male', ['male_worksuit01', 'shoes05'], 'short02', 'eyebrow005', 'blue'),
    ('h6', H, .50, .50, .65, .65, 'african', 'young_african_male', ['male_casualsuit05', 'shoes06'], 'afro01', 'eyebrow006', 'brown'),
    ('h7', H, .88, .55, .45, .50, 'african', 'old_african_male', ['male_elegantsuit01', 'shoes05'], 'short01', 'eyebrow007', 'brown'),
    # policier (coéquipiers du −3) : chemise marine ; la page assombrit la tenue en uniforme
    ('p1', H, .55, .50, .65, .60, 'caucasian', 'young_caucasian_male2', ['male_casualsuit01', 'shoes03'], 'short02', 'eyebrow005', 'brown'),
    ('f1', F, .50, .45, .45, .55, 'caucasian', 'young_caucasian_female', ['female_casualsuit01', 'shoes01'], 'ponytail01', 'eyebrow007', 'green'),
    ('f2', F, .70, .65, .45, .50, 'african', 'middleage_african_female', ['female_elegantsuit01', 'shoes03'], 'bob01', 'eyebrow008', 'brown'),
    ('f3', F, .92, .65, .40, .35, 'caucasian', 'old_caucasian_female', ['male_casualsuit05', 'shoes02'], 'bob02', 'eyebrow009', 'lightblue'),
    ('f4', F, .45, .40, .50, .45, 'asian', 'young_asian_female', ['female_sportsuit01', 'shoes06'], 'long01', 'eyebrow001', 'brown'),
    ('f5', F, .50, .55, .50, .60, 'african', 'young_african_female', ['male_casualsuit06', 'shoes04'], 'braid01', 'eyebrow002', 'brown'),
    ('f6', F, .68, .55, .45, .45, 'caucasian', 'middleage_caucasian_female', ['male_casualsuit01', 'shoes05'], 'long01', 'eyebrow003', 'bluegreen'),
]
ONLY = os.environ.get('ONLY')
if ONLY: VARIANTES = [v for v in VARIANTES if v[0] in ONLY.split(',')]
# faces gardées au plus, par rôle (le téléphone affiche une cinquantaine d'habitants, deux fois en VR)
MAXF = {'vetement': 1900, 'chaussures': 320, 'cheveux': 1300}   # en triangles
TEX = {'peau': 1024}   # taille des textures (512 sinon)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
S = HumanService.get_default_deserialization_settings(); S['subdiv_levels'] = 0

def role(o, name):
    n = o.name
    if '.body' in n or 'generic' in n or n.endswith('1591') or n.endswith('1605'): return 'peau'
    if 'low-poly' in n: return 'yeux'
    if 'eyebrow' in n: return 'sourcils'
    if 'eyelash' in n: return None
    if 'shoes' in n: return 'chaussures'
    for v in VARIANTES:
        if v[9] in n: return 'cheveux'
    return 'vetement'

def decimate(o, maxf):
    n = sum(len(p.vertices) - 2 for p in o.data.polygons)   # en triangles
    if n <= maxf: return
    bpy.ops.object.select_all(action='DESELECT'); bpy.context.view_layer.objects.active = o; o.select_set(True)
    m = o.modifiers.new('deci', 'DECIMATE'); m.ratio = maxf / n
    bpy.ops.object.modifier_move_to_index(modifier='deci', index=0)
    bpy.ops.object.modifier_apply(modifier='deci')

done = set()
for (nom, sexe, age, poids, muscle, taille, race, peau, habits, cheveux, sourcils, yeux) in VARIANTES:
    rc = {'asian': 0., 'caucasian': 0., 'african': 0.}; rc[race] = 1.
    info = {
        'phenotype': {'gender': sexe, 'age': age, 'muscle': muscle, 'weight': poids, 'proportions': .55, 'height': taille, 'cupsize': .5, 'firmness': .5, 'race': rc},
        'rig': 'game_engine', 'proxy': ('male1591/male1591.proxy' if sexe else 'female1605/female1605.proxy'),
        'eyes': 'low-poly/low-poly.mhclo', 'eyebrows': f'{sourcils}/{sourcils}.mhclo', 'hair': f'{cheveux}/{cheveux}.mhclo',
        'clothes': [f'{c}/{c}.mhclo' for c in habits],
        'skin_mhmat': f'{peau}/{peau}.mhmat', 'skin_material_type': 'GAMEENGINE', 'clothes_material_type': 'GAMEENGINE', 'eyes_material_type': 'GAMEENGINE',
        'name': 'mpfb_' + nom,
    }
    before = set(bpy.data.objects)
    bm = HumanService.deserialize_from_dict(info, S)
    new = [o for o in bpy.data.objects if o not in before]
    arm = next(o for o in new if o.type == 'ARMATURE'); arm.name = 'mpfb_' + nom
    for o in new:
        if o.type != 'MESH': continue
        if o is bm:   # le corps de base est remplacé par le maillage allégé (proxy)
            continue
        r = role(o, nom)
        if r is None: bpy.data.objects.remove(o); continue
        # masques (parties du corps cachées sous les vêtements) appliqués ; l'armature reste
        bpy.ops.object.select_all(action='DESELECT'); bpy.context.view_layer.objects.active = o; o.select_set(True)
        for m in list(o.modifiers):
            if m.type != 'ARMATURE': bpy.ops.object.modifier_apply(modifier=m.name)
        if r in MAXF: decimate(o, MAXF[r])
        o.name = f'mpfb_{nom}__{r}'
        for s in o.material_slots:
            if s.material: s.material.name = f'{nom}_{r}'
        if len(o.data.uv_layers) > 1:
            for u in list(o.data.uv_layers)[1:]: o.data.uv_layers.remove(u)
    bpy.data.objects.remove(bm)
    # doigts supprimés (poids reportés sur la main) : 23 os au lieu de 53, moins de calcul par habitant
    fing = [b.name for b in arm.data.bones if b.name.split('_')[0] in ('index', 'middle', 'ring', 'pinky', 'thumb')]
    for o in arm.children:
        if o.type != 'MESH': continue
        for n in fing:
            vg = o.vertex_groups.get(n)
            if not vg: continue
            hand = o.vertex_groups.get('hand_' + n[-1]) or o.vertex_groups.new(name='hand_' + n[-1])
            for v in o.data.vertices:
                for g in v.groups:
                    if g.group == vg.index: hand.add([v.index], g.weight, 'ADD')
            o.vertex_groups.remove(vg)
    bpy.ops.object.select_all(action='DESELECT'); bpy.context.view_layer.objects.active = arm; arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for n in fing: arm.data.edit_bones.remove(arm.data.edit_bones[n])
    bpy.ops.object.mode_set(mode='OBJECT')
    body = next(o for o in bpy.data.objects if o.name == f'mpfb_{nom}__peau')
    arm['hauteur'] = round(max((body.matrix_world @ v.co).z for v in body.data.vertices), 4)
    arm['femme'] = 1 if sexe < .5 else 0
    # pas de propriétés MPFB dans le fichier
    for o in [arm] + list(arm.children):
        for k in list(o.keys()):
            if k not in ('hauteur', 'femme'): del o[k]
    print('VARIANTE', nom, arm['hauteur'], [(c.name, len(c.data.polygons)) for c in arm.children])

# couleurs des yeux par personnage : image de l'iris choisie dans la bibliothèque
EYES = os.path.join(bpy.utils.extension_path_user('bl_ext.user_default.mpfb'), 'data', 'eyes', 'materials')
for (nom, *_, yeux) in VARIANTES:
    m = bpy.data.materials.get(f'{nom}_yeux')
    if not m: continue
    img = bpy.data.images.load(os.path.join(EYES, f'{yeux}_eye.png'), check_existing=True)
    for n in m.node_tree.nodes:
        if n.type == 'TEX_IMAGE': n.image = img

# textures : réduites, sans canal alpha quand il ne sert pas ; pas de carte de transparence séparée
for m in bpy.data.materials:
    if not m.node_tree: continue
    nt = m.node_tree; bs = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    r = m.name.split('_', 1)[-1]
    alpha = r in ('cheveux', 'sourcils')
    for l in list(nt.links):
        if l.to_node == bs and l.to_socket.name == 'Alpha' and not alpha: nt.links.remove(l)
    for n in list(nt.nodes):
        if n.type == 'TEX_IMAGE' and n.name.startswith('AlphaMap'):
            if alpha:
                d = next((x for x in nt.nodes if x.name.startswith('Diffuse')), None)
                if d: nt.links.new(d.outputs['Alpha'], bs.inputs['Alpha'])
            nt.nodes.remove(n)
    m.blend_method = 'CLIP' if alpha else 'OPAQUE'
    if bs:
        bs.inputs['Roughness'].default_value = .85
        if 'Specular IOR Level' in bs.inputs: bs.inputs['Specular IOR Level'].default_value = .2
    for n in nt.nodes:
        if n.type == 'TEX_IMAGE' and n.image and n.image.name not in done:
            done.add(n.image.name); im = n.image; t = TEX.get(r, 512)
            if im.size[0] > t: im.scale(t, t)

bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', use_selection=False, export_apply=True, export_skins=True, export_animations=False,
                          export_extras=True, export_image_format='WEBP', export_image_quality=82, export_yup=True,
                          export_texcoords=True, export_normals=True, export_tangents=False, export_morph=False)
print('OK', OUT, os.path.getsize(OUT))
