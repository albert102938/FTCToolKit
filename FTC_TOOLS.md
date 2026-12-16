# FTC gear, pulley, belt, sprocket and chain generators for Fusion 360

Five more tools next to Auto Pocket. The easiest way to get them is the
**FTC Toolkit** add-in, which holds all six tools behind one button (see
[Installing](#installing)). Each tool is also still available as its own
add-in:

| Add-in | Makes |
| --- | --- |
| **FTC Gear Generator** (`FTCGears`) | Spur, helical and double-helical (herringbone) involute gears, optionally with the gear it meshes with, placed at the right centre distance |
| **FTC Pulley Generator** (`FTCPulleys`) | GT2, GT3 and HTD 5M timing belt pulleys with flanges |
| **FTC Belt Generator** (`FTCBelts`) | A closed GT2 / GT3 / HTD 5M belt around two pulleys, at the exact centre distance for its tooth count, optionally with both pulleys |
| **FTC Sprocket Generator** (`FTCSprockets`) | Sprockets for goBILDA's 8 mm chain (steel or plastic), #25 and #35, with the real tooth profile, optionally a second one at the exact centre distance for a whole number of links |
| **FTC Chain Generator** (`FTCChains`) | A closed goBILDA 8 mm (steel or plastic), #25 or #35 roller chain around two sprockets, with rollers, plates and pins, at the exact centre distance for its number of links, optionally with both sprockets |

Gears, pulleys and sprockets all get a **shaft bore**, with clearance:

* **8 mm REX** (goBILDA's shaft: a 7 mm hex with its corners rounded to
  8 mm), the default;
* **5 mm hex**;
* **6 mm D**;
* **Round hole** of any diameter, 14 mm by default (a goBILDA 8 mm bearing).

They can also get **mounting holes**: goBILDA's 16 mm square pattern (4 holes
for M4 screws at the corners of a 16 mm square), to bolt the part to a goBILDA
hub, usually with a 14 mm round hole for the hub. Gears, pulleys and
sprockets can also have a **hub**.

Each button's icon shows the part it makes, and hovering it shows a bigger
picture, like Fusion's own commands. Every part goes into its own new
component. A plate made with them can then be lightened with Auto Pocket.

![Gears, pulleys, a belt drive and a chain drive](docs/ftc_tools.png)

## Installing

### FTC Toolkit (all six tools, one button)

1. Download **`FTCToolkit.zip`** from this branch and unzip it. You get a
   folder named `FTCToolkit` that holds `FTCToolkit.py`, `FTCToolkit.manifest`
   and one sub-folder per tool.
2. In Fusion press **Shift+S**, open the **Add-Ins** tab and click the green
   **+** next to *My Add-Ins*.
3. Select the `FTCToolkit` folder itself (not the folder around it), then
   **Run**. Tick **Run on Startup** to keep it.
4. If you installed the separate add-ins before (Auto Pocket, FTCGears, ...),
   **Stop** them and untick their **Run on Startup**, or you get their
   buttons as well.

An **FTC Toolkit** button appears in **Solid → Create**. It opens a small menu
with one row per tool: Auto Pocket, Gears, Pulleys, Belts, Sprockets and
Chains. Hover a row to see a picture of what it makes; click it and the menu
closes and that tool's full dialog opens.

### One tool on its own

Same as Auto Pocket, once per add-in:

1. Download the ZIP from this branch (`FTCGears.zip`, `FTCPulleys.zip`,
   `FTCBelts.zip`, `FTCSprockets.zip`, `FTCChains.zip`) and unzip it. You get a folder with the
   same name, holding e.g. `FTCGears.py` and `FTCGears.manifest`.
2. In Fusion press **Shift+S**, open the **Add-Ins** tab and click the green
   **+** next to *My Add-Ins*.
3. Select that folder itself (not the folder around it), then **Run**. Tick
   **Run on Startup** to keep it.

The separate add-ins' buttons appear in **Solid → Create**. Each dialog shows the key sizes
(pitch and outside diameters, centre distance, belt or chain length) and
warnings as you type, and has a **Live preview**: what you see in the preview is
kept when you press **Create**, so nothing is built twice. Your last settings are
remembered.

## Gear Generator

* **Teeth, module, pressure angle.** Module = pitch diameter / teeth (in mm).
  Gears only mesh with the same module and pressure angle (almost always 20°).
* **Gear type.** Spur; Helical (helix angle and direction); Double helical,
  where each half turns the opposite way from the middle, so there is no axial
  thrust.
* **Backlash.** Play between two meshing gears; each tooth is thinned by half
  of it. 0.1–0.2 mm suits 3D-printed gears.
* **Profile shift.** Moves the teeth outwards (+) or inwards (−). Below 17
  teeth (at 20°) the roots of a normal gear are undercut. The dialog says so
  and tells you the shift that avoids it.
* **Mating gear.** Give its tooth count and it is made too: placed on +X at the
  working centre distance (shift included), turned so the teeth mesh. Helical
  mates get the opposite hand.

The teeth are generated the way a real gear cutter makes them: a standard rack
(straight flanks at the pressure angle, rounded tip) rolls around the pitch
circle, and the tooth is whatever it never touches. That gives the exact
involute (checked against the textbook formula) plus the true root fillet and
undercut. The tests turn pairs of gears through a full tooth and check that
they never overlap.

Helical gears are made with **Sweep** and a twist angle (a straight path along
the gear's axis). If your Fusion has no twist option on Sweep, the add-in
switches to a **Loft** through turned copies of the tooth outline. Herringbone
gears are two such halves swept out from the middle.

## Pulley Generator

* **Belt**: GT2 (2 mm), GT3 (3 mm) or HTD 5M (5 mm).
* **Teeth, belt width, extra width.** The toothed part is belt width + extra.
* **Flanges** on both sides, one side or none, with height (above the teeth)
  and thickness. On a two-pulley drive, one flange on each pulley, on opposite
  sides, is enough.
* **Groove clearance** makes the grooves bigger. Leave it at 0 for machined
  pulleys; try 0.05–0.1 mm if a 3D-printed pulley grips the belt too tightly.

The outside diameter is N × pitch / π − 2 × pitch line offset (GT2 20T =
12.22 mm, as published). Each groove is a round bottom the size of the belt
tooth tip, two flanks that open slightly outwards and fillets onto the outside
diameter. Pitch, pitch line offset, tooth height and tip radius are the
published belt sizes. The flank angle and fillets are close approximations, so
**print one test pulley** with your belt before printing a batch.

## Belt Generator

* **Pulley 1 / pulley 2 teeth** and the belt profile.
* **Size by**:
  * **Belt length (teeth)**: the centre distance follows.
  * **Centre distance**: you give the distance you would like. The add-in
    uses the nearest whole belt and shows both nearest belts with their exact
    distances.
* **Model the belt teeth**: off gives a plain band, which is faster for long
  belts.
* **Also make both pulleys**: same flanges and bore for both, turned so the
  belt teeth sit in their grooves.

Pulley 1 is at the origin and pulley 2 on +X. The belt's pitch line is exactly
N × pitch long (two pitch-circle arcs and the two outer tangents), so the
distance shown is the real one for that belt. Also shown: the ratio, and how
many teeth are in mesh on the smaller pulley (6 or more is recommended).

## Sprocket Generator

* **Chain**: goBILDA's 8 mm pitch chain, **steel** (3308 series, ISO 05B) or
  **plastic** (3309 series); #25 (1/4 in, ServoCity) or #35 (3/8 in).
  goBILDA's steel and plastic chains run on the same sprockets, so the teeth
  are the same for both. Thickness defaults to a typical tooth width for the
  chain.
* **Seat clearance** gives the rollers extra room (raise it a little for
  3D-printed sprockets).
* **Tooth side profile** (on by default) rounds every tooth off towards its
  tip on both faces, as machined sprockets such as goBILDA's are, so the chain
  finds its way onto the teeth. Turn it off for flat-sided teeth.
* **Second sprocket**: its teeth, and either the **chain length in links** or
  a **centre distance** (rounded up to the next number of links, even for
  steel chain; plastic chain can have any number). It is
  placed on +X at the exact centre distance for that chain, turned so a roller
  sits in a seat of both. **Sketch the chain path** adds the chain's pitch line.

Tooth form (ANSI B29.1), in the plane:

* Each roller seat is an arc a little larger than the roller (1.005 × roller
  + 0.003 in).
* Each flank is an arc centred on the next roller, so it runs smoothly into
  the seat.
* The tips are cut at the ANSI outside diameter, P (0.6 + cot(180°/N)).

And across the tooth (the tooth side profile): an arc of radius P on each
face that narrows the tip by 0.1 P per side (less on thin plates).

## Chain Generator

Works like the belt generator:

* **Chain**, **Sprocket 1 / 2 teeth**, and either the **chain length in
  links** or a **centre distance**: the nearest chain at or above it is
  used, and the dialog shows the two nearest chains and their centre
  distances. Steel chain needs an even number of links (an odd one needs an
  offset link); goBILDA's plastic chain can have any number, since all its
  links are the same.
* The chain is laid out tight: every link exactly one pitch long, every
  roller on a straight span or in a sprocket seat. The centre distance comes
  from that layout and agrees with the standard chain length formula to
  within 0.02 %.
* Steel chain is modelled as rollers, inner plates, outer plates and pins;
  goBILDA plastic chain as its moulded links (below). Either way it is one
  body, in its own component, centred on the sprocket teeth.
* **Also make both sprockets** builds them with the same options as the
  sprocket generator, turned so the rollers sit in their seats.
* The dialog shows the ratio and how many teeth the chain wraps on the smaller
  sprocket.

Chain sizes used (ISO 606 / ANSI): goBILDA 8 mm steel (05B) roller 5.0 mm,
3.0 mm between the inner plates, pin 2.31 mm, plates 0.8 × 7.1 mm; goBILDA
8 mm plastic: see below; #25 3.30 / 3.18 / 2.31 mm, plates 0.76 × 5.9 mm;
#35 5.08 / 4.77 / 3.58 mm, plates 1.27 × 9.0 mm.

goBILDA plastic chain (3309 series), from goBILDA's link drawing: every link
is the same moulded piece, 8 mm pitch, 6.5 mm tall and 9 mm wide overall.
Its **narrow end** holds a Ø5 mm roller between two 1.45 mm plates (3.1 mm
apart), with a Ø3 mm pin standing out of each plate. The plates then step
outwards in a Z-shaped **joggle** into the **wide end**, which wraps round
the next link's narrow end (0.1 mm clear of it) and takes its pins in its
Ø3 mm holes. The pins are modelled Ø2.8 mm, so they sit loose in the holes
and every link is its own body, free to turn on its neighbours. The small
fillets of the moulding are left off.

## Limits

* These add-ins have been checked with automated tests and a stand-in for
  Fusion's API, but haven't been run in Fusion itself yet. If something fails,
  the error is shown and also written to `last_run.log` in the add-in's folder.
  Please send it.
* The shaft presets are nominal sizes. Check them against your hardware and
  set the clearance for how you make the part.
* Gears: external gears only (no internal gears or racks). Pulleys, belts
  and chains: two-wheel drives only (no idlers or tensioners).
* goBILDA's own drawings weren't available while writing this. The 8 mm
  chain is the standard 05B and the teeth follow the ANSI tooth form; the
  8 mm REX bore is a 7 mm hex rounded to 8 mm; the mounting holes are 4 ×
  Ø4.3 mm at the corners of a 16 mm square. Check one printed or cut part
  against your hardware before making many.

## Development

The geometry is plain Python in `shared/ftccad` and is shared by the five
add-ins:

* `gears.py`, `timing.py`, `sprockets.py`, `bores.py`: tooth and bore outlines.
* `drive.py`: belt length and centre distance, belt outline.
* `build.py`, `parts.py`, `addin.py`: the Fusion side.

Fusion loads each add-in folder on its own, so each carries a copy of
`ftccad`. **Edit `shared/ftccad`, then run `tools/sync_shared.py`.** A test
fails if the copies differ.

```bash
python tests/test_ftccad.py
```

```bash
python tests/test_ftc_addins_mock.py
```

```bash
python tests/test_toolkit_mock.py
```

```bash
python tools/make_zips.py
```

* `tests/test_ftccad.py`: the involute matches the formula; gear pairs don't
  interfere; pulleys, belts, sprockets and bores are closed outlines with the
  published sizes; belt teeth sit in the pulley grooves; chain links are
  exactly one pitch, no roller runs into a tooth and the link plates of a
  layer never touch.
* `tests/test_ftc_addins_mock.py`: runs every add-in against a fake `adsk`.
  Each dialog builds, reads back and validates; every sketch is closed chains
  of shared sketch points; features run in order, with both the Sweep and the
  Loft way of making helical gears.
* `tools/make_ftc_icons.py` draws the toolbar icons and
  `tools/make_toolclips.py` the tooltip pictures (all add-ins, Auto Pocket's
  too).
  `tools/render_ftc_preview.py` draws `docs/ftc_tools.png`.
  `tools/make_zips.py` syncs `ftccad`, assembles the toolkit and builds every
  add-in's ZIP.
* `FTCToolkit/FTCToolkit.py` is the menu. `tools/make_toolkit.py` copies Auto
  Pocket and the five generators into `FTCToolkit/` as sub-packages and draws
  the toolkit's icon and tooltip picture; edit the tools in their own folders,
  never the copies. `tests/test_toolkit_mock.py` checks the copies are in sync,
  that the toolkit puts only its menu button in the toolbar, and that each menu
  row closes the menu and opens the right tool.
