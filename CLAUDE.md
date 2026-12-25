# Quartier VR — consignes pour Claude

Jeu VR pour smartphone dans un casque type Cardboard (WebXR, suivi de position ARCore).
Joué sur https://test77000-cpu.github.io/urbain-vr/. La personne travaille souvent depuis son téléphone,
ordinateur éteint : appliquer ces règles sans qu'elle ait à les répéter.

## Règles à chaque modification du jeu

1. **Changer le numéro de version** aux deux endroits, sinon la mise à jour ne se fait pas sur le téléphone :
   - `index.html` : `<p class="small" id="ver">Version N · description</p>`
   - `sw.js` : constante `const V = 'quartier-vN';`
2. **Enregistrer et pousser sur `main`**, sans pull request.
3. **Donner automatiquement le lien** https://test77000-cpu.github.io/urbain-vr/?v=N avec le nouveau numéro.
4. **Répondre en français**, simplement.

## Informations sur le projet

- Tout le jeu est dans `index.html` (Three.js r170 dans `lib/`).
- `sw.js` gère le mode hors ligne ; sa liste `FILES` est à tenir à jour quand on ajoute, renomme ou supprime un fichier.
- Les modèles 3D (personnages, voitures et leur intérieur, arbres, mobilier urbain, mains et pistolet, hélicoptère), les textures de la ville et l'éclairage
  précalculé de la ville sont faits avec Blender. Les scripts sont dans `blender/`, expliqués dans `blender/README.md`.
  Quand un modèle change, créer un nouveau nom de fichier (`_v2`, `_v3`…) et supprimer l'ancien
  (mettre à jour `index.html` et la liste `FILES` de `sw.js`).
- `v83.html` est une **sauvegarde** du jeu d'avant les personnages MPFB (version 83), pour y revenir si besoin :
  ne pas la modifier, et garder les fichiers qu'elle charge (dont `personnages_v2.glb`) dans le dépôt et dans `FILES`.
- `outils/autonome.py` fabrique la version HTML autonome du jeu (`python3 outils/autonome.py` depuis la racine).

## Tester

- Utiliser le Chromium et le Playwright préinstallés : servir le dépôt avec un serveur local
  (ex. `python3 -m http.server`), ouvrir `index.html` et faire des captures d'écran.
- `window.quartier` donne accès à l'état du jeu.
- Pour regénérer un modèle ou l'éclairage, réinstaller `bpy` (Blender en module Python : `pip install bpy`).
