# Éclairage précalculé avec Blender

Les rues, façades et l'intérieur de l'épicerie situés à moins de 22 m du centre utilisent un éclairage
calculé dans Blender (Cycles) : ombres du soleil, occlusion ambiante dans les coins, lumière qui rebondit
entre les façades, éclairage intérieur de la boutique. La page charge `ville_<BAKE>.glb` (géométrie + UV de lightmap)
et `ville_lumiere_<BAKE>.jpg` (éclairage), `BAKE` étant une constante de `index.html`, puis affiche ces surfaces avec des matériaux non éclairés en temps réel,
ce qui est aussi plus léger pour le téléphone. Si ces fichiers sont absents, la page revient à l'éclairage
en temps réel.

## Refaire le baking (après une modification de la ville)

```bash
pip install bpy            # Blender en module Python (ou utiliser blender -b -P ... -- arguments)
node exporter.js ../index.html near.glb
python bake_lumiere.py near.glb ../ville_v11.glb ../ville_lumiere_v11.jpg 4096 128
# puis passer BAKE à 'v11' dans index.html et supprimer les anciens fichiers
```

Le baking final (4096 px, 128 échantillons) prend environ 20 minutes sur 4 cœurs ; l'image est filtrée
puis réduite à 2048 px. Les noms de matériaux du .glb doivent correspondre à ceux de la page : refaites l'export et le baking,
avec un nouveau numéro de version, à chaque changement de la géométrie proche. Si les fichiers ne
correspondent pas, la page l'indique dans la console et garde l'éclairage en temps réel.

## Mains et pistolet

`mains_pistolet.py` modélise les deux mains et le pistolet, puis les exporte dans `mains_pistolet_v1.glb` :

- **Mains** : le maillage est fait de métaballes, puis allégé. Les ongles et la manche de veste sont modélisés à part. L'occlusion ambiante est calculée par Cycles et stockée dans les couleurs de sommets.
- **Squelette** : il compte 16 os. Chaque os relie deux des 21 points suivis par MediaPipe (`os_a_b`), et le jeu oriente chaque os d'après les points vus par la caméra.
- **Pistolet** : il est fait de biseaux et de découpes booléennes (stries, fenêtre d'éjection, rail). Il porte des points de visée blancs et un module laser.

```
python mains_pistolet.py ../mains_pistolet_v1.glb
```

Après une modification, changez le numéro dans le nom du fichier (et `HANDS_GLB` dans `index.html`), sinon le cache du téléphone garde l'ancien modèle.


## Hélicoptère

```
python helico.py ../helico_v3.glb
```
Modélisation (cabine en œuf, verrière, poutre, dérive, patins, rotors), dépliage UV et précalcul couleur × occlusion ambiante (Cycles) en une texture par pièce : carlingue, rotor, rotor_queue ; la verrière reste transparente.

## Habitants, habitacle des voitures, platanes

- `personnages.py` → `personnages_v2.glb` : corps d'homme (mince ou fort) et de femme, tête détaillée (paupières, nez, narines, oreilles, lèvres),
  six coiffures, frange, barbe, moustache, lunettes ; t-shirt, veste ouverte sur une chemise, jupe ou robe, ceinture, sac en bandoulière ;
  bras et jambes articulés (coude, genou), mains à quatre doigts et pouce, chaussures à semelle.
  Chaque pièce est sculptée à partir de volumes simples fondus ensemble (remaillage en voxels, mèches par déplacement pour les cheveux), lissée puis allégée ;
  l'ombre douce des creux (occlusion ambiante) est calculée par Cycles, pièce par pièce sur un mannequin habillé, et rangée dans les couleurs de sommets.
  Les pièces sont nommées `piece__teinte` : la page colore chaque teinte (peau, haut, bas, cheveux, chaussures…) pour chaque passant.
- `habitacle.py` → `habitacle_v1.glb` : intérieur de la citadine et de la berline (tableau de bord et compteurs, console, sièges, banquette, contre-portes, ciel de toit, montants, rétroviseur) et volant à part, qui tourne quand on braque.
  Il n'est affiché que dans la voiture que l'on conduit ; la carrosserie de cette voiture est découpée autour de l'habitacle par des plans de coupe.
- `arbres.py` → `arbres_v1.glb` : trois platanes (tronc et branches par modificateur « Skin », écorce tachetée et feuillage en touffes de feuilles découpées, textures générées par le script).
  Dans la ville précalculée, chaque arbre garde une silhouette invisible (matériau `ombre_seule`) qui projette son ombre pendant le baking sans être exportée.

```
python personnages.py ../personnages_v2.glb
python habitacle.py ../habitacle_v1.glb
python arbres.py ../arbres_v1.glb
```
