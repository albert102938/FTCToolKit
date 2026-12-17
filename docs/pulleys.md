# Pulleys

[← Back to the overview](../README.md)

Makes a timing belt pulley for **GT2** (2 mm pitch), **GT3** (3 mm) or
**HTD 5M** (5 mm) belts, with the real tooth grooves, flanges and a shaft
hole.

![A flanged timing pulley](img/hero_pulleys.png)

**Where to find it:** **FTC ToolKit ▾ → Pulley Generator**. If you need two pulleys
*and* the belt, use [Belts](belts.md) instead: it makes all three, at the
right distance.

## Step by step

1. Open **Pulleys**.
2. Choose the **Belt** type, the number of **Teeth** and the **Belt width**.
3. Choose the **Flanges** and the **Shaft** hole
   ([shafts and mounting](shafts-and-mounting.md)).
4. Check the sizes in the box at the bottom and press **Create**.

## What the sizes mean

![Pulley from the front and cut through the middle](img/pulley_diagram.png)

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Belt** | GT2 (2 mm) | GT2, GT3 or HTD 5M. Must match your belt. |
| **Teeth** | 20 | Number of grooves. More teeth = bigger pulley. Use at least 10–12: belts wear fast on tiny pulleys. |
| **Belt width** | 6 mm | Your belt's width. GT2: 6 or 9 mm. GT3 and HTD 5M: 9 or 15 mm. |
| **Extra width** | 1 mm | The toothed part is belt width + this, so the belt doesn't rub on the flanges. |
| **Groove clearance** | 0 mm | Makes the grooves bigger. 0 for machined pulleys; 0.05–0.1 mm if a 3D printed pulley grips the belt too tightly. |
| **Flanges** | Both sides | Both sides, One side or None. Flanges keep the belt from walking off. With two pulleys, a flange on one side of each (opposite sides) is enough. |
| **Flange height** | 1.5 mm | How far the flange stands above the teeth. |
| **Flange thickness** | 1 mm | |
| **Shaft bore and mounting and hub** | 8 mm REX | See [shafts and mounting holes](shafts-and-mounting.md). |
| **Live preview** | On | |

## The box at the bottom

* **Pitch Ø** (where the belt's cords run) and **outside Ø** (tips of the
  teeth), and the flange Ø.
* **Belt travel per turn**: teeth × pitch. For example 20 teeth GT2 =
  40 mm of belt per turn of the pulley.
* Warnings if there are too few teeth.

## Tips for FTC

* **GT2** is light and common for small mechanisms; **HTD 5M** carries much
  more load (drivetrains, lifts).
* **The ratio** of two pulleys is teeth 2 ÷ teeth 1, as with gears.
* **3D printed pulleys:** print with the teeth vertical (pulley flat on the
  bed); add 0.05 mm *Groove clearance* if the belt doesn't sit down.
* **REX bore on a small pulley:** an 8 mm REX bore needs room. If the box
  says the bore is too big, add teeth or use the 5 mm hex bore.
