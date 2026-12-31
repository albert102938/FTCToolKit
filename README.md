# FTC Toolkit for Fusion 360

Twelve tools for FTC robots, on one panel in Fusion 360:

![Auto Pocket, gears, pulleys, belts, sprockets, chains, spacers, standoffs, screws, export, part import and buy list](docs/img/tools.png)

| | Tool | What it does | Guide |
|---|---|---|---|
| <img src="src/AutoPocket/resources/32x32@2x.png" width="40"> | **Auto Pocket** | Lightens a flat plate: cuts pockets in it and leaves ribs, an edge frame and rings around the holes | [Auto Pocket guide](docs/auto-pocket.md) |
| <img src="src/FTCGears/resources/32x32@2x.png" width="40"> | **Gears** | Spur, helical and herringbone gears, and the gear that meshes with them at the right distance | [Gears guide](docs/gears.md) |
| <img src="src/FTCPulleys/resources/32x32@2x.png" width="40"> | **Pulleys** | GT2, GT3 and HTD 5M timing belt pulleys, with flanges | [Pulleys guide](docs/pulleys.md) |
| <img src="src/FTCBelts/resources/32x32@2x.png" width="40"> | **Belts** | A closed timing belt around two pulleys, at the exact centre distance | [Belts guide](docs/belts.md) |
| <img src="src/FTCSprockets/resources/32x32@2x.png" width="40"> | **Sprockets** | Sprockets for goBILDA 8 mm chain (steel or plastic), #25 and #35 | [Sprockets guide](docs/sprockets.md) |
| <img src="src/FTCChains/resources/32x32@2x.png" width="40"> | **Chains** | A closed roller chain around two sprockets, link by link, at the exact centre distance | [Chains guide](docs/chains.md) |
| <img src="src/FTCSpacers/resources/32x32@2x.png" width="40"> | **Spacers** | A round spacer between two faces, on a shaft or hole, at exactly the length of the gap | [Spacers guide](docs/spacers.md) |
| <img src="src/FTCStandoffs/resources/32x32@2x.png" width="40"> | **Standoffs** | goBILDA round 6 mm or 8 mm REX standoffs on the holes you pick, square to the plate, in the lengths goBILDA sells | [Standoffs guide](docs/standoffs.md) |
| <img src="src/FTCScrews/resources/32x32@2x.png" width="40"> | **Screws** | Screws in every matching hole of a plate: goBILDA, MISUMI TSARA and standard ones, in the right length, with countersinks cut into the plate and nuts | [Screws guide](docs/screws.md) |
| <img src="src/FTCExport/resources/32x32@2x.png" width="40"> | **Export** | Exports many plates or parts at once into one folder: DXF files for the CNC (nested on sheets if you want) or STL / 3MF files for 3D printing; identical parts go in one file with how many to make | [DXF guide](docs/export-dxf.md), [3D print guide](docs/export-3d.md) |
| <img src="src/FTCPartImport/resources/32x32@2x.png" width="40"> | **Part Import** | Paste the link of a goBILDA, REV, AndyMark, Offset Robotics, Plex or Studica part (or its SKU): its STEP model is downloaded, unzipped and imported | [Part Import guide](docs/part-import.md) |
| <img src="src/FTCBuyList/resources/32x32@2x.png" width="40"> | **Buy List** | Lists every bought part in the design with its SKU, name, quantity and link, grouped by maker, as an Excel or CSV file | [Buy List guide](docs/buy-list.md) |

## Install in 2 minutes

![Download, unzip, Shift+S, add the folder, Run](docs/img/install_steps.png)

1. Download **[FTCToolkit.zip](https://github.com/albert102938/FTCToolKit/raw/main/downloads/FTCToolkit.zip)**.
2. Unzip it, and put the `FTCToolkit` folder somewhere it can stay (for
   example *Documents*). Fusion runs it from there, so don't delete it later.
3. In Fusion 360 press **Shift + S** and open the **Add-Ins** tab.
4. Click the green **+** next to *My Add-Ins* and select the **`FTCToolkit`**
   folder itself (the one that holds `FTCToolkit.py`).
5. Click **Run**, and tick **Run on Startup** so it is there every time.

More detail, updating to a new version and removing it:
[installation guide](docs/install.md).

## Using it

![The FTC ToolKit panel, its list of tools, and a tool's window](docs/img/toolkit_menu.png)

1. In the **Design** workspace, on the **Solid** tab, find the **FTC
   ToolKit** panel at the right end of the toolbar.
2. Click a tool's button, or **FTC ToolKit ▾** for the list of every tool.
   Hold the mouse over a tool to see a picture of what it makes. To give a
   tool its own button or a keyboard shortcut, see
   [pins and keyboard shortcuts](docs/install.md#pin-your-favourite-tools-add-keyboard-shortcuts).
3. The tool's own window opens. Change the values: with **Live preview** on,
   the part appears in the design as you type, and the box at the bottom shows
   its key sizes and any warnings.
4. Press **Create** (**Pocket** in Auto Pocket). Each tool remembers your last
   settings for next time.

Each generator puts its parts in a **new component** at the origin; move it
into place with **Move/Copy** or a **Joint**. Auto Pocket works on a plate
you already have.

## Which tool do I need?

* **My plate is too heavy:** [Auto Pocket](docs/auto-pocket.md).
* **Two shafts close together, compact and stiff:** gears.
  [Gears](docs/gears.md).
* **Two shafts further apart, light and quiet:** a belt.
  [Pulleys](docs/pulleys.md) for single pulleys,
  [Belts](docs/belts.md) for the belt with both pulleys at the right distance.
* **Two shafts further apart, high load:** a chain.
  [Sprockets](docs/sprockets.md) for single sprockets,
  [Chains](docs/chains.md) for the chain with both sprockets.
* **Something to fill the gap between two plates on a shaft:**
  [Spacers](docs/spacers.md).
* **goBILDA standoffs between two plates:** [Standoffs](docs/standoffs.md).
* **Screws in all the holes of a plate:** [Screws](docs/screws.md).
* **Plates ready to be cut on the CNC:** [Export, DXF](docs/export-dxf.md).
* **Parts ready to be 3D printed:** [Export, 3D print](docs/export-3d.md).
* **A goBILDA, REV, AndyMark, Offset Robotics, Plex or Studica part in my design:** [Part Import](docs/part-import.md).
* **The list of parts to order for my robot:** [Buy List](docs/buy-list.md).

## Something not working?

See [troubleshooting](docs/troubleshooting.md). The most common fixes:

* *"Failed to add script"*: you selected the folder around `FTCToolkit`, or
  the ZIP itself. Select the `FTCToolkit` folder that holds `FTCToolkit.py`.
* **No FTC ToolKit panel:** make sure you are in the **Design** workspace with the
  **Solid** tab open, and that the add-in shows as running in **Shift + S**.
* **Old icons:** restart Fusion.

## Good to know

* The tools have been checked with automated tests and a stand-in for Fusion's
  programming interface; Auto Pocket has been used in Fusion itself. If
  something goes wrong, the steps in [troubleshooting](docs/troubleshooting.md)
  say what to send so it can be fixed.
* Each tool is also available as its own add-in (`AutoPocket.zip`,
  `FTCGears.zip`, ... in [downloads/single-tools](downloads/single-tools)) if you want just
  one. Install either the toolkit or
  the single add-ins, not both, or you get two buttons for the same tool.
* Current version: **v1.4**. What changed: [what's new](docs/changelog.md).
  From v1.4 the toolkit updates itself: it tells you when a new version is out and, on Yes, installs it and restarts by itself ([updating](docs/install.md#updating-to-a-new-version)).
* In this repository: [`downloads`](downloads) (the toolkit ZIP to install; the single tools are in its `single-tools` folder),
  [`docs`](docs) (the guides), [`src`](src) (the add-ins' code) and
  [`dev`](dev) (tests and build, for developers: [dev/README.md](dev/README.md)).

## Support the project

FTC Toolkit is free and will stay free for every FTC team. If it saved your
team time and you want to help keep it going:

* Tell other teams about it, and star the repository.
* Report bugs and ideas in [Issues](https://github.com/albert102938/FTCToolKit/issues).

Made by Albert Comanescu, FTC team 25538 ARRA.
Questions or want to collaborate: on Discord, **albert_102938**.

## Disclaimer

FTC Toolkit is an independent, community project. It is **not affiliated with,
endorsed by or sponsored by** FIRST, goBILDA, REV Robotics, AndyMark, Offset
Robotics, Plex, Studica or Autodesk. All product names and trademarks belong to
their owners and are used only to say which parts the tools work with.

Part Import downloads the models that those makers publish on their own
websites. The models stay under each maker's own terms. Check the terms before
you use them for anything other than your own robot.

Always check generated parts (dimensions, tolerances, fit) before cutting or
printing them. The software is provided as is, without warranty.

## License

[MIT](LICENSE).

<!-- folder description: FTC Toolkit for Fusion 360: the tools, install, support and licence; set 2026-12-17 20:35:23 -->
