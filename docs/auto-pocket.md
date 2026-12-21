# Auto Pocket

[← Back to the overview](../README.md)

Auto Pocket lightens a flat plate. You select the plate, choose a pattern
and a few sizes, and it draws pockets that leave **ribs** between them, a
solid **frame** along the edge and a **ring** of material around every hole.
It works on any outline and any thickness, and keeps the holes that are
already there.

![A plate before and after Auto Pocket](img/ap_before_after.png)

**Where to find it:** **FTC ToolKit ▾ → Auto Pocket**. (As a separate add-in:
**Solid → Modify → Auto Pocket**.)

## Step by step

![Select the face, adjust with the live preview, press Pocket, cut](img/ap_steps.png)

1. **Finish the plate first:** its outline and every hole (bolt holes,
   bearing holes, slots). Auto Pocket keeps material around what is there.
2. Open **Auto Pocket** and click the plate's **flat face**. You can also
   click the plate body; the largest flat face is used.
3. Choose a **Pattern** and set the sizes (below). With **Live preview** on,
   the pockets are drawn in **orange** on the plate as you change values. The
   preview adds nothing to the design, so it is fast even in a big assembly.
   The box at the bottom says how many pockets there are and how much of the
   face they remove.
4. *(Optional)* Open **Keep-out regions** and select sketch profiles or
   closed sketch curves that must stay solid: under a motor, a standoff, where
   wires pass.
5. Choose the **Operation** (below) and click **Pocket**. A progress window
   shows each step; **Stop** cancels and adds nothing.
6. Only if you chose *Sketch only*, cut the pockets yourself:
   1. Press **E** (Extrude).
   2. Drag a selection window **just inside the plate's edge**, so every
      pocket profile is selected, in all the Auto Pocket sketches at once.
      They hold only pocket outlines, so nothing else gets selected.
   3. Set **Operation** to **Cut** and **Extent** to **All** (or a distance).
   4. Click **OK**.

**How the cut is made, and why it's fast:** Auto Pocket builds every
pocket as a solid in Fusion's memory, where there is no timeline, no
sketch and nothing drawn on screen. It then adds them to the design all at
once and cuts them from the plate with a single **Combine**. There is no
sketch, no profile to find and no Extrude, which are the steps Fusion is
slow at on a plate with hundreds of pockets. In the timeline that's two
items: *Auto Pocket – \<pattern\> – pocket solids* (a base feature) and
the *Auto Pocket – \<pattern\>* Combine, grouped together. To try again,
delete that group and run Auto Pocket again; it opens with your last
settings.

With *Sketch only*, the pocket outlines are drawn in several small
sketches of at most 150 lines and arcs each, named *Auto Pocket –
\<pattern\> (1 of 8)* and so on, because Fusion slows down a lot on one
sketch with thousands of lines.

## Patterns

![The five patterns on the same plate](img/ap_patterns.png)

| Pattern | What it looks like | Best for |
|---|---|---|
| **Truss** (the default) | Triangles whose corners sit on your holes | Gearbox and bearing plates: ribs run straight from hole to hole, along the load |
| **Voronoi** | Irregular, organic cells; ribs spread out from the holes | The organic look; *Randomness* and *Seed* change it |
| **Triangles** (isogrid) | A grid of equilateral triangles | Stiffest for its weight; the classic machined look |
| **Hexagons** | Honeycomb | Even stiffness in every direction |
| **Pentagons** | Cairo pentagon tiling | Something different that is still regular |

Not sure? Start with **Truss** for plates with bearings and gears, and
**Triangles** for everything else, then press **Randomize** a few times.

## The settings

![What each size means](img/ap_settings.png)

### Ribs and pockets

| Setting | Default | What it does |
|---|---|---|
| **Pocket size** | 25 mm | Roughly how big one pocket is (the spacing of the pattern). Smaller = more, smaller pockets, a stiffer and heavier plate. |
| **Rib width** | 3 mm | The width of the ribs between pockets. Every rib is exactly this wide. |
| **Edge frame width** | 4 mm | The solid frame along the whole outline, the same width everywhere, curves and notches included. Set it separately from the ribs (often a bit wider). |
| **Material around holes** | 3 mm | The ring kept around every hole and keep-out region. Big holes (see *for holes from Ø*) get a ring as wide as the ribs instead. |
| **Corner radius** | 1.6 mm | The fillet in every pocket corner. Use at least your end mill's radius (1/8" bit = 1.6 mm), or the machine can't cut it. |
| **Min pocket width** | 5 mm | Pockets narrower than this are left solid, because the tool would not fit or they would save almost nothing. |

### Pattern options

| Setting | What it does |
|---|---|
| **Pattern angle** | Turns the pattern. (Not for Truss, whose ribs follow the holes.) |
| **Randomize** (dice button) | A new random layout: a new seed, and a new angle for Triangles, Hexagons and Pentagons. Press it until you like what you see. |
| **Ribs meet in hole centres** | Ribs meet in the centre of every big hole, like spokes, so the load goes straight from hole to hole. |
| **for holes from Ø** | Which holes count as big for the option above. Default 6 mm, so a 14 mm bearing hole qualifies and a bolt hole doesn't. |
| **No solid blocks** | Joins pockets that would be cut up or too small, so no solid area wider than a rib is left. Where that needs it, pockets narrower than *Min pocket width* are still cut, down to the tool diameter. |
| **Random seed** | Voronoi and Truss: a number that picks the layout. Change it for a different one. |
| **Randomness** | Voronoi only: 0 = regular cells, 1 = fully irregular. |
| **Smoothing passes** | Voronoi and Truss: more passes make the cells more even. |
| **Min angle between ribs** | Truss only, default 35°: ribs that would meet at a sharper angle are left out, because the fillets between them would fill the joint with solid material. 0 keeps every rib. |
| **Symmetric pattern on symmetric parts** | If the plate and its holes are mirror symmetric, the pockets are made symmetric too, in every style. Holes a few mm off their mirror place don't stop it: the pattern keeps material round each of them and round its mirror place. The box at the bottom says when a part was found symmetric. |
| **Mirror the holes** | For a plate whose outline is symmetric but whose holes are not. The holes missing on the other side are added there (blue in the preview) and cut right through the plate, so the part and its pattern become symmetric. A rectangle has two mirror lines: use the one that needs **the fewest new holes**, **the other line**, or **both lines**. A mirrored hole that would run into a hole already there is not cut. Default: *No*. |

### Keep-out regions

Select sketch profiles or closed sketch curves that must stay solid. They get
the same ring of material as holes.

### Output

| Setting | What it does |
|---|---|
| **Operation** | **Cut through plate (fastest)**, the default: the pockets go right through the plate, made as one solid and cut with one Combine (see above). **Cut to depth**: pockets that don't go through, for thick plates. **Sketch only (pocket outlines)**: draws the outlines for you to edit or cut yourself (step 6 above); slower on big plates. |
| **Pocket depth** | Only with *cut to depth*. |
| **Live preview** | Draws the orange preview as you change values. |

## Rules it always follows

* **Ribs** between pockets are exactly *Rib width*. The **edge frame** is
  exactly *Edge frame width*, parallel to the outline all the way round.
* **Every hole keeps a ring** of material, whatever its shape.
* **Nothing falls out:** a hole that would end up floating inside a pocket
  gets extra ribs. Every hole is held by at least two ribs (or a rib and the
  frame), and from more than one side.
* **Big holes and groups of holes are held from every side:** a bearing
  hole, a square or slotted hole, or a hole with bolt holes right next to
  it (its group) gets a rib on every side, to the next rib or the frame.
  The material around the bolt holes doesn't count as a rib.
* **Straight ribs:** every rib runs straight until it meets another rib, a
  hole or the frame; ribs never bend on their own in the middle of the
  plate. Where a straight rib can't fit, a third rib holds the bend, or the
  two ribs are removed.
* **No thin slivers:** pockets too small to machine are left solid, and
  corners the tool can't reach are rounded the way the tool would cut them.
* **Small parts work too:** if the chosen *Pocket size* fits no pockets on a
  small part, smaller sizes are tried; the box at the bottom says which size
  was used.
* The plate always stays **one piece**. Pockets never touch each other, the
  edge or a hole.

## Starting values for FTC plates

| Setting | 1/8" (3 mm) aluminium, CNC router | Laser or waterjet | 3D printed |
|---|---|---|---|
| Pocket size | 20–30 mm | 15–25 mm | 20–30 mm |
| Rib width | 3–4 mm | 2.5–3 mm | 2.5–4 mm (about 3 nozzle widths or more) |
| Edge frame width | 4–5 mm | 3–4 mm | 4 mm |
| Material around holes | 3 mm | 2.5–3 mm | 3 mm |
| Corner radius | 1.6 mm (1/8" end mill) | 1 mm | 1–2 mm |
| Min pocket width | 5 mm | 4 mm | 5 mm |
| Pattern | Truss or Triangles | any | any |

## Tips

* **Pockets cut in the wrong body?** With the cut options only the
  selected plate is cut, never a part that touches it. With *Sketch only*
  you choose the body when you extrude.
* **Want it lighter?** Bigger *Pocket size*, thinner ribs, or Truss.
  **Want it stiffer?** Smaller pockets and Triangles.
* **For heavily loaded plates** (drivetrain sides, arm pivots) use wider ribs
  and Truss, and check the part yourself: Auto Pocket doesn't run a stress
  analysis.
* **Blind holes** (drilled from the other side, not through the face you
  select) aren't seen. Draw them as keep-out regions.
* **Imported DXF/STEP plates** with spline edges work; the splines are turned
  back into lines and arcs first.
