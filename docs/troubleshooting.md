# Troubleshooting

[← Back to the overview](../README.md)

## Installing

### "Failed to add script"

Fusion says: *make sure that the selected folder contains a script and
.manifest file with the same name as the folder*. You selected the wrong folder. Select the **`FTCToolkit`** folder that
holds `FTCToolkit.py` and `FTCToolkit.manifest`, not the folder around it
(Windows often unzips into `FTCToolkit\FTCToolkit`), and not the ZIP file.
See the [installation guide](install.md).

### I clicked Run but there is no FTC ToolKit panel

Switch to the **Design** workspace and the **Solid** tab; the **FTC
ToolKit** panel is at the right end of the toolbar (if the window is
narrow, look behind the **»** at the end of the toolbar). In **Shift + S**, check that FTCToolkit shows as running. If
Fusion showed an error when you clicked Run, see
[what to send](#what-to-send-when-something-goes-wrong).

### The add-in disappeared after a restart

Tick **Run on Startup** for FTCToolkit in **Shift + S**. If it is gone
from the list, the `FTCToolkit` folder was moved or deleted: put it back,
or add it again.

### I see two buttons for the same tool

Both the toolkit and a separate add-in (e.g. AutoPocket) are running.
**Stop** the one you don't want in **Shift + S** and untick its **Run on
Startup**.

### The icons or pictures are the old ones after an update

Restart Fusion; it keeps icons in memory.

## Using the tools

### Create (or Pocket) is greyed out

The values don't work together. Read the box at the bottom of the window:
it says what is wrong, for example a bore too big for the part, a chain too
short for its sprockets, or teeth wider than the chain's inner plates.

### Auto Pocket: nothing happens when I click the plate

Click the **flat face** of the plate, or the plate body. Curved faces and
sketch profiles can't be selected as the plate.

### Auto Pocket: some areas stay solid

Usually the pocket would be narrower than *Min pocket width* or the tool
(2 × *Corner radius*). Try a smaller *Corner radius* or *Min pocket width*,
a different *Pocket size*, or press **Randomize**.

### Auto Pocket: pressing Pocket is slow

The progress window shows which step it is on. If it stays on one step
for long, press **Stop** (nothing is added), then send
`FTCToolkit/AutoPocket/last_run.log`: it records how long each step took,
as it happens.

**On a Mac** there is no progress window and no **Stop**: Fusion shows its
busy cursor until the pockets are cut. (On a Mac, the progress window can
stop the cut half way, so Auto Pocket does without it.)

Use **Operation → Cut through plate** (the default) or **Cut to depth**:
they need no sketch and are the fastest. *Sketch only* is the slow one on
big plates. Turning off *Live preview* while you change many values also
helps in very large designs.

If Fusion won't make the pocket solids or the Combine on some plate, Auto
Pocket draws sketches and cuts them with Extrude instead, which is slower.
`last_run.log` then says why it switched.

### Auto Pocket: Extrude doesn't select every pocket

Drag the selection window from just inside one corner of the plate to just
inside the opposite corner. The Auto Pocket sketches only hold pocket
outlines, so everything inside the window is a pocket, whichever sketch it
is in.

### A long chain or belt makes Fusion slow

That is a lot of geometry. Turn off *Model the belt teeth* while designing
belts, and hide the chain or belt component while you work on other parts.

### Part Import: the part isn't found or isn't imported

* **"has no part ..."**: check the SKU, or paste the link of the part's page.
* **"No STEP model was found"**: the page has no STEP file (or only an
  Onshape link). Download the model yourself and paste the file's path into
  **Link or SKU**.
* **Offset Robotics** asks you to sign in once: type your Offset e-mail and
  password in Part Import. **Studica** pages open in your browser: click the
  STEP download there and the file is imported from your Downloads folder.

More in the [Part Import guide](part-import.md#when-it-doesnt-work).

### Buy List: a part is missing, or counted wrong

* A part is found by the **SKU in its component's name**. Rename the
  component so its name holds the SKU (e.g. `1120-0001-0048 U-Channel`).
* **Hidden** parts (light bulb off) are left out, with everything in them.
  Show them, or hide spares on purpose.
* The parts inside a bought part (a motor's shaft and gears) are not
  counted: they come with it.
* **"Could not save"**: the file is open in Excel. Close it and press
  **Save list** again.

### The part is at the wrong place

Every generated part is a new component at the origin (the second gear,
pulley or sprocket on +X). Move it with **Move/Copy** or a **Joint**.

## Known limits

* **Gears:** external gears only (no internal gears or racks).
* **Belts and chains:** two-wheel drives only (no idlers or tensioners in the
  model).
* **Pulleys:** the groove flanks and fillets are close approximations of the
  belt makers' shapes. **Print one test pulley** with your belt before
  printing many.
* **goBILDA sizes:** the 8 mm chain is the standard 05B chain with the ANSI
  tooth form; the REX bore is a 7 mm hex rounded to 8 mm; the mounting holes
  are 4 × Ø4.3 mm on a 16 mm square. Check one printed or cut part against
  your goBILDA hardware before making many, and adjust *Clearance* for your
  printer or machine.
* **Auto Pocket** doesn't do a stress analysis. It only sees holes that go
  through the face you select (draw blind holes as keep-out regions).

## What to send when something goes wrong

Open a GitHub **issue** on this repository (or send it to whoever maintains
your team's copy) with:

1. **What you did:** the tool, the settings (a screenshot of the window is
   easiest) and what you expected.
2. **The error message**, if Fusion showed one (a screenshot is fine).
3. **`last_run.log`** from the tool's folder:
   `FTCToolkit/<tool>/last_run.log`, for example
   `FTCToolkit/FTCGears/last_run.log`. It holds the error and what the tool
   was doing.
4. **Auto Pocket only:** also `FTCToolkit/AutoPocket/last_plate.json`. It
   holds the plate's outline and your settings, so the problem can be
   reproduced exactly without your design.

If the add-in's folder can't be written to (on a Mac, a folder in
*Downloads*, *Desktop* or *Documents* that Fusion has no permission for),
Auto Pocket keeps these files in *~/Library/Application Support/FTC
Toolkit/Auto Pocket* instead; its error message says where they are.
