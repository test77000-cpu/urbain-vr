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
python bake_lumiere.py near.glb ../ville_v5.glb ../ville_lumiere_v5.jpg 4096 128
# puis passer BAKE à 'v5' dans index.html et supprimer les anciens fichiers
```

Le baking final (4096 px, 128 échantillons) prend environ 20 minutes sur 4 cœurs ; l'image est filtrée
puis réduite à 2048 px. Les noms de matériaux du .glb doivent correspondre à ceux de la page : refaites l'export et le baking,
avec un nouveau numéro de version, à chaque changement de la géométrie proche. Si les fichiers ne
correspondent pas, la page l'indique dans la console et garde l'éclairage en temps réel.
