# رادار ترند — frontend (React + TypeScript)

The product UI, rebuilt as a React app that ships as a static bundle to Vercel.
It reads one frozen digest snapshot from `public/data/` (no server), so the same
build works on any static host.

## Run

```bash
npm install
node scripts/sync-data.mjs   # refresh public/data from the pipeline (Pages JSON)
npm run dev                  # http://localhost:5173
```

## Gates (all must pass before a deploy)

```bash
npm run typecheck   # tsc --noEmit
npm run lint        # eslint, flat config, @typescript-eslint + react-hooks
npm run test        # vitest + testing-library, 35 tests
npm run build       # tsc --noEmit && vite build -> dist/
```

## Deploy

`dist/` is a pure static folder; Vercel needs no build step. `public/vercel.json`
lands at the deployment root and carries the security headers, the immutable
cache rule for `/assets/*` and a 5-minute cache for `/data/*`.

Production: <https://trendpilot-eight.vercel.app/>

## Layout

- `src/lib/` — pure logic: types, formatting, digest joins, prompt building, model calls, storage.
- `src/state/store.tsx` — one load, one context: digest, content, health, counts, route, theme, draft.
- `src/components/` — one file per tab (Today, Ideas, Feeds, Studio, Settings) plus Dock and the source sheet.
- `src/styles/app.css` — the original design system, reused unchanged.
- `src/styles/touch.css` — the 44px minimum-target overrides (added for the phone build).
- `public/report.html` — the single audit report page, copied from `trendpilot/api/web/report.html` and relinked to this host.

`public/data/` is generated, not source: `scripts/sync-data.mjs` rewrites it and
`.gitignore` keeps it out of the repository.
