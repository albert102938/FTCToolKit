"""Read a STEP file (with its colours, if it has any), mesh it, and save
the triangles as .npz for step_render.py. Needs OpenCascade's Python
wrapper (pip install cadquery-ocp); only used to draw the docs' pictures.

    python3 dev/tools/step_mesh.py part.step part.npz [deflection mm]

The gecko wheel of docs/img/partimport_steps.png (goBILDA 3613-4008-0048):

    python3 dev/tools/step_mesh.py 3613-4008-0048.step gecko.npz 0.12
    python3 dev/tools/step_render.py gecko.npz dev/tools/assets/gecko_wheel.png 640 -35 25 148,199,236
"""
import sys
import numpy as np
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ColorType
from OCP.OCP.collections import Sequence_TDF_Label as TDF_LabelSequence
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.Quantity import Quantity_Color
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box

doc = TDocStd_Document(TCollection_ExtendedString("doc"))
r = STEPCAFControl_Reader(); r.SetColorMode(True)
r.ReadFile(sys.argv[1]); r.Transfer(doc)
st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
labels = TDF_LabelSequence(); st.GetFreeShapes(labels)
shape = st.GetShape_s(labels.Value(1))
bb = Bnd_Box(); BRepBndLib.Add_s(shape, bb)
print('bbox', bb.CornerMin().Coord(), bb.CornerMax().Coord())
BRepMesh_IncrementalMesh(shape, float(sys.argv[3]) if len(sys.argv) > 3 else 0.05, False, 0.3, True)
tris, cols = [], []
seen = {}
exp = TopExp_Explorer(shape, TopAbs_FACE)
while exp.More():
    f = TopoDS.Face(exp.Current())
    c = Quantity_Color()
    col = None
    for t in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
        if ct.GetColor(f, t, c):
            col = (c.Red(), c.Green(), c.Blue()); break
    loc = TopLoc_Location()
    tri = BRep_Tool.Triangulation_s(f, loc)
    if tri is not None:
        tr = loc.Transformation()
        pts = np.array([[*tri.Node(i).Transformed(tr).Coord()] for i in range(1, tri.NbNodes() + 1)])
        rev = f.Orientation() == TopAbs_REVERSED
        for i in range(1, tri.NbTriangles() + 1):
            a, b, cc = tri.Triangle(i).Get()
            if rev: b, cc = cc, b
            tris.append(pts[[a - 1, b - 1, cc - 1]]); cols.append(col or (-1, -1, -1))
    exp.Next()
tris = np.array(tris); cols = np.array(cols)
print('triangles', len(tris), 'colours', set(map(tuple, np.round(cols, 2))) if len(cols) < 10**7 else '')
np.savez(sys.argv[2], tris=tris, cols=cols)
