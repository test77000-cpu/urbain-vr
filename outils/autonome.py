# Fabrique un seul fichier HTML autonome (tout intégré : three.js, modèles, lumière, police) : quartier-vr-autonome.html
# Usage : python3 outils/autonome.py   (depuis la racine du dépôt)
# Le suivi des mains par la caméra (MediaPipe, 22 Mo) n'y est pas : l'arme s'affiche alors d'après la profondeur, comme sans caméra.
import base64, re, os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rd = lambda p: open(os.path.join(R, p), 'rb').read()
b64 = lambda p: base64.b64encode(rd(p)).decode()
s = rd('index.html').decode()
BAKE = re.search(r"const BAKE = '(v\d+)'", s).group(1)
HELI = re.search(r"'(helico_v\d+\.glb)'", s).group(1)
HANDS = re.search(r"const HANDS_GLB = '([^']+)'", s).group(1)
def js(p):
    t = rd(p).decode()
    return t.replace("from '../utils/BufferGeometryUtils.js'", "from 'three/addons/utils/BufferGeometryUtils.js'")
dataJS = lambda t: 'data:text/javascript;base64,' + base64.b64encode(t.encode()).decode()
imap = {
  'three': dataJS(js('lib/three/build/three.module.min.js')),
  'three/addons/utils/BufferGeometryUtils.js': dataJS(js('lib/three/examples/jsm/utils/BufferGeometryUtils.js')),
  'three/addons/loaders/GLTFLoader.js': dataJS(js('lib/three/examples/jsm/loaders/GLTFLoader.js')),
  'three/addons/geometries/RoundedBoxGeometry.js': dataJS(js('lib/three/examples/jsm/geometries/RoundedBoxGeometry.js')),
}
import json
s = re.sub(r'<script type="importmap">.*?</script>', lambda m: '<script type="importmap">' + json.dumps({'imports': imap}) + '</script>', s, flags=re.S)
for f in ('archivo-latin', 'archivo-latin-ext'):
    s = s.replace(f"url(lib/fonts/{f}.woff2)", f"url(data:font/woff2;base64,{b64('lib/fonts/' + f + '.woff2')})")
s = re.sub(r'<link rel="(manifest|icon|apple-touch-icon)"[^>]*>\n', '', s)
EXTRA = re.findall(r"loadAsync\('((?:personnages_mpfb|personnages|habitacle|arbres|voitures|mobilier)_v\d+\.glb)'\)", s)
UG = dict(re.findall(r"(m\d): '(v\d+)'", re.search(r"const UG_BAKE = \{([^}]*)\}", s).group(1)))
UGL = dict(re.findall(r"(m\d): '(v\d+)'", re.search(r"UG_LM = \{([^}]*)\}", s).group(1)))
UGF = {f'sous_sol_{n}_{v}.glb': 'model/gltf-binary' for n, v in UG.items()} | {f'sous_sol_{n}_lumiere_{v}.jpg': 'image/jpeg' for n, v in UGL.items()}
TEX = sorted(set(re.findall(r"'(tex_\w+_v\d+\.(?:jpg|png))'", s)))   # textures de la ville, lues par window.__F dans la page
files = {**UGF, **{n: 'image/png' if n.endswith('.png') else 'image/jpeg' for n in TEX}, f'ville_{BAKE}.glb': 'model/gltf-binary', f'ville_lumiere_{BAKE}.jpg': 'image/jpeg', HELI: 'model/gltf-binary', HANDS: 'model/gltf-binary', **{n: 'model/gltf-binary' for n in EXTRA}}
blobs = '<script>window.__F={};' + ''.join(
    f"window.__F[{json.dumps(n)}]=URL.createObjectURL(new Blob([Uint8Array.from(atob(document.getElementById({json.dumps('f-' + n)}).textContent),c=>c.charCodeAt(0))],{{type:{json.dumps(t)}}}));"
    for n, t in files.items()) + '</script>\n'
datas = ''.join(f'<script type="application/octet-stream" id="f-{n}">{b64(n)}</script>\n' for n in files)
s = s.replace('<script type="importmap">', datas + blobs + '<script type="importmap">', 1)
F = lambda n: f"(window.__F[{n}]||{n})"
s = s.replace("loadAsync(`ville_${BAKE}.glb`)", "loadAsync(" + F("`ville_${BAKE}.glb`") + ")")
s = s.replace("loadAsync(`ville_lumiere_${BAKE}.jpg`)", "loadAsync(" + F("`ville_lumiere_${BAKE}.jpg`") + ")")
s = s.replace("new GLTFLoader().load(HANDS_GLB,", "new GLTFLoader().load(" + F("HANDS_GLB") + ",")
s = s.replace(f"new GLTFLoader().load('{HELI}',", "new GLTFLoader().load(" + F(f"'{HELI}'") + ",")
for n in EXTRA: s = s.replace(f"loadAsync('{n}')", "loadAsync(" + F(f"'{n}'") + ")")
s = s.replace('<p class="small" id="ver">Version', '<p class="small" id="ver">Fichier autonome · Version')
out = os.path.join(R, 'quartier-vr-autonome.html'); open(out, 'w').write(s)
print(out, round(len(s) / 1e6, 1), 'Mo')
