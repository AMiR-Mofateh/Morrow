# Morrow brand guide

<p align="center"><img src="../branding/png/symbol-512.png" width="300" alt="The Morrow mark"></p>

## The mark: *Morning Star*

Before every sunrise, the morning star appears low in the sky — the herald of tomorrow. *Morrow* means
tomorrow, and the mark tells that exact moment with three elements and no lettering:

| Element | Meaning |
|---|---|
| **A silver crescent**, lit from one side, its tips fading into the night | today, coming to an end |
| **A luminous four-point star** at the centre of *tomorrow's circle* — the circle whose edge carves the crescent | tomorrow, arriving |
| **A thin streak of light** that starts exactly at today's edge and runs forward through the star | the horizon of the new day; momentum |

The crescent is tilted 15°, like a real evening moon, so the mark feels alive rather than static. The streak
never starts in empty space — tomorrow's light grows out of what you finished today. That is Morrow's whole
idea in one image: *plan today, shape tomorrow*.

### How it was chosen

The first identity (a lowercase *m* built from two arches) was retired as not distinctive enough
(`branding/concepts/retired-two-arches/`). The new direction started from a night-sky reference — crescent,
blue star, light streak — and was explored in three rounds:

1. **Directions** (`sheet_v3.png`): morning star, diamond ring, rising star, horizon bowl, eclipse light, flat.
   Star-beside-crescent and crescent-as-bowl arrangements were rejected because they read as flag or religious
   symbols; the eclipse version lost its star at small sizes.
2. **Refinement** (`sheet_v4.png`): crescent weight, star size, four candidate blues, an ambient "night sky"
   behind the tile, streak length.
3. **Details** (`sheet_v5.png`): the 15° tilt (kept), rim light on the crescent (kept), a glint where the
   streak leaves the crescent (rejected — it read as a smudge).

### Construction

Defined once in [`morrow/ui/brand.py`](../morrow/ui/brand.py) on a unit square:

- Today's circle: centre (0.43, 0.50), radius 0.30. Tomorrow's circle: offset 0.14·r along the 15° axis,
  radius 0.915·r. The crescent is their difference, computed with exact arc intersections.
- The star: centre of tomorrow's circle; half-width 0.085, half-height 0.12; concave arms (pinch 0.17).
- The streak: from tomorrow's circle's left edge to x = 0.95, tapering lens shape, gradient fading forward.
- **Small sizes (≤ 40 px):** a simplified mark — a fuller solid crescent and a larger crisp star, no glow or
  streak — so the taskbar and tray icons stay legible.

Every asset (SVG with real gradients, PNG, ICO, installer art, banner and the logo inside the app) is generated
from that code by `python branding\build_brand.py`.

## Colour

| Role | Value | |
|---|---|---|
| **Ion** — the Morrow blue | `#4C9EFF` | luminous azure: the star, progress, focus, active states |
| Ion highlight | `#DCEBFF` → white core | the star's glow and the streak's brightest point |
| Ion depth (fills) | `#3F87FF` → `#2663E8` gradient | primary buttons: subtle gloss, white text ≥ 4.5 : 1 at the base |
| Silver | `#E6EBF3` → `#AEB8C8` → `#626C7E` | the crescent (brushed metal, lit from one side) |
| Night ink | `#07080B` | icon tile, installer panel |
| App background / panels | `#08080A` · `#0C0C0F` · `#111115` | |
| Graphite text | `#ECEEF3` · `#A2A5B0` · `#6B6E7A` | |
| Signals | `#F0B132` amber · `#FF5F57` red | due soon / overdue, destructive |

Accent alternatives in Settings stay within the same family: Cobalt `#5A78FF`, Glacier `#5CB8FF`,
Indigo `#8080FF`.

Gloss is used sparingly: the star's light, a two-stop gradient on primary buttons and chart bars. Everything
else stays flat.

## The name

The logo is the symbol alone. Where the product name must appear next to it (sidebar, onboarding, About,
installer, banner), it is set in **wide-spaced light capitals** — `M O R R O W` — in cool grey `#8E97AA`,
tracking 0.42 em. The name never goes inside the mark.

## Assets

| File | Use |
|---|---|
| `branding/svg/morrow-app-icon.svg` | App icon (mark on the night tile), vector |
| `branding/svg/morrow-symbol.svg` | The mark on transparent background, with glow |
| `branding/svg/morrow-symbol-flat.svg` | Flat two-tone version (favicons, print, small reproduction) |
| `branding/svg/morrow-symbol-mono.svg` | Single-colour white version |
| `branding/png/app-icon-{16…1024}.png` | App icon rasters (simplified mark at 16–40 px) |
| `branding/png/symbol-{256…2048}.png` | The mark, transparent |
| `branding/png/hero-{1x,2x}.png` | Mark with the spaced name below (README / presentations) |
| `branding/morrow.ico` | Windows icon (16–256 px) |
| `branding/installer/*.png` | Installer wizard art for every DPI |
| `branding/social-preview.png` | 1280 × 640 repository / social banner |

### Usage

- Always on dark backgrounds (night ink or darker). On light surfaces use the flat or mono version inside a dark
  tile.
- Keep clear space around the mark of at least the star's height.
- Don't recolour the crescent blue or the star silver, rotate the mark, add extra stars, or put text inside it.
