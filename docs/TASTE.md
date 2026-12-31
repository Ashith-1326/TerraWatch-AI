# TerraWatch AI — Taste File

Design direction written before the redesign, per the design taste system
(Emil Kowalski spacing/motion + Apple type/hierarchy + premium-not-AI).
TerraWatch is the full-quality sample other projects get measured against.

## Direction in one line

A field observatory at dusk: deep forest green, warm cream paper type,
one amber signal colour — cartographic, editorial, specific. If the logo
were swapped it could not be a SaaS template.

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

## Motion (Emil Kowalski discipline)

- 160–300ms, `cubic-bezier(.22,1,.36,1)` ease-out; drawer uses a
  spring-like `cubic-bezier(.32,.72,0,1)`.
- Purpose only: panel entrance rise, hover nudges, press scale `.97–.985`,
  scan line while analysing. Nothing delays the user.
- `prefers-reduced-motion` respected (animations/transitions collapse).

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
