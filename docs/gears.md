# Gears

[← Back to the overview](../README.md)

Makes **spur**, **helical** and **double helical (herringbone)** involute
gears, and if you want, the gear that meshes with it, already at the right
centre distance and turned so the teeth mesh.

![A gear pair](img/hero_gears.png)

**Where to find it:** **FTC ToolKit ▾ → Gear Generator**.

## Step by step

1. Open **Gears**.
2. Choose the **Gear type** and set **Teeth**, **Module** and **Face width**.
3. For a pair, set **Mating gear → Teeth** (0 = no second gear).
4. Choose the **Shaft** hole (default: goBILDA 8 mm REX) and, if you want,
   **Mounting holes** and a **hub** ([shafts and mounting](shafts-and-mounting.md)).
5. Watch the live preview and the box at the bottom (sizes, centre distance,
   ratio, warnings), then press **Create**.

The gear is a new component at the origin; the mating gear is another new
component on +X at the centre distance. Move them into place together.

## How gears are sized

![Pitch circles, centre distance and diameters](img/gears_diagram.png)

Everything follows from **teeth** and **module** (the tooth size):

| | Formula | Example: 14T and 28T, module 2 |
|---|---|---|
| Pitch Ø | teeth × module | 28 mm and 56 mm |
| Outside Ø | pitch Ø + 2 × module | 32 mm and 60 mm |
| Centre distance | (teeth 1 + teeth 2) × module ÷ 2 | 42 mm |
| Ratio | teeth 2 ÷ teeth 1 | 2 : 1 (the 28T turns at half speed, with twice the torque) |

Two gears only mesh if they have the **same module** and **pressure
angle**. Helical gears also need the **same helix angle** and **opposite
hands**; the mating gear gets the opposite hand automatically.

## Gear types

![Spur, helical and double helical teeth seen from the side](img/gear_types.png)

| Type | Good for | Watch out |
|---|---|---|
| **Spur** | Simple, efficient, easy to print and machine | A bit noisier |
| **Helical** | Quieter and smoother, more teeth in contact | Pushes the shaft sideways (axial load): support it with a bearing or collar |
| **Double helical** | Quiet like helical, and the two halves cancel the sideways push | Needs both gears lined up exactly in the axial direction |

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Gear type** | Spur | Spur, Helical or Double helical (herringbone). |
| **Teeth** | 20 | Number of teeth. Under 17 the bottom of the teeth gets undercut (weaker): the box warns you and suggests a profile shift. |
| **Module** | 1 mm | The tooth size: pitch Ø ÷ teeth. Bigger module = bigger, stronger teeth. |
| **Pressure angle** | 20° | The tooth's slope. Leave it at 20° unless you match a gear that uses another. |
| **Helix angle** | 20° | Helical types only: how much the teeth lean. 15–30° is usual. |
| **Helix direction** | Right hand | Helical types only. The mating gear gets the opposite hand. |
| **Face width** | 8 mm | How thick the gear is. |
| **Backlash** | 0.1 mm | Play between two meshing gears (each tooth is thinned by half of it). 0.1–0.2 mm for 3D printed gears. |
| **Profile shift** | 0 | Moves the teeth outwards (+) or inwards (–), in modules. +0.3 to +0.5 makes small gears (under 17 teeth) stronger. The centre distance follows. |
| **Mating gear → Teeth** | 0 | 0 = none. Otherwise the second gear is made, at the right distance, meshing. |
| **Mating gear → Profile shift** | 0 | The second gear's own profile shift. |
| **Shaft bore and mounting and hub** | 8 mm REX | See [shafts and mounting holes](shafts-and-mounting.md). |
| **Live preview** | On | Shows the gear as you type. What you see is kept when you press **Create**. |

## The box at the bottom

* For each gear: **pitch Ø**, **outside Ø** and **root Ø** (bottom of the
  teeth), plus warnings (undercut, pointed teeth).
* For helical gears: how far the teeth turn across the face.
* For a pair: **centre distance** and **ratio**. Use the centre distance
  to place the shaft holes in your plates.

## Tips for FTC

* **3D printed:** module 1 to 1.5, face width 6–10 mm, backlash 0.15 mm.
  Print flat; helical and herringbone print well without supports.
* **Machined (aluminium, Delrin):** match the module to your cutter; backlash
  0.05–0.1 mm.
* **Small pinion?** Use at least 12 teeth, with a profile shift of +0.3 to
  +0.5 below 17 teeth.
* **Bore:** the REX bore needs a gear big enough for material round it: the
  box tells you if the bore is too big for the gear.
