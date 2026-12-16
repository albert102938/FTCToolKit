# Belts

[← Back to the overview](../README.md)

Makes a closed **GT2**, **GT3** or **HTD 5M** timing belt around two
pulleys, with its teeth sitting in the pulley grooves, at the **exact centre
distance** for a belt you can buy. It can make both pulleys too.

![A belt drive](img/hero_belts.png)

**Where to find it:** **FTC Toolkit → Belts**.

## Step by step

1. Open **Belts** and choose the **Belt** type.
2. Set **Pulley 1 teeth** and **Pulley 2 teeth**.
3. Choose **Size by**:
   * **Belt length (teeth)** if you already have a belt: enter its number of
     teeth and the centre distance is worked out.
   * **Centre distance** if your shafts are already placed: enter the distance
     you want; the box shows the two nearest belts you can buy and their exact
     distances, and the nearest one is used.
4. Leave **Also make both pulleys** on to get the pulleys too (with
   **Flanges** and the **Shaft** hole).
5. Press **Create**. The belt and each pulley are separate components:
   pulley 1 at the origin, pulley 2 on +X.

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
