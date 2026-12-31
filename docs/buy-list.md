# Buy List

[← Back to the overview](../README.md)

Reads every part in your design and saves the **list of what to buy**: each
part's SKU, name, quantity and a link to its page, **grouped by maker**
(goBILDA, REV Robotics, AndyMark, Offset Robotics, Plex, McMaster-Carr, ...).
It is saved as an Excel workbook or a CSV file, ready to order from or to
share with the team.

![Your robot, the Buy List window, the list to order](img/buylist_steps.png)

**Where to find it:** **FTC ToolKit ▾ → Buy List**.

## Step by step

1. Open the design of your robot (the top-level assembly).
2. Open **Buy List**. The box at the bottom already says what was found,
   for example *23 parts to buy (118 pieces) from 4 makers*, and how many
   parts come from each maker.
3. Check the **Folder** and the **File name**. The first time the folder is
   your desktop; the name is the design's name plus *Buy list*.
4. Press **Save list**. The parts are looked up on their makers' sites (a
   few seconds the first time), the file is saved and opened.

## How a part is recognised

A part is counted when its maker's **SKU** is in the **component's name**.
Only the names are read, which keeps the tool quick on a big robot. The
STEP models the makers give out are named after the SKU, so a part
downloaded from goBILDA, REV or AndyMark is recognised as it is, and
[Part Import](part-import.md) always puts the SKU in the name of the parts
it imports.

| Maker | SKU looks like |
|---|---|
| goBILDA | `1120-0001-0048` |
| REV Robotics | `REV-41-1300` |
| AndyMark | `am-4630` |
| Offset Robotics | `HEXH-HEX-007-05` |
| Plex Robotics | `PLX-07-0002-0300` |
| McMaster-Carr | `91290A115` |
| MISUMI (TSARA screws) | `TSARA4-10` |

* **Quantities:** every time a part is used counts once. Six copies of
  `1120-0001-0048` are 6 U-channels.
* **Only what is shown is listed.** A part or sub-assembly that is hidden
  (light bulb off in the browser) is left out, with everything in it. Hide
  spare or alternative versions before making the list.
* **A bought part's insides are not counted:** the shaft, gears and screws
  inside a motor's STEP model are part of the motor.
* **Your own parts** (plates, printed parts: components with no SKU and
  nothing inside) are left out, or listed in their own group with **List made parts too**, so
  you see what still has to be made.
* A part you renamed is still found, as long as the SKU stays in its name.
  If a part is missing from the list, rename its component so the name
  holds the SKU, for example `1120-0001-0048 U-Channel`.
* **A sub-assembly** of your own (no SKU in its name) is looked into, and
  every part in it is counted as many times as the sub-assembly is used.

## What is in the file

![A buy list in Excel](img/buylist_sheet.png)

* **Excel (.xlsx):** a sheet **All parts** with every maker one under the
  other, and one sheet per maker with its total. The links can be clicked.
  It prints on landscape pages, as wide as the page.
* **CSV (.csv):** one table with a **Maker** column, for Google Sheets or
  any other program.

| Column | What it holds |
|---|---|
| **SKU** | The maker's part number, as it is in the maker's shop. |
| **Name** | The name in the maker's shop, or the component's name if the part wasn't found online. |
| **Quantity** | How many times the part is used in the design. |
| **Link** | The part's page in the shop, or a search for its SKU there. |

## Names and links

With **Find product pages online** on, every part is looked up on its
maker's site, for its page and its full name. What was found is remembered
on your computer, so the next list is made at once, even with no internet.
Parts downloaded with [Part Import](part-import.md) need no lookup at all:
their page and name are in your parts library.

When a part can't be found online (or the option is off), its link is a
search for its SKU on the maker's site, and the name is the component's.
McMaster-Carr parts always get a direct link to their SKU.

## The settings

| Setting | Default | What it does |
|---|---|---|
| **Folder** | the desktop | Where the list is saved. The tool remembers the last one. |
| **Choose folder...** | | Opens a window to pick the folder. |
| **File name** | *design name* - Buy list | The file's name; its extension is added. |
| **Format** | Excel workbook | Excel (.xlsx) or CSV (.csv). |
| **Find product pages online** | On | Looks the parts up on the makers' sites for their pages and names. |
| **List made parts too** | Off | Also lists the parts with no SKU, in a group of their own. |
| **Open the list when done** | On | Opens the file after saving it. |

## Tips

* Make the list from the **top-level design** of the robot, with every
  sub-assembly in it, so nothing is left out.
* **Spare parts:** the list has what the design uses. Add spares in the
  spreadsheet before ordering.
* If the file is **open in Excel**, it can't be saved again: close it and
  press **Save list** once more.
