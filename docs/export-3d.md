# Export: 3D print files (STL, 3MF)

[← Back to the overview](../README.md)

Exports many parts at once, **one STL or 3MF file per part**, all into one
folder, ready for the slicer. Parts that are exactly the same go in **one
file, with how many to print in its name**. A mirrored part (a left and a
right bracket) is a different part to print, so it gets its own file.

![Export](img/hero_export.png)

**Where to find it:** **FTC ToolKit ▾ → Export**, then **Export: 3D print**.
The same tool also exports plates as DXF files for the CNC: see
[Export: DXF files](export-dxf.md).

## Step by step

1. Open **Export** and choose **3D print: STL or 3MF** at the top.
2. Click every part you want to print. You can also drag a box around
   several of them. Parts inside sub-components work too.
   Tick **Hide picked parts** to hide each one as you pick it, so the rest
   is easier to see and click (they all come back when the dialog closes).
   Picked the wrong one? **Undo last pick** (or **Ctrl+Z**, **Cmd+Z** on a
   Mac) drops the last part you picked, again for the one before.
3. Check the **Folder**, or press **Choose folder...** to pick another one.
   The first time it is a folder called *FTC 3D print* on your desktop. It
   is made if it doesn't exist yet.
4. Optional: type a **File name**, e.g. *Robot*, to get *Robot 1*,
   *Robot 2*... instead of the parts' names.
5. Pick the **Format** (STL or 3MF) and the **Mesh quality**.
6. The box at the bottom lists the files that will be written, e.g.
   *3 STL files for 6 parts*.
7. Press **Export**. A message says how many files were written and how
   long it took, and the folder opens.

## Identical parts

With **One file for identical parts** on (the default), parts that are
exactly the same shape (to 0.01 mm) are exported once:

| You selected | Files written |
|---|---|
| 4 spacers, 2 brackets, 1 mirrored bracket | `Spacer - 4 pcs.stl`, `Bracket - 2 pcs.stl`, `Bracket mirrored.stl` |

* Parts that are **moved or turned** are the same part.
* A **mirrored** part is **not** the same: a left and a right bracket
  can't be printed from one file, so each gets its own.
* A hole moved by a fraction of a millimetre, or a different length, makes
  it a different part.
* The check is quick: copies of the same component are recognised at once;
  other parts are compared by their number of faces, volume and area
  first, and by their full shape only when those match.

Turn the option off to get one file per selected part.

## File names

| The part is... | File name |
|---|---|
| the only body of its component | the component's name, e.g. `Spacer.stl` |
| one of several bodies in a component | component and body, e.g. `Bracket - Left.stl` |
| a body in the top level of the design | the body's name, e.g. `Body12.stl` |
| several identical parts | with how many to print, e.g. `Spacer - 4 pcs.stl` |
| with a **File name** of your own | numbered, e.g. `Robot 1.stl`, `Robot 2 - 3 pcs.stl` (`Robot 01` from ten files on) |

Two different parts with the same name get `(2)`, `(3)`... Characters that
Windows or macOS refuse in file names are replaced by `_`.

## Format and mesh quality

* **STL:** read by every slicer (Bambu Studio, PrusaSlicer, Cura,
  OrcaSlicer...). It is written in binary and always in **millimetres**
  (STL files carry no units, and slicers read millimetres), whatever the
  units of your design: your part opens at the right size, not 10 or 25.4
  times too big or too small.
* **3MF:** smaller files (about a fifth of the STL) that carry their
  units. Use it if your slicer reads it (all the modern ones do).
* **Mesh quality** is how closely the triangles follow curved faces:
  **High** for gears, pulleys and round parts, **Medium** for most parts,
  **Low** for big, flat parts when you want small files.

**Fast:** each part's mesh is calculated by Fusion in one go and the tool
writes the file itself, so a whole robot takes seconds, not minutes (a
progress bar with a **Stop** button shows how far it is; not on a Mac).
Every mesh is checked before it is written: it must be closed (no holes
or loose edges) and hold the part's whole volume. A part whose mesh fails
the check is exported with Fusion's own exporter instead (slower; the
message at the end names it). Only one file per different part is
meshed, so identical parts cost nothing extra.

| Mesh quality | The mesh is at most this far from the real surface | Curves turn at most | Good for |
|---|---|---|---|
| High | 0.01 mm | 10° a triangle | gears, pulleys, round parts |
| Medium | 0.025 mm | 15° | most parts |
| Low | 0.1 mm | 25° | big, flat parts, small files |

Even Low is finer than a 0.4 mm nozzle prints.

The parts are exported as they sit in the design: put them flat on the
build plate in the slicer.

## Settings

| Setting | What it does | Default |
|---|---|---|
| Parts | The bodies to export | — |
| Hide picked parts | Hides each part as you pick it, until the dialog closes | off |
| Undo last pick | Drops the part picked last (also Ctrl+Z / Cmd+Z) | — |
| Folder | Where the files go | *FTC 3D print* on the desktop |
| File name | Your own name, numbered per different part | empty: the parts' names |
| Format | STL or 3MF | STL |
| Mesh quality | High, Medium or Low | High |
| One file for identical parts | One file per shape, with *- N pcs* | on |
| Open the folder when done | Opens the folder after the export | on |

The folder, format, quality and options are remembered for next time; the
file name is not.

## Problems

* **"Pick at least one part.":** click at least one body.
* **A part opens at the wrong size in the slicer:** check that the slicer
  imports STL in millimetres; the files are always written in mm.
* **Two parts that look the same got two files:** they differ somewhere
  (a hole, a chamfer, a mirror). That's on purpose: printing one for both
  would give a wrong part.
