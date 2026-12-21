// Builds the static site into dist/: one page per language from src/index.html
// and the text in src/i18n/<lang>.json. No dependencies; run with `node build.mjs`.
import { cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import path from 'node:path';

const SITE = 'https://www.delrioworks.com/';
const SRC = 'src';
const OUT = 'dist';

// `dir` is where the page lives inside dist/. The first language is the default.
// Non-root pages link to dir/index.html explicitly because CloudFront only
// serves index.html automatically at the site root.
const LANGS = [
  { code: 'en', dir: '' },
  { code: 'es', dir: 'es' },
];

const pagePath = (lang) => (lang.dir ? `${lang.dir}/index.html` : '');
const pageUrl = (lang) => SITE + pagePath(lang);

const escapeHtml = (value) =>
  String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

const template = await readFile(path.join(SRC, 'index.html'), 'utf8');
const texts = {};
for (const lang of LANGS) {
  texts[lang.code] = JSON.parse(await readFile(path.join(SRC, 'i18n', `${lang.code}.json`), 'utf8'));
}

// Every language must define exactly the same keys as the default one.
const [defaultLang] = LANGS;
const expectedKeys = Object.keys(texts[defaultLang.code]).sort().join('\n');
for (const lang of LANGS.slice(1)) {
  const keys = Object.keys(texts[lang.code]).sort().join('\n');
  if (keys !== expectedKeys) {
    const a = new Set(Object.keys(texts[defaultLang.code]));
    const b = new Set(Object.keys(texts[lang.code]));
    const missing = [...a].filter((k) => !b.has(k));
    const extra = [...b].filter((k) => !a.has(k));
    throw new Error(`${lang.code}.json differs from ${defaultLang.code}.json — missing: [${missing}] extra: [${extra}]`);
  }
}

await rm(OUT, { recursive: true, force: true });
await cp(SRC, OUT, {
  recursive: true,
  filter: (src) => {
    const rel = path.relative(SRC, src);
    return rel !== 'index.html' && rel !== 'i18n' && !rel.startsWith(`i18n${path.sep}`);
  },
});

const urls = Object.fromEntries(LANGS.map((l) => [`url_${l.code}`, pageUrl(l)]));

for (const lang of LANGS) {
  const base = lang.dir ? '../'.repeat(lang.dir.split('/').length) : '';
  const other = LANGS.find((l) => l !== lang); // two languages: the switch goes to the other one
  const vars = {
    ...Object.fromEntries(Object.entries(texts[lang.code]).map(([k, v]) => [k, escapeHtml(v)])),
    ...urls,
    lang: lang.code,
    default_lang: defaultLang.code,
    base,
    url_self: pageUrl(lang),
    home_href: `${base}${pagePath(lang) || 'index.html'}`,
    switch_href: `${base}${pagePath(other) || 'index.html'}`,
    switch_lang: other.code,
    year: String(new Date().getFullYear()),
  };

  const missing = new Set();
  const html = template.replace(/\{\{\s*(\w+)\s*\}\}/g, (match, key) => {
    if (!(key in vars)) missing.add(key);
    return vars[key] ?? match;
  });
  if (missing.size) throw new Error(`${lang.code}: no value for {{${[...missing].join('}}, {{')}}}`);

  const outFile = path.join(OUT, lang.dir, 'index.html');
  await mkdir(path.dirname(outFile), { recursive: true });
  await writeFile(outFile, html);
  console.log(`built ${outFile}`);
}

const today = new Date().toISOString().slice(0, 10);
const alternates = LANGS.map(
  (l) => `    <xhtml:link rel="alternate" hreflang="${l.code}" href="${pageUrl(l)}"/>`,
).join('\n');
const sitemap = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
${LANGS.map((l) => `  <url>
    <loc>${pageUrl(l)}</loc>
    <lastmod>${today}</lastmod>
${alternates}
  </url>`).join('\n')}
</urlset>
`;
await writeFile(path.join(OUT, 'sitemap.xml'), sitemap);
console.log(`built ${path.join(OUT, 'sitemap.xml')}`);
