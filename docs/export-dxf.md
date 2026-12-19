# Export: DXF files for the CNC

[← Back to the overview](../README.md)

Exports many plates at once, **one DXF file per plate**, all into one
folder, ready for the CNC router or laser cutter. Each file holds the
plate's outline with every hole and pocket in it. Plates that are exactly
the same go in **one file, with how many to cut in its name**. It can also
**nest** them: lay them all out on sheets of your size, one DXF per sheet.

![Export](img/hero_export.png)

**Where to find it:** **FTC ToolKit ▾ → Export**, then **Export: DXF**.
The same tool also exports parts for 3D printing: see
[Export: 3D print files](export-3d.md).

## Step by step

1. Open **Export** and choose **DXF: plates for the CNC** at the top.
2. Click every plate you want to cut. You can also drag a box around several
   of them. Plates inside sub-components work too.
   Tick **Hide picked parts** to hide each one as you pick it, so the rest
   is easier to see and click (they all come back when the dialog closes).
   Picked the wrong one? **Undo last pick** (or **Ctrl+Z**, **Cmd+Z** on a
   Mac) drops the last part you picked, again for the one before.
3. Check the **Folder**, or press **Choose folder...** to pick another one.
   The first time it is a folder called *FTC DXF* on your desktop. It is
   made if it doesn't exist yet.
4. Optional: type a **File name**, e.g. *Robot*, to get *Robot 1*,
   *Robot 2*... instead of the plates' names (see below).
5. Optional: tick **Nest on sheets** and give the sheet size (see below).
6. The box at the bottom lists the files that will be written, e.g.
   *3 DXF files for 5 plates*, and with nesting how many sheets they take.
7. Press **Export**. A message says how many files were written, and the
   folder opens.

## What goes in each file

* The plate's **biggest flat face** (its top or bottom), with all its edges:
  the outline, the holes and the pockets that go right through. When that
  side of the plate is in several faces (a plate made from several sketch
  profiles, for example), all of them are taken, and the lines between them
  are left out.
* Every outline is **one closed polyline** (arcs stay true arcs; splines
  become short lines within 0.01 mm). Curve ends that miss each other by
  less than 0.02 mm (edges that don't quite meet in the model) are joined,
  so CNC software takes every pocket. If an outline still has a bigger gap,
  the message at the end names the file.
* The file is in **millimetres** (DXF R12, which every CAD, CAM and laser
  program reads).
* The face is seen from outside the plate: a plate lying flat keeps the
  design's X axis to the right, a standing one keeps up as up.
* **Fast, and nothing changes in your design:** the tool only reads the
  plate's edges and writes the file itself. No sketch is made and the units
  are not touched, so Fusion has nothing to compute (no "Compute started"
  messages) and even a big batch of plates takes a few seconds on a slow
  laptop.

## File names

| The plate is... | File name |
|---|---|
| the only body of its component | the component's name, e.g. `Side plate - 4 mm.dxf` |
| one of several bodies in a component | component and body, e.g. `Bracket - Left - 2 mm.dxf` |
| a body in the top level of the design | the body's name, e.g. `Base plate - 4 mm.dxf` |
| the same component used twice | numbered, e.g. `Side plate - 4 mm (2).dxf` |

The thickness at the end lets you group the files by the sheet they are cut
from. Turn off **Thickness in file name** if you don't want it.

**A name of your own.** Type a name in **File name**, e.g. *Robot*, and the
files are called *Robot 1*, *Robot 2*, *Robot 3*... one number for each
different plate, in the order you picked them (*Robot 01*, *Robot 02*...
from ten files on, so they sort right). The thickness and the number of
pieces are added as usual: `Robot 2 - 4 mm - 2 pcs.dxf`. Leave it empty to
use the plates' names. The name is not remembered for the next export.

### Identical plates: one file, how many to cut

With **One file for identical plates** on (the default), plates that are
exactly the same part get one file, with the count at the end of its name:
`Side plate - 4 mm - 2 pcs.dxf`. The same part means the same thickness and
the same outline and holes, to 0.01 mm, wherever the plate is in the robot:
moved, turned, flipped over or **mirrored** (a left and a right side plate
that are mirror images of each other count as the same part, since a flat
plate cut from a sheet is just turned over). A single hole that is
different, even by 0.05 mm, makes it a different part, with a file of its
own. Turn the option off to get one file per plate, as before.

## Nesting on sheets

Tick **Nest on sheets** and the **Sheet** settings appear: the sheet's
**width** and **height**, the **space between plates** and the **margin
from the edge**. The box at the bottom shows at once how many sheets the
plates take and how much of the sheets is used, and changes as you type.

On **Export**, besides the usual files, the tool makes a folder
*Nested sheets 600 x 400 mm* with **one DXF per sheet**, every plate in its
place, as many times as it is needed (a `- 2 pcs` plate is on the sheets
twice):

* `4 mm - sheet 1 of 2.dxf`, `4 mm - sheet 2 of 2.dxf`, `3 mm - sheet 1 of 1.dxf`:
  plates of **different thicknesses go on different sheets**. With a
  **File name**, it comes first: `Robot - 4 mm - sheet 1 of 2.dxf`.
* The sheet's corner is at 0, 0 and the plates are inside the margin. The
  sheet's edge is not drawn, so nothing extra is cut.
* Each plate is turned so it takes the least room (a plate drawn at an angle
  is straightened), and turned a quarter turn where that fits better.
* Plates are laid out by the rectangle round each of them: a small plate is
  not put inside a big plate's pocket, and L-shaped plates don't interlock.
  For the last few percent of material, your CAM software's own nesting can
  still do better.
* A plate bigger than the sheet is left out of the sheets (the box and the
  message name it); its own DXF is still written.
* Exporting again replaces the sheet files in that folder.

Set the **space between plates** to at least your cutter's diameter (a
3.175 mm, 1/8" bit: 5 mm is a good start).

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Plates** | none | The bodies to export, as many as you like. |
| **Hide picked parts** | Off | Hides each part as you pick it, until the dialog closes. |
| **Undo last pick** | | Drops the part picked last (also **Ctrl+Z** / **Cmd+Z**). |
| **Folder** | *FTC DXF* on the desktop | Where the files go. The tool remembers the last one. |
| **Choose folder...** | | Opens a window to pick the folder. |
| **File name** | empty | A name for the files, numbered: *Robot 1*, *Robot 2*... Empty: the plates' names. |
| **Nest on sheets** | Off | Also lays the plates out on sheets, one DXF per sheet, in a folder of their own. |
| **Sheet width / height** | 600 x 400 mm | The sheet the plates are cut from (shown with Nest on sheets). |
| **Space between plates** | 5 mm | Free space between two plates on a sheet. |
| **Margin from the edge** | 5 mm | Kept free all round the sheet. |
| **One file for identical plates** | On | Plates that are exactly the same (moved, turned or mirrored) share one file, with `- 2 pcs` in its name. |
| **Thickness in file name** | On | Adds the plate thickness, e.g. ` - 4 mm`. |
| **Open the folder when done** | On | Opens the folder after the export. |

## Tips for CNC

* **Pockets that don't go through** (blind pockets, countersinks) are
  exported as lines on the face, like any other edge. A 2D cut goes right
  through, so check those plates before cutting.
* A plate is exported as seen from the face that was picked, which can be
  its bottom. That is the same plate turned over; for a 2D cut it makes no
  difference.
* Name your components before exporting (for example *Left side plate*),
  so the files are easy to tell apart.
