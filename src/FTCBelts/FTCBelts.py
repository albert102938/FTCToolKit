"""FTC Belt Generator (Fusion 360 add-in).

A closed timing belt (GT2, GT3, HTD 5M) around two pulleys: give the belt
length in teeth, or the centre distance you would like and it picks the
nearest belt. The belt is placed at the exact centre distance for its tooth
count, with its teeth in the grooves; it can make both pulleys too. Pick
two shafts in the design and the drive is built on them (at their distance
apart, the nearest whole belt), with an arrow to slide it along the shafts.
"""

import math
import os

from .ftccad import addin, build as BU, drive as DR, parts, timing as TM

HERE = os.path.dirname(os.path.abspath(__file__))
MODES = [('teeth', 'Belt length (teeth)'), ('center', 'Centre distance')]
PROFILES = [(p.key, p.label) for p in TM.PROFILES]


class BeltTool(addin.Tool):
    CMD_ID = 'FTCBeltGeneratorCmd'
    NAME = 'FTC Belt Generator'
    TIP = ('A closed GT2 / GT3 / HTD 5M belt around two pulleys at the exact centre '
           'distance, optionally with the pulleys.')
    DEFAULTS = dict(addin.Tool.BORE_DEFAULTS, profile='gt2', n1=20, n2=20, mode='teeth',
                    belt_teeth=100, center=80.0, belt_width=6.0, teeth_shown=True,
                    pulleys=True, flanges='both', preview=True)

    def build_inputs(self, inputs, d):
        self.shaft_inputs(inputs)
        self.choice(inputs, 'profile', 'Belt', PROFILES, d['profile'])
        g = inputs.addGroupCommandInput('g_drive', 'Drive')
        g.isExpanded = True
        c = g.children
        self.integer(c, 'n1', 'Pulley 1 teeth', 8, 300, d['n1'])
        self.integer(c, 'n2', 'Pulley 2 teeth', 8, 300, d['n2'])
        self.choice(c, 'mode', 'Size by', MODES, d['mode'],
                    'Belt length: the centre distance follows. Centre distance: the '
                    'nearest whole belt is used, at its exact centre distance.')
        self.integer(c, 'belt_teeth', 'Belt teeth', 20, 2000, d['belt_teeth'])
        self.length(c, 'center', 'Centre distance', d['center'])
        self.length(c, 'belt_width', 'Belt width', d['belt_width'])
        self.check(c, 'teeth_shown', 'Model the belt teeth', d['teeth_shown'],
                   'Off: a plain band (faster for long belts).')
        p = inputs.addGroupCommandInput('g_pulleys', 'Pulleys')
        p.isExpanded = True
        self.check(p.children, 'pulleys', 'Also make both pulleys', d['pulleys'])
        self.choice(p.children, 'flanges', 'Flanges', parts.FLANGES, d['flanges'])
        self.bore_inputs(inputs, d, hub=False)
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def read(self, inputs):
        d = {}
        d['profile'] = self.key_of(inputs.itemById('profile'), PROFILES)
        d['n1'] = inputs.itemById('n1').value
        d['n2'] = inputs.itemById('n2').value
        d['mode'] = self.key_of(inputs.itemById('mode'), MODES)
        d['belt_teeth'] = inputs.itemById('belt_teeth').value
        d['center'] = self.mm(inputs, 'center')
        d['belt_width'] = self.mm(inputs, 'belt_width')
        d['teeth_shown'] = inputs.itemById('teeth_shown').value
        d['pulleys'] = inputs.itemById('pulleys').value
        d['flanges'] = self.key_of(inputs.itemById('flanges'), parts.FLANGES)
        self.read_bore(inputs, d)
        d['preview'] = inputs.itemById('preview').value
        self.read_shafts(inputs, d)
        return d

    def on_input(self, inputs, changed_id):
        self.bore_changed(inputs, changed_id)
        self.shafts_changed(inputs, changed_id)

    def update_visibility(self, inputs, d):
        free = self.placed(d) is None      # on picked shafts their distance sets the belt
        inputs.itemById('mode').isVisible = free
        inputs.itemById('belt_teeth').isVisible = free and d['mode'] == 'teeth'
        inputs.itemById('center').isVisible = free and d['mode'] == 'center'
        self.shaft_visibility(inputs, d)
        inputs.itemById('flanges').isVisible = d['pulleys']
        inputs.itemById('g_bore').isVisible = d['pulleys']
        self.bore_visibility(inputs, d)

    def belt(self, d):
        """(belt teeth, exact centre distance) or (None, None)."""
        prof = TM.BY_KEY[d['profile']]
        fr = self.placed(d)
        if fr:
            n = int(round(DR.belt_teeth_for(prof, d['n1'], d['n2'], fr['dist'])))
        elif d['mode'] == 'teeth':
            n = int(d['belt_teeth'])
        else:
            n = int(round(DR.belt_teeth_for(prof, d['n1'], d['n2'], max(d['center'], 1e-3))))
        C = DR.belt_center(prof, d['n1'], d['n2'], n)
        return n, C

    def validate(self, d):
        prof = TM.BY_KEY[d['profile']]
        if self.place_problem(d):
            return self.place_problem(d)
        if d['belt_width'] <= 0:
            return 'Belt width must be greater than zero.'
        n, C = self.belt(d)
        if C is None or C < DR.min_center(prof, d['n1'], d['n2']):
            if self.placed(d):
                return 'The shafts are too close together for these pulleys.'
            return 'That belt is too short for these pulleys (they would touch).'
        if d['pulleys']:
            room = TM.outer_radius(prof, min(d['n1'], d['n2'])) - prof.height - 1.0
            return self.bore_problem(d, room)
        return ''

    def info(self, d):
        prof = TM.BY_KEY[d['profile']]
        try:
            n, C = self.belt(d)
        except Exception:
            return ''
        if C is None:
            return ''
        R1, R2 = TM.pitch_radius(prof, d['n1']), TM.pitch_radius(prof, d['n2'])
        lines = ['<b>%d-tooth belt</b> (%.0f mm long): centre distance <b>%.3f mm</b>'
                 % (n, n * prof.pitch, C)]
        fr = self.placed(d)
        if fr:
            lines.append('The shafts are <b>%.3f mm</b> apart: the belt is %.3f mm %s '
                         'than that (%s).'
                         % (fr['dist'], abs(C - fr['dist']),
                            'shorter' if C <= fr['dist'] else 'longer',
                            'tight' if C <= fr['dist'] else 'slack'))
            exact = DR.belt_teeth_for(prof, d['n1'], d['n2'], fr['dist'])
            lo, hi = int(math.floor(exact)), int(math.ceil(exact))
            opts = []
            for k in sorted(set((lo, hi))):
                c = DR.belt_center(prof, d['n1'], d['n2'], k)
                if c:
                    opts.append('%dT at %.2f mm' % (k, c))
            lines.append('Belts around that distance: %s' % ', '.join(opts))
        elif d['mode'] == 'center':
            exact = DR.belt_teeth_for(prof, d['n1'], d['n2'], d['center'])
            lo, hi = int(math.floor(exact)), int(math.ceil(exact))
            opts = []
            for k in sorted(set((lo, hi))):
                c = DR.belt_center(prof, d['n1'], d['n2'], k)
                if c:
                    opts.append('%dT at %.2f mm' % (k, c))
            lines.append('Your %.2f mm needs %.2f teeth; nearest belts: %s'
                         % (d['center'], exact, ', '.join(opts)))
        lines.append('Ratio %d:%d = %.3f' % (d['n2'], d['n1'], d['n2'] / float(d['n1'])))
        phi = math.asin((R1 - R2) / C)
        small = min(d['n1'], d['n2'])
        wrap = math.pi - 2 * abs(phi)
        in_mesh = small * wrap / (2 * math.pi)
        lines.append('Teeth in mesh on the smaller pulley: %.1f%s'
                     % (in_mesh, ' (6+ recommended)' if in_mesh < 6 else ''))
        return '<br>'.join(lines)

    def make(self, design, d):
        prof = TM.BY_KEY[d['profile']]
        n, _C = self.belt(d)
        light = d.get('light', False)       # dragging the move arrow
        outer, inner, C, ph1, ph2 = DR.belt_loops(prof, d['n1'], d['n2'], n,
                                                  d['teeth_shown'] and not light)
        fr = self.placed(d)
        # on picked shafts: pulley 2 on shaft 2, the drive centred on the
        # plane of the move arrow
        x2 = fr['dist'] if fr else C
        tf = 1.0 if d['pulleys'] and d['flanges'] != 'none' else 0.0
        mid = (tf + (d['belt_width'] + 1.0) / 2.0) if d['pulleys'] else d['belt_width'] / 2.0
        zs = -mid if fr else 0.0
        z0 = zs
        if d['pulleys'] and light:
            h = d['belt_width'] + 1.0 + 2 * tf
            for k, (n_k, x) in enumerate(((d['n1'], 0.0), (d['n2'], x2))):
                parts.stand_in(design, 'Pulley %d' % (k + 1), TM.outer_radius(prof, n_k), h,
                               x=x, z=zs, frame=fr)
            z0 = zs + tf + 0.5
        elif d['pulleys']:
            pd = dict(d, teeth=d['n1'], extra=1.0, fit=0.0, flange_h=prof.thickness + 0.3,
                      flange_t=1.0, hub_dia=0.0, hub_len=0.0)
            _o, tf = parts.build_pulley(design, pd, z=zs, phase=ph1, frame=fr)
            pd['teeth'] = d['n2']
            parts.build_pulley(design, pd, x=x2, z=zs, phase=ph2, frame=fr)
            z0 = zs + tf + 0.5
        _occ, comp = BU.new_component(design, '%s belt %dT x %g mm'
                                      % (prof.label.split(' (')[0], n, d['belt_width']),
                                      frame=fr)
        sk = BU.Sketch(comp, z0, 'Belt')
        sk.draw(outer)
        sk.draw(inner)
        BU.extrude(comp, sk.profile(loops=2), d['belt_width'], BU.NEW)


tool = BeltTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
