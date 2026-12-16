"""FTC Spacer Generator (Fusion 360 add-in).

A round spacer that fills the gap between two faces: pick the two faces it
goes between and the shaft (or the centre of a bearing hole, a circle or a
point) it sits on, type its inside and outside diameters, and it is made at
exactly the length of the gap, on that centre.
"""

import math
import os

from .ftccad import addin, bores as BO, build as BU, placement as PL, shapes as S

HERE = os.path.dirname(os.path.abspath(__file__))
# (inside, outside) diameter: over a shaft, and in line past a shaft's end
# (a spacer under a screw into the end of the shaft)
OVER_SHAFT = (8.2, 11.0)
PAST_SHAFT = (4.2, 8.0)
# a picked shaft's size + this = the hole, so it slides on after 3D printing
CLEARANCE = 0.2
WALL = 2.0              # outside = the hole's widest + 2 x this
HOLES = [('round', 'Round'), ('hex', 'Hex')]
COS30 = math.cos(math.pi / 6)


def auto_sizes(where, shaft):
    """(inside, outside) mm the dialog fills in. ``where`` 'over' / 'past' /
    'none' / None, ``shaft`` what ``placement.shaft_profile`` found, or None.
    The inside is a round hole's diameter or a hex hole's across its corners:
    the same for both, so either slides over the shaft's widest."""
    if where == 'past':
        return PAST_SHAFT
    if shaft:
        inner = round(shaft['dia'] + CLEARANCE, 2)
        return inner, round(inner + 2 * WALL, 2)
    return OVER_SHAFT


def shaft_text(shaft):
    if shaft is None:
        return ''
    if shaft['kind'] == 'hex':
        return 'hex %g mm across the flats, Ø%g mm across the corners' % (
            round(shaft['flat'], 2), round(shaft['dia'], 2))
    return 'Ø%g mm' % round(shaft['dia'], 2)


class SpacerTool(addin.Tool):
    CMD_ID = 'FTCSpacerGeneratorCmd'
    NAME = 'FTC Spacer Generator'
    TIP = ('A round spacer between two faces, on a shaft or the centre of a hole: pick the faces '
           'and the centre, type the diameters, and it is made at exactly the right length.')
    DEFAULTS = {'hole': 'round', 'inner': OVER_SHAFT[0], 'outer': OVER_SHAFT[1], 'gap': 0.0,
                'preview': True}

    def build_inputs(self, inputs, d):
        self.typed = set()               # sizes typed by hand are never replaced
        self.auto_set = {}               # the sizes this tool filled in
        faces = inputs.addSelectionInput('faces', 'Between faces',
                                         'Pick the two flat faces the spacer goes between')
        faces.addSelectionFilter('PlanarFaces')
        faces.setSelectionLimits(2, 2)
        faces.tooltip = ('The two parallel faces the spacer fills the gap between, e.g. the '
                         'facing sides of two plates.')
        center = inputs.addSelectionInput('center', 'On',
                                          'Pick the shaft, or the centre: a hole, circle or point')
        for f in ('CylindricalFaces', 'CircularEdges', 'SolidBodies', 'Occurrences',
                  'ConstructionLines', 'SketchCircles', 'SketchLines', 'SketchPoints',
                  'ConstructionPoints'):
            center.addSelectionFilter(f)
        center.setSelectionLimits(1, 1)
        center.tooltip = ('Where the spacer sits: a shaft (its round face, its body, or its '
                          'component: a linked one too, clicked in the browser), '
                          'a bearing or bolt hole (its round face or edge), a sketch circle, an '
                          'axis, or a point.')
        self.choice(inputs, 'hole', 'Inside hole', HOLES, d['hole'],
                    'Round: the spacer turns freely on the shaft. Hex: it is keyed to a hex or '
                    'REX shaft and turns with it.')
        self.length(inputs, 'inner', 'Inside size', d['inner'],
                    'Round hole: its diameter. Hex hole: across its corners. Set when you pick a '
                    'shaft: the shaft\'s size + 0.2 mm, so a 3D-printed spacer slides on; 4.2 mm '
                    'past the end of a shaft (an M4 screw into it). Type to change.')
        self.length(inputs, 'outer', 'Outside diameter', d['outer'],
                    'Set when you pick a shaft: a 2 mm wall around the hole. Type to change.')
        self.length(inputs, 'gap', 'Gap at each end', d['gap'],
                    'Makes the spacer this much shorter at each end, so it slides in easily. '
                    '0 = it touches both faces.')
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def read(self, inputs):
        d = {'hole': self.key_of(inputs.itemById('hole'), HOLES), 'inner': self.mm(inputs, 'inner'), 'outer': self.mm(inputs, 'outer'),
             'gap': self.mm(inputs, 'gap'), 'preview': inputs.itemById('preview').value}
        d['place'] = self.place_of(inputs)
        d['where'] = self.where(inputs, d['place'])
        d['shaft'] = self.shaft_of(inputs) if d['where'] == 'over' else None
        return d

    def shaft_of(self, inputs):
        """The picked shaft's size (``placement.shaft_profile``) or None."""
        center = inputs.itemById('center')
        if center.selectionCount < 1:
            return None
        try:
            found = PL.shaft_profile(center.selection(0).entity)
        except Exception:
            self._log()
            return None
        if found is None:
            self.note(center.selection(0).entity)
        return found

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
            self.note(center.selection(0).entity)
            return 'none'
        return 'over' if PL.over_shaft(fr, span) else 'past'

    def note(self, entity):
        """What was read from the pick, into last_run.log (to tell why a
        shaft was not recognised or measured)."""
        try:
            text = PL.describe(entity)
        except Exception:
            import traceback
            text = traceback.format_exc()
        try:
            with open(self.log_file, 'w') as f:
                f.write(text + '\n')
        except Exception:
            pass

    def on_input(self, inputs, changed_id):
        if changed_id in ('inner', 'outer'):
            # typed by hand, not a size this tool just filled in (Fusion
            # reports those as changes too)
            auto = self.auto_set.get(changed_id)
            if auto is None or abs(self.mm(inputs, changed_id) - auto) > 1e-6:
                self.typed.add(changed_id)
        elif changed_id in ('faces', 'center'):
            where = self.where(inputs, self.place_of(inputs))
            shaft = self.shaft_of(inputs) if where == 'over' else None
            for id_, v in zip(('inner', 'outer'), auto_sizes(where, shaft)):
                if id_ not in self.typed:
                    self.auto_set[id_] = v
                    inputs.itemById(id_).value = v * addin.MM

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
                 'Shaft: <b>%s</b>' % shaft_text(d.get('shaft')) if d.get('shaft') else '',
                 'Spacer: <b>%sØ%g / Ø%g mm, %.2f mm long</b>'
                 % ('hex ' if d['hole'] == 'hex' else '', d['inner'], d['outer'],
                    self.spacer_length(d)),
                 'Hex hole: %g mm across the flats.' % round(d['inner'] * COS30, 2)
                 if d['hole'] == 'hex' and d['inner'] > 0 else '']
        wall = (d['outer'] - d['inner']) / 2.0
        if wall < 1.2:
            lines.append('Thin wall (%.2f mm): print it slowly or make it thicker.' % wall)
        return '<br>'.join(ln for ln in lines if ln)

    def make(self, design, d):
        fr = d['place']
        L = self.spacer_length(d)
        hexed = d['hole'] == 'hex' and d['inner'] > 0
        name = 'Spacer %s%g x %g x %.2f mm' % ('hex ' if hexed else '', d['inner'], d['outer'], L)
        _occ, comp = BU.new_component(design, name, z=d['gap'], angle=self.hex_turn(d, fr),
                                      frame=fr)
        sk = BU.Sketch(comp, 0.0, 'Spacer')
        sk.draw([S.Circle((0.0, 0.0), d['outer'] / 2.0)])
        if hexed:
            sk.draw(BO.bore_loop('hex', d['inner'] * COS30))     # its corners on the inside Ø
        elif d['inner'] > 0:
            sk.draw([S.Circle((0.0, 0.0), d['inner'] / 2.0)])
        BU.extrude(comp, sk.profile(loops=2 if d['inner'] > 0 else 1), L, BU.NEW)


    @staticmethod
    def hex_turn(d, fr):
        """How far to turn the spacer so its hex hole lines up with the
        picked hex shaft's flats (radians; 0 for anything else)."""
        shaft = d.get('shaft')
        if d['hole'] != 'hex' or not shaft or shaft['kind'] != 'hex':
            return 0.0
        n = shaft['normal']
        a = math.atan2(sum(x * y for x, y in zip(n, fr['ey'])),
                       sum(x * y for x, y in zip(n, fr['ex'])))
        return a - math.pi / 6          # the hex's flats face 30 deg + k x 60 deg


tool = SpacerTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
