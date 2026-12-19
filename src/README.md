# Source code

Each add-in's code, kept once. To install the tools, use the ZIPs in
[downloads](../downloads); this folder is for changing them.

| Folder | What it is |
|---|---|
| [`FTCToolkit`](FTCToolkit) | The toolkit: the FTC ToolKit panel with all eleven tools |
| [`AutoPocket`](AutoPocket) | Auto Pocket; the pocketing engine is in `AutoPocket/pocketing` |
| [`FTCGears`](FTCGears) | Gear generator |
| [`FTCPulleys`](FTCPulleys) | Timing pulley generator |
| [`FTCBelts`](FTCBelts) | Timing belt generator |
| [`FTCSprockets`](FTCSprockets) | Sprocket generator |
| [`FTCChains`](FTCChains) | Roller chain generator |
| [`FTCSpacers`](FTCSpacers) | Spacer generator |
| [`FTCStandoffs`](FTCStandoffs) | Standoff generator |
| [`FTCExportDXF`](FTCExportDXF) | DXF Export: plates to DXF files |
| [`FTCExport3D`](FTCExport3D) | 3D Print Export: parts to STL or 3MF files |
| [`FTCPartImport`](FTCPartImport) | Part Import: a maker's part from its link or SKU; `partfetch.py` finds and downloads it (no Fusion needed) |
| [`FTCBuyList`](FTCBuyList) | Buy List: the parts to order, grouped by maker; `buylist.py` counts them and writes the file (no Fusion needed) |
| [`ftccad`](ftccad) | Geometry and Fusion helpers shared by the generators and DXF Export |

These folders can't be added to Fusion as they are: the build script
([`dev/tools/build.py`](../dev/tools/build.py)) puts each add-in together
with what it needs. See the [development guide](../dev/README.md).

<!-- folder description: Source of the add-ins: one folder per tool, shared code in ftccad; set 2026-12-17 21:30:34 -->
