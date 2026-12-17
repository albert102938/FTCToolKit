# Installing, updating and removing

[← Back to the overview](../README.md)

![Download, unzip, Shift+S, add the folder, Run](img/install_steps.png)

## Install the FTC Toolkit

1. **Download** [FTCToolkit.zip](https://github.com/albert102938/FTCToolKit/raw/main/downloads/FTCToolkit.zip).
   On the GitHub page you can also open the `downloads` folder, click
   `FTCToolkit.zip` and then the download button (↓).
2. **Unzip it.**
   * Windows: right-click the ZIP → **Extract All…**
   * Mac: double-click the ZIP.

   You get a folder called **`FTCToolkit`**. Inside it are `FTCToolkit.py`,
   `FTCToolkit.manifest`, a `resources` folder and one folder per tool.
   Move the `FTCToolkit` folder somewhere permanent, such as *Documents* or a
   folder for your team's Fusion tools. **Fusion runs the add-in from this
   folder**, so if you delete or move it, the add-in disappears.
3. **Open the Add-Ins window.** In Fusion 360 press **Shift + S**, or go to
   **Utilities → Add-Ins → Scripts and Add-Ins**. Click the **Add-Ins** tab.
4. **Add the folder.** Click the green **+** next to *My Add-Ins*. In the
   folder picker, select the **`FTCToolkit`** folder (the one that holds
   `FTCToolkit.py`) and confirm.
   * If Fusion says *"Failed to add script… make sure that the selected folder
     contains a script and .manifest file with the same name as the folder"*,
     you picked the wrong folder: usually the folder *around* `FTCToolkit`
     (e.g. `FTCToolkit (1)` or the folder Windows made when unzipping).
     Open it and select the `FTCToolkit` folder inside.
5. **Run it.** Select **FTCToolkit** in the list and click **Run**. Tick
   **Run on Startup** so it loads every time Fusion starts.

A new **FTC** panel now appears in the **Design** workspace, on the
**Solid** tab, at the right end of the toolbar. It holds the **FTC Toolkit**
button (a toolbox) and **Auto Pocket**; the **FTC ▾** drop-down lists every
tool. If you don't see the panel, the toolbar may be too narrow: widen the
Fusion window or look for the **»** at the end of the toolbar.

![The FTC panel, the toolkit menu and a tool's window](img/toolkit_menu.png)

## Pin your favourite tools, add keyboard shortcuts

* **Pin a tool to the FTC panel:** in the FTC Toolkit menu, click the pin
  in the corner of a tool's card. It turns yellow and the tool gets its own
  button in the FTC panel. Click the pin again to take it off. Only the
  tools you pin get a button; the rest stay in the **FTC ▾** drop-down.
  Fusion's own way works too: open **FTC ▾**, click **⋮** next to a tool
  and choose **Pin to Toolbar**. Your pins are kept when Fusion restarts.
* **Give a tool a keyboard shortcut:** open **FTC ▾**, click **⋮** next to
  the tool and choose **Change Keyboard Shortcut**, then press the keys you
  want. **Pin to Shortcuts** in the same menu puts the tool in the **S**
  box (press **S** in the design and type its name). This works for the
  **FTC Toolkit** menu button too.
* **Rather have a plain list?** Click **Show as a list** at the bottom of
  the menu; **Show as cards** brings the cards back.

## One tool on its own

Every tool also comes as its own add-in, with its own button. They are in
the [downloads](../downloads) folder: `AutoPocket.zip` (button in
**Solid → Modify**), `FTCGears.zip`, `FTCPulleys.zip`, `FTCBelts.zip`,
`FTCSprockets.zip`, `FTCChains.zip`, `FTCSpacers.zip`, `FTCStandoffs.zip` and `FTCExportDXF.zip`
(buttons in **Solid → Create**).
Install them the same way, selecting the folder with the add-in's name.

Use either the toolkit **or** the separate add-ins. With both running you
get two buttons for the same tool (they don't conflict, it's just
cluttered): in **Shift + S**, **Stop** the ones you don't want and untick
their **Run on Startup**.

## Updating to a new version

1. In **Shift + S** → **Add-Ins**, select **FTCToolkit** and click **Stop**.
2. Download the new `FTCToolkit.zip`, unzip it, and replace the contents of
   your existing `FTCToolkit` folder with the new ones (same place on disk).
3. Back in **Shift + S**, select **FTCToolkit** and click **Run**.
4. If the toolbar still shows old icons or pictures, restart Fusion: it keeps
   icons in memory.

Your settings are kept in each tool's folder (`settings.json`). Replacing the
folder resets them to the defaults, which is harmless.

## Removing it

In **Shift + S** → **Add-Ins**, select **FTCToolkit**, click **Stop**, untick
**Run on Startup**, then remove it from the list (the **–**/remove option on
the entry). Then delete the `FTCToolkit` folder. Parts you made with the
tools stay in your designs: they are ordinary sketches and bodies.

## Where things are saved

Inside the `FTCToolkit` folder, each tool has its own folder
(`AutoPocket`, `FTCGears`, …) where it keeps:

| File | What it is |
|---|---|
| `settings.json` | Your last settings, so the window opens the way you left it |
| `last_run.log` | What happened in the last run, and any error, with the time each step took |
| `last_plate.json` | Auto Pocket only: the plate outline and settings of the last run, to reproduce a problem |

These are what to send when something goes wrong
([troubleshooting](troubleshooting.md)).
