"""FTC Standoff Generator (Fusion 360 add-in).

goBILDA M4 standoffs, round 6 mm (1501 Series) or 8 mm REX (1516 Series):
pick the holes on a plate (their round edges) or sketch circles, type a
length goBILDA sells, and a standoff stands on each, square to the plate.
All of them are copies of one part, so the design stays light; the threads
are left out for the same reason.
"""

import os

from .ftccad import addin, build as BU, placement as PL, standoffs as SO

HERE = os.path.dirname(os.path.abspath(__file__))


class StandoffTool(addin.Tool):
    CMD_ID = 'FTCStandoffGeneratorCmd'
    NAME = 'FTC Standoff Generator'
    TIP = ('goBILDA M4 standoffs, round 6 mm or 8 mm REX, standing on the holes you pick, square '
           'to the plate, in the lengths goBILDA sells.')
    DEFAULTS = {'kind': 'rex8', 'length': 16.0, 'flip': False, 'preview': True}

    def build_inputs(self, inputs, d):
        circles = inputs.addSelectionInput('circles', 'On holes',
                                           'Pick the holes (their round edges), sketch circles, or '
                                           'a plate\'s face for all its M4 holes')
        for f in ('CircularEdges', 'SketchCircles', 'PlanarFaces'):
            circles.addSelectionFilter(f)
        circles.setSelectionLimits(1, 0)
        circles.tooltip = ('Click the round edge of each hole on the plate, one after the other '
                           '(or sketch circles): a standoff stands on each, on the side of the '
                           'plate you clicked. Or click the plate\'s face: a standoff on every M4 '
                           'hole in it (%g to %g mm across).' % PL.M4_HOLE)
        self.choice(inputs, 'kind', 'Standoff', SO.KEYS, d['kind'],
                    'Round 6 mm: goBILDA 1501 Series. 8 mm REX: goBILDA 1516 Series. Both take M4 '
                    'screws at each end.')
        self.length(inputs, 'length', 'Length', d['length'], self.length_tip(d['kind']))
        self.check(inputs, 'flip', 'Flip side', d['flip'],
                   'Put the standoffs on the other side of the plate.')
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    @staticmethod
    def length_tip(kind):
        return 'Only the lengths goBILDA sells: %s mm.' % SO.lengths_text(kind)

    def read(self, inputs):
        d = {'kind': self.key_of(inputs.itemById('kind'), SO.KEYS),
             'length': round(self.mm(inputs, 'length'), 3),
             'flip': inputs.itemById('flip').value, 'preview': inputs.itemById('preview').value}
        sel = inputs.itemById('circles')
        spots, bad = [], 0
        for i in range(sel.selectionCount):
            e = sel.selection(i).entity
            found = PL.holes_on_face(e)
            if found is None:
                c = PL.circle_on_plate(e)
                found = [c] if c else None
            if found is None:
                bad += 1
                continue
            for c, n in found:
                # the same hole picked twice (its edge and its face): one standoff
                if all(sum((a - b) ** 2 for a, b in zip(c, s_['origin'])) > 1e-6 for s_ in spots):
                    spots.append(PL.standing(c, n, d['flip']))
        d['spots'], d['bad'], d['picked'] = spots, bad, sel.selectionCount
        return d

    def on_input(self, inputs, changed_id):
        if changed_id == 'kind':
            inputs.itemById('length').tooltip = self.length_tip(
                self.key_of(inputs.itemById('kind'), SO.KEYS))

    def validate(self, d):
        if d['bad']:
            return 'Pick round edges of holes, sketch circles or a plate\'s face.'
        if not d['spots']:
            if d['picked']:
                return 'No M4 holes on the face picked: pick the holes\' edges instead.'
            return 'Pick the holes the standoffs stand on.'
        return SO.problem(d['kind'], d['length'])

    def info(self, d):
        if not d['spots'] or SO.problem(d['kind'], d['length']):
            return ''
        f = SO.family(d['kind'])
        n = len(d['spots'])
        holes = ('tapped right through' if SO.through(d['kind'], d['length'])
                 else 'tapped %g mm deep at each end' % f['depth'])
        return '<br>'.join([
            '<b>%d standoff%s</b>: goBILDA <b>%s</b>' % (n, '' if n == 1 else 's',
                                                      SO.sku(d['kind'], d['length'])),
            '%s, %g mm long' % (f['name'], d['length']),
            'M4 x 0.7, %s (threads not modelled).' % holes,
            'Buy %d pack%s of 4.' % ((n + 3) // 4, '' if (n + 3) // 4 == 1 else 's')])

    def body_for(self, key, L):
        """The standoff made in memory (kept for the next preview), or None
        when that does not work here."""
        cache = self.__dict__.setdefault('bodies', {})
        if (key, L) not in cache:
            try:
                cache[(key, L)] = BU.solid_body(SO.solid_plan(key, L))
            except Exception:
                self._log()
                cache[(key, L)] = None
        return cache[(key, L)]

    def quick_preview(self, design, d):
        """One standoff made in memory, drawn on every hole: nothing is
        added to the design until OK, so picking more holes stays quick."""
        body = self.body_for(d['kind'], d['length'])
        if body is None:
            return False
        self.graphics = BU.show_copies(design, body, d['spots'])
        return True

    def make(self, design, d):
        key, L = d['kind'], d['length']
        name = 'Standoff %s (%s %g mm)' % (SO.sku(key, L), 'REX' if key == 'rex8' else 'round', L)
        body = self.body_for(key, L)
        if body is not None:
            body = BU.copy_body(body)
        _occ, comp = BU.new_component(design, name, frame=d['spots'][0])
        if body is not None:
            BU.add_body(design, comp, body, 'Standoff')
        else:
            # the slower way: a sketch, an extrusion and a turned cut
            sk = BU.Sketch(comp, 0.0, 'Standoff')
            sk.draw(SO.outline(key))
            BU.extrude(comp, sk.profile(), L, BU.NEW)
            BU.revolve_cut(comp, SO.cuts(key, L), 'Holes and chamfers')
        for fr in d['spots'][1:]:
            BU.add_copy(design, comp, fr)


tool = StandoffTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
