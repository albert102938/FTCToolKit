# Chains

[← Back to the overview](../README.md)

Makes a closed roller chain around two sprockets, **link by link**, at the
**exact centre distance** for its number of links, and optionally both
sprockets. Chains: **goBILDA 8 mm steel** (3308 series) and **goBILDA 8 mm
plastic** (3309 series), **#25** (ServoCity) and **#35**.

![A chain drive](img/hero_chains.png)

**Where to find it:** **FTC ToolKit ▾ → Chain Generator**. It works like
[Belts](belts.md).

## Step by step

1. Open **Chains** and choose the **Chain**.
2. Set **Sprocket 1 teeth** and **Sprocket 2 teeth**.
3. Choose **Size by**:
   * **Chain length (links)** if you know the chain length: the centre distance
     is worked out.
   * **Centre distance** if your shafts are already placed: the nearest chain
     at or above that distance is used, and the box shows the two nearest
     chains and their distances.
   * Shafts already in the design? Pick them instead: see
     [on shafts you already have](#on-shafts-you-already-have).
4. Leave **Also make both sprockets** on to get the sprockets too (with
   **Tooth width**, **Shaft** hole and **Mounting holes**).
5. Press **Create**. The chain and each sprocket are separate components:
   sprocket 1 at the origin, sprocket 2 on +X.

## On shafts you already have

If the shafts are already in your design, the drive can be built on them:

1. In **Place on shafts**, pick **shaft 1**, then **shaft 2**. A shaft can be
   * a round shaft, or the round face of a bore or bearing,
   * a hex, REX or D shaft body (click the shaft itself),
   * the shaft's component, also a linked one (click it in the browser),
   * a construction axis or a sketch line.
2. The two shafts must be parallel. Their distance apart replaces **Size by**:
   the nearest chain at or above that distance is used, and the box says how
   much longer it is than your shafts are apart (the slack to take up).
3. Sprocket 1 goes on shaft 1, sprocket 2 on shaft 2, and the chain in between. The
   chain keeps its own exact length, laid out from shaft 1, so when it is a
   little shorter or longer than the shafts are apart it sits that much off
   shaft 2.
4. Drag the **arrow** on shaft 1, or type a distance in **Move along
   shafts**, to slide the drive along the shafts. While you drag, the
   preview shows plain stand-ins (no teeth), so it follows the mouse
   quickly; the real parts are made when you press **Create**.

Clear the selection to go back to building the drive at the origin.

## How a chain drive is sized

![Two sprockets, the chain and the centre distance](img/chain_diagram.png)

* **Chain length** = links × pitch. 40 links of 8 mm chain = 320 mm.
* **Centre distance**: where to put the two shafts. The tool lays the chain
  out tight, every link exactly one pitch long and every roller in a sprocket
  seat, and measures the distance from that.
* **Ratio** = sprocket 2 teeth ÷ sprocket 1 teeth.

## Steel or plastic chain

![goBILDA steel and plastic chain on the same sprockets](img/chain_types.png)

| | Steel (3308 series) | Plastic (3309 series) |
|---|---|---|
| Links | Inner and outer links alternate | Every link is the same moulded piece |
| Number of links | **Even** (an odd chain needs an offset link) | **Any** |
| Modelled as | Rollers, inner plates, outer plates and pins | goBILDA's moulded links (below) |
| Sprockets | Same 8 mm sprockets | Same 8 mm sprockets |

The plastic link follows goBILDA's drawing: 8 mm pitch, 6.5 mm tall, 9 mm
wide. A narrow end holds a Ø5 mm roller and two pins, then a Z-shaped step
leads to a wide end that wraps round the next link and takes its pins in
Ø3 mm holes. Each link is its own body, free to turn on its neighbours.

![goBILDA plastic chain link, from above and from the side](img/plastic_link.png)

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Place on shafts** | None | Two parallel shafts to build the drive on, and **Move along shafts** (see above). |
| **Chain** | goBILDA 8 mm steel | goBILDA 8 mm steel, goBILDA 8 mm plastic, #25 (ServoCity), #35. |
| **Sprocket 1 teeth / Sprocket 2 teeth** | 14 / 28 | |
| **Size by** | Chain length | *Chain length (links)* or *Centre distance*. |
| **Chain links** | 60 | Steel: even numbers only. Plastic: any number. |
| **Centre distance** | 100 mm | The distance you want (with *Centre distance*). |
| **Also make both sprockets** | On | Makes both sprockets, turned so the rollers sit in their seats. |
| **Tooth width** | 2.6 mm | Sprocket thickness. The chain is centred on it. |
| **Seat clearance** | 0.05 mm | Extra room round each roller. |
| **Tooth side profile** | On | See [Sprockets](sprockets.md). |
| **Shaft bore and mounting** | 8 mm REX | See [shafts and mounting holes](shafts-and-mounting.md). |
| **Live preview** | On | |

## The box at the bottom

* The **links**, the chain length and the exact **centre distance**.
* With *Centre distance*: the two nearest chains and their distances.
* Pitch Ø of both sprockets and the **ratio**.
* **Teeth engaged on the smaller sprocket**: 5 or more is recommended.

## Tips for FTC

* **Tension:** plan a tensioner or slotted holes. A chain at the exact
  theoretical distance is often slightly loose once it has run in.
* **Long chains are many bodies:** a 100-link chain is a lot of geometry. If
  Fusion slows down, hide the chain component while you work on the rest.
* **Plastic chain** is lighter and quieter, and any length works; **steel**
  takes more load.
