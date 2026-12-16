# Auto Pocket — automatic plate pocketing for Fusion 360

A Fusion 360 add-in that lightens flat plates in one click, made with FTC teams
in mind. Select the flat face of a plate, choose a pattern and the rib, border
and hole sizes. The add-in draws a sketch of filleted pockets and cuts them
through the plate (or to a depth you set). It works on any plate thickness and
any outline, and keeps the holes that are already in it.

**Also in this repository:** FTC gear, pulley, belt, sprocket and chain
generators, and the **FTC Toolkit** add-in, which puts Auto Pocket and all
five generators behind one button with a small menu. See
[FTC_TOOLS.md](FTC_TOOLS.md).

![Pattern styles on a drivetrain side plate](docs/preview_rail.png)
![Pattern styles on a gearbox plate](docs/preview_gearbox.png)

## Patterns

| Style | Looks like | Good for |
|---|---|---|
| **Triangles (isogrid)** | Equilateral triangle grid | Highest stiffness per weight, the classic machined look |
| **Truss (ribs connect holes)** | Triangles whose corners sit on your holes | Gearbox and bearing plates: ribs run straight from hole to hole along the load paths |
| **Voronoi (organic)** | Irregular cells, ribs radiate from holes | The organic look from the photos, with adjustable randomness, seed and smoothing |
| **Hexagons (honeycomb)** | Honeycomb | Even stiffness in every direction |
| **Pentagons (Cairo)** | Cairo pentagon tiling | Something different that is still regular |

## Design rules it enforces

* **Ribs:** neighbouring pockets are always separated by exactly the *Rib width*.
* **Edge frame:** a solid frame of *Edge frame width* runs parallel to the
  whole plate outline, including curved edges and notches, and is the same
  width everywhere: the pockets along the edge end exactly on an offset of
  the outline. Its width is set separately from the rib width, so you can
  make the frame wider than the ribs. Truss triangles on the edge are grown
  out to the outline, so holes near the edge and rounded corners don't leave
  a strip of solid between the last rib and the frame, and a truss rib that
  would meet the edge at a shallow angle (a long solid wedge) is left out.
  The frame is only wider where ribs meet it.
* **Material around holes:** every hole (round, slot or any shape) keeps a ring
  of *Material around holes*. Big holes (from the *for holes from Ø* size up,
  e.g. bearings) get a ring exactly as wide as the ribs instead.
* **Holes stay connected:** if a hole would end up floating inside a pocket,
  connector ribs are added, so no part can fall out. A hole close to the edge
  is tied to the edge frame by one short rib; others get ribs to the corners
  of their cell.
* **Every hole held from all sides:** each hole is held by at least two ribs
  (or the frame), and no side of it wider than 160° is left without one. A
  hole whose ribs all sit on one side gets an extra rib into the middle of
  the open side, so the hole sits in the middle of a rib or on a junction,
  never on the side of a rib. That rib always runs on until it meets
  material (another rib or the frame); it never ends in the middle of a
  pocket. In Truss every hole is a node.
* **No crowded truss nodes:** ribs that would leave a truss node at less
  than *Min angle between ribs* (default 35°) are left out, because the corner
  fillets of the thin pocket between them would fill the node with solid
  material. Both ends of a removed rib keep at least two ribs (a hole next
  to the edge at least one, as the frame holds it too). Also left out:
  one of two ribs leaving a node with no room for a pocket between them
  (the triangle between them is too thin for *Min pocket width*), and any
  rib that runs along the edge frame too close for a pocket between them
  over a long stretch (or goes from a hole next to the edge back to that
  same edge): it would leave only a sliver of pocket, or a band of solid,
  next to the frame. Rounded outline corners are handled: a rib only counts
  as running along the frame if it really stays close to it.
* **Pockets in notches:** where the outline turns in (a notch, a step) and
  the holes around it stand well clear of it, the ribs run from hole to hole
  across the notch and the space between them and the frame becomes a
  pocket of its own, instead of being added to the pocket next to it.
  With wider ribs there may be no room left for it (the two ribs would run
  into each other): the truss is then worked out again without that pocket,
  and the space goes to the pocket next to it.
* **No loose truss nodes:** a node inside the plate where only two ribs
  meet at an angle (not a hole, not on the edge) would fold under load. It
  gets a third rib, into the pocket on its open side, along the middle of
  the angle, to the far side of that pocket; where that would leave a pocket
  too thin or an angle under *Min angle between ribs*, the two ribs are
  taken away instead.
* **Symmetry:** when the whole part is mirror symmetric (outline and holes
  match within 0.2 mm) about one line, or two perpendicular lines like a
  rectangle with a hole in each corner, the pattern is worked out on one
  side and mirrored, in every style, so the pockets are symmetric too. A
  cell the mirror line cuts through becomes one cell with its mirror image,
  so no rib has to run along the line; the lattice is centred on the line
  (or half a cell off it, whichever removes more material). Merging cells
  and support ribs are mirrored as well. On parts that are not symmetric as
  a whole, Truss still mirrors the ribs around groups of holes that are
  (within 0.5 mm). The dialog says when a part was found symmetric. Turn it
  off with *Symmetric pattern on symmetric parts*.
* **Ribs meet in hole centres:** every hole at least *for holes from Ø* big
  (default 6 mm, so a 14 mm bearing qualifies) gets ribs that meet in its
  centre like spokes. Triangles and hexagons bend the grid locally so a rib
  junction lands exactly on each big hole. Voronoi makes the hole centre a
  junction, and Truss runs its ribs through the hole centres. Smaller bolt holes
  just get a ring of material.
* **No solid blocks:** a cell that would be cut up by the border or a hole, or
  would end up too small to machine, is merged with its neighbour. The plate
  is then all ribs, border and hole rings, with no solid areas wider than a rib
  left over. Where it is needed for that, pockets narrower than *Min pocket
  width* are still cut, down to the tool diameter (2 × corner radius). The
  only exception is the small node where several ribs and their corner
  fillets meet. You can turn this off.
* **Randomize:** the dice button picks a new random layout: a new seed, plus a
  new angle for Triangles, Hexagons and Pentagons. Press it until you like what
  you see.
* **Machinable corners:** every pocket corner is filleted with *Corner radius*,
  which should be at least your end mill radius (1/8" bit = 1.6 mm). Where the
  tool can't reach into a narrow corner, the add-in rounds it the way the tool
  would cut it.
* **No useless pockets:** pockets narrower than *Min pocket width* (or the
  tool diameter, with *No solid blocks* on), and tiny slivers, are left solid.
* **Small parts:** on a small or narrow part (e.g. a 106 x 43 mm plate or a
  20 mm strip) the chosen *Pocket size* may fit no pockets, or leave most of
  the part solid. Then smaller sizes are tried, and if one removes clearly
  more material it is used; the dialog says which size it took.

The plate material always stays in one piece. Pockets never touch each other,
the edge or a hole.

## Installing

1. Download **`AutoPocket.zip`** from this branch and unzip it. You get a folder
   named `AutoPocket` that contains `AutoPocket.py` and `AutoPocket.manifest`.
   If you download the whole repository with **Code → Download ZIP** instead,
   make sure you're on this branch, not `main`, and use the `AutoPocket` folder
   *inside* the unzipped folder.
2. In Fusion 360 open **Utilities → Add-Ins → Scripts and Add-Ins** (or press
   **Shift+S**).
3. On the **Add-Ins** tab, click the green **+** next to *My Add-Ins* and select
   the `AutoPocket` folder itself, not the folder around it.
4. Select **AutoPocket** and click **Run**. Tick **Run on Startup** to have it
   load every time.

The **Auto Pocket** button then appears in **Solid → Modify**.

If you'd rather have all the FTC tools behind one button, install
**`FTCToolkit.zip`** instead (see [FTC_TOOLS.md](FTC_TOOLS.md#installing)):
Auto Pocket is then in the toolkit's menu.

## Using it

1. Click **Solid → Modify → Auto Pocket**.
2. Select the **flat face** of the plate. You can also click the plate body; the
   add-in then uses its largest flat face.
3. Pick a **Pattern** and adjust the sizes. With *Live preview* on, the pocket
   outlines are drawn in orange on the plate as you change values. The preview
   only draws lines on screen and adds nothing to the design, so it stays fast
   even in a large assembly. The box at the bottom shows how many pockets were
   made and roughly how much of the face was removed.
4. *(Optional)* Expand **Keep-out regions** and select sketch profiles or closed
   sketch curves that must stay solid, for example where a motor or standoff
   sits or where wires pass.
5. Choose the **Operation**:
   * *Sketch only (fastest)*, the default: only the sketch is made. Drawing
     takes a few seconds; the cut is the slow part in Fusion, so you choose
     when to do it. To cut: press **E** (Extrude), drag a selection window
     just inside the plate edge so every pocket profile is selected (the
     sketch holds only pocket outlines), set **Operation** to *Cut* and
     **Extent** to *All* (or a distance), then **OK**.
   * *Sketch + cut through plate* does the cut for you.
   * *Sketch + cut to depth* for partial-depth pockets in thick plates.
6. Click **Pocket**. The sketch and the cut are grouped in the timeline as
   *Auto Pocket – <pattern>*, so you can delete them in one step and run the
   tool again.

Your last settings are remembered.

### Suggested starting values (FTC aluminium plates)

| Setting | 1/8" (3 mm) router-cut plate | Laser / waterjet |
|---|---|---|
| Pocket size | 20–30 mm | 15–25 mm |
| Rib width | 3–4 mm | 2.5–3 mm |
| Edge frame width | 4–5 mm | 3–4 mm |
| Material around holes | 3 mm (≥ hole radius on bolt holes) | 2.5–3 mm |
| Corner radius | 1.6 mm (1/8" end mill) | 1 mm |
| Min pocket width | 5 mm | 4 mm |

## How it works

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

## Development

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

## Limits

* Only the selected face's edges are used. Holes that don't reach that face,
  such as blind holes drilled from the other side, aren't seen. Add them as
  keep-out regions.
* Edges drawn as splines (common in parts imported from DXF or other CAD
  programs) are converted back into lines and arcs within 0.02 mm before
  pocketing. Without that, a spline outline turned into thousands of tiny
  segments and could take minutes.
* If a part fails, the error is written to `AutoPocket/last_run.log` and the
  plate outline and settings to `AutoPocket/last_plate.json` (saved before
  the computation starts, so it is there even if Fusion is stopped).
* The tool doesn't run a structural (FEA) analysis. For parts that carry high
  loads, use thicker ribs and the Truss pattern, and check the part yourself.
