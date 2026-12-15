"""FTC Gear Generator (Fusion 360 add-in).

Spur, helical and double-helical (herringbone) involute gears, with an
optional mating gear placed at the right centre distance, a shaft bore and
a hub. Tooth flanks are generated like a real gear cutter would make them,
so small gears get the true root fillet (and undercut).
"""

import math
import os

from .ftccad import addin, build as BU, gears as GR, shapes as S

HERE = os.path.dirname(os.path.abspath(__file__))

TYPES = [('spur', 'Spur'), ('helical', 'Helical'), ('double', 'Double helical (herringbone)')]
HANDS = [('right', 'Right hand'), ('left', 'Left hand')]


class GearTool(addin.Tool):
    CMD_ID = 'FTCGearGeneratorCmd'
    NAME = 'FTC Gear Generator'
    TIP = ('Spur, helical and double-helical gears, with an optional mating gear at '
           'the right centre distance, a shaft bore and a hub.')
    DEFAULTS = dict(addin.Tool.BORE_DEFAULTS, type='spur', teeth=20, module=1.0, pressure=20.0,
                    helix=20.0, hand='right', width=8.0, backlash=0.1, shift=0.0, mate=0,
                    mate_shift=0.0, preview=True)

    def build_inputs(self, inputs, d):
        self.choice(inputs, 'type', 'Gear type', TYPES, d['type'])
        g = inputs.addGroupCommandInput('g_gear', 'Gear')
        g.isExpanded = True
        c = g.children
        self.integer(c, 'teeth', 'Teeth', 4, 400, d['teeth'])
        self.length(c, 'module', 'Module', d['module'],
                    'Tooth size: pitch diameter / teeth. Gears only mesh with the same module '
                    'and pressure angle.')
        self.angle(c, 'pressure', 'Pressure angle', d['pressure'], 'Almost always 20 deg.')
        self.angle(c, 'helix', 'Helix angle', d['helix'], 'Usually 15-30 deg.')
        self.choice(c, 'hand', 'Helix direction', HANDS, d['hand'],
                    'A mating helical gear needs the opposite hand (made automatically).')
        self.length(c, 'width', 'Face width', d['width'])
        self.length(c, 'backlash', 'Backlash', d['backlash'],
                    'Play between two meshing gears; each tooth is thinned by half of it. '
                    '0.1-0.2 mm for 3D-printed gears.')
        fs = c.addFloatSpinnerCommandInput('shift', 'Profile shift', '', -1.0, 1.0, 0.05, float(d['shift']))
        fs.tooltip = ('Moves the teeth outwards (+) or inwards (-), x module. A positive shift '
                      'makes small gears (under 17 teeth) stronger by avoiding undercut.')
        m = inputs.addGroupCommandInput('g_mate', 'Mating gear')
        m.isExpanded = True
        self.integer(m.children, 'mate', 'Teeth (0 = none)', 0, 400, d['mate'],
                     'Also make the gear it meshes with, placed at the right centre distance '
                     'and turned so the teeth mesh.')
        fs = m.children.addFloatSpinnerCommandInput('mate_shift', 'Profile shift', '', -1.0, 1.0, 0.05,
                                                    float(d['mate_shift']))
        fs.tooltip = 'Profile shift of the mating gear. The centre distance follows.'
        self.bore_inputs(inputs, d)
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def read(self, inputs):
        d = {}
        d['type'] = self.key_of(inputs.itemById('type'), TYPES)
        d['teeth'] = inputs.itemById('teeth').value
        d['module'] = self.mm(inputs, 'module')
        d['pressure'] = math.degrees(inputs.itemById('pressure').value)
        d['helix'] = math.degrees(inputs.itemById('helix').value)
        d['hand'] = self.key_of(inputs.itemById('hand'), HANDS)
        d['width'] = self.mm(inputs, 'width')
        d['backlash'] = self.mm(inputs, 'backlash')
        d['shift'] = inputs.itemById('shift').value
        d['mate'] = inputs.itemById('mate').value
        d['mate_shift'] = inputs.itemById('mate_shift').value
        self.read_bore(inputs, d)
        d['preview'] = inputs.itemById('preview').value
        return d

    def on_input(self, inputs, changed_id):
        self.bore_changed(inputs, changed_id)

    def update_visibility(self, inputs, d):
        hel = d['type'] != 'spur'
        inputs.itemById('helix').isVisible = hel
        inputs.itemById('hand').isVisible = hel
        inputs.itemById('mate_shift').isVisible = d['mate'] > 0
        self.bore_visibility(inputs, d)

    def gears(self, d):
        beta = d['helix'] if d['type'] != 'spur' else 0.0
        g1 = GR.Gear(d['teeth'], d['module'], d['pressure'], beta, d['shift'], d['backlash'])
        g2 = None
        if d['mate'] >= 4:
            g2 = GR.Gear(d['mate'], d['module'], d['pressure'], beta, d['mate_shift'], d['backlash'])
        return g1, g2

    def validate(self, d):
        if d['module'] <= 0 or d['width'] <= 0:
            return 'Module and face width must be greater than zero.'
        if d['type'] != 'spur' and not (0 < d['helix'] < 45):
            return 'Use a helix angle between 0 and 45 deg.'
        if not (10 <= d['pressure'] <= 30):
            return 'Use a pressure angle between 10 and 30 deg (normally 20).'
        if 0 < d['mate'] < 4:
            return 'The mating gear needs at least 4 teeth (0 = none).'
        g1, g2 = self.gears(d)
        for g in (g1, g2):
            if g is None:
                continue
            if g.rf <= 0.5 * g.m or g.tooth_tip_half_angle() <= 0.02 / g.z:
                return 'The %d-tooth gear does not work: %s' % (g.z, ' '.join(g.check()))
            msg = self.bore_problem(d, g.rf - max(1.0, g.m))
            if msg:
                return msg
        return ''

    def info(self, d):
        try:
            g1, g2 = self.gears(d)
        except Exception:
            return ''
        lines = []
        for g in (g1, g2):
            if g is None:
                continue
            lines.append('<b>%d teeth</b>: pitch Ø %.3f mm, outside Ø %.3f mm, root Ø %.3f mm'
                         % (g.z, 2 * g.rp, 2 * g.ra, 2 * g.rf))
            for msg in g.check():
                lines.append('&nbsp;&nbsp;' + msg)
        if d['type'] != 'spur':
            lines.append('Transverse module %.4f mm; the teeth turn %.1f deg across the face.'
                         % (g1.mt, math.degrees(g1.lead_angle(d['width']))))
        if g2 is not None:
            a = GR.center_distance(g1, g2)
            lines.append('<b>Centre distance %.3f mm</b>, ratio %d:%d = %.3f'
                         % (a, g2.z, g1.z, g2.z / float(g1.z)))
        return '<br>'.join(lines)

    def make(self, design, d):
        g1, g2 = self.gears(d)
        sign = 1.0 if d['hand'] == 'right' else -1.0
        kind = dict(TYPES)[d['type']].split(' (')[0]
        self.make_gear(design, d, g1, sign, 0.0, 0.0, '%s gear %dT m%g' % (kind, g1.z, g1.m))
        if g2 is not None:
            a = GR.center_distance(g1, g2)
            self.make_gear(design, d, g2, -sign, a, GR.mate_phase(g2),
                           '%s gear %dT m%g' % (kind, g2.z, g2.m))

    def make_gear(self, design, d, g, sign, x, phase, name):
        _occ, comp = BU.new_component(design, name, x=x)
        loop = S.rotate_loop(g.profile(), phase) if phase else g.profile()
        w = d['width']
        if d['type'] == 'spur':
            BU.prism(comp, loop, 0.0, w, BU.NEW, 'Teeth')
        elif d['type'] == 'helical':
            BU.twisted(comp, loop, 0.0, w, sign * g.lead_angle(w), BU.NEW, 'Teeth')
        else:
            half = w / 2.0
            tw = sign * g.lead_angle(half)
            BU.twisted(comp, loop, half, half, tw, BU.NEW, 'Teeth')
            BU.twisted(comp, loop, half, -half, tw, BU.JOIN, 'Teeth')
        top = w
        if d['hub_dia'] > 0 and d['hub_len'] > 0:
            BU.disc(comp, w, d['hub_len'], d['hub_dia'] / 2.0, BU.JOIN, 'Hub')
            top += d['hub_len']
        BU.cut_loop(comp, self.bore_loop(d), 0.0, top, 'Bore')


tool = GearTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
