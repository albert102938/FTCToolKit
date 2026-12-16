# Spacers

[← Back to the overview](../README.md)

Makes a round spacer that fills the gap between two faces exactly: pick the
two faces, pick the shaft or hole it sits on, type its inside and outside
diameters. It is made at the length of the gap, in the right place.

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
4. The diameters are filled in from what you picked (see below); type
   others if you want.
5. The box shows the gap and the spacer's size. Press **Create**: the spacer
   is a new component, on the shaft, from one face to the other.

## The sizes it picks

When **On** is a shaft (its body, its round face or the round edge at its
end), the tool measures the shaft from end to end and looks at where the
spacer is along it:

| The spacer is... | Inside / outside diameter | For |
|---|---|---|
| **over the shaft** (the faces are along the shaft) | **8.2 / 11 mm** | sliding over an 8 mm REX shaft |
| **past the end of the shaft** (the faces are beyond it, in line with it) | **4.2 / 8 mm** | an M4 screw going into the end of the shaft |

For anything else picked as **On** (a hole, a circle, a point, an axis) it
uses 8.2 / 11 mm. Once you type a diameter yourself, it stays as you typed
it, whatever you pick next.

The box at the bottom of the window always says what it found: *over the
shaft*, *past the end of the shaft* or *not a shaft*. If it says *not a shaft*
for a shaft, pick the shaft's body instead (in the browser, or by clicking
it while the **On** box is active).

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Between faces** | | The two parallel faces the spacer goes between. |
| **On** | | The shaft, hole, circle, point or axis it sits on. |
| **Inside diameter** | 8.2 or 4.2 mm | The hole through it (see above). 0 makes a solid rod. |
| **Outside diameter** | 11 or 8 mm | See above. |
| **Gap at each end** | 0 mm | Makes the spacer that much shorter at each end, so it slides in easily (for example 0.1 mm for a printed spacer). |
| **Live preview** | On | |

## Tips for FTC

* For a printed spacer on a shaft, add about 0.2 mm to the shaft size for
  the inside diameter.
* The spacer's name says its size, e.g. *Spacer 8.2 x 14 x 24.00 mm*, so
  you can tell several apart in the browser.
* If the gap changes later (a thicker plate, say), delete the spacer and make
  it again: it is not linked to the faces.
