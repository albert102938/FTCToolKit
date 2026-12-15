# Auto Pocket — automatic plate pocketing for Fusion 360

A Fusion 360 add-in that lightens flat plates in one click, made with FTC teams
in mind. Select the flat face of a plate, choose a pattern and the rib, border
and hole sizes. The add-in draws a sketch of filleted pockets and cuts them
through the plate (or to a depth you set). It works on any plate thickness and
any outline, and keeps the holes that are already in it.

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
| **Squares (grid)** | Square grid | Simple and easy to read |
| **Diamonds** | Grid at 45° | Shear stiffness on long rails |
| **Circles** | Round lightening holes, shrunk to fit near edges and holes | Quick to cut, very forgiving |

## Design rules it enforces

* **Ribs:** neighbouring pockets are always separated by exactly the *Rib width*.
* **Border:** a solid rim of *Border width* runs along the whole outside edge,
  including curved edges.
* **Material around holes:** every hole (round, slot or any shape) keeps a ring
  of *Material around holes*.
* **Holes stay connected:** if a hole would end up floating inside a pocket,
  connector ribs are added from the hole to the corners of the cell, so no part
  can fall out.
* **Solid hubs:** holes that sit close together, such as a bearing with its bolt
  circle, a motor face or two neighbouring bearings, are joined into one clean
  boss. You don't get thin slivers squeezed between bolts. You can turn this off.
* **Align ribs to holes:** the pattern is lined up on the largest hole group.
  In Voronoi the ribs radiate out of the holes, and in Truss the ribs run from
  hole to hole.
* **Machinable corners:** every pocket corner is filleted with *Corner radius*,
  which should be at least your end mill radius (1/8" bit = 1.6 mm). Where the
  tool can't reach into a narrow corner, the add-in rounds it the way the tool
  would cut it.
* **No useless pockets:** pockets narrower than *Min pocket width*, and tiny
  slivers, are left solid.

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

## Using it

1. Click **Solid → Modify → Auto Pocket**.
2. Select the **flat face** of the plate. You can also click the plate body; the
   add-in then uses its largest flat face.
3. Pick a **Pattern** and adjust the sizes. With *Live preview* on, the cut
   updates as you change values. The box at the bottom shows how many pockets
   were made and roughly how much of the face was removed.
4. *(Optional)* Expand **Keep-out regions** and select sketch profiles or closed
   sketch curves that must stay solid, for example where a motor or standoff
   sits or where wires pass.
5. Choose the **Operation**:
   * *Cut through plate* for normal lightening pockets.
   * *Cut to depth* for partial-depth pockets in thick plates.
   * *Sketch only* to get just the sketch so you can edit it before cutting.
6. Click **Pocket**. The sketch and the cut are grouped in the timeline as
   *Auto Pocket – &lt;pattern&gt;*, so you can delete them in one step and run the
   tool again.

Your last settings are remembered.

### Suggested starting values (FTC aluminium plates)

| Setting | 1/8" (3 mm) router-cut plate | Laser / waterjet |
|---|---|---|
| Pocket size | 20–30 mm | 15–25 mm |
| Rib width | 3–4 mm | 2.5–3 mm |
| Border width | 4–5 mm | 3–4 mm |
| Material around holes | 3 mm (≥ hole radius on bolt holes) | 2.5–3 mm |
| Corner radius | 1.6 mm (1/8" end mill) | 1 mm |
| Min pocket width | 5 mm | 4 mm |

## How it works

All the geometry is pure Python in [`AutoPocket/pocketing`](AutoPocket/pocketing).
It doesn't use Fusion, so it can be tested and previewed anywhere.

1. The edges of the face are projected into a new sketch on that face and
   chained into loops. The largest loop is the outline, and the loops inside it
   are holes.
2. Keep-out shapes are built: a band along the outline, a ring around each hole,
   your keep-out regions, and solid hubs. Arcs stay as true arcs.
3. The pattern generator lays out cells (lattice tilings, Voronoi with Lloyd
   relaxation and hole-anchored seeds, or a Delaunay truss through hole centres
   and outline corners).
4. Each cell is inset by half a rib and clipped against the keep-outs, using a
   small planar-arrangement boolean. If a hole would be left as an island,
   connector ribs are added.
5. The result is rebuilt into lines and arcs, and every corner is filleted
   tangentially. Unreachable slivers are closed off with a single tool-radius
   arc.
6. The pockets are drawn as closed sketch loops that share their end points,
   then extrude-cut into the selected body only.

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
* `tests/test_bridge_mock.py` runs the Fusion bridge against a fake `adsk` API
  and checks that every drawn pocket is a closed chain of shared sketch points.
* `tools/render_preview.py` renders all styles on a sample plate to a PNG.
* `tools/make_icons.py` regenerates the toolbar icons, using the engine itself.

## Limits

* Only the selected face's edges are used. Holes that don't reach that face,
  such as blind holes drilled from the other side, aren't seen. Add them as
  keep-out regions.
* The tool doesn't run a structural (FEA) analysis. For parts that carry high
  loads, use thicker ribs and the Truss pattern, and check the part yourself.
