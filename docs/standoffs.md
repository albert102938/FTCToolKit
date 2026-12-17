# Standoffs

[← Back to the overview](../README.md)

Puts goBILDA M4 standoffs on the holes you pick, standing square to the plate.
There are two kinds: the round 6 mm one (1501 Series) and the 8 mm REX one
(1516 Series). You can only type a length goBILDA sells, so whatever you
model, you can buy.

![goBILDA REX standoffs standing on a plate's holes](img/hero_standoffs.png)

**Where to find it:** **FTC ToolKit ▾ → Standoff Generator**.

## Step by step

1. Open **Standoff Generator**.
2. **On holes**: click the round edge of each hole the standoffs stand on,
   one after the other, on the side of the plate they go. You can pick as
   many as you want. A sketch circle works too.

   To put one on **every M4 hole of a plate** at once, click the plate's
   face instead. Every hole 3.9 to 5 mm across in that face gets a standoff;
   bigger holes (bearings, shafts) are skipped. You can mix both: the face,
   plus a few hole edges elsewhere.
3. **Standoff**: **Round 6 mm (1501 Series)** or **8 mm REX (1516 Series)**.
4. **Length**: type the length. If goBILDA doesn't sell it, the window says
   so and gives the nearest lengths it does sell.
5. If they came out on the wrong side of the plate, tick **Flip side**.
6. The box shows goBILDA's part number and how many 4-packs to buy. Press
   **Create**.

Every standoff is a copy of the same part: change one and they all change.
That also keeps the design light.

The standoff is made in one go, as a ready-made body, with no sketch and no
cut in the timeline. So it's quick, and it never changes the plate or
anything else it touches.

While the window is open, the standoffs are only drawn on screen, all from
that one body. Nothing goes into the design yet, so picking more holes stays
quick. When you press **Create**, they are added to the design, once.

## What they look like

| | Round 6 mm (1501 Series) | 8 mm REX (1516 Series) |
|---|---|---|
| Outside | Ø6 mm round | 7 mm across the flats, Ø8 mm across the rounded corners |
| Threads | M4 x 0.7, 8 mm deep at each end | M4 x 0.7, 9 mm deep at each end |
| Ends | 0.3 mm chamfer | 0.45 mm chamfer on the corners |
| Part number | 1501-0006-XXXX | 1516-4008-XXXX |

XXXX is the length × 10, so 0160 means 16 mm.

To keep the design light, the threads aren't modelled. The tapped holes are
drawn at the M4 tap drill size (Ø3.3 mm) with the drill's pointed end. Short
standoffs, where the two holes would meet, are tapped right through.

## Lengths

| Kind | Lengths goBILDA sells (mm) |
|---|---|
| Round 6 mm | 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 19, 20, 22, 24, 26, 27, 28, 30, 32, 36, 38, 40, 43, 48, 50, 54, 56, 58, 60 |
| 8 mm REX | 6, 8, 10, 12, 14, 16, 18, 19, 20, 22, 24, 26, 27, 28, 32, 36, 40, 43, 48, 50, 56, 64, 72, 80, 88, 96, 120, 144, 168, 240, 264, 288 |

These lengths come from goBILDA's product pages. If goBILDA sells a length
that isn't here, add it to the `lengths` list in `src/ftccad/standoffs.py`.

## The settings

| Setting | Default | What it does |
|---|---|---|
| **On holes** | | The round edges of the holes (or sketch circles) the standoffs stand on. |
| **Standoff** | 8 mm REX | Round 6 mm (1501 Series) or 8 mm REX (1516 Series). |
| **Length** | 16 mm | Only the lengths goBILDA sells (above). |
| **Flip side** | Off | Puts them on the other side of the plate. |
| **Live preview** | On | |

## Tips for FTC

* 43 mm and 48 mm REX standoffs fit goBILDA U-Channel: 43 mm inside it, 48 mm
  across it.
* Pick the hole's edge on the face where the standoff goes. On the far face
  of the plate, it goes on the far side.
* A sketch circle has no plate behind it, so the standoff goes along the
  sketch's normal. If it's on the wrong side, tick **Flip side**.
