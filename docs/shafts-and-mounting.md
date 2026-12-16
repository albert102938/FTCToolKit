# Shafts, mounting holes and hubs

[← Back to the overview](../README.md)

Gears, pulleys and sprockets (and the pulleys and sprockets that Belts and
Chains make) share the same **Shaft bore and mounting** section.

![The four shaft holes and the goBILDA 16 mm mounting pattern](img/bores.png)

## Shaft

| Choice | Size | Use it for |
|---|---|---|
| **8 mm REX** (default) | 7 mm hex with its corners rounded to 8 mm | goBILDA's REX shafts: the part drives the shaft directly |
| **5 mm hex** | 5 mm across flats | REV and other 5 mm hex shafts and motor outputs |
| **6 mm D** | Ø6 mm with a flat at 5.5 mm | D-shaft motors and servos |
| **Round hole** | Any diameter, 14 mm by default | A **bearing** (goBILDA's 8 mm bore flanged bearings sit in a 14 mm hole), or the boss of a goBILDA **hub** |

| Setting | Default | What it does |
|---|---|---|
| **Hole diameter** | 14 mm | Only for *Round hole*. |
| **Clearance** | 0.1 mm | Added on every side of the hole. About 0.1 mm for a 3D printed part. Machined parts can use less. |

## Mounting holes

| Choice | What it is |
|---|---|
| **None** (default) | Just the shaft hole. |
| **goBILDA 16 mm square** | 4 holes for **M4** screws (Ø4.3 mm) on the corners of a 16 mm square, to bolt the part to a goBILDA hub. Use it with a **14 mm round hole** for the hub's boss. |

The tool checks that the holes fit: if the part is too small for the bore or
the mounting holes, or the holes would cut into each other, the box at the
bottom says so and **Create** stays disabled.

## Hub

Gears, Pulleys and Sprockets can also get a **hub**: a round boss on one
face, for set screws or extra bearing length.

| Setting | Default | What it does |
|---|---|---|
| **Hub diameter** | 0 | 0 = no hub. |
| **Hub length** | 0 | How far the hub sticks out of one face. |

## Which one for goBILDA parts?

* Part **straight on a REX shaft**: *8 mm REX*, no mounting holes.
* Part **bolted to a goBILDA hub**: *Round hole* 14 mm and *goBILDA 16 mm
  square* mounting holes.
* Part **spinning freely on a bearing**: *Round hole* 14 mm (goBILDA 8 mm bore
  flanged bearing) and press the bearing in.
