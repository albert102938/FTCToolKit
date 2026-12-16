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
   * a shaft: its round face, or the shaft body for a hex, REX or D shaft;
   * a hole: its round face or its round edge (a bearing hole, a bolt hole);
   * a sketch circle, a sketch point or a construction point (the spacer is
     then square to the faces);
   * a construction axis or a sketch line.
4. Type the **Inside diameter** and **Outside diameter**.
5. The box shows the gap and the spacer's size. Press **Create**: the spacer
   is a new component, on the shaft, from one face to the other.

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Between faces** | | The two parallel faces the spacer goes between. |
| **On** | | The shaft, hole, circle, point or axis it sits on. |
| **Inside diameter** | 8.2 mm | The hole through it. 8.2 mm slides over an 8 mm REX shaft, 4.2 mm over an M4 screw. 0 makes a solid rod. |
| **Outside diameter** | 14 mm | |
| **Gap at each end** | 0 mm | Makes the spacer that much shorter at each end, so it slides in easily (for example 0.1 mm for a printed spacer). |
| **Live preview** | On | |

## Tips for FTC

* For a printed spacer on a shaft, add about 0.2 mm to the shaft size for
  the inside diameter.
* The spacer's name says its size, e.g. *Spacer 8.2 x 14 x 24.00 mm*, so
  you can tell several apart in the browser.
* If the gap changes later (a thicker plate, say), delete the spacer and make
  it again: it is not linked to the faces.
