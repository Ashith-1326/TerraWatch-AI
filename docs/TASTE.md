# TerraWatch AI — Taste File

Design direction written before the redesign, per the design taste system
(Emil Kowalski spacing/motion + Apple type/hierarchy + premium-not-AI).
TerraWatch is the full-quality sample other projects get measured against.

## Direction in one line

A field observatory at dusk: deep forest green, warm cream paper type,
one amber signal colour — cartographic, editorial, specific. If the logo
were swapped it could not be a SaaS template.

## Two colours — knowing when to stop (uxui_shrut reel)

"Sometimes, the best design decision is knowing when to stop. No third
colour needed." TerraWatch obeys it literally:

- **Brand colour 1 — forest green.** **Brand colour 2 — amber.** That is
  the whole brand palette; shades of each are tints, not new colours.
- Everything else is a **cream/ink neutral**, or a **semantic data
  colour** (red = loss, green = gain) that only ever encodes data in
  overlays, alerts, legend and hotspot markers — never decoration,
  never chrome, never the logo.
- Stray hues are audited out: no default browser blue (checkbox and
  range slider are custom-styled amber/forest), no Leaflet default blue
  links/controls, no random teals/purples/greys with a colour cast.
- All hex values live in `:root` tokens in `static/style.css`
  (brand / neutral / semantic groups). If a new colour is proposed,
  the answer is stop — use a tint, a neutral, or nothing.

## Palette (colour-wheel logic)

| Token | Value | Role |
|---|---|---|
| Forest | `#0b2114` / `#102c1b` / `#173a24` | Primary surfaces — trust, canopy depth |
| Cream | `#f8f1de`, paper `#efe3c2`, muted `#d9c9a1` | Text on forest (AA+ contrast, never submerged) |
| Amber | `#f5a623` (hi `#ffb93e`) | Complementary to green on the wheel — the **one saturated CTA**, active states, brand accent. Used sparingly so it always means "act / look here" |
| Red | `#ff6b5e` text / `#e63b2e` deep | **Loss and danger only** — never decoration |
| Green | `#4ade80` | **Gain / healthy only** |
| Drawer | cream `#f8f1de` on ink-green text | Warm editorial canvas for methodology reading |

No purple/cyan gradient, no glass-card grid, no glow blobs.

## Type pairing

- **Display:** Georgia (editorial serif, human voice) — headline
  "Where did the forest go?", tight `-0.02em` tracking, hierarchy by
  size/weight/contrast, not by adding boxes.
- **Body:** system sans (`-apple-system…`) 15px / 1.55 — readable, zero
  webfont download (India bandwidth, CSP-friendly).
- **Labels/data:** ui-monospace, uppercase, letterspaced — the
  cartographer's annotation voice (coordinates, IST clock, metrics).

## Layout

- Full-screen real Esri satellite map is the hero; panels float as a
  field console (controls left, field report right, before/after stage
  bottom-centre). One focal point per panel.
- **4/8pt spacing scale** (`--s1…--s8`), optical alignment, numbered
  region index (`01–06`), hairline rules instead of heavy boxes.
- Custom topographic contour SVG art generated in-code (two summits,
  sinusoidal wobble, Haikei-style) over the map at low opacity — made
  for this brand, never hotlinked.
- Distinctive brand mark: contour rings around an amber clearing dot.

## Motion (Emil Kowalski discipline + animation-reel techniques)

Techniques named in the kategari_chinmai animation reel (GSAP, Lenis,
Vanta.js, React Bits, 3D/scroll effects), implemented **vanilla** — no CDN
libraries: CSP is `default-src 'self'`, Leaflet is vendored, and hotlinked
animation libs would break security headers, add weight on Indian
hardware/broadband, and risk supply-chain drift for effects CSS/JS do in
~100 lines. Exact reel repo list was comment-gated and is not claimed.

- **GSAP-style:** staggered entrances (brand → actions → panels → regions
  `--i` × 45ms, metrics × 50ms), spring-like
  `cubic-bezier(.34,1.4,.4,1)` for hover lifts, timing tokens
  `--t-fast/med/slow` (160/240/340ms), scan-line on an eased 1.1s cycle.
- **Lenis-style:** smooth panel/drawer scrolling (`scroll-behavior:smooth`,
  momentum, overscroll containment, thin custom scrollbars). No scroll
  hijacking — this is a data console, not a landing page.
- **Vanta-style background:** topographic contour layer parallaxes subtly
  against the pointer (transform-only, rAF-throttled, 700ms ease). No
  WebGL. Off on touch, small screens and reduced-motion.
- **React Bits micro-interactions:** animated number counters on the field
  report (750ms ease-out, en-IN formatting), region-card hover lift/glow,
  metric lift, hotspot-row slide + amber inset, press feedback everywhere.
- **Scroll animations:** IntersectionObserver reveals alerts/hotspot rows
  as they enter the results panel (staggered 40ms).
- **3D effect:** stage card perspective tilt following the pointer,
  max ±2°, transform-only.
- `prefers-reduced-motion` fully respected: animations/transitions
  collapse, counters jump to final values, parallax/tilt/reveals disabled,
  smooth scrolling off. Nothing delays the user; contrast unchanged.

## Components & icons

- Custom inline SVG icons (play, upload, download, clock, book, alert,
  close) — **no emoji as UI icons**, anywhere.
- Real controls: region list, timeline scrubber, sensitivity slider,
  before/after divider, severity table that flies the map to hotspots.

## Copy voice

Specific and honest, never filler: "Where did the forest go?",
"Nothing is kept — the pair is analysed and discarded.",
synthetic samples labelled synthetic in the first paragraph.
No invented social proof, ratings or user counts — ever.

## Avoid list

Purple gradient · glassmorphism clone · emoji icons · generic
"Empower your workflow" copy · stock/AI filler imagery · same theme as
the last project · low-contrast themed text · busy decoration ·
bottom tag/footer strips.

## Observatory redesign (2027-01-01, after Ashith's live verdict: "trash, simple")

He was right about perception: the synthetic patch sat centre-stage like
cartoon green with red blobs, the real satellite map was buried behind
opaque panels, and huge dark empty space surrounded everything. Fix:

- **The real Esri satellite map is the hero** — full-screen, colour-graded
  tiles, edge vignette only. Glass panels (blur + saturate) frame it left
  and right; the centre of the screen is living imagery, not empty dark.
- **Hotspots live on the real map**: dashed amber analysis footprint,
  glowing red/amber bbox polygons, pulsing severity rings with rank
  numbers. Tapping a hotspot row flies the map there and opens its popup.
  Positions are approximate around the region centre — stated in popups.
- **Before/after is a drawer, not the stage**: bottom-centre comparison
  card, 16/10 crop, drag-handle divider, SYNTHETIC SAMPLE tag on the image.
  Synthetic patches are texture-graded for display only (seeded multi-scale
  value noise + grain + deep-canopy colour grade, canvas, deterministic so
  before/after share terrain shading); analysis runs on raw pixels and the
  UI says so. Uploads get the same display grade, no synthetic tag.
- **Live stats strip** bottom-centre: forest lost, hotspots, carbon,
  vegetation — the answer at a glance over the map.
- Region picker is a compact 2-col card mosaic; upload pair collapses into
  a dashed disclosure box; map badge names the real imagery + coordinates.
- Motion: scan sweep across the real map while analysing, pulsing rings,
  staggered entrances, animated counters, spring hovers, smooth panel
  scroll. Reduced-motion collapses all of it.
- Bug caught in QA: `region.zoom` is absent from the analysis payload —
  `Math.max(undefined, 12)` made zoom NaN and Leaflet threw "infinite
  tiles", blanking the map. Zoom is now a literal. Screenshot QA must
  confirm tiles actually painted (sandbox Chrome needs tile interception;
  the egress proxy's auth is unsupported by Chrome's proxy flag).

## Polish pass — design workflow patterns (2027-01-01)
Reel workflow applied (inspiration → patterns → ready components → workflow;
exact resource list comment-gated/unverified, principles only). Audit vs
map-first GIS + Linear/Vercel panel patterns. Clear wins shipped:
skeleton metric cards on first paint + shimmer while analysing (aria-busy),
panel collapse to full map (button + `H`), keyboard shortcuts (`R` run,
`1–6` regions, `M` method, `Esc` close; ignored while typing), shortcut
hint chips + `<kbd>` in Run button, CSS tooltips on method/exports/overlay,
styled empty states (alerts/hotspots/history), hotspot rows keyboard-focusable
(Enter/Space flies map), refined amber focus ring with dark halo.
Two-colour forest+amber kept; no CDN; CSP/reduced-motion intact
(shimmer/spin disabled under reduced-motion).
