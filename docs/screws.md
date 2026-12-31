# Screws

[← Back to the overview](../README.md)

Puts screws in the holes of a plate: click its face and every hole that fits
the screw gets one. The length is worked out for you, a countersunk screw
cuts its countersink into the plate, and nuts can go underneath.

![Socket head screws going into a plate's holes](img/hero_screws.png)

**Where to find it:** **FTC ToolKit ▾ → Screw Tool**.

## Step by step

1. Open **Screw Tool**.
2. **Plate or holes**: click the plate's face on the side the screw heads go.
   Every hole in it that fits the screw gets one; bearing holes and other
   sizes are left empty. For single holes, click their round edges instead.
   You can pick several plates and mix both.
3. **Screw** and **Thread**: the type of head and M3, M4 or M5 (see
   [the types](#the-types)).
4. **Goes into**: a threaded part (a standoff, a tapped hole), a lock nut or
   a plain nut. Nuts are added to the design.
5. **Other parts under it**: the thickness of anything else between the plate
   and the thread or nut. Leave 0 for the plate alone.
6. The box lists how many screws go in, their length and part number, and the
   holes left empty. Press **Create**.

While the window is open the screws are only drawn on screen. **Create** adds
them, and cuts the countersinks. All screws of one length are copies of one
part, together in one *Screws* component, so the browser stays tidy and the
design light. The threads aren't modelled.

## Which holes match

When you click a face, a hole gets a screw if it is within **Hole tolerance**
of the usual clearance hole, so holes printed a bit small or drilled a bit big
still count.

| Thread | Usual hole | Matched with the default 0.5 mm |
|---|---|---|
| M3 | 3.2 mm | 2.8 to 3.7 mm |
| M4 | 4.3 mm | 3.8 to 4.8 mm |
| M5 | 5.3 mm | 4.8 to 5.8 mm |

A hole more than 0.2 mm smaller than the screw, or nearly as wide as its
head, is never matched, whatever the tolerance.

## The length

The tool measures the plate at each hole, by following the hole's wall. It
reads only the hole, not the rest of the robot, so it is quick in any design.
Then it takes the shortest screw made that is long enough:

* into a thread: the plate + other parts + 1.25 × the screw's diameter
  (5 mm for M4);
* with a nut: the plate + other parts + the nut + one turn of thread.

Plates of different thickness picked together each get their own length. It
doesn't look for what is under the plate: type that in **Other parts under
it**. To choose the length yourself, untick **Automatic length**.

## Countersunk screws

With **Countersink the plate** on, each hole gets a 90° countersink the right
size for that head, so the screw ends flush (or **Head below the face**
deeper, 0.1 mm by default).

* It is a normal **Chamfer** feature named *Countersinks* on the plate: edit
  it or delete it like any other.
* A hole that is already countersunk isn't cut again. The screw sits in the
  countersink it has.
* If the plate is too thin for the head, the window says so. The **MISUMI
  TSARA** screws have a very low head: M4 needs only about 1.35 mm, against
  2.25 mm for an ordinary one.
* A linked plate can't be changed from this design: break its link, or untick
  the option.

## The types

| Screw | Threads | Part number |
|---|---|---|
| Socket head, goBILDA 2800 | M3, M4 | 2800-000X-XXXX |
| Button head, goBILDA 2802 | M4 | 2802-0004-XXXX |
| Low-profile socket head, goBILDA 2804 | M4 | 2804-0004-XXXX |
| Hex head, goBILDA 2813 | M4 | 2813-0004-XXXX |
| Countersunk, low head, MISUMI TSARA (Phillips) | M3, M4, M5 | TSARA4-10 for M4 x 10 |
| Countersunk, hex key (ISO 10642 / DIN 7991) | M3, M4, M5 | standard |
| Countersunk, Phillips (ISO 7046 / DIN 965) | M3, M4, M5 | standard |
| Socket head (ISO 4762 / DIN 912) | M3, M4, M5 | standard |
| Button head (ISO 7380) | M3, M4, M5 | standard |
| Low-profile socket head (DIN 7984) | M3, M4, M5 | standard |
| Hex head (ISO 4017 / DIN 933) | M3, M4, M5 | standard |
| Pan head, Phillips (ISO 7045 / DIN 7985) | M3, M4, M5 | standard |

goBILDA's M4 screws get goBILDA's nuts (2812 lock nut, 2811 plain nut); all
others get standard ones (DIN 985, ISO 4032). Only lengths that are made can
be used.

The [Buy List](buy-list.md) counts all of them: goBILDA and MISUMI ones with
their part number and link, standard ones under *Other makers* (for example
`ISO10642-M4x12`). It counts single screws, so check how many are in a pack.

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Plate or holes** | | Flat faces of plates, or round edges of single holes. |
| **Screw** | Socket head, goBILDA 2800 | The head and the maker or standard. |
| **Thread** | M4 | M3, M4 or M5. |
| **Hole tolerance** | 0.5 mm | How far a hole may be from the usual size. |
| **Countersink the plate** | On | Only for countersunk screws. |
| **Head below the face** | 0.1 mm | Only for countersunk screws. 0 = exactly flush. |
| **Goes into** | A threaded part | A threaded part, a lock nut or a plain nut. |
| **Other parts under it** | 0 mm | What else the screw goes through. |
| **Automatic length** | On | Off: type a length that is made. |
| **Live preview** | On | |

## Tips for FTC

* Put the [standoffs](standoffs.md) on the plate first, then the screws from
  the other side of the same holes, with **Goes into** on a threaded part.
* Run [Auto Pocket](auto-pocket.md) before the screws: it keeps material
  around the holes, and the countersinks don't get in its way.
* A countersink is a cone, which a flat CNC cut can't make. [Export](export-dxf.md)
  writes the hole at its normal size in the DXF; after cutting the plate,
  make the countersink with a 90° bit.
