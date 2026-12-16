"""FTC Spacer Generator (Fusion 360 add-in).

A round spacer that fills the gap between two faces: pick the two faces it
goes between and the shaft (or the centre of a bearing hole, a circle or a
point) it sits on, type its inside and outside diameters, and it is made at
exactly the length of the gap, on that centre.
"""

import os

from .ftccad import addin, build as BU, placement as PL, shapes as S

HERE = os.path.dirname(os.path.abspath(__file__))
# (inside, outside) diameter: over a shaft, and in line past a shaft's end
# (a spacer under a screw into the end of the shaft)
OVER_SHAFT = (8.2, 11.0)
PAST_SHAFT = (4.2, 8.0)


class SpacerTool(addin.Tool):
    CMD_ID = 'FTCSpacerGeneratorCmd'
    NAME = 'FTC Spacer Generator'
    TIP = ('A round spacer between two faces, on a shaft or the centre of a hole: pick the faces '
           'and the centre, type the diameters, and it is made at exactly the right length.')
    DEFAULTS = {'inner': OVER_SHAFT[0], 'outer': OVER_SHAFT[1], 'gap': 0.0, 'preview': True}

    def build_inputs(self, inputs, d):
        self.sizes_typed = False         # diameters typed by hand are never replaced
        self.auto_sizes = None
        faces = inputs.addSelectionInput('faces', 'Between faces',
                                         'Pick the two flat faces the spacer goes between')
        faces.addSelectionFilter('PlanarFaces')
        faces.setSelectionLimits(2, 2)
        faces.tooltip = ('The two parallel faces the spacer fills the gap between, e.g. the '
                         'facing sides of two plates.')
        center = inputs.addSelectionInput('center', 'On',
                                          'Pick the shaft, or the centre: a hole, circle or point')
        for f in ('CylindricalFaces', 'CircularEdges', 'SolidBodies', 'ConstructionLines',
                  'SketchCircles', 'SketchLines', 'SketchPoints', 'ConstructionPoints'):
            center.addSelectionFilter(f)
        center.setSelectionLimits(1, 1)
        center.tooltip = ('Where the spacer sits: a shaft (round face or hex / REX / D shaft body), '
                          'a bearing or bolt hole (its round face or edge), a sketch circle, an '
                          'axis, or a point.')
        self.length(inputs, 'inner', 'Inside diameter', d['inner'],
                    'Set when you pick: 8.2 mm over a shaft (slides over 8 mm REX), 4.2 mm past '
                    'the end of a shaft (an M4 screw into it). Type to change.')
        self.length(inputs, 'outer', 'Outside diameter', d['outer'])
        self.length(inputs, 'gap', 'Gap at each end', d['gap'],
                    'Makes the spacer this much shorter at each end, so it slides in easily. '
                    '0 = it touches both faces.')
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def read(self, inputs):
        d = {'inner': self.mm(inputs, 'inner'), 'outer': self.mm(inputs, 'outer'),
             'gap': self.mm(inputs, 'gap'), 'preview': inputs.itemById('preview').value}
        d['place'] = self.place_of(inputs)
        d['where'] = self.where(inputs, d['place'])
        return d

    def where(self, inputs, fr):
        """'over' a picked shaft, 'past' its end, 'none' (what was picked is
        not on a shaft) or None (nothing to tell yet)."""
        if not isinstance(fr, dict):
            return None
        center = inputs.itemById('center')
        try:
            span = PL.shaft_span(center.selection(0).entity)
        except Exception:
            self._log()          # last_run.log: what went wrong
            return 'none'
        if span is None:
            return 'none'
        return 'over' if PL.over_shaft(fr, span) else 'past'

    def on_input(self, inputs, changed_id):
        if changed_id in ('inner', 'outer'):
            # typed by hand (not the sizes set below, should Fusion report those)
            now = (self.mm(inputs, 'inner'), self.mm(inputs, 'outer'))
            if getattr(self, 'auto_sizes', None) is None or \
                    max(abs(a - b) for a, b in zip(now, self.auto_sizes)) > 1e-6:
                self.sizes_typed = True
        elif changed_id in ('faces', 'center') and not self.sizes_typed:
            fr = self.place_of(inputs)
            sizes = PAST_SHAFT if self.where(inputs, fr) == 'past' else OVER_SHAFT
            self.auto_sizes = sizes
            inputs.itemById('inner').value = sizes[0] * addin.MM
            inputs.itemById('outer').value = sizes[1] * addin.MM

    @staticmethod
    def place_of(inputs):
        """The spacer's frame (see ``placement.between``), None while
        something is still to be picked, or an error message."""
        faces, center = inputs.itemById('faces'), inputs.itemById('center')
        if faces.selectionCount < 2 or center.selectionCount < 1:
            return None
        planes = [PL.plane_of(faces.selection(i).entity) for i in range(2)]
        c = PL.center_of(center.selection(0).entity)
        if None in planes:
            return 'Pick two flat faces.'
        if c is None:
            return 'Could not find the centre of what was picked for "On".'
        return PL.between(planes[0], planes[1], c)

    def validate(self, d):
        if d['place'] is None:
            return 'Pick the two faces and the shaft or centre.'
        if isinstance(d['place'], str):
            return d['place']
        if d['inner'] < 0 or d['outer'] <= 0:
            return 'The outside diameter must be greater than zero (inside: 0 for a solid rod).'
        if d['outer'] - d['inner'] < 0.8:
            return 'The outside diameter must be at least 0.8 mm bigger than the inside.'
        if d['gap'] < 0 or self.spacer_length(d) < 0.1:
            return 'The gap leaves no spacer.'
        return ''

    @staticmethod
    def spacer_length(d):
        return d['place']['length'] - 2 * d['gap']

    def info(self, d):
        fr = d.get('place')
        if not isinstance(fr, dict):
            return ''           # the message above says what is missing
        lines = ['Gap between the faces: <b>%.2f mm</b>' % fr['length'],
                 {'over': 'On a shaft: the spacer goes <b>over the shaft</b>.',
                  'past': 'On a shaft: the spacer is <b>past the end of the shaft</b>, in line '
                          'with it.',
                  'none': 'On: not a shaft (a hole, circle, point or axis).'}.get(d['where'], ''),
                 'Spacer: <b>Ø%g / Ø%g mm, %.2f mm long</b>'
                 % (d['inner'], d['outer'], self.spacer_length(d))]
        wall = (d['outer'] - d['inner']) / 2.0
        if wall < 1.2:
            lines.append('Thin wall (%.2f mm): print it slowly or make it thicker.' % wall)
        return '<br>'.join(ln for ln in lines if ln)

    def make(self, design, d):
        fr = d['place']
        L = self.spacer_length(d)
        name = 'Spacer %g x %g x %.2f mm' % (d['inner'], d['outer'], L)
        _occ, comp = BU.new_component(design, name, z=d['gap'], frame=fr)
        sk = BU.Sketch(comp, 0.0, 'Spacer')
        sk.draw([S.Circle((0.0, 0.0), d['outer'] / 2.0)])
        if d['inner'] > 0:
            sk.draw([S.Circle((0.0, 0.0), d['inner'] / 2.0)])
        BU.extrude(comp, sk.profile(loops=2 if d['inner'] > 0 else 1), L, BU.NEW)


tool = SpacerTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
