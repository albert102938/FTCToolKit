# Development

How the tools work inside, and how to test and build them. For using the
tools, see the [README](README.md).

Repository layout:

| Folder | What it is |
|---|---|
| `AutoPocket/` | The Auto Pocket add-in; the geometry engine is in `AutoPocket/pocketing` (plain Python, no Fusion needed) |
| `FTCGears/`, `FTCPulleys/`, `FTCBelts/`, `FTCSprockets/`, `FTCChains/` | The five generator add-ins |
| `shared/ftccad/` | Geometry and Fusion helpers shared by the generators (copied into each by `tools/sync_shared.py`) |
| `FTCToolkit/` | The one-button toolkit: `FTCToolkit.py` is the menu, the tool folders inside are copies made by `tools/make_toolkit.py` |
| `tests/` | Tests, runnable without Fusion |
| `tools/` | Picture, icon and ZIP builders, and debugging helpers |
| `docs/` | The user guide; `docs/img` is drawn by `tools/make_docs_images.py` |
| `*.zip` | Ready-to-install add-ins, built by `tools/make_zips.py` |

Requirements for the tests and tools:

```bash
pip install matplotlib pillow pytest
```

To rebuild everything after a change (icons, tooltip pictures, toolkit copies,
ZIPs, guide pictures):

```bash
python tools/make_ftc_icons.py
```

```bash
python tools/make_toolclips.py
```

```bash
python tools/make_zips.py
```

```bash
python tools/make_docs_images.py
```

## Auto Pocket: how it works

All the geometry is pure Python in [`AutoPocket/pocketing`](AutoPocket/pocketing).
It doesn't use Fusion, so it can be tested and previewed anywhere.

1. The edges of the face are read directly from the solid (no sketch yet) and
   chained into loops: the outer loop is the outline, and the others are holes.
2. Keep-out shapes are built: a band along the outline, a ring around each hole,
   and your keep-out regions. Arcs stay as true arcs.
3. The pattern generator lays out cells: lattice tilings warped so a rib
   junction sits on each big hole, Voronoi with Lloyd relaxation and seeds
   ringed around the holes, or a Delaunay truss through hole centres and
   outline corners.
4. Each cell is inset by half a rib and clipped against the keep-outs, using a
   small planar-arrangement boolean. If a hole would be left as an island,
   connector ribs are added. Cells that would leave solid blocks are merged
   with a neighbour and pocketed again.
5. The result is rebuilt into lines and arcs, and every corner is filleted
   tangentially. Unreachable slivers are closed off with a single tool-radius
   arc. Where a pocket has notches too small for the fillets, the pocket is
   replaced by exactly the area the end mill can reach (shrunk by the tool
   radius and grown back), instead of being left solid. Pieces too small to
   draw are removed and their neighbours stretched over them, so every
   outline stays exactly closed.
6. Only when you press **Pocket** is a sketch created. All pockets are written
   to a temporary SVG file and imported into the sketch in one call, which is
   much faster than drawing hundreds of lines and arcs one by one. Fusion's
   SVG units, mirroring and placement are measured first with two
   calibration lines and corrected, and the imported points are checked
   against the engine's. If anything doesn't match, the sketch is drawn the
   old way instead: closed loops of lines and arcs that share their end
   points, where a pocket Fusion refuses is skipped (you are told how many).
   If a cut was asked for, all pockets are extrude-cut into the selected body
   only, in one feature; if Fusion refuses it, the sketch stays and you are
   told. The time each step took, and how many closed profiles Fusion
   found in the sketch, is written to `AutoPocket/last_run.log`.

## Auto Pocket: tests and tools

```bash
pip install matplotlib pillow pytest
```

```bash
python tests/test_engine.py
```

```bash
python tests/test_bridge_mock.py
```

```bash
python tools/render_preview.py rail docs
```

* `tests/test_engine.py` runs every style, plus a random sweep of settings, on
  sample plates. It checks rib width, border, hole ring, closed loops and that
  every pocket lies inside the plate.
* `tools/frame_check.py` lists, for each sample plate and style, the places
  where the edge frame is wider than a rib meeting it would explain, and any
  hole held by fewer than two ribs. `tests/test_engine.py` runs it too.
* `tools/replay.py` replays a run from Fusion exactly: every **Pocket** writes
  the plate outline, holes and settings to `AutoPocket/last_plate.json`.
  `python3 tools/replay.py last_plate.json out.png` prints the pockets, the
  dropped pieces with their reasons and the frame and hole checks, and
  renders the result.
* `tools/solid_check.py` (needs numpy and scipy) marks solid blocks and frame
  gaps on a rendered plate.
* `tests/test_bridge_mock.py` runs the Fusion bridge against a fake `adsk` API
  and checks that every drawn pocket is a closed chain of shared sketch points.
* `tools/render_preview.py` renders all styles on a sample plate to a PNG.
* `tools/make_ftc_icons.py AutoPocket` regenerates the toolbar icon (a plate
  pocketed by the engine itself), `tools/make_toolclips.py AutoPocket` the
  tooltip picture.

## Gears: how the teeth are made

The teeth are generated the way a real gear cutter makes them: a standard rack
(straight flanks at the pressure angle, rounded tip) rolls around the pitch
circle, and the tooth is whatever it never touches. That gives the exact
involute (checked against the textbook formula) plus the true root fillet and
undercut. The tests turn pairs of gears through a full tooth and check that
they never overlap.

Helical gears are made with **Sweep** and a twist angle (a straight path along
the gear's axis). If your Fusion has no twist option on Sweep, the add-in
switches to a **Loft** through turned copies of the tooth outline. Herringbone
gears are two such halves swept out from the middle.

## Pulleys: groove shape

The outside diameter is N × pitch / π − 2 × pitch line offset (GT2 20T =
12.22 mm, as published). Each groove is a round bottom the size of the belt
tooth tip, two flanks that open slightly outwards and fillets onto the outside
diameter. Pitch, pitch line offset, tooth height and tip radius are the
published belt sizes. The flank angle and fillets are close approximations, so
**print one test pulley** with your belt before printing a batch.

## Sprockets: tooth form

Tooth form (ANSI B29.1), in the plane:

* Each roller seat is an arc a little larger than the roller (1.005 × roller
  + 0.003 in).
* Each flank is an arc centred on the next roller, so it runs smoothly into
  the seat.
* The tips are cut at the ANSI outside diameter, P (0.6 + cot(180°/N)).

And across the tooth (the tooth side profile): an arc of radius P on each
face that narrows the tip by 0.1 P per side (less on thin plates).

## Chains: sizes

Chain sizes used (ISO 606 / ANSI): goBILDA 8 mm steel (05B) roller 5.0 mm,
3.0 mm between the inner plates, pin 2.31 mm, plates 0.8 × 7.1 mm; goBILDA
8 mm plastic: see below; #25 3.30 / 3.18 / 2.31 mm, plates 0.76 × 5.9 mm;
and #35 5.08 / 4.77 / 3.58 mm, plates 1.27 × 9.0 mm.

goBILDA plastic chain (3309 series), from goBILDA's link drawing: every link
is the same moulded piece, 8 mm pitch, 6.5 mm tall and 9 mm wide overall.
Its **narrow end** holds a Ø5 mm roller between two 1.45 mm plates (3.1 mm
apart), with a Ø3 mm pin standing out of each plate. The plates then step
outwards in a Z-shaped **joggle** into the **wide end**, which wraps round
the next link's narrow end (0.1 mm clear of it) and takes its pins in its
Ø3 mm holes. The pins are modelled Ø2.8 mm, so they sit loose in the holes
and every link is its own body, free to turn on its neighbours. The small
fillets of the moulding are left off.

## FTC generators and the toolkit: code, tests and tools

The geometry is plain Python in `shared/ftccad` and is shared by the five
add-ins:

* `gears.py`, `timing.py`, `sprockets.py`, `bores.py`: tooth and bore outlines.
* `drive.py`: belt length and centre distance, belt outline.
* `build.py`, `parts.py`, `addin.py`: the Fusion side.

Fusion loads each add-in folder on its own, so each carries a copy of
`ftccad`. **Edit `shared/ftccad`, then run `tools/sync_shared.py`.** A test
fails if the copies differ.

```bash
python tests/test_ftccad.py
```

```bash
python tests/test_ftc_addins_mock.py
```

```bash
python tests/test_toolkit_mock.py
```

```bash
python tools/make_zips.py
```

* `tests/test_ftccad.py`: the involute matches the formula; gear pairs don't
  interfere; pulleys, belts, sprockets and bores are closed outlines with the
  published sizes; belt teeth sit in the pulley grooves; chain links are
  exactly one pitch, no roller runs into a tooth and the link plates of a
  layer never touch.
* `tests/test_ftc_addins_mock.py`: runs every add-in against a fake `adsk`.
  Each dialog builds, reads back and validates; every sketch is closed chains
  of shared sketch points; features run in order, with both the Sweep and the
  Loft way of making helical gears.
* `tools/make_ftc_icons.py` draws the toolbar icons and
  `tools/make_toolclips.py` the tooltip pictures (all add-ins, Auto Pocket's
  too).
  `tools/render_ftc_preview.py` draws `docs/ftc_tools.png`.
  `tools/make_zips.py` syncs `ftccad`, assembles the toolkit and builds every
  add-in's ZIP.
* `FTCToolkit/FTCToolkit.py` is the menu. `tools/make_toolkit.py` copies Auto
  Pocket and the five generators into `FTCToolkit/` as sub-packages and draws
  the toolkit's icon and tooltip picture; edit the tools in their own folders,
  never the copies. `tests/test_toolkit_mock.py` checks the copies are in sync,
  that the toolkit puts only its menu button in the toolbar, and that each menu
  row closes the menu and opens the right tool.
* `tools/make_docs_images.py` draws the pictures in `docs/img` from the same
  geometry the tools use.
