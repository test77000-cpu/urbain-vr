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
python3 -m http.server 8123 --directory ..      # dans un autre terminal : les textures se chargent par un serveur local
node exporter.js http://localhost:8123/index.html near.glb
python bake_lumiere.py near.glb ../ville_v13.glb ../ville_lumiere_v13.jpg 6144 192
# puis passer BAKE à 'v13' dans index.html, mettre à jour sw.js et supprimer les anciens fichiers
```

Le baking final (6144 px, 192 échantillons, 4 rebonds) prend un peu plus d'une heure sur 4 cœurs ; l'image est débruitée
par OpenImageDenoise (la bibliothèque livrée avec bpy, appelée directement), puis réduite à 3072 px. Les noms de matériaux du .glb doivent correspondre à ceux de la page : refaites l'export et le baking,
avec un nouveau numéro de version, à chaque changement de la géométrie proche. Si les fichiers ne
correspondent pas, la page l'indique dans la console et garde l'éclairage en temps réel.

## Textures de la ville et mobilier urbain

`textures_ville.py` dessine les textures du quartier avec des nœuds de matériaux (bruits et cellules en 4D, pour que chaque motif
se raccorde bord à bord), « cuits » dans une image par Cycles ; les tags et les plaques sont modélisés puis rendus vus de face :

- `tex_asphalte_v1.jpg` : asphalte à gravillons, rustines d'enrobé plus sombre avec leur joint, fissures, taches d'huile (tuile de 8 m) ;
- `tex_trottoir_v1.jpg` : dalles de 50 cm de teintes variées, bords usés, taches, chewing-gums, quelques dalles fendues (tuile de 8 m) ;
- `tex_bordure_v1.jpg` : granit des bordures, joints tous les mètres, pied sale et arête épaufrée ;
- `tex_salete_etage_v1.jpg`, `tex_salete_rdc_v1.jpg` : salissures multipliées sur les façades dessinées par la page (coulures sous les appuis
  de fenêtres, coins, bandeaux, pied de mur éclaboussé et moussu) ;
- `tex_tags_v1.png` : quatre tags à la bombe (contour, coulures), posés sur les rideaux de fer ;
- `tex_plaques_v1.png` : plaque d'égout en fonte, regard en béton, grille d'avaloir, posés à plat sur la chaussée et les trottoirs.
- `tex_herbe_v1.jpg` (tuile de 4 m) : pelouse du parc (brins, trèfle, herbe sèche, terre à nu, pâquerettes).
- `tex_gravier_v1.jpg` (tuile de 4 m) : gravier stabilisé de l'allée et de la promenade du parc.
- `tex_touffes_v1.png` : quatre touffes d'herbe vues de côté (brins modélisés, deux avec des fleurs des champs), fond transparent,
  posées en plans croisés sur la pelouse et les buttes.

`mobilier.py` → `mobilier_v1.glb` : potelet en fonte, arceau à vélos, vélo de ville (roues à rayons, garde-boue, porte-bagages ;
la page change la teinte du matériau `cadre`), panneaux « passage piéton », « zone 30 », « stationnement interdit » (pictogrammes modélisés),
borne à incendie ; ombre des creux dans les couleurs de sommets. Comme les platanes, chaque objet laisse une silhouette `ombre_seule` pour le baking.

```
ONLY=asphalte,trottoir python textures_ville.py ..   # ONLY : asphalte, trottoir, bordure, salete, tags, plaques, herbe, gravier, touffes (tout si absent)
python mobilier.py ../mobilier_v1.glb
```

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
- `habitacle.py` → `habitacle_v2.glb` : intérieur de la citadine et de la berline (tableau de bord et compteurs, console, sièges, banquette, contre-portes, ciel de toit, montants, rétroviseur) et volant à part, qui tourne quand on braque.
  Il n'est affiché que dans la voiture que l'on conduit ; la carrosserie de cette voiture est découpée autour de l'habitacle par des plans de coupe.
- `voitures.py` → `voitures_v1.glb` : carrosserie de la citadine et de la berline (même profil d'habitacle que `CAR_TYPES` dans la page),
  passages de roue creusés, vitres, joints de portes, montants noirs, pare-chocs, calandre, rétroviseurs, poignées, plaques, essuie-glaces ;
  les optiques sont des objets à part (`feux_<type>__phare`, `__arriere`, `__stop`, `__cligno_g`, `__cligno_d`, `__recul`) que la page allume
  (phares la nuit, stop au freinage, clignotants dans les virages, recul) ; une roue détaillée à part, dessinée une fois pour toutes les voitures.
  Ombre des creux calculée par Cycles dans les couleurs de sommets ; la page remplace le matériau `peinture` par la teinte de chaque voiture.
- `arbres.py` → `arbres_v1.glb` : trois platanes (tronc et branches par modificateur « Skin », écorce tachetée et feuillage en touffes de feuilles découpées, textures générées par le script).
  Dans la ville précalculée, chaque arbre garde une silhouette invisible (matériau `ombre_seule`) qui projette son ombre pendant le baking sans être exportée.

```
python personnages.py ../personnages_v2.glb
python habitacle.py ../habitacle_v2.glb
python voitures.py ../voitures_v1.glb
python arbres.py ../arbres_v1.glb
```

## Sous-sols de la tour (−1 parking, −2 sous-sol)

`sous_sols.py` modélise chaque niveau entièrement dans Blender et calcule son éclairage (Cycles) :

- **−1, parking** : poteaux à bandes jaunes et noires avec leur repère (A1…B6), poutres, gaine de ventilation, tuyaux de sprinklers, chemins de câbles,
  marquages au sol (places numérotées, flèches, STOP, passage piéton, zone hachurée devant l'ascenseur), butées, taches d'huile, néons,
  panneaux lumineux, portes d'issue de secours, robinets d'incendie, caisse automatique, rampe de sortie fermée par un rideau métallique et une barrière.
  Les voitures garées servent de volumes d'ombre pendant le calcul ; la page les dessine ensuite à leur place.
- **−2, sous-sol** : même plan que le quartier ; murs en parpaings écaillés, sol sale avec flaques, plafond taché, tuyaux rouillés, câbles qui pendent,
  néons jaunâtres (certains morts, un qui clignote), tags et fresque, tentes igloo, matelas et bâches posés par simulation de tissu, chariots,
  poubelles (dont renversées), sacs, cartons, palettes, fût où brûle un feu (flammes animées par la page), lanternes, bougies, corde à linge, rats, gravats, portes rouillées.

Les grandes surfaces reçoivent l'éclairage dans une image (2ᵉ jeu d'UV), les accessoires dans les couleurs de sommets ; les décalcomanies
(tags, marquages, flaques…) reprennent l'éclairage de la surface sous elles. Les textures sont dessinées par `sous_sols_textures.py`
(`python sous_sols_textures.py planche.jpg` en montre une planche). Les obstacles, les voitures et les feux sont rangés dans les « extras » du .glb.

```
python sous_sols.py m1 ../sous_sol_m1_v1.glb ../sous_sol_m1_lumiere_v1.jpg 4096 96
python sous_sols.py m2 ../sous_sol_m2_v2.glb ../sous_sol_m2_lumiere_v2.jpg 4096 96
```

Environ 20 à 40 minutes par niveau sur 4 cœurs (un essai rapide : `1024 8`). Garder les ruelles libres : au moins 1 m de passage entre les objets. Après une modification, passer la version du niveau dans `UG_BAKE` (`index.html`) à la suivante
et renommer les fichiers (et la liste `FILES` de `sw.js`). L'exposition de chaque niveau se règle avec `UG_EXPO` dans `index.html`.

## Habitants réalistes (MPFB / MakeHuman)

`personnages_mpfb.py` → `personnages_mpfb_v1.glb` : 14 habitants faits avec l'extension Blender **MPFB** (MakeHuman), avec les
ressources de la bibliothèque MakeHuman, sous licence CC0 (corps allégé, peaux, yeux, sourcils, cheveux, vêtements et chaussures).
Chaque personnage a le squelette « game_engine » de MPFB, sans les doigts (23 os). Ses vêtements et ses cheveux sont allégés
(environ 4 500 triangles par habitant) et ses textures réduites (WebP). Le jeu fait suivre à chaque os les articulations
animées de ses habitants (buste, épaules, coudes, poignets, hanches, genoux, chevilles). La marche, les personnes assises et
les coéquipiers du −3 gardent donc leurs mouvements. `p1` est le policier, assombri par la page en uniforme marine.

```
pip install bpy
# extension MPFB : https://extensions.blender.org/add-ons/mpfb/ (fichier .zip), installée dans ce Blender :
python -c "import bpy; bpy.ops.extensions.package_install_files(filepath='add-on-mpfb-v2.0.18.zip', repo='user_default', enable_on_install=True); bpy.ops.wm.save_userpref()"
# ressources : makehuman_system_assets_cc0.zip (https://static.makehumancommunity.org/assets/assetpacks/makehuman_system_assets.html),
# à décompresser dans ~/.config/blender/<version>/extensions/.user/user_default/mpfb/data/
python personnages_mpfb.py ../personnages_mpfb_v1.glb      # ONLY=h1,f2 pour ne refaire que certains personnages (test)
```

L'ancien jeu (version 83, personnages faits par `personnages.py`) est gardé dans `v83.html`, qui charge `personnages_v2.glb`.
