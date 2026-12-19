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

A new **FTC ToolKit** panel now appears in the **Design** workspace, on
the **Solid** tab, at the right end of the toolbar, with a button for every
tool; click **FTC ToolKit ▾** under them for the list of every tool.
If you don't see the panel, the toolbar may be too narrow: widen the Fusion
window or look for the **»** at the end of the toolbar.

![The FTC ToolKit panel, its list of tools and a tool's window](img/toolkit_menu.png)

## Pin your favourite tools, add keyboard shortcuts

Both are done with Fusion's own menu, in the **FTC ToolKit ▾** list: hold
the mouse over a tool and click the **⋮** at the right of its row.

* **Unpin from Toolbar** takes a tool's button off the panel (if the panel
  is too wide for your screen, keep only the tools you use most);
  **Pin to Toolbar** puts it back. Every tool stays in the list. Your pins are kept when
  Fusion restarts.
* **Change Keyboard Shortcut**, then press the keys you want, to open the
  tool from the keyboard.
* **Pin to Shortcuts** puts the tool in the **S** box (press **S** in the
  design and type its name).

## One tool on its own

Every tool also comes as its own add-in, with its own button. They are in
the [downloads/single-tools](../downloads/single-tools) folder: `AutoPocket.zip` (button in
**Solid → Modify**), `FTCGears.zip`, `FTCPulleys.zip`, `FTCBelts.zip`,
`FTCSprockets.zip`, `FTCChains.zip`, `FTCSpacers.zip`, `FTCStandoffs.zip`,
`FTCExportDXF.zip`, `FTCExport3D.zip`, `FTCPartImport.zip` and `FTCBuyList.zip` (buttons in
**Solid → Create**).
Install them the same way, selecting the folder with the add-in's name.

Use either the toolkit **or** the separate add-ins. With both running you
get two buttons for the same tool (they don't conflict, it's just
cluttered): in **Shift + S**, **Stop** the ones you don't want and untick
their **Run on Startup**.

## Updating to a new version

**The toolkit updates itself.** Each time Fusion starts, the toolkit looks
on GitHub for a newer release, quietly in the background. If there is one,
a message shows what is new and asks **Update now?**

* **Yes:** the new version is downloaded, checked and put in place of the
  old one, and the toolkit restarts by itself inside Fusion with it, all in
  a few seconds. Nothing else to click; your settings, pinned tools and open
  designs stay as they are. If anything goes wrong, nothing is changed and
  you are offered the download page.
* **No:** you are asked again the next time Fusion starts.

Only the public release page on GitHub is read: nothing about you or your
designs is sent. With no internet nothing happens, and Fusion is never held
up. This works from v1.4 on (if you downloaded v1.4 before 19 December
2026, download it once more), and only in the toolkit (the single add-ins
don't update themselves). A school lab that installs versions itself can
turn it off by setting the environment variable `FTCTOOLKIT_NO_UPDATES=1`.

To update by hand instead (or the single add-ins):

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

Outside the `FTCToolkit` folder, so they survive an update:

| Where | What it is |
|---|---|
| *Documents/FTC Parts* | Part Import's parts library: every part downloaded, one folder per maker and SKU. Change it in **Save parts in**. |
| Your user folder: *%APPDATA%\\FTC Toolkit* (Windows), *~/Library/Application Support/FTC Toolkit* (Mac) | Part Import's Offset Robotics sign-in (never the password), and the Buy List's remembered product pages and names |
