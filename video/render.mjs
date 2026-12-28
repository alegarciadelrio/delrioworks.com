// Renders clients.html to MP4. Needs ffmpeg and a Chromium binary; no npm packages.
//   node video/render.mjs [en|es ...]            -> video/out/delrioworks-clients-<lang>.mp4 + poster
//   node video/render.mjs en --stills 1,5,10     -> PNG stills at those seconds, for checking
// For another video, add <name>.html and pass --video <name>.
// Set CHROME to the browser path if it isn't found automatically.
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { readFile, mkdir, mkdtemp, rm, writeFile, glob } from 'node:fs/promises';
import { homedir, tmpdir } from 'node:os';
import { join, extname, normalize } from 'node:path';

const WORKERS = 8, ROOT = join(import.meta.dirname, '..'), OUT = join(import.meta.dirname, 'out');
const args = process.argv.slice(2);
const si = args.indexOf('--stills');
const stills = si >= 0 ? args.splice(si, 2)[1].split(',').map(Number) : null;
const vi = args.indexOf('--video');
const video = vi >= 0 ? args.splice(vi, 2)[1] : 'clients';
const langs = args.length ? args : ['en', 'es'];
await mkdir(OUT, { recursive: true });

const types = { '.html': 'text/html', '.json': 'application/json', '.woff2': 'font/woff2' };
const server = createServer(async (req, res) => {
  try {
    const path = normalize(new URL(req.url, 'http://x').pathname);
    const body = await readFile(join(ROOT, path));
    res.writeHead(200, { 'content-type': types[extname(path)] ?? 'application/octet-stream' }).end(body);
  } catch { res.writeHead(404).end(); }
}).listen(0, '127.0.0.1');
await new Promise(r => server.once('listening', r));

async function findChrome() {
  if (process.env.CHROME) return process.env.CHROME;
  for await (const f of glob(join(homedir(), '.cache/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell'))) return f;
  throw new Error('No Chromium found; set CHROME=/path/to/chrome');
}
const chromePath = await findChrome(), browsers = [];
async function launch() {
  const profile = await mkdtemp(join(tmpdir(), 'dw-video-'));
  const chrome = spawn(chromePath, ['--headless', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--hide-scrollbars', '--force-color-profile=srgb', 'about:blank']);
  browsers.push({ chrome, profile });
  return new Promise((ok, fail) => {
    let log = '';
    chrome.stderr.on('data', d => { log += d; const m = log.match(/ws:\/\/[^:]+:(\d+)/); if (m) ok(m[1]); });
    chrome.once('exit', () => fail(new Error('Chromium exited: ' + log)));
  });
}

async function openPage(lang) {
  const port = await launch();
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  let id = 0; const waiting = new Map(); let loaded; const load = new Promise(r => loaded = r);
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.method === 'Page.loadEventFired') loaded();
    if (m.method === 'Runtime.consoleAPICalled') console.log('page:', ...m.params.args.map(a => a.value));
    if (m.id) { const [ok, fail] = waiting.get(m.id); waiting.delete(m.id); m.error ? fail(new Error(m.error.message)) : ok(m.result); }
  };
  const send = (method, params = {}) => new Promise((ok, fail) => { waiting.set(++id, [ok, fail]); ws.send(JSON.stringify({ id, method, params })); });
  const run = async expression => {
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value;
  };
  await send('Page.enable'); await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/video/${video}.html?lang=${lang}` });
  await load;
  const duration = await run('window.ready'), fps = await run('window.FPS');
  // PNG, not JPEG: JPEG frames leave visible colour bands in the background gradient.
  const shot = async t => {
    await run(`render(${t})`);
    const r = await send('Page.captureScreenshot', { format: 'png', optimizeForSpeed: true });
    return Buffer.from(r.data, 'base64');
  };
  return { duration, fps, shot };
}

try {
  await Promise.all(langs.map(async lang => {
    const name = join(OUT, `delrioworks-${video}-${lang}`);
    if (stills) {
      const page = await openPage(lang);
      for (const t of stills) await writeFile(`${name}-${t.toFixed(2).padStart(6, '0')}.png`, await page.shot(t));
      return;
    }
    // Each worker renders its own stretch of the video; the stretches are then joined without re-encoding.
    const count = Math.max(1, Math.floor(WORKERS / langs.length));
    const parts = await Promise.all(Array.from({ length: count }, async (_, w) => {
      const page = await openPage(lang), total = Math.round(page.duration * page.fps), file = `${name}.part${w}.mp4`;
      const from = Math.round(total * w / count), to = Math.round(total * (w + 1) / count);
      const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-c:v', 'png', '-framerate', page.fps, '-i', '-',
        '-vf', 'scale=out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=yuv420p', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-threads', '2',
        '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', file], { stdio: ['pipe', 'inherit', 'inherit'] });
      const done = new Promise((ok, fail) => ff.once('exit', c => c ? fail(new Error('ffmpeg exited with ' + c)) : ok()));
      for (let f = from; f < to; f++) if (!ff.stdin.write(await page.shot(f / page.fps))) await new Promise(r => ff.stdin.once('drain', r));
      ff.stdin.end(); await done;
      if (w === count - 1) await writeFile(`${name}-poster.png`, await page.shot(page.duration));
      return file;
    }));
    await writeFile(`${name}.parts.txt`, parts.map(f => `file '${f}'`).join('\n'));
    const joiner = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', `${name}.parts.txt`, '-c', 'copy', '-movflags', '+faststart', `${name}.mp4`], { stdio: 'inherit' });
    await new Promise((ok, fail) => joiner.once('exit', c => c ? fail(new Error('joining failed')) : ok()));
    for (const f of [...parts, `${name}.parts.txt`]) await rm(f);
    console.log(`${name}.mp4`);
  }));
} finally {
  for (const { chrome, profile } of browsers) {
    chrome.removeAllListeners('exit');
    if (chrome.exitCode === null) { const gone = new Promise(r => chrome.once('exit', r)); chrome.kill(); await gone; }
    await rm(profile, { recursive: true, force: true, maxRetries: 5 });
  }
  server.close();
}
