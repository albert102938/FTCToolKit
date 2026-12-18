# DXF Export

[← Back to the overview](../README.md)

Exports many plates at once, **one DXF file per plate**, all into one
folder, ready for the CNC router or laser cutter. Each file holds the
plate's outline with every hole and pocket in it.

![Plates ready to be exported](img/hero_exportdxf.png)

**Where to find it:** **FTC ToolKit ▾ → DXF Export**.

## Step by step

1. Open **DXF Export**.
2. Click every plate you want to cut. You can also drag a box around several
   of them. Plates inside sub-components work too.
3. Check the **Folder**, or press **Choose folder...** to pick another one.
   The first time it is a folder called *FTC DXF* on your desktop. It is
   made if it doesn't exist yet.
4. The box at the bottom lists the file each plate will get.
5. Press **Export**. A message says how many files were written, and the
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

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Plates** | none | The bodies to export, as many as you like. |
| **Folder** | *FTC DXF* on the desktop | Where the files go. The tool remembers the last one. |
| **Choose folder...** | | Opens a window to pick the folder. |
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
