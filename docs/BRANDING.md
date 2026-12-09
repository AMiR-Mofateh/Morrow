# Morrow brand guide

<p align="center"><img src="../branding/png/app-icon-256.png" width="128" alt="Morrow app icon"></p>

## The mark: *Two days*

Morrow's symbol is a lowercase **m** built from two arches.

- The first arch is **today** — white, complete.
- The second arch is **tomorrow** — electric blue, in front, already taking shape.
- Between them sits a thin dark cut, the **midnight seam**: the moment one day becomes the next. It also makes
  tomorrow's arch read as *in front of* today's, giving the flat mark depth.

The idea is the product in one shape: what you finish today carries straight into tomorrow. The same arches
read as continuity and rhythm (a wave), and as the letter that starts the name — so the symbol works on its
own, without the wordmark.

### How it was chosen

Seven directions were drawn and tested at 16–256 px (`branding/concepts/sheet_v1.png`): the two-arch *m*,
a stepped *m*, an "in-progress" arch with a dot, an eclipse, a threshold arch, a flowing stroke and a broken
ring. Eclipses, rings and loading-spinner shapes were rejected as clichés; the "in-progress" variant read as
"Mr."; the flowing stroke fell apart at small sizes. The two-arch *m* was refined in a second round
(`branding/concepts/sheet_v2.png`) — seam width, slanted terminals, squarer shoulders, overlap and weight —
and the seam variant with round shoulders and flat terminals was kept.

### Construction

The geometry is defined once, analytically, in [`morrow/ui/brand.py`](../morrow/ui/brand.py): flat-capped
monoline arches (stroke 11.5 % of the canvas, arch radius 14.8 %), with the seam computed as the exact
intersection of today's arch with tomorrow's arch dilated by 2.2 %. Every asset — SVG, PNG, ICO, installer art and
the logo drawn inside the app — is generated from that code, so they can never drift apart. At 16–48 px the
stems and baseline snap to the pixel grid, which keeps the icon sharp in the taskbar.

### Wordmark

`morrow` is set in custom monoline lettering drawn from the same parts: the **m** is the symbol, **o** a ring,
**r** a stem and shoulder, and **w** the *m* turned upside down — the name begins with today/tomorrow and ends
with its mirror.

## Colour

| Role | Hex | |
|---|---|---|
| Electric blue (accent, tomorrow) | `#2F62FF` | primary actions, progress, focus |
| Paper white (today, text) | `#ECEEF3` | primary text, today's arch |
| Ink | `#0B0B0E` | icon tile |
| App background | `#08080A` | |
| Sidebar / panels | `#0C0C0F` | |
| Surfaces | `#111115` · `#16161B` · `#1D1D23` | cards, inputs, hover |
| Graphite text | `#A2A5B0` · `#6B6E7A` · `#464954` | secondary, tertiary, disabled |
| Signals | `#F0B132` amber · `#FF5F57` red | due soon / overdue, destructive |

Accent alternatives offered in Settings (all in the blue family): Cobalt `#3D5AFE`, Azure `#2B8CFF`,
Indigo `#6366F1`.

## Typography

Segoe UI (Windows' system face) for interface text: true Semibold weights for titles, Light with tabular
figures for the focus timer, small tracked capitals for section labels.

## Assets

| File | Use |
|---|---|
| `branding/svg/morrow-symbol.svg` (+ `-light`, `-mono`) | Symbol, vector |
| `branding/svg/morrow-app-icon.svg` | App icon (symbol on ink tile) |
| `branding/svg/morrow-wordmark.svg` (+ `-light`) | Wordmark |
| `branding/png/app-icon-{16…1024}.png` | App icon rasters |
| `branding/png/symbol-{256…2048}.png` | Symbol rasters (transparent) |
| `branding/png/wordmark-*.png`, `lockup-*.png` | Wordmark and icon + wordmark lockup |
| `branding/morrow.ico` | Windows icon (16–256 px; hinted small sizes) |
| `branding/installer/*.png` | Installer wizard art for every DPI |
| `branding/social-preview.png` | 1280 × 640 repository / social banner |

Regenerate everything with `python branding\build_brand.py`.

### Usage

- On dark backgrounds use the white + blue versions; on light backgrounds use `-light` (ink + blue).
- Keep clear space of at least one stroke width around the symbol; don't recolour today's and tomorrow's
  arches with the same colour except in the single-colour `-mono` version.
- Don't remove or widen the seam, add effects (glows, gradients, shadows) or rotate the mark.
