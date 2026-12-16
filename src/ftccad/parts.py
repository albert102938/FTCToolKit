"""Whole parts built in Fusion, shared between add-ins (the belt generator
makes pulleys too)."""

from . import bores as BO
from . import build as BU
from . import timing as TM

FLANGES = [('both', 'Both sides'), ('one', 'One side'), ('none', 'None')]


def build_pulley(design, d, x=0.0, y=0.0, z=0.0, phase=0.0, name=None, angle=0.0,
                 frame=None):
    """Make one pulley from settings ``d`` (shared with the belt add-in).
    Returns the occurrence and the z where the toothed part starts."""
    prof = TM.BY_KEY[d['profile']]
    n = d['teeth']
    name = name or '%s pulley %dT' % (prof.label.split(' (')[0], n)
    _occ, comp = BU.new_component(design, name, x=x, y=y, z=z, angle=angle, frame=frame)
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
    cut_mount(comp, d, top)
    return _occ, tf


def stand_in(design, name, r, h, x=0.0, z=0.0, frame=None):
    """A plain disc standing in for a pulley or sprocket while the drive is
    being moved (quick to rebuild at every step of the drag)."""
    from . import shapes as S
    _occ, comp = BU.new_component(design, name, x=x, z=z, frame=frame)
    BU.prism(comp, [S.Circle((0.0, 0.0), r)], 0.0, h, BU.NEW, name)
    return comp


def cut_mount(comp, d, top):
    """Cut the shaft bore and the mounting holes through 0..top mm."""
    BU.cut_loop(comp, BO.shaft_loop(d['bore_preset'], d['bore_dia'], d['bore_clear']), 0.0, top,
                'Bore')
    holes = BO.pattern_loops(d.get('pattern', 'none'))
    if holes:
        sk = BU.Sketch(comp, 0.0, 'Mounting holes')
        for h in holes:
            sk.draw(h)
        BU.extrude_all(comp, sk, top, BU.CUT)


def build_sprocket(design, d, teeth, x=0.0, y=0.0, z=0.0, phase=0.0, name=None, frame=None):
    """Make one roller chain sprocket from settings ``d`` (shared with the
    chain add-in): ANSI teeth, the tooth side profile on both faces (the
    teeth narrow towards the tip, so the chain finds its way on), an optional
    hub, the shaft bore and a bolt pattern. Returns the occurrence."""
    from . import shapes as S
    from . import sprockets as SP
    ch = SP.BY_KEY[d['chain']]
    t = d['thickness']
    name = name or '%s sprocket %dT' % (ch.label.split(' (')[0], teeth)
    occ, comp = BU.new_component(design, name, x=x, y=y, z=z, frame=frame)
    loop = SP.sprocket_profile(ch, teeth, d.get('seat', 0.0))
    if phase:
        loop = S.rotate_loop(loop, phase)
    BU.prism(comp, loop, 0.0, t, BU.NEW, 'Teeth')
    top = t
    hub_r = d['hub_dia'] / 2.0 if d.get('hub_dia', 0) > 0 and d.get('hub_len', 0) > 0 else 0.0
    if d.get('chamfer', True):
        c = SP.tooth_chamfer(ch, teeth, t)
        if c is not None:
            secs = [SP.chamfer_section(ch, teeth, t, top=False)]
            if hub_r < c[0] - 0.2:
                secs.append(SP.chamfer_section(ch, teeth, t, top=True))
            try:
                BU.revolve_cut(comp, secs, 'Tooth side profile')
            except Exception:
                pass        # flat-sided teeth still work; never lose the part over it
    if hub_r:
        BU.disc(comp, top, d['hub_len'], hub_r, BU.JOIN, 'Hub')
        top += d['hub_len']
    cut_mount(comp, d, top)
    return occ
