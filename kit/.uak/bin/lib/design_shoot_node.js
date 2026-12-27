// The kit can live inside either a CommonJS or an ES module project.
// Resolve Playwright as the project would, independently of where this script lives.
(async function main() {
  const fs = await import('node:fs');
  const path = await import('node:path');
  const {createRequire} = await import('node:module');
  const [project, config, html, out] = process.argv.slice(2);
  const fromProject = createRequire(path.resolve(project, 'package.json'));
  let entry;
  for (const name of ['playwright', '@playwright/test', 'playwright-core']) {
    try {
      entry = fromProject.resolve(name);
      break;
    } catch (err) {
      if (!['MODULE_NOT_FOUND', 'ERR_PACKAGE_PATH_NOT_EXPORTED'].includes(err.code)) throw err;
    }
  }
  if (!entry) {
    process.exitCode = 1;
    return;
  }
  if (config === '--probe') return;  // Resolution alone, without loading the project's code.

  const {chromium} = fromProject(entry);
  const http = await import('node:http');
  const vm = await import('node:vm');
  const probes = JSON.parse(fs.readFileSync(config, 'utf8'));
  // Node Playwright serializes functions, whereas it evaluates a string as an expression.
  // These are the kit's three functions, passed by design_round.py outside the served folder.
  const {MEDIA, QA, MASS} = Object.fromEntries(Object.entries(probes).map(
    ([name, source]) => [name, vm.runInNewContext('(' + source + ')')]));
  const root = fs.realpathSync(path.dirname(path.dirname(html)));
  // Resolve both ends before taking the relative path: the round itself can be a symlink.
  function inRound(file) {
    const rel = path.relative(root, file);
    return path.isAbsolute(rel) || rel.split(path.sep)[0] === '..' ? null : rel;
  }
  const pagePath = inRound(fs.realpathSync(html));
  if (!pagePath) throw new Error('The variant HTML is outside the round');
  const mime = {'.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript',
    '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml', '.woff2': 'font/woff2',
    '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.wasm': 'application/wasm',
    '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
    '.avif': 'image/avif', '.mp4': 'video/mp4', '.webm': 'video/webm', '.mp3': 'audio/mpeg'};
  // Canvas and fetch need an HTTP origin. Serve only regular files in the round, including
  // byte ranges for video seeking. Bind to loopback and let the system choose a free port.
  const server = http.createServer((req, res) => {
    const fail = code => res.writeHead(code).end();
    if (req.method !== 'GET' && req.method !== 'HEAD') return fail(405);
    try {
      const name = decodeURIComponent(new URL(req.url, 'http://127.0.0.1').pathname);
      const file = fs.realpathSync(path.join(root, name));
      if (!inRound(file)) return fail(404);
      const stat = fs.statSync(file);
      if (!stat.isFile()) return fail(404);
      const size = stat.size;
      let start = 0, end = size - 1;
      const range = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range || '');
      if (range) {
        start = range[1] ? Number(range[1]) : Math.max(0, size - Number(range[2]));
        if (range[1] && range[2]) end = Math.min(end, Number(range[2]));
        if (start > end) {
          res.setHeader('Content-Range', 'bytes */' + size);
          return fail(416);
        }
        res.setHeader('Content-Range', 'bytes ' + start + '-' + end + '/' + size);
      }
      res.writeHead(range ? 206 : 200, {'Accept-Ranges': 'bytes', 'Content-Length': end - start + 1,
        'Content-Type': mime[path.extname(file).toLowerCase()] || 'application/octet-stream'});
      if (req.method === 'HEAD' || !size) return res.end();
      const stream = fs.createReadStream(file, {start, end});
      stream.on('error', () => res.destroy());
      res.on('close', () => stream.destroy());
      stream.pipe(res);
    } catch {
      fail(404);
    }
  });

  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const report = {};
  try {
    const url = 'http://127.0.0.1:' + server.address().port + '/' +
      pagePath.split(path.sep).map(encodeURIComponent).join('/');
    const browser = await chromium.launch({args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
    try {
      for (const [width, height] of [[1920, 1080], [1280, 720], [390, 844]]) {
        const scale = width < 500 ? 2 : 1;
        const page = await browser.newPage({viewport: {width, height}, deviceScaleFactor: scale});
        const errors = [];
        page.on('pageerror', err => errors.push(err.message || String(err)));
        // A page that polls never reaches networkidle. As the Python capture does, note it and go on.
        let late = false;
        const response = await page.goto(url, {waitUntil: 'networkidle', timeout: 60000}).catch(err => {
          late = true;
          errors.push('load: ' + String(err.message || err).slice(0, 120));
        });
        // Navigation can resolve normally on a 404. Never save that page as a successful variant.
        if (!response && !late) throw new Error('No HTTP response for the variant');
        if (response && !response.ok()) throw new Error('HTTP ' + response.status() + ' loading the variant');
        await page.waitForTimeout(3200);
        for (const fullPage of [false, true]) {
          await page.evaluate(MEDIA);
          const label = String(width) + (fullPage ? '-full' : '');
          const scroll = Number(await page.evaluate(() => document.documentElement.scrollHeight)) || height;
          const seconds = fullPage ? Math.max(90, Math.floor(scroll * scale / 100)) : 60;
          try {
            await page.screenshot({path: path.join(out, label + '.png'), fullPage, timeout: seconds * 1000});
          } catch (err) {
            const why = String(err).includes('Timeout') ?
              'timed out after ' + seconds + ' s: the page keeps repainting; pause loops off screen' :
              'failed: ' + String(err.message).slice(0, 120);
            console.log('SHOOT_TIMEOUT ' + label + ' ' + why);
            if (!report.timeouts) report.timeouts = [];
            report.timeouts.push(label + ' ' + why);
          }
        }
        let qa = {};
        try {
          qa = await page.evaluate(QA) || {};
          const rects = qa.textRects || [];
          delete qa.textRects;
          const png = path.join(out, '1920.png');
          if (width === 1920 && qa.sig && fs.existsSync(png)) {
            Object.assign(qa.sig, await page.evaluate(MASS, {
              png: fs.readFileSync(png).toString('base64'), rects, w: width, h: height}));
          }
        } catch (err) {
          console.log('QA not measured at ' + width + ': ' + String(err.message).slice(0, 120));
        }
        report[width] = {...qa, errors: errors.length, first: (errors[0] || '').slice(0, 160)};
        await page.close();
      }
    } finally {
      await browser.close();
    }
  } finally {
    server.close();
    if (server.closeAllConnections) server.closeAllConnections();
  }
  fs.writeFileSync(path.join(out, 'qa.json'), JSON.stringify(report, null, 2));
})().catch(err => {
  console.error(err.message || String(err));
  process.exitCode = 1;
});
