"""FTC Pulley Generator (Fusion 360 add-in).

Timing belt pulleys for GT2, GT3 and HTD 5M belts: toothed section for the
belt width, optional flanges, shaft bore and hub.
"""

import os

from .ftccad import addin, parts, timing as TM

HERE = os.path.dirname(os.path.abspath(__file__))
FLANGES = parts.FLANGES


class PulleyTool(addin.Tool):
    CMD_ID = 'FTCPulleyGeneratorCmd'
    NAME = 'FTC Pulley Generator'
    TIP = 'Timing belt pulleys for GT2, GT3 and HTD 5M belts, with flanges, shaft bore and hub.'
    DEFAULTS = dict(addin.Tool.BORE_DEFAULTS, profile='gt2', teeth=20, belt_width=6.0, extra=1.0,
                    flanges='both', flange_h=1.5, flange_t=1.0, fit=0.0, preview=True)

    def build_inputs(self, inputs, d):
        self.choice(inputs, 'profile', 'Belt', [(p.key, p.label) for p in TM.PROFILES], d['profile'])
        g = inputs.addGroupCommandInput('g_pulley', 'Pulley')
        g.isExpanded = True
        c = g.children
        self.integer(c, 'teeth', 'Teeth', 8, 300, d['teeth'])
        self.length(c, 'belt_width', 'Belt width', d['belt_width'], 'GT2: 6 or 9 mm. GT3 / HTD 5M: 9 or 15 mm.')
        self.length(c, 'extra', 'Extra width', d['extra'], 'Toothed part = belt width + this.')
        self.length(c, 'fit', 'Groove clearance', d['fit'],
                    'Makes the grooves this much bigger (0 for machined pulleys, about '
                    '0.05-0.1 mm if a 3D-printed pulley grips the belt too tightly).')
        f = inputs.addGroupCommandInput('g_flange', 'Flanges')
        f.isExpanded = True
        self.choice(f.children, 'flanges', 'Flanges', FLANGES, d['flanges'],
                    'Flanges keep the belt from walking off. With two pulleys, flanges on '
                    'one side of each (opposite sides) are enough.')
        self.length(f.children, 'flange_h', 'Flange height', d['flange_h'], 'How far the flange stands above the teeth.')
        self.length(f.children, 'flange_t', 'Flange thickness', d['flange_t'])
        self.bore_inputs(inputs, d)
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def read(self, inputs):
        d = {}
        d['profile'] = self.key_of(inputs.itemById('profile'), [(p.key, p.label) for p in TM.PROFILES])
        d['teeth'] = inputs.itemById('teeth').value
        for k in ('belt_width', 'extra', 'fit', 'flange_h', 'flange_t'):
            d[k] = self.mm(inputs, k)
        d['flanges'] = self.key_of(inputs.itemById('flanges'), FLANGES)
        self.read_bore(inputs, d)
        d['preview'] = inputs.itemById('preview').value
        return d

    def on_input(self, inputs, changed_id):
        self.bore_changed(inputs, changed_id)

    def update_visibility(self, inputs, d):
        fl = d['flanges'] != 'none'
        inputs.itemById('flange_h').isVisible = fl
        inputs.itemById('flange_t').isVisible = fl
        self.bore_visibility(inputs, d)

    def validate(self, d):
        prof = TM.BY_KEY[d['profile']]
        if d['belt_width'] <= 0 or d['extra'] < 0:
            return 'Belt width must be greater than zero.'
        if d['flanges'] != 'none' and (d['flange_t'] <= 0 or d['flange_h'] <= 0):
            return 'Flange height and thickness must be greater than zero.'
        bad = [m for m in TM.check(prof, d['teeth'], d['fit']) if 'overlap' in m]
        if bad:
            return bad[0]
        return self.bore_problem(d, TM.outer_radius(prof, d['teeth']) - prof.height - 1.0)

    def info(self, d):
        prof = TM.BY_KEY[d['profile']]
        n = d['teeth']
        rp, ro = TM.pitch_radius(prof, n), TM.outer_radius(prof, n)
        lines = ['Pitch Ø %.3f mm, outside Ø %.3f mm' % (2 * rp, 2 * ro)]
        if d['flanges'] != 'none':
            lines.append('Flange Ø %.2f mm' % (2 * (ro + d['flange_h'])))
        lines.append('Belt travel per turn: %.1f mm' % (n * prof.pitch))
        lines.extend(TM.check(prof, n, d['fit']))
        return '<br>'.join(lines)

    def make(self, design, d):
        parts.build_pulley(design, d)


tool = PulleyTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
