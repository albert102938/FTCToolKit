"""Shared geometry and Fusion helpers for the FTC CAD add-ins.

The source of truth lives in ``shared/ftccad``; ``tools/sync_shared.py``
copies it into every add-in folder (Fusion loads each add-in folder on its
own, so each needs its own copy). Everything except ``build`` and ``addin``
is plain Python and is tested outside Fusion. Lengths are in millimetres;
``build`` converts to Fusion's centimetres.
"""
