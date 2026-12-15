# FTC gear, pulley, belt and sprocket generators for Fusion 360

Four more add-ins next to Auto Pocket, each installed on its own:

| Add-in | Makes |
| --- | --- |
| **FTC Gear Generator** (`FTCGears`) | Spur, helical and double-helical (herringbone) involute gears, optionally with the gear it meshes with, placed at the right centre distance |
| **FTC Pulley Generator** (`FTCPulleys`) | GT2, GT3 and HTD 5M timing belt pulleys with flanges |
| **FTC Belt Generator** (`FTCBelts`) | A closed GT2 / GT3 / HTD 5M belt around two pulleys, at the exact centre distance for its tooth count, optionally with both pulleys |
| **FTC Sprocket Generator** (`FTCSprockets`) | #25, #35 and 05B roller chain sprockets, optionally a second one at the centre distance for a whole number of links, with the chain path |

Gears, pulleys and sprockets all get a **shaft bore** (5 mm hex, 8 mm round,
6 mm D, 1/2 in hex, 14 mm bearing seat, or any round / hex / rounded hex / D
size, with clearance) and an optional **hub**. Every part goes into its own new
component. A plate made with them can then be lightened with Auto Pocket.

![Gears, pulleys, a belt drive and sprockets](docs/ftc_tools.png)

## Installing

Same as Auto Pocket, once per add-in:

1. Download the ZIP from this branch (`FTCGears.zip`, `FTCPulleys.zip`,
   `FTCBelts.zip`, `FTCSprockets.zip`) and unzip it. You get a folder with the
   same name, holding e.g. `FTCGears.py` and `FTCGears.manifest`.
2. In Fusion press **Shift+S**, open the **Add-Ins** tab and click the green
   **+** next to *My Add-Ins*.
3. Select that folder itself (not the folder around it), then **Run**. Tick
   **Run on Startup** to keep it.

The buttons appear in **Solid → Create**. Each dialog shows the key sizes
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

* **Chain**: #25 (1/4 in), #35 (3/8 in) or 05B (8 mm). Thickness defaults to a
  typical tooth width for the chain.
* **Seat clearance** gives the rollers extra room (raise it a little for
  3D-printed sprockets).
* **Second sprocket**: its teeth, and either the **chain length in links** or
  a **centre distance** (rounded up to the next even number of links). It is
  placed on +X at the centre distance for that chain. **Sketch the chain path**
  adds a sketch of the chain's pitch line around both, for checking
  clearances.

Tooth form (ANSI):

* Each roller seat is an arc a little larger than the roller (1.005 × roller
  + 0.003 in).
* Each flank is an arc centred on the next roller, so it runs smoothly into
  the seat.
* The tips are cut at the ANSI outside diameter, P (0.6 + cot(180°/N)).

The chain length uses the standard formula (2C/P + (N1+N2)/2 +
P/C·((N2−N1)/2π)²), which is accurate to a small fraction of a link.

## Limits

* These add-ins have been checked with automated tests and a stand-in for
  Fusion's API, but haven't been run in Fusion itself yet. If something fails,
  the error is shown and also written to `last_run.log` in the add-in's folder.
  Please send it.
* The shaft presets are nominal sizes. Check them against your hardware and
  set the clearance for how you make the part.
* Gears: external gears only (no internal gears or racks). Pulleys and belts:
  two-pulley drives only (no idlers).

## Development

The geometry is plain Python in `shared/ftccad` and is shared by the four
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
python tools/make_zips.py
```

* `tests/test_ftccad.py`: the involute matches the formula; gear pairs don't
  interfere; pulleys, belts, sprockets and bores are closed outlines with the
  published sizes; belt teeth sit in the pulley grooves.
* `tests/test_ftc_addins_mock.py`: runs every add-in against a fake `adsk`.
  Each dialog builds, reads back and validates; every sketch is closed chains
  of shared sketch points; features run in order, with both the Sweep and the
  Loft way of making helical gears.
* `tools/make_ftc_icons.py` draws the toolbar icons.
  `tools/render_ftc_preview.py` draws `docs/ftc_tools.png`.
  `tools/make_zips.py` syncs `ftccad` and builds every add-in's ZIP.
