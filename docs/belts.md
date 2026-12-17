# Belts

[← Back to the overview](../README.md)

Makes a closed **GT2**, **GT3** or **HTD 5M** timing belt around two
pulleys, with its teeth sitting in the pulley grooves, at the **exact centre
distance** for a belt you can buy. It can make both pulleys too.

![A belt drive](img/hero_belts.png)

**Where to find it:** **FTC ToolKit ▾ → Belt Generator**.

## Step by step

1. Open **Belts** and choose the **Belt** type.
2. Set **Pulley 1 teeth** and **Pulley 2 teeth**.
3. Choose **Size by**:
   * **Belt length (teeth)** if you already have a belt: enter its number of
     teeth and the centre distance is worked out.
   * **Centre distance** if your shafts are already placed: enter the distance
     you want; the box shows the two nearest belts you can buy and their exact
     distances, and the nearest one is used.
   * Shafts already in the design? Pick them instead: see
     [on shafts you already have](#on-shafts-you-already-have).
4. Leave **Also make both pulleys** on to get the pulleys too (with
   **Flanges** and the **Shaft** hole).
5. Press **Create**. The belt and each pulley are separate components:
   pulley 1 at the origin, pulley 2 on +X.

## On shafts you already have

If the shafts are already in your design, the drive can be built on them:

1. In **Place on shafts**, pick **shaft 1**, then **shaft 2**. A shaft can be
   * a round shaft, or the round face of a bore or bearing,
   * a hex, REX or D shaft body (click the shaft itself),
   * the shaft's component, also a linked one (click it in the browser),
   * a construction axis or a sketch line.
2. The two shafts must be parallel. Their distance apart replaces **Size by**:
   the nearest belt you can buy is used, and the box says how far its exact
   centre distance is from your shafts (*tight* if it is shorter, *slack* if
   longer).
3. Pulley 1 goes on shaft 1, pulley 2 on shaft 2, and the belt in between. The
   belt keeps its own exact length, laid out from shaft 1, so when it is a
   little shorter or longer than the shafts are apart it sits that much off
   shaft 2.
4. Drag the **arrow** on shaft 1, or type a distance in **Move along
   shafts**, to slide the drive along the shafts. While you drag, the
   preview shows plain stand-ins (no teeth), so it follows the mouse
   quickly; the real parts are made when you press **Create**.

Clear the selection to go back to building the drive at the origin.

## How a belt drive is sized

![Two pulleys, the belt and the centre distance](img/belt_diagram.png)

* **Belt length** = belt teeth × pitch. A 110-tooth GT2 belt is 220 mm long.
  Belts are sold by their number of teeth (or this length).
* **Centre distance**: the distance between the two shafts. It comes out of
  the belt length and the two pulleys. The tool works it out exactly, and
  that is where to put your shaft holes.
* **Ratio** = pulley 2 teeth ÷ pulley 1 teeth.

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Place on shafts** | None | Two parallel shafts to build the drive on, and **Move along shafts** (see above). |
| **Belt** | GT2 (2 mm) | GT2, GT3 or HTD 5M. |
| **Pulley 1 teeth / Pulley 2 teeth** | 20 / 20 | |
| **Size by** | Belt length | *Belt length (teeth)* or *Centre distance* (see the steps above). |
| **Belt teeth** | 100 | The belt you have (with *Belt length*). |
| **Centre distance** | 80 mm | The distance you want (with *Centre distance*). |
| **Belt width** | 6 mm | |
| **Model the belt teeth** | On | Off: a plain band, faster for very long belts. |
| **Also make both pulleys** | On | Makes both pulleys, turned so the belt's teeth sit in their grooves. |
| **Flanges** | Both sides | For the pulleys made here. |
| **Shaft bore and mounting** | 8 mm REX | For the pulleys made here. See [shafts and mounting](shafts-and-mounting.md). |
| **Live preview** | On | |

## The box at the bottom

* The **belt** (teeth and length) and the exact **centre distance**.
* With *Centre distance*: the distance you asked for needs a certain number of
  teeth, so the box lists the nearest belts and the distance each one gives.
* The **ratio**.
* **Teeth in mesh on the smaller pulley**: with fewer than 6, the belt can
  skip under load. Use a bigger small pulley or move the shafts further
  apart.

## Tips for FTC

* **Tension:** design a way to adjust the centre distance a little (slotted
  holes or a tensioner); a belt at the exact theoretical distance is often a
  bit loose in practice.
* **Buy the belt first**, then design around its tooth count with
  *Belt length*.
* For long belts, turn off *Model the belt teeth* while you design, and turn
  it on for the final model.
