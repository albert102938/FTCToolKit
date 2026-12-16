"""FTC Sprocket Generator (Fusion 360 add-in).

Roller chain sprockets (#25 as goBILDA uses, #35, 05B) with the ANSI tooth
form in both views: the seats and flanks in the plane, and the tooth side
profile that narrows each tooth towards its tip. Shaft bore, goBILDA bolt
pattern and hub; optionally a second sprocket at the exact centre distance
for a whole number of links, with the chain's pitch line sketched.
"""

import math
import os

from .ftccad import addin, bores as BO, build as BU, parts, shapes as S, sprockets as SP

HERE = os.path.dirname(os.path.abspath(__file__))
CHAINS = [(c.key, c.label) for c in SP.CHAINS]
MODES = [('links', 'Chain length (links)'), ('center', 'Centre distance')]
PATTERNS = [(k, t) for k, t, _n, _b, _h, _a in BO.PATTERNS]
GOBILDA = dict(bore_preset='gobilda', bore='round', bore_size=14.0, bore_size2=0.0,
               bore_clear=0.0, hub_dia=0.0, hub_len=0.0, pattern='gb16')


class SprocketTool(addin.Tool):
    CMD_ID = 'FTCSprocketGeneratorCmd'
    NAME = 'FTC Sprocket Generator'
    TIP = ('Roller chain sprockets (#25 like goBILDA, #35, 05B) with real tooth profiles, '
           'shaft bore, goBILDA bolt pattern and hub, and an optional second sprocket at the '
           'exact centre distance for the chain.')
    DEFAULTS = dict(addin.Tool.BORE_DEFAULTS, chain='25', teeth=16, thickness=2.8, seat=0.05,
                    chamfer=True, mate=0, mode='links', links=60, center=100.0, path=True,
                    preview=True)
    DEFAULTS.update(GOBILDA)

    def build_inputs(self, inputs, d):
        self.choice(inputs, 'chain', 'Chain', CHAINS, d['chain'])
        g = inputs.addGroupCommandInput('g_sprocket', 'Sprocket')
        g.isExpanded = True
        c = g.children
        self.integer(c, 'teeth', 'Teeth', 6, 200, d['teeth'])
        self.length(c, 'thickness', 'Thickness', d['thickness'],
                    'Tooth width: about 2.8 mm for #25, 4.3 mm for #35, 2.6 mm for 05B.')
        self.length(c, 'seat', 'Seat clearance', d['seat'],
                    'Extra room around each roller (on the radius). Raise it a little for '
                    '3D-printed sprockets.')
        self.check(c, 'chamfer', 'Tooth side profile', d['chamfer'],
                   'Round the teeth off towards the tip on both faces (ANSI tooth section, '
                   'like goBILDA and other machined sprockets), so the chain slides on. '
                   'Off: flat-sided teeth.')
        m = inputs.addGroupCommandInput('g_mate', 'Second sprocket')
        m.isExpanded = True
        mc = m.children
        self.integer(mc, 'mate', 'Teeth (0 = none)', 0, 200, d['mate'])
        self.choice(mc, 'mode', 'Size by', MODES, d['mode'])
        self.integer(mc, 'links', 'Chain links', 10, 1000, d['links'],
                     'Use an even number: an odd one needs an offset (half) link.')
        self.length(mc, 'center', 'Centre distance', d['center'])
        self.check(mc, 'path', 'Sketch the chain path', d['path'],
                   'A sketch of the chain pitch line around both sprockets, for checking clearances.')
        self.bore_inputs(inputs, d)
        self.choice(inputs.itemById('g_bore').children, 'pattern', 'Bolt pattern', PATTERNS,
                    d['pattern'], 'goBILDA hub-mount pattern: 4 holes for M4 screws on a 16 mm '
                    'circle around the 14 mm bore.')
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def read(self, inputs):
        d = {}
        d['chain'] = self.key_of(inputs.itemById('chain'), CHAINS)
        d['teeth'] = inputs.itemById('teeth').value
        d['thickness'] = self.mm(inputs, 'thickness')
        d['seat'] = self.mm(inputs, 'seat')
        d['chamfer'] = inputs.itemById('chamfer').value
        d['mate'] = inputs.itemById('mate').value
        d['mode'] = self.key_of(inputs.itemById('mode'), MODES)
        d['links'] = inputs.itemById('links').value
        d['center'] = self.mm(inputs, 'center')
        d['path'] = inputs.itemById('path').value
        self.read_bore(inputs, d)
        d['pattern'] = self.key_of(inputs.itemById('pattern'), PATTERNS)
        d['preview'] = inputs.itemById('preview').value
        return d

    def on_input(self, inputs, changed_id):
        self.bore_changed(inputs, changed_id)
        if changed_id == 'chain':
            ch = SP.BY_KEY[self.key_of(inputs.itemById('chain'), CHAINS)]
            inputs.itemById('thickness').value = ch.width * addin.MM
        if changed_id == 'bore_preset':
            self.pattern_follows_preset(inputs)

    def update_visibility(self, inputs, d):
        two = d['mate'] > 0
        for k in ('mode', 'path'):
            inputs.itemById(k).isVisible = two
        inputs.itemById('links').isVisible = two and d['mode'] == 'links'
        inputs.itemById('center').isVisible = two and d['mode'] == 'center'
        self.bore_visibility(inputs, d)

    def drive(self, d):
        """(links, centre distance, phase 1, phase 2, rollers) for the second
        sprocket, or Nones."""
        ch = SP.BY_KEY[d['chain']]
        if d['mate'] <= 0:
            return None, None, 0.0, 0.0, None
        if d['mode'] == 'links':
            links = int(d['links'])
        else:
            exact = SP.chain_links(ch, d['teeth'], d['mate'], max(d['center'], 1e-3))
            links = int(math.ceil(exact - 1e-9))
            if links % 2:
                links += 1
        lay = SP.chain_layout(ch, d['teeth'], d['mate'], links)
        if lay is None:
            return links, None, 0.0, 0.0, None
        C, a, b, rollers = lay
        return links, C, a, b, rollers

    def validate(self, d):
        ch = SP.BY_KEY[d['chain']]
        if d['thickness'] <= 0:
            return 'Thickness must be greater than zero.'
        if 0 < d['mate'] < 6:
            return 'The second sprocket needs at least 6 teeth (0 = none).'
        if d['mate']:
            _l, C, _a, _b, _r = self.drive(d)
            if C is None or C < SP.outer_radius(ch, d['teeth']) + SP.outer_radius(ch, d['mate']) + 2:
                return 'That chain is too short for these sprockets (they would touch).'
        room = SP.pitch_radius(ch, min(d['teeth'], d['mate'] or d['teeth'])) - ch.roller / 2.0 - 1.5
        if BO.pattern_radius(d['pattern']) >= room:
            return 'The bolt pattern does not fit inside these teeth: use more teeth or no pattern.'
        return self.bore_problem(d, room)

    def info(self, d):
        ch = SP.BY_KEY[d['chain']]
        n = d['teeth']
        lines = ['Pitch Ø %.3f mm, outside Ø %.3f mm'
                 % (2 * SP.pitch_radius(ch, n), 2 * SP.outer_radius(ch, n))]
        lines.extend(SP.check(ch, n))
        if d['mate'] > 0:
            try:
                links, C, _a, _b, _r = self.drive(d)
            except Exception:
                return '<br>'.join(lines)
            if C:
                lines.append('Second sprocket %dT: pitch Ø %.3f mm'
                             % (d['mate'], 2 * SP.pitch_radius(ch, d['mate'])))
                lines.append('<b>%d links</b> (%.1f mm of chain): centre distance <b>%.3f mm</b>'
                             % (links, links * ch.pitch, C))
                if d['mode'] == 'center':
                    lines.append('Your %.2f mm needs %.2f links; rounded up to an even number.'
                                 % (d['center'], SP.chain_links(ch, n, d['mate'], d['center'])))
                if links % 2:
                    lines.append('Odd number of links: needs an offset (half) link.')
                lines.append('Ratio %d:%d = %.3f' % (d['mate'], n, d['mate'] / float(n)))
        return '<br>'.join(lines)

    def make(self, design, d):
        n = d['teeth']
        if d['mate'] <= 0:
            parts.build_sprocket(design, d, n)
            return
        links, C, a, b, rollers = self.drive(d)
        occ = parts.build_sprocket(design, d, n, phase=a)
        parts.build_sprocket(design, d, d['mate'], x=C, phase=b)
        if d['path'] and rollers:
            comp = occ.component
            loop = [S.Line(rollers[i], rollers[(i + 1) % len(rollers)]) for i in range(len(rollers))]
            sk = BU.Sketch(comp, d['thickness'] / 2.0, 'Chain pitch line (%d links)' % links)
            sk.draw(loop)


tool = SprocketTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
