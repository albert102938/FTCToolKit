"""Shared geometry and Fusion helpers for the FTC CAD add-ins.

It lives once in ``src/ftccad``; ``dev/tools/build.py`` copies it into every
generator add-in (Fusion loads each add-in folder on its own, so each needs
its own copy). Everything except ``build`` and ``addin`` is plain Python and
is tested outside Fusion. Lengths are in millimetres; ``build`` converts to
Fusion's centimetres.
"""
