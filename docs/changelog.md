# What's new

[← Back to the overview](../README.md)

## Next version (not released yet)

* New tool, **Screws**: click a plate's face and every matching hole gets a
  screw (goBILDA, MISUMI TSARA low countersunk, or standard ISO / DIN; M3,
  M4, M5), with a tolerance for holes that are a bit off. It works out the
  length from the plate's thickness, cuts the countersinks for countersunk
  screws and can add the nuts. See [Screws](screws.md).
* **Buy List** knows MISUMI's TSARA screws and lists the Screw Tool's
  standard screws and nuts too.
* **Export, countersunk plates:** the DXF always has a countersunk hole at
  the size it goes through, also on plates countersunk on both sides, and
  the thickness in the file name is the plate's own.
* **Auto Pocket, symmetric Voronoi:** on a symmetric plate the Voronoi
  cells are now laid out symmetrically from the start, instead of being cut
  down the middle and mirrored. So there are no more double-width ribs or
  solid lumps on the centre line, and ribs no longer bend there: each one
  crosses it straight or runs along it as a single rib.
* **Auto Pocket, mirror the holes:** new option for plates with a symmetric
  outline but holes on one side only. It adds the missing holes on the
  other side, so the whole plate and its pattern are symmetric. See
  [Pattern options](auto-pocket.md#pattern-options).
* **Auto Pocket, straight ribs:** a few ribs could still bend halfway, next
  to a big hole, near the edge or where there was little room. Those are
  straightened too now, in every pattern.
* **Auto Pocket, both halves the same:** the pockets on the two sides of a
  symmetric plate are exact mirror images, and a hole midway between two
  edges is joined to both.
* **Export, hide the picked parts:** tick *Hide picked parts* and each part
  disappears as you pick it (and is no longer drawn as selected), so the
  rest of the robot is easier to see and click; the dialog counts the
  parts picked. Everything comes back when the dialog closes.
* **Export, undo a pick:** *Undo last pick* (or Ctrl+Z, Cmd+Z on a Mac)
  drops the part picked last, then the one before.

## v1.5

**New: export 3D printed parts, many at once, as STL or 3MF.** If you have
v1.4, the toolkit offers this update by itself the next time Fusion starts.

* **3D print files (STL or 3MF):** pick many parts and export them at once,
  one file per part, into one folder for the slicer. It is fast: Fusion
  calculates each mesh in one go and the tool writes the file itself, so a
  whole robot takes seconds. Every mesh is checked closed and whole first.
  A progress bar with a Stop button shows how far it is. STL files are
  always in millimetres. Choose High, Medium or Low mesh quality.
  See [3D print files](export-3d.md).
* **Identical parts in one file:** parts that are exactly the same are
  exported once, with how many to make in the file name, e.g.
  `Spacer - 4 pcs.stl` or `Side plate - 4 mm - 2 pcs.dxf`. A mirrored 3D
  part is a different print, so it gets its own file; a mirrored plate is
  the same DXF. An option turns it off.
* **DXF nesting on sheets:** tick *Nest on sheets*, give the sheet size, and
  the plates are laid out on as few sheets as possible (each thickness on
  its own sheets), one DXF per sheet in a folder of their own. The dialog
  shows the number of sheets as you type.
* **A file name of your own:** type a name, e.g. *Robot*, and the files are
  numbered *Robot 1*, *Robot 2*... one number per different part.
* **One Export tool:** the 3D print export and DXF Export are one tool,
  **Export**: choose *3D print* or *DXF* at the top. Each kind remembers
  its own folder. See [DXF files](export-dxf.md).
* **Cleaner icons:** Export is an arrow going up out of a tray, Part Import
  an arrow going into it.

## v1.4 (important update)

Fixes a bug that left some pockets **open**: on a plate cut by Auto Pocket,
a sketch or a DXF of the plate could have pockets that were not closed
(not selectable as a profile, skipped by CNC software). Update before you
cut or export your next plates.

* **Auto Pocket, open pockets in a sketch of the cut plate:** about one
  arc in a hundred had its ends a few hundredths of a millimetre off its
  own circle. Fusion still cut the plate, but the edges it made did not
  quite meet, so a sketch or a DXF of the plate had some pockets open by a
  few microns (not selectable as a profile, not taken by CNC software).
  Every arc now runs exactly through its ends.
* **The toolkit updates itself** (added to the v1.4 download on 19 December
  2026; if you got v1.4 before that, download it once more): each time
  Fusion starts, the toolkit looks on GitHub for a newer release, in the
  background (only the public release page is read). If there is one, a
  message shows what is new and asks **Update now?** On Yes the new version
  is downloaded, checked and put in place, keeping your settings, and the
  toolkit restarts by itself inside Fusion with it, in a few seconds; open
  designs stay open. On No you are asked again at the next start.
* **DXF Export, much faster:** the tool no longer goes through a Fusion
  sketch (make a sketch, project every edge, unlink them, switch the units,
  save, delete), which made Fusion recompute again and again ("Compute
  started / finished" dozens of times per plate) and could take minutes on
  a slow laptop. It now reads the plate's edges and writes the DXF itself:
  nothing is made in the design, so there is nothing to compute. Each
  outline is one closed polyline (DXF R12, millimetres).
* **DXF Export, pockets open by a few microns:** curve ends less than
  0.02 mm apart are joined in the file, so plates pocketed with an older
  version (or modelled that way) export with every pocket closed.
* **DXF Export, missing pockets:** some pockets could be left out of the
  file. The tool relied on what Fusion projects by itself when a sketch is
  made on a face, and took only the biggest face of the plate's side, while
  a plate's side can be in several faces. Now every edge round the whole
  side is put in the sketch one by one, and the lines between its faces are
  left out.
* **Auto Pocket, symmetry on parts with holes a little off:** a part
  whose outline is symmetric, but with some holes a few millimetres off
  their mirror place (two holes in the middle shifted to one side, for
  example), was taken as not symmetric at all, so the whole pattern came
  out lopsided. Such a part now gets a symmetric pattern in every style:
  material is kept round each of those holes and round its mirror place.
  The box at the bottom of the dialog says how many holes are off.
* **Auto Pocket, straight ribs on symmetric parts:** in the Voronoi style
  (and the others), a rib that bent in the air where only two ribs meet was
  left bent on a symmetric part whenever fixing it on one side would have
  broken the symmetry. Each bend is now fixed together with its mirror
  images. Straightening also runs again after the extra ribs it adds, and
  small bends (from about 10°) are straightened too.
* **Auto Pocket, bolt holes next to a bearing:** in the Voronoi style a
  small hole right next to a big one (or a hole too close to it for ribs
  of its own) was left alone in a pocket, held by a short stub. The ribs
  around the big hole are now turned so that one runs straight through the
  small hole: it sits on that rib or where it meets another one. With
  several small holes round a bearing (its bolt pattern), the ribs run out
  through all of them like spokes.
* **Auto Pocket, small holes next to a node:** in the Voronoi style a
  small hole close to a point where ribs meet, but not on it, now gets that
  point moved onto its centre.
* **Auto Pocket, holes near the edge:** a hole whose material ring nearly
  reaches the edge is joined to it by a rib, instead of leaving a thin
  strip of pocket between them.
* **Auto Pocket, pattern list:** Truss is now first (and the default for a
  new install), then Voronoi, Triangles, Hexagons and Pentagons.

## v1.3

* **Auto Pocket on a Mac:** the cut no longer runs with the progress window
  (on a Mac it could stop the cut half way, so nothing was pocketed); Fusion
  shows its busy cursor instead. Everywhere, a Stop reported before anyone
  could press it is ignored. Where the add-in's folder can't be written,
  the log and the last plate go to a folder of the user's own, and the
  error message says where.
* New tool, **Part Import**: paste the link of a goBILDA, REV Robotics,
  AndyMark or Offset Robotics part's page (or type its SKU) and its STEP
  model is downloaded, unzipped and imported into your design. Plex
  Robotics pages work too (its own parts' Google Drive files and the parts
  it resells), and Studica pages, through your browser. The window
  has just the link (or SKU) and the folder parts are saved in. Pages with
  several models (all the sizes of a gear, the parts of a kit) let you pick
  one. Offset Robotics gives its CAD only to signed-in users: type your
  Offset e-mail and password once and the add-in stays signed in (the
  password is never saved), or let your browser get the file. Plex pages
  with no STEP link are looked up on the maker's site by the SKU they show.
  Every part is kept in a parts library on your computer, so it imports at
  once and offline the next time. Other sites work when the page links its
  STEP file, and the path of a STEP or ZIP on your computer can be pasted
  too. See [Part Import](part-import.md).
* New tool, **Buy List**: reads every part in the design and saves the list
  to order, as an Excel workbook or a CSV file: each part's SKU, name,
  quantity and a link to its page, grouped by maker (goBILDA, REV Robotics,
  AndyMark, Offset Robotics, Plex, McMaster-Carr). Parts are recognised by
  the SKU in their component's name, and only names are read, so it is
  quick on a big robot. A motor's insides are not counted, and neither is
  anything hidden. Names and pages are looked up on the makers' sites once
  (several at a time) and remembered. Parts with no SKU can be listed too,
  as the parts to make. Part Import always puts the SKU in the name of the
  parts it imports. See [Buy List](buy-list.md).
* New tools appear pinned on the FTC ToolKit panel, also for those who
  unpinned some tools before.

## v1.2

* The toolkit has its own **FTC ToolKit** panel on the Solid tab, in place
  of the toolbox button and its menu. Every tool is a button on it, and in
  its drop-down, where Fusion lets you unpin a tool from the panel or give
  it a keyboard shortcut. See
  [pins and keyboard shortcuts](install.md#pin-your-favourite-tools-add-keyboard-shortcuts).
* The tools' names no longer start with "FTC" (they are on the FTC ToolKit
  panel already): **Gear Generator**, **DXF Export** and so on.
* **Auto Pocket** works on plates whose outline has edges shorter than a
  micron where two arcs meet, which some CAD and DXF files have. Such a
  plate used to get no pockets at all.
* **Auto Pocket**, in every pattern:
  * Ribs are straight: a rib no longer bends in the middle of the plate
    where no other rib meets it.
  * Square and big holes, and holes grouped with the bolt holes next to
    them, are held by ribs from every side, not from one side only.
  * Fewer solid blocks: a narrow cell on a plate's mirror line is joined to
    the pockets on both sides, and cells with a corner that is nearly flat
    are pocketed instead of left solid.

## v1.1

* **Belts** and **Chains** can be built on shafts that are already in your
  design: pick two parallel shafts (a round face, a hex / REX / D shaft
  body or its component, linked ones too, an axis or a sketch line) and the pulleys or sprockets go on them,
  with the belt or chain in between. An arrow on the shaft slides the whole
  drive along the shafts. See [Belts](belts.md#on-shafts-you-already-have)
  and [Chains](chains.md#on-shafts-you-already-have).
* New tool, **Spacers**: pick the two faces a spacer goes between and the
  shaft or hole it sits on, and it is made at exactly the length of the
  gap. It measures the shaft and sizes the spacer to slide over it (the
  shaft's widest + 0.2 mm, with a 2 mm wall), with a round or a hex hole
  lined up with the shaft's flats; 4.2 / 8 mm
  past the end of a shaft (for a screw into it). See [Spacers](spacers.md).
* New tool, **Standoffs**: goBILDA round 6 mm (1501 Series) or 8 mm REX
  (1516 Series) standoffs standing on the holes you pick, square to the
  plate: pick the holes one by one, or a plate's face for all its M4
  holes. Only the lengths goBILDA sells can be typed. See
  [Standoffs](standoffs.md).
* Every tool's cuts (bores, holes) now change only the part being made,
  never a plate or shaft it touches.
* **Auto Pocket** cuts much faster after you press **Pocket**, above all
  on big plates. The pockets are built as solids in Fusion's memory and cut
  from the plate with a single Combine, with no sketch and no Extrude,
  which were the steps Fusion was slow at. *Cut through plate* is now the
  default. *Sketch only* draws the outlines in several small sketches
  instead of one big one. A progress window shows each step, with a
  **Stop** button that cancels and adds nothing, and `last_run.log`
  records each step as it happens.
* New tool, **DXF Export**: pick any number of plates and get one DXF file
  per plate, all in one folder, named after the plates and their thickness.
  See [DXF Export](export-dxf.md).

## v1.0

The first release:

* **Auto Pocket**: lightens a flat plate with pockets, ribs, an even frame
  along the edge and rings around the holes, in five patterns.
* **Gears**, **Pulleys**, **Belts**, **Sprockets** and **Chains**
  generators, sized for goBILDA hardware (8 mm REX shafts, 16 mm mounting
  pattern, goBILDA 8 mm steel and plastic chain).
* **FTC Toolkit**: all six tools behind one button.
