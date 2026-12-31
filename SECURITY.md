# Security — TerraWatch AI

## Reporting

Found a vulnerability? Open a GitHub issue on
[Ashith-1326/TerraWatch-AI](https://github.com/Ashith-1326/TerraWatch-AI)
(or contact the maintainer via GitHub) with steps to reproduce. Please don't
run load/DoS tests against the live free-tier demo — reproduce locally
(`uvicorn app.main:app`) instead.

## Auth model: intentionally public, no accounts

TerraWatch is a public demo. **There are no user accounts, passwords, API
keys or secrets in this system at all** — nothing to log into, nothing to
hash, nothing to leak. Adding a fake login would be theatre, so instead the
expensive surface (image analysis) is protected directly:

| Control | Setting |
|---|---|
| Rate limit | `/api/analyze/sample` 30/min/IP, `/api/analyze/upload` 15/min/IP (in-memory sliding window, `429` + `Retry-After`) |
| Upload size | 8 MB per image, 17 MB whole request (`413`) |
| Upload type | PNG / JPEG / WebP only — format sniffed from bytes, never trusted from filename or MIME type; filename never used as a path, uploads never written to disk |
| Decompression bombs | Header checked before decoding: max 8192 px/side, 25 megapixels, min 8×8 |
| Input bounds | `patch_area_ha` finite, 0–10,000,000; sensitivity finite 0–1; labels length-capped and control-char stripped |
| Export IDs | Server-generated 12-hex only; anything else is a 404 before DB/filename use (no path traversal, no header injection) |
| SQL | Parameterized queries everywhere; history `limit` clamped 1–100 |
| XSS | All API strings HTML-escaped in the frontend (history labels are user-supplied); CSP with no `unsafe-inline` for scripts |
| CORS | No CORS middleware — same-origin only, no wildcard, no credentials |
| Headers | CSP (Esri tiles + Swagger hosts allowlisted; Leaflet vendored locally), `nosniff`, `X-Frame-Options: DENY` + `frame-ancestors 'none'`, Referrer-Policy, Permissions-Policy, HSTS over HTTPS |
| Errors | Generic client errors; stack traces logged server-side only |
| History growth | SQLite pruned to newest 500 analyses |
| Secrets | None required. Only env var is optional `TERRAWATCH_DB` (a file path, see `.env.example`). `.env*` is gitignored |

## Known limits (honest)

- **Rate limiting is per-instance and IP-based.** Correct for the single
  free-tier instance; `X-Forwarded-For` is trusted for client identity
  behind Render's proxy and is spoofable by a direct client, which only
  weakens rate limiting (no auth decision depends on it). A multi-instance
  or paid deploy should move this to a shared store / platform WAF.
- **`style-src` keeps `'unsafe-inline'`** because Leaflet positions map
  panes via inline style attributes; removing it breaks the map. Scripts do
  not get `unsafe-inline`.
- **CDN trust:** Leaflet 1.9.4 is vendored under `static/vendor/leaflet/`
  (BSD-2-Clause, © Vladimir Agafonkin / CloudMade) — no CDN dependency for
  the app itself. Only Swagger UI (jsDelivr, for `/docs`, no SRI yet) and
  Esri tiles (`server.arcgisonline.com`) are external.
- **Public API docs** at `/docs` are intentional — the API is public and
  unauthenticated by design.
- **History is shared and ephemeral:** anyone can see recent analysis
  metadata (region, labels, hectares) via `/api/history`; it resets on
  restart. Don't put anything sensitive in upload labels.
- Uploaded images are analysed in memory and discarded; only the numeric
  result + labels are stored.

## Honest scope limits (not security, but stated everywhere)

Built-in sample patches are **synthetic** (seeded, labelled). Indices are
RGB-only Excess Green + VARI — **NDVI is not computed** (needs NIR).
Hectares/carbon are estimates from supplied patch area and a stated factor.
