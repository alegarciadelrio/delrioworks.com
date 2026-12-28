# delrioworks.com

Company website for DelrioWorks SAS, in English (`/`) and Spanish (`/es/`).

## How it's built

The site is one page template plus one text file per language:

| Path | What it is |
| --- | --- |
| `src/index.html` | Page template. Text is written as `{{key}}` placeholders. |
| `src/i18n/en.json`, `src/i18n/es.json` | The text for each language, under the same keys. |
| `src/css`, `src/js`, `src/images`, `src/fonts` | Assets, shared by both languages. |
| `src/videos` | The home page video and its preview image, one per language. Made with `video/`. |
| `build.mjs` | Generates `dist/` from `src/`. Node only, no dependencies. |

```sh
node build.mjs        # writes dist/index.html, dist/es/index.html and dist/sitemap.xml
```

Open `dist/index.html` in a browser to preview. `dist/` is not committed.

The build fails if a placeholder has no text, or if `en.json` and `es.json` don't have
exactly the same keys, so a missing translation never gets deployed.

### Editing text

- Change a sentence: edit it in `src/i18n/en.json` and/or `src/i18n/es.json`.
- Add new text: put `{{new_key}}` in `src/index.html` and add `new_key` to **both** JSON files.
- Values are plain text (the build escapes `&`, `<`, `>` and quotes), so don't put HTML in them.

## Deploy

Every push to `main` runs `.github/workflows/deploy.yml`: it builds the site, syncs `dist/`
to S3 and invalidates CloudFront.

The Spanish page is linked as `/es/index.html` because CloudFront only serves
`index.html` automatically at the site root.
