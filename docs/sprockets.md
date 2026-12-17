# Sprockets

[← Back to the overview](../README.md)

Makes roller chain sprockets with the real tooth shape (ANSI) and the
rounded tooth sides of machined sprockets, for **goBILDA 8 mm chain**
(steel or plastic, same sprockets), **#25** (ServoCity) and **#35** chain.
It can make a second sprocket at the exact centre distance for a whole number
of links, and sketch the chain path.

![A sprocket with goBILDA mounting holes](img/hero_sprockets.png)

**Where to find it:** **FTC ToolKit ▾ → Sprocket Generator**. If you need two sprockets
*and* the chain itself, use [Chains](chains.md).

## Step by step

1. Open **Sprockets**, choose the **Chain** and the number of **Teeth**.
2. Leave **Thickness** as filled in for that chain, unless you need it
   thinner or thicker.
3. *(Optional)* For a second sprocket, set **Second sprocket → Teeth** and
   either the **Chain links** or the **Centre distance**.
4. Choose the **Shaft** hole and **Mounting holes**
   ([shafts and mounting](shafts-and-mounting.md)).
5. Press **Create**.

## What the sizes mean

![Pitch circle, outside diameter and the tooth side profile](img/sprocket_diagram.png)

* **Pitch Ø**: the circle through the roller centres. Two sprockets at the
  right centre distance have their chain on these circles.
* **Outside Ø**: the tips of the teeth; leave room for it plus the chain.
* **Tooth side profile**: the teeth get narrower towards the tip, so the
  chain finds its way onto them.

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Chain** | goBILDA 8 mm steel | goBILDA 8 mm steel (3308 series), goBILDA 8 mm plastic (3309 series), #25 (ServoCity), #35. |
| **Teeth** | 14 | At least 8; 12+ runs smoother and wears the chain less. |
| **Thickness** | 2.6 mm | The tooth width. It is filled in when you pick a chain: 2.6 mm for 8 mm chain, 2.8 mm for #25, 4.3 mm for #35. It must fit between the chain's inner plates. |
| **Seat clearance** | 0.05 mm | Extra room round each roller. Raise it a little (0.1–0.2 mm) for 3D printed sprockets. |
| **Tooth side profile** | On | Rounds the teeth off towards the tip on both faces, like goBILDA's machined sprockets. Off: flat-sided teeth. |
| **Second sprocket → Teeth** | 0 | 0 = none. Otherwise a second sprocket is made on +X. |
| **Size by** | Chain length | *Chain length (links)* or *Centre distance*. |
| **Chain links** | 60 | Steel chain: use an even number (an odd one needs an offset link). Plastic chain: any number. |
| **Centre distance** | 100 mm | Rounded up to the next number of links that fits (even for steel chain). |
| **Sketch the chain path** | On | A sketch of the chain's pitch line round both sprockets, for checking clearances. |
| **Shaft bore and mounting and hub** | 8 mm REX | See [shafts and mounting holes](shafts-and-mounting.md). |
| **Live preview** | On | |

## Tips for FTC

* goBILDA's **steel and plastic** 8 mm chains run on the **same sprockets**:
  choose either; the teeth are the same.
* **To bolt a sprocket to a goBILDA hub**, use a **14 mm round hole** and the
  **goBILDA 16 mm** mounting holes (the hub's boss goes in the round hole).
* **3D printed:** *Seat clearance* 0.1–0.15 mm, and keep *Tooth side
  profile* on.
* At least **5 teeth** of the small sprocket should be in contact with the
  chain; [Chains](chains.md) shows how many there are.
