// Exporte la géométrie proche du quartier (near.glb) pour le baking Blender.
// Usage : node exporter.js http://localhost:8123/index.html near.glb   (nécessite le paquet npm « playwright » et un Chromium)
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path');
const [page, out] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const p = await b.newPage();
  p.on('pageerror', e => console.error(e.message));
  await p.goto(/^https?:/.test(page) ? page : 'file://' + path.resolve(page));   // par un serveur local (http://…) pour que les textures se chargent
  await p.waitForFunction(() => window.quartier && window.quartier.exportNear, null, { timeout: 60000 });
  const b64 = await p.evaluate(() => window.quartier.exportNear());
  fs.writeFileSync(out, Buffer.from(b64, 'base64'));
  console.log(out, fs.statSync(out).size, 'octets');
  await b.close();
})();
