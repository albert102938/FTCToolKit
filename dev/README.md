# Development

How the tools work inside, and how to test and build them. This folder
holds the tests ([`tests`](tests)) and the build script, picture makers and
debugging helpers ([`tools`](tools)). For using the tools, see the
[README](../README.md).

Repository layout:

| Folder | What it is |
|---|---|
| `src/AutoPocket/` | The Auto Pocket add-in; the geometry engine is in `src/AutoPocket/pocketing` (plain Python, no Fusion needed) |
| `src/FTCGears/`, `FTCPulleys/`, `FTCBelts/`, `FTCSprockets/`, `FTCChains/` | The five generator add-ins |
| `src/FTCSpacers/` | The spacer generator |
| `src/FTCStandoffs/` | The standoff generator |
| `src/FTCScrews/` | The Screw Tool |
| `src/FTCExport/` | Export: many plates to DXF files (`dxf.py`, `nesting.py`) or parts to STL / 3MF (`print3d.py`); `FTCExport.py` is the dialog |
| `src/FTCPartImport/` | Part Import: a vendor part's STEP model from its link or SKU (`partfetch.py` finds and downloads it, without Fusion) |
| `src/FTCBuyList/` | Buy List: the parts to order (`buylist.py` counts them by SKU and writes the Excel or CSV file, without Fusion; the build gives it a copy of `partfetch.py`) |
| `src/ftccad/` | Geometry and Fusion helpers shared by the generators and Export |
| `src/FTCToolkit/` | The toolkit: `FTCToolkit.py` makes the FTC ToolKit panel |
| `dev/tests/` | Tests, runnable without Fusion |
| `dev/tools/` | The build script, picture and icon makers, debugging helpers |
| `docs/` | The user guide; `docs/img` is drawn by `dev/tools/make_docs_images.py` |
| `downloads/` | The toolkit ZIP; `downloads/single-tools/` has each tool's own ZIP. Made by `dev/tools/build.py` |

Every file is kept once, in `src/`. Fusion loads each add-in from one
folder, so `dev/tools/build.py` puts together what each one needs in
`build/` (not committed): each generator gets its own copy of `ftccad`, and
the toolkit gets every tool as a sub-folder, and each gets the `LICENSE`.
It then zips the toolkit into `downloads/` and each tool into `downloads/single-tools/`. To try a change in Fusion, run the build and add the folder
from `build/` (for example `build/FTCToolkit`) in the Add-Ins dialog.

Requirements for the tests and tools:

```bash
pip install matplotlib pillow pytest
```

Commands are run from the repository's top folder. After a change, redraw
what it affects, then build:

```bash
python dev/tools/make_ftc_icons.py
```

```bash
python dev/tools/make_toolclips.py
```

```bash
python dev/tools/make_toolkit.py
```

```bash
python dev/tools/make_docs_images.py
```

```bash
python dev/tools/build.py
```

The first two draw every tool's toolbar icon and tooltip picture, the third
the toolkit's own icon and tooltip (made from the tools' icons), the fourth
the pictures of the user guide.

## Auto Pocket: how it works

All the geometry is pure Python in [`src/AutoPocket/pocketing`](../src/AutoPocket/pocketing).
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
python dev/tests/test_engine.py
```

```bash
python dev/tests/test_bridge_mock.py
```

```bash
python dev/tools/render_preview.py rail
```

* `dev/tests/test_engine.py` runs every style, plus a random sweep of settings, on
  sample plates. It checks rib width, border, hole ring, closed loops and that
  every pocket lies inside the plate.
* `dev/tools/frame_check.py` lists, for each sample plate and style, the places
  where the edge frame is wider than a rib meeting it would explain, and any
  hole held by fewer than two ribs. `dev/tests/test_engine.py` runs it too.
* `dev/tools/replay.py` replays a run from Fusion exactly: every **Pocket** writes
  the plate outline, holes and settings to `AutoPocket/last_plate.json`.
  `python3 dev/tools/replay.py last_plate.json out.png` prints the pockets, the
  dropped pieces with their reasons and the frame and hole checks, and
  renders the result.
* `dev/tools/solid_check.py` (needs numpy and scipy) marks solid blocks and frame
  gaps on a rendered plate.
* `dev/tests/test_bridge_mock.py` runs the Fusion bridge against a fake `adsk` API
  and checks that every drawn pocket is a closed chain of shared sketch points.
* `dev/tools/render_preview.py` renders all styles on a sample plate to a PNG.
* `dev/tools/make_ftc_icons.py AutoPocket` regenerates the toolbar icon (a plate
  pocketed by the engine itself), `dev/tools/make_toolclips.py AutoPocket` the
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

The geometry is plain Python in `src/ftccad` and is shared by the five
add-ins:

* `gears.py`, `timing.py`, `sprockets.py`, `bores.py`: tooth and bore outlines.
* `drive.py`: belt length and centre distance, belt outline.
* `build.py`, `parts.py`, `addin.py`: the Fusion side.

Fusion loads each add-in folder on its own, so each generator needs its own
copy of `ftccad`; `dev/tools/build.py` puts one in each. Edit only
`src/ftccad`.

```bash
python dev/tests/test_ftccad.py
```

```bash
python dev/tests/test_ftc_addins_mock.py
```

```bash
python dev/tests/test_toolkit_mock.py
```

```bash
python dev/tests/test_partfetch.py
```

```bash
python dev/tests/test_buylist.py
```

```bash
python dev/tools/build.py
```

* `dev/tests/test_ftccad.py`: the involute matches the formula; gear pairs don't
  interfere; pulleys, belts, sprockets and bores are closed outlines with the
  published sizes; belt teeth sit in the pulley grooves; chain links are
  exactly one pitch, no roller runs into a tooth and the link plates of a
  layer never touch.
* `dev/tests/test_ftc_addins_mock.py`: runs every add-in against a fake `adsk`.
  Each dialog builds, reads back and validates; every sketch is closed chains
  of shared sketch points; features run in order, with both the Sweep and the
  Loft way of making helical gears.
* `dev/tools/make_ftc_icons.py` draws the toolbar icons and
  `dev/tools/make_toolclips.py` the tooltip pictures (all add-ins, Auto Pocket's
  too).
  `dev/tools/render_ftc_preview.py` draws every part on one sheet.
  `dev/tools/build.py` puts the add-ins together in `build/` and zips them
  into `downloads/` (the toolkit) and `downloads/single-tools/` (each tool).
* `dev/tests/test_partfetch.py`: Part Import's look-up, offline, on pages
  shaped like goBILDA's, REV's and AndyMark's (product, variant and search
  pages): the right STEP link and SKU are found, SKUs go straight to the
  maker's STEP files, ZIPs are unpacked, the library is used the second
  time; Offset Robotics (its sign-in too), Plex and Studica pages.
  `--live` also looks up real parts on every site.
* `dev/tests/test_buylist.py`: the Buy List's counting (through
  sub-assemblies, not inside bought parts, hidden parts left out), names
  and links, and the Excel and CSV files it writes.
* `src/FTCToolkit/FTCToolkit.py` is the FTC ToolKit panel. The build copies Auto Pocket,
  the generators, Export, Part Import and Buy List into the toolkit as sub-folders
  (without their own `.manifest`, so Fusion lists only the toolkit); `dev/tools/make_toolkit.py`
  draws the toolkit's icon and tooltip picture. The tests build the add-ins
  into a scratch folder and load them from there.
  `dev/tests/test_toolkit_mock.py` checks that the toolkit puts every tool on
  its own panel, pinned at first, and remembers the pins.
* `dev/tools/make_docs_images.py` draws the pictures in `docs/img` from the same
  geometry the tools use.
* `dev/tools/tidy_folders.py`: GitHub shows next to each folder the message of
  the last commit that changed it. Run it after committing a change: it
  makes one small commit per folder whose message isn't its description
  (the descriptions are in the script), so every folder says what it is.
* `dev/tools/step_mesh.py` and `dev/tools/step_render.py` draw a maker's real
  part from its STEP file (the gecko wheel in the Part Import picture, kept
  in `dev/tools/assets`). They need `pip install cadquery-ocp`; nothing
  else does.

<!-- folder description: Development: tests, build script and picture tools; set 2026-12-17 21:30:34 -->

## Publishing a release

The toolkit updates itself from the **latest published release** on GitHub
(not a draft or a pre-release), so for each release:

1. Set the version everywhere (`VERSION` in `src/FTCToolkit/FTCToolkit.py`
   and `"version"` in every `.manifest`), run `python3 dev/tools/build.py`
   and push to `main`.
2. Make the release with a tag that is that version: `v1.5` for `1.5.0`.
   The updater refuses a ZIP whose manifest version differs from the tag.
3. Attach `downloads/FTCToolkit.zip` (any name starting with `FTCToolkit`
   and ending in `.zip`, e.g. `FTCToolkit-v1.5.zip`). Without one, the
   updater takes `downloads/FTCToolkit.zip` from the repository at the tag.
4. The release notes are shown in the update message: start bullets with a
   **bold title**, only the titles are shown.
