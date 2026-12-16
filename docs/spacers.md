# Spacers

[← Back to the overview](../README.md)

Makes a round spacer that fills the gap between two faces exactly: pick the
two faces and the shaft or hole it sits on. It measures the shaft and sizes
the spacer to slide over it, with a round or a hex hole, at the length of the
gap, in the right place.

![A spacer between two plates, on a shaft](img/hero_spacers.png)

**Where to find it:** **FTC Toolkit → Spacer Generator**.

## Step by step

1. Open **Spacer Generator**.
2. **Between faces**: click the two flat faces the spacer goes between, for
   example the inside faces of two plates. They must be parallel.
3. **On**: click what the spacer sits on. Any of these works:
   * a shaft: its body, its round face or the round edge at its end;
   * a hole: its round face or its round edge (a bearing hole, a bolt hole);
   * a sketch circle, a sketch point or a construction point (the spacer is
     then square to the faces);
   * a construction axis or a sketch line.
4. **Inside hole**: **Round** (the spacer turns freely on the shaft) or
   **Hex** (it is keyed to a hex or REX shaft and turns with it).
5. The sizes are filled in from what you picked (see below); type others if
   you want.
6. The box shows the gap and the spacer's size. Press **Create**: the spacer
   is a new component, on the shaft, from one face to the other.

## The sizes it picks

When **On** is a shaft (its body, its round face or the round edge at its
end), the tool measures the shaft from end to end and looks at where the
spacer is along it:

| The spacer is... | Inside | Outside |
|---|---|---|
| **over the shaft**, round hole | the shaft's diameter + 0.2 mm | inside + 4 mm (a 2 mm wall) |
| **over the shaft**, hex hole | the shaft's size across the flats + 0.2 mm | a 2 mm wall at the hole's corners |
| **past the end of the shaft** (the faces are beyond it, in line with it) | 4.2 mm, round | 8 mm (an M4 screw into the end of the shaft) |

The 0.2 mm is there so a 3D-printed spacer slides on. For example:

| Shaft | Round hole | Hex hole |
|---|---|---|
| 8 mm REX (7 mm across the flats) | 8.2 / 12.2 mm | 7.2 / 12.4 mm |
| 5 mm hex | 5.97 / 9.97 mm | 5.2 / 10.1 mm |
| 6 mm D shaft | 6.2 / 10.2 mm | 6.2 / 11.2 mm |

A round hole goes over the shaft's widest (a REX shaft's rounded corners, a
hex shaft's corners). A hex hole is turned to line up with the hex shaft's
flats.

For anything else picked as **On** (a hole, a circle, a point, an axis) it
uses 8.2 / 11 mm for a round hole and 7.2 / 12.4 mm for a hex one (for 8 mm
REX). Once you type a size yourself, it stays as you typed it, whatever you
pick next.

The box at the bottom of the window always says what it found: *over the
shaft*, *past the end of the shaft* or *not a shaft*, and the shaft's size
when it measured one. If it says *not a shaft*
for a shaft, pick the shaft's body instead (in the browser, or by clicking
it while the **On** box is active).

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Between faces** | | The two parallel faces the spacer goes between. |
| **On** | | The shaft, hole, circle, point or axis it sits on. |
| **Inside hole** | Round | Round, or Hex for a spacer keyed to a hex or REX shaft. |
| **Inside size** | from the shaft | Round hole: its diameter. Hex hole: across its flats. 0 makes a solid rod. |
| **Outside diameter** | from the shaft | See above. |
| **Gap at each end** | 0 mm | Makes the spacer that much shorter at each end, so it slides in easily (for example 0.1 mm for a printed spacer). |
| **Live preview** | On | |

## Tips for FTC

* If your printer prints holes tight, pick everything first, then type a
  slightly bigger inside size: once typed, it is not changed again.
* The spacer's name says its size, e.g. *Spacer 8.2 x 14 x 24.00 mm*, so
  you can tell several apart in the browser.
* If the gap changes later (a thicker plate, say), delete the spacer and make
  it again: it is not linked to the faces.
