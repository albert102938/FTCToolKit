"""Whole parts built in Fusion, shared between add-ins (the belt generator
makes pulleys too)."""

from . import bores as BO
from . import build as BU
from . import timing as TM

FLANGES = [('both', 'Both sides'), ('one', 'One side'), ('none', 'None')]


def build_pulley(design, d, x=0.0, y=0.0, z=0.0, phase=0.0, name=None, angle=0.0):
    """Make one pulley from settings ``d`` (shared with the belt add-in).
    Returns the occurrence and the z where the toothed part starts."""
    prof = TM.BY_KEY[d['profile']]
    n = d['teeth']
    name = name or '%s pulley %dT' % (prof.label.split(' (')[0], n)
    _occ, comp = BU.new_component(design, name, x=x, y=y, z=z, angle=angle)
    tf = d['flange_t'] if d['flanges'] != 'none' else 0.0
    tw = d['belt_width'] + d['extra']
    BU.prism(comp, TM.pulley_profile(prof, n, d['fit'], phase), tf, tw, BU.NEW, 'Teeth')
    rfl = TM.outer_radius(prof, n) + d['flange_h']
    top = tf + tw
    if d['flanges'] != 'none':
        BU.disc(comp, 0.0, tf, rfl, BU.JOIN, 'Flange')
    if d['flanges'] == 'both':
        BU.disc(comp, top, tf, rfl, BU.JOIN, 'Flange')
        top += tf
    if d.get('hub_dia', 0) > 0 and d.get('hub_len', 0) > 0:
        BU.disc(comp, top, d['hub_len'], d['hub_dia'] / 2.0, BU.JOIN, 'Hub')
        top += d['hub_len']
    loop = BO.bore_loop(d['bore'], d['bore_size'], d['bore_size2'], d['bore_clear'])
    BU.cut_loop(comp, loop, 0.0, top, 'Bore')
    return _occ, tf
