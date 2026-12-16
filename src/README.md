# Source code

Each add-in's code, kept once. To install the tools, use the ZIPs in
[downloads](../downloads); this folder is for changing them.

| Folder | What it is |
|---|---|
| [`FTCToolkit`](FTCToolkit) | The toolkit: one button that opens a menu of all nine tools |
| [`AutoPocket`](AutoPocket) | Auto Pocket; the pocketing engine is in `AutoPocket/pocketing` |
| [`FTCGears`](FTCGears) | Gear generator |
| [`FTCPulleys`](FTCPulleys) | Timing pulley generator |
| [`FTCBelts`](FTCBelts) | Timing belt generator |
| [`FTCSprockets`](FTCSprockets) | Sprocket generator |
| [`FTCChains`](FTCChains) | Roller chain generator |
| [`FTCSpacers`](FTCSpacers) | Spacer generator |
| [`FTCStandoffs`](FTCStandoffs) | Standoff generator |
| [`FTCExportDXF`](FTCExportDXF) | DXF Export: plates to DXF files |
| [`ftccad`](ftccad) | Geometry and Fusion helpers shared by the generators and DXF Export |

These folders can't be added to Fusion as they are: the build script
([`dev/tools/build.py`](../dev/tools/build.py)) puts each add-in together
with what it needs. See the [development guide](../dev/README.md).
