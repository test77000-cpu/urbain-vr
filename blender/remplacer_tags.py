"""Remplace, dans un sous-sol déjà calculé, les images des tags et de la fresque (écrits à la main par sous_sols_textures.py),
sans refaire l'éclairage : la géométrie et les UV ne changent pas.

  python remplacer_tags.py ../sous_sol_m2_v2.glb ../sous_sol_m2_v6.glb
"""
import sys, os, io, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sous_sols_textures as T

src, dst = sys.argv[1:3]
d = open(src, 'rb').read()
n = struct.unpack('<I', d[12:16])[0]; j = json.loads(d[20:20 + n]); o = 20 + n; bn = struct.unpack('<I', d[o:o + 4])[0]; binc = d[o + 8:o + 8 + bn]
G = T.Gen(23)
new = {'deco_tags': T.atlas_tags(G), 'deco_fresque': T.fresque(G)}
repl = {}
for im in j['images']:
    if im.get('name') in new:
        b = io.BytesIO(); new[im['name']].save(b, 'PNG', optimize=True); repl[im['bufferView']] = b.getvalue()
out = bytearray()
for i, bv in enumerate(j['bufferViews']):
    data = repl.get(i, binc[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']])
    while len(out) % 4: out.append(0)
    bv['byteOffset'] = len(out); bv['byteLength'] = len(data); out += data
while len(out) % 4: out.append(0)
j['buffers'][0]['byteLength'] = len(out)
js = json.dumps(j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4)
glb = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(out)) + struct.pack('<II', len(js), 0x4E4F534A) + js + struct.pack('<II', len(out), 0x004E4942) + bytes(out)
open(dst, 'wb').write(glb); print(dst, len(glb), 'images remplacées :', len(repl))
