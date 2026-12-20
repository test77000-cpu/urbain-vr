# Urbain VR — Quartier VR

Jeu de réalité virtuelle pour smartphone placé dans un casque (type Cardboard).
Une scène urbaine de 25 × 25 m que l'on parcourt **en marchant réellement** : la position est suivie
par la caméra arrière du téléphone (WebXR + ARCore).

- Carrefour de deux rues : trottoirs, passages piétons, lampadaires, arbres, voitures garées
- Trois immeubles R+2 et une tour de 10 étages
- Voitures qui circulent (elles s'arrêtent pour vous, les passants et au carrefour, et reviennent à l'autre bout de la rue) et passants animés sur les trottoirs, les passages piétons, les ruelles et dans l'épicerie
- Des ruelles pavées qui communiquent toutes : un anneau de ruelles fait le tour du quartier et débouche sur les deux rues principales (ruelles des Potiers, du Puits, des Cordiers, des Vignes), rejoint par la ruelle du Four et le passage des Tanneurs (sous un porche)
- La tour Horizon se visite : porte sur la rue, hall, ascenseur (boutons au regard : « Appeler » sur le palier, étages dans la cabine) qui dessert les 10 étages vitrés, avec vue sur le quartier et les collines.
- Le bouton « Toit » de l'ascenseur mène au toit : une planche dépasse de 2 m côté est ; au-delà (ou à côté), on tombe jusqu'au sol
- S'arrêter au 3e étage avec l'ascenseur ouvre directement le jeu Vallée VR
- Un hélicoptère vert (modélisé et ombré dans Blender : blender/helico.py → helico_v3.glb) attend sur sa plateforme ronde, en porte-à-faux à l'ouest du toit, reliée au toit par une passerelle. En s'en approchant, une bulle propose de le piloter. Il va là où l'on regarde (regard droit devant : à l'horizontale ; vers le haut ou le bas : il monte ou descend ; regard très plongeant : il descend sur place). Un toucher l'arrête ou le fait repartir. Il se pose dans la rue ou sur le toit de la tour, et une bulle propose alors d'en descendre
- La caissière de l'épicerie : on lui parle au regard, elle va chercher l'article demandé dans les rayons et le pose sur le comptoir
- La place des Muses, au sud-ouest : fontaine à vasque, statues grecques (Athéna, Apollon, Calliope), bancs
- Une épicerie au rez-de-chaussée, avec porte automatique, rayons, frigos et comptoir

## Rendu

L'éclairage des rues, des façades et de l'épicerie est précalculé dans Blender (ombres douces, coins
assombris, lumière qui rebondit) : voir [`blender/`](blender/README.md).

## Jouer

1. Activer GitHub Pages : *Settings → Pages → Deploy from a branch → `main` / `(root)`*.
2. Sur un téléphone **Android**, ouvrir dans **Chrome** : `https://test77000-cpu.github.io/urbain-vr/`
   (« Google Play Services pour la RA » doit être installé ; iPhone non pris en charge).
3. Laisser la caméra arrière à découvert (retirer le cache avant du casque).
4. Se placer au milieu d'un bord d'un terrain plat et dégagé de 25 × 25 m, face à l'intérieur.
5. Toucher « Entrer en VR », tourner le téléphone à l'horizontale, le glisser dans le casque.

- Double appui sur l'écran / bouton du casque : revenir au point de départ.
- Bouton Retour d'Android : quitter.
- Réglages du casque (écart des yeux, angle de vue, lentilles, hauteur des yeux) dans le menu.
- « Aperçu à l'écran » : visite au clavier/souris ou au doigt, sans casque.

## À voir et à faire

- **Boulangerie** (au coin de l'avenue, à l'ouest du carrefour) : on entre par la vitrine sur l'avenue et on ressort par la porte de service, dans la ruelle du Four.
- **Balcons** sur les façades des rues et de la place, avec des habitants accoudés qui vous font signe.
- **Conduire une voiture** : regardez de près une voiture arrêtée (ou garée), une bulle propose de la conduire. Elle va là où vous regardez ; un toucher : démarrer / s'arrêter ; regard vers l'arrière : marche arrière. À l'arrêt, un toucher : descendre (la voiture reste garée).
- **Météo et heure** (menu, ou panneau du casque en regardant vers le bas) : soleil, pluie ou neige ; clarté du plein jour à la nuit. La nuit, les lampadaires (rues, place des Muses, quelques ruelles) et des fenêtres s'allument.

Les habitants (visage, mains, coiffures), l'intérieur des voitures et les platanes sont modélisés dans Blender : voir [`blender/`](blender/README.md).

## Télécommande Bluetooth

Une télécommande Bluetooth de casque VR (mode manette de préférence, sinon mode clavier ou multimédia) se règle dans le menu, section « Télécommande Bluetooth », qui affiche chaque bouton reçu.
Bouton principal : comme un toucher de l'écran ; B ou « suivant » : avancer / s'arrêter ; C, D ou « précédent » : retour au point de départ ; joystick ou flèches maintenus : avancer / reculer.

## ⚠️ Sécurité

Dans le casque, on ne voit plus le monde réel. Utiliser un espace plat, totalement dégagé,
d'au moins 25 × 25 m, avec une personne qui accompagne.

## Hors connexion et partage

- Tout ce dont le jeu a besoin est dans le dépôt (three.js, MediaPipe et son modèle de mains, police Archivo dans `lib/`) : aucune ressource externe.
- `sw.js` (service worker) garde le jeu sur le téléphone dès la première ouverture avec internet ; ensuite il se lance sans connexion (aussi depuis l'icône « Installer sur l'écran d'accueil », `manifest.webmanifest`).
- Le bouton « Envoyer le jeu par WhatsApp » du menu ouvre WhatsApp avec le lien du jeu.
- À chaque nouvelle version : changer `V` dans `sw.js` et y mettre à jour la liste des fichiers (ville_vN, helico_vN…).
- Seul le passage vers Vallée VR (3e étage) demande une connexion.
