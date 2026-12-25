// Quartier VR : tout le jeu est gardé sur le téléphone pour jouer hors connexion.
// La page (index.html) est reprise sur le réseau quand il y en a (mises à jour), sinon depuis le téléphone ;
// les autres fichiers (noms versionnés) viennent du téléphone dès qu'ils y sont.
// v83.html : sauvegarde du jeu d'avant les personnages MPFB (garder les fichiers qu'elle utilise, dont personnages_v2.glb).
const V = 'quartier-v86';
const FILES = [
  './', 'index.html', 'v83.html', 'manifest.webmanifest', 'icone-192.png', 'icone-512.png',
  'ville_v13.glb', 'ville_lumiere_v13.jpg', 'helico_v3.glb', 'mains_pistolet_v1.glb',
  'personnages_v2.glb', 'personnages_mpfb_v1.glb', 'habitacle_v2.glb', 'voitures_v1.glb', 'arbres_v1.glb', 'mobilier_v1.glb',
  'tex_asphalte_v1.jpg', 'tex_trottoir_v1.jpg', 'tex_bordure_v1.jpg', 'tex_salete_etage_v1.jpg', 'tex_salete_rdc_v1.jpg', 'tex_tags_v1.png', 'tex_plaques_v1.png',
  'tex_herbe_v1.jpg', 'tex_gravier_v1.jpg', 'tex_touffes_v1.png',
  'sous_sol_m1_v1.glb', 'sous_sol_m1_lumiere_v1.jpg', 'sous_sol_m2_v2.glb', 'sous_sol_m2_v3.glb', 'sous_sol_m2_lumiere_v2.jpg',
  'lib/three/build/three.module.min.js',
  'lib/three/examples/jsm/utils/BufferGeometryUtils.js', 'lib/three/examples/jsm/loaders/GLTFLoader.js',
  'lib/three/examples/jsm/geometries/RoundedBoxGeometry.js',
  'lib/fonts/archivo-latin.woff2', 'lib/fonts/archivo-latin-ext.woff2',
  'lib/mediapipe/vision_bundle.mjs', 'lib/mediapipe/wasm/vision_wasm_internal.js', 'lib/mediapipe/wasm/vision_wasm_internal.wasm',
  'lib/mediapipe/hand_landmarker.task',
];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(V).then(c => c.addAll(FILES.map(f => new Request(f, { cache: 'reload' })))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('quartier-') && k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  if (req.mode === 'navigate' || url.pathname.endsWith('/index.html') || url.pathname.endsWith('/')) {
    // page : réseau d'abord (3 s au plus), sinon la copie gardée
    e.respondWith((async () => {
      const c = await caches.open(V);
      try {
        const r = await Promise.race([fetch(req, { cache: 'no-cache' }), new Promise((_, no) => setTimeout(no, 3000))]);
        if (r.ok) c.put('index.html', r.clone());
        return r;
      } catch (err) { return (await c.match('index.html')) || (await c.match('./')) || Response.error(); }
    })());
    return;
  }
  e.respondWith(caches.match(req, { ignoreSearch: true }).then(hit => hit || fetch(req).then(r => {
    if (r.ok && r.type === 'basic') { const cp = r.clone(); caches.open(V).then(c => c.put(req, cp)); }
    return r;
  })));
});
