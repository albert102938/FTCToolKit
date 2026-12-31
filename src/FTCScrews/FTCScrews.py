"""FTC Screw Tool (Fusion 360 add-in).

Puts screws in the holes picked, or in every matching hole of a plate's
face: goBILDA, MISUMI TSARA (low countersunk) and standard ISO / DIN ones.
The length is worked out from each hole's own depth, a countersunk screw can
cut its countersink into the plate, and nuts can go under it. All screws of
one length are copies of one part, so the design stays light.
"""

import os

from .ftccad import addin, build as BU, placement as PL, screws as SC

HERE = os.path.dirname(os.path.abspath(__file__))
STEEL, NUT_RGB = (150, 155, 162), (118, 178, 225)
WALL = 0.2             # mm of plate a countersink must leave under it


class ScrewTool(addin.Tool):
    CMD_ID = 'FTCScrewToolCmd'
    NAME = 'FTC Screw Tool'
    TIP = ('Screws in the holes you pick, or in every matching hole of a plate: goBILDA, MISUMI '
           'and standard ones, with the length worked out, countersinks cut into the plate and '
           'nuts.')
    DEFAULTS = {'family': 'gb_socket', 'size': 'M4', 'into': 'thread', 'extra': 0.0,
                'auto': True, 'length': 10.0, 'tol': 0.5, 'sink': True, 'below': 0.1,
                'preview': True}

    def build_inputs(self, inputs, d):
        self.cache = {}
        sel = inputs.addSelectionInput('holes', 'Plate or holes',
                                       'Pick a plate\'s face for all its matching holes, or the '
                                       'round edges of single holes')
        for f in ('PlanarFaces', 'CircularEdges'):
            sel.addSelectionFilter(f)
        sel.setSelectionLimits(1, 0)
        sel.tooltip = ('Click the plate\'s face on the side the screw heads go: every hole in it '
                       'that fits the screw gets one. Or click the round edge of each hole. '
                       'Several plates can be picked.')
        self.choice(inputs, 'family', 'Screw', SC.KEYS, d['family'],
                    'The head and who makes it. A countersunk one ends flush with the plate.')
        self.choice(inputs, 'size', 'Thread', SC.SIZE_KEYS, d['size'])
        self.length(inputs, 'tol', 'Hole tolerance', d['tol'],
                    'When you pick a face: how far a hole may be from the usual clearance hole '
                    '(3.2 mm for M3, 4.3 mm for M4, 5.3 mm for M5) and still get a screw.')
        self.check(inputs, 'sink', 'Countersink the plate', d['sink'],
                   'Cut a 90 deg countersink into each hole, so the head ends flush. It is a '
                   'Chamfer feature of the plate: it can be edited or deleted later.')
        self.length(inputs, 'below', 'Head below the face', d['below'],
                    '0 = exactly flush. 0.1 mm keeps it from sticking out.')
        self.choice(inputs, 'into', 'Goes into', SC.INTO, d['into'],
                    'What holds the screw under the plate. Nuts are added to the design.')
        self.length(inputs, 'extra', 'Other parts under it', d['extra'],
                    'The thickness of anything else the screw goes through, between the plate and '
                    'the thread or nut. The plate itself is measured.')
        self.check(inputs, 'auto', 'Automatic length', d['auto'],
                   'The shortest screw made that is long enough, worked out for each hole.')
        self.length(inputs, 'length', 'Length', d['length'])
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def unview(self):
        # the plates may have changed: read their holes again
        self.cache = {}

    def _holes(self, entity):
        """``placement.plate_holes``, remembered while the dialog is open: a
        plate with many holes is read once, not at every click."""
        cache = self.__dict__.setdefault('cache', {})
        try:
            key = entity.entityToken
        except Exception:
            key = None
        if key is None:
            return PL.plate_holes(entity)
        if key not in cache:
            cache[key] = PL.plate_holes(entity)
        return cache[key]

    def read(self, inputs):
        d = {'family': self.key_of(inputs.itemById('family'), SC.KEYS),
             'size': self.key_of(inputs.itemById('size'), SC.SIZE_KEYS),
             'into': self.key_of(inputs.itemById('into'), SC.INTO)}
        for k in ('extra', 'length', 'tol', 'below'):
            d[k] = round(self.mm(inputs, k), 3)
        for k in ('auto', 'sink', 'preview'):
            d[k] = inputs.itemById(k).value
        d['flat'] = SC.is_flat(d['family'])
        d['cut'] = d['flat'] and d['sink']
        size = SC.size_of(d['size'])
        sel = inputs.itemById('holes')
        d.update(picked=sel.selectionCount, bad=0, unfit=[], others=[], linked=0, odd=0, holes=[])
        if SC.problem(d['family'], size):
            return d
        lo, hi = SC.hole_range(d['family'], size, d['tol'])
        widest = SC.widest_hole(d['family'], size)
        seen = set()
        for i in range(sel.selectionCount):
            e = sel.selection(i).entity
            found = self._holes(e)
            if found is None:
                d['bad'] += 1
                continue
            whole_face = PL.is_face(e)
            for h in found:
                # picked twice: by its edge and its face, or from both sides
                spot, far = PL.hole_ends(h)
                if spot in seen:
                    continue
                if whole_face:
                    if not lo - 1e-6 <= h['dia'] <= hi + 1e-6 or (h['sunk'] and not d['flat']):
                        d['others'].append(h['dia'])
                        continue
                elif not size - SC.UNDERSIZE - 1e-6 <= h['dia'] <= widest + 1e-6:
                    d['unfit'].append(h['dia'])
                    continue
                seen.update((spot, far))
                d['holes'].append(self._plan(d, size, h, e))
        return d

    def _plan(self, d, size, h, entity):
        """What goes in one hole: the countersink to cut, the length and the
        frames of the screw and the nut."""
        fr = PL.standing(h['center'], h['normal'])
        out = {'dia': h['dia'], 'depth': h['depth'], 'edge': h['edge'], 'cut': 0.0, 'thin': False}
        drop = 0.0
        if d['flat']:
            flush = SC.sink_dia(d['family'], size)
            if h['sunk'] >= flush - 1.0:
                drop = (h['sunk'] - flush) / 2.0        # sits in the countersink it has
            elif d['cut']:
                if h['sunk']:
                    d['odd'] += 1                       # a small chamfer in the way
                elif PL.is_linked(entity):
                    d['linked'] += 1
                else:
                    out['cut'] = SC.sink_depth(d['family'], size, h['dia'], d['below'])
                    out['thin'] = bool(h['depth']) and out['cut'] > h['depth'] - WALL
                drop = d['below']
        grip = h['depth'] + d['extra']
        if d['auto']:
            out['length'] = SC.pick_length(d['family'], size, grip, d['into']) if h['depth'] else None
        else:
            out['length'] = d['length']
        out['need'] = SC.needed(size, grip, d['into'], SC.BY_KEY[d['family']]['maker'])
        out['frame'] = PL.moved(fr, -drop)
        out['nut'] = PL.moved(fr, -grip) if d['into'] != 'thread' and h['depth'] else None
        return out

    def update_visibility(self, inputs, d):
        for k, on in (('sink', d['flat']), ('below', d['cut']), ('length', not d['auto'])):
            inputs.itemById(k).isVisible = on

    def on_input(self, inputs, changed_id):
        if changed_id in ('family', 'size'):
            ls = SC.lengths(self.key_of(inputs.itemById('family'), SC.KEYS),
                            SC.size_of(self.key_of(inputs.itemById('size'), SC.SIZE_KEYS)))
            inputs.itemById('length').tooltip = 'Lengths made: %s mm.' % ', '.join('%g' % x for x in ls)

    def validate(self, d):
        size = SC.size_of(d['size'])
        msg = SC.problem(d['family'], size, None if d['auto'] else d['length'])
        if msg:
            return msg
        if d['bad']:
            return 'Pick flat faces of plates or round edges of holes.'
        if d['unfit']:
            return ('An %s screw does not fit a %s mm hole you picked.'
                    % (d['size'], self._sizes(d['unfit'])))
        if not d['holes']:
            if d['picked']:
                lo, hi = SC.hole_range(d['family'], size, d['tol'])
                more = (' It has %s mm holes: raise the tolerance or choose another thread.'
                        % self._sizes(d['others'])) if d['others'] else ''
                return 'No %g to %g mm holes on the face picked.%s' % (lo, hi, more)
            return 'Pick a plate\'s face, or the holes.'
        if d['linked']:
            return ('This plate is a linked part, which Fusion cannot change here: break its link, '
                    'or untick Countersink the plate.')
        thin = [h for h in d['holes'] if h['thin']]
        if thin:
            h = max(thin, key=lambda t: t['cut'] - t['depth'])
            return ('The plate is too thin: this head needs a %.2g mm deep countersink and the '
                    'plate has %.2g mm.%s' % (h['cut'], h['depth'], '' if d['family'] == 'tsara' else
                                              ' MISUMI TSARA has a much lower head.'))
        if any(h['nut'] is None for h in d['holes']) and d['into'] != 'thread':
            return 'Could not measure how thick the plate is at a hole: use no nut there.'
        none = [h for h in d['holes'] if h['length'] is None]
        if none:
            if not none[0]['depth']:
                return ('Could not measure how thick the plate is at a hole: untick Automatic '
                        'length and type one.')
            return ('No %s screw of this type is %.3g mm long or more: choose another type.'
                    % (d['size'], max(h['need'] for h in none)))
        return ''

    @staticmethod
    def _sizes(dias, most=4):
        out = sorted(set('%.3g' % x for x in dias), key=float)
        return ', '.join(out[:most]) + (', ...' if len(out) > most else '')

    @staticmethod
    def _by_length(d):
        out = {}
        for h in d['holes']:
            out.setdefault(h['length'], []).append(h)
        return sorted(out.items())

    def info(self, d):
        if not d['holes'] or self.validate(d):
            return ''
        size = SC.size_of(d['size'])
        n = len(d['holes'])
        lines = ['<b>%d screw%s</b> in %s mm holes' % (n, '' if n == 1 else 's',
                                                      self._sizes([h['dia'] for h in d['holes']]))]
        for L, hs in self._by_length(d):
            maker, sku, name = SC.info(d['family'], size, L)
            lines.append('%d x %s: <b>%s</b>' % (len(hs), name, sku))
        if d['others']:
            lines.append('%d other hole%s left empty (%s mm)'
                         % (len(d['others']), '' if len(d['others']) == 1 else 's',
                            self._sizes(d['others'])))
        cuts = sum(1 for h in d['holes'] if h['cut'])
        if cuts:
            lines.append('OK cuts %d countersink%s, %.3g mm wide.'
                         % (cuts, '' if cuts == 1 else 's',
                            SC.sink_dia(d['family'], size, d['below'])))
        if d['odd']:
            lines.append('%d hole%s already a small chamfer: remove it to get a countersink there.'
                         % (d['odd'], ' has' if d['odd'] == 1 else 's have'))
        if not d['auto']:
            short = sum(1 for h in d['holes'] if h['depth'] and h['length'] < h['need'] - 1e-6)
            if short:
                lines.append('<b>Short:</b> %d should be at least %.3g mm.'
                             % (short, max(h['need'] for h in d['holes'])))
        if d['into'] != 'thread':
            _m, sku, name = SC.nut_info(d['into'], size, SC.BY_KEY[d['family']]['maker'])
            lines.append('%d x %s: <b>%s</b>' % (n, name, sku))
        return '<br>'.join(lines)

    # -- building ---------------------------------------------------------------
    def body_for(self, *key):
        """A screw ('screw', family, size, length) or a nut ('nut', kind, size,
        maker) made in memory, kept for the next preview."""
        cache = self.__dict__.setdefault('bodies', {})
        if key not in cache:
            plan = (SC.solid_plan if key[0] == 'screw' else SC.nut_plan)(*key[1:])
            cache[key] = BU.solid_body(plan)
        return cache[key]

    def _parts(self, d):
        """[(body key, (maker, sku, name), frames)] of everything to add."""
        size = SC.size_of(d['size'])
        maker = SC.BY_KEY[d['family']]['maker']
        out = [(('screw', d['family'], size, L), SC.info(d['family'], size, L),
                [h['frame'] for h in hs]) for L, hs in self._by_length(d)]
        if d['into'] != 'thread':
            out.append((('nut', d['into'], size, maker), SC.nut_info(d['into'], size, maker),
                        [h['nut'] for h in d['holes']]))
        return out

    def quick_preview(self, design, d):
        """The screws drawn on screen only: nothing is added or cut until OK.
        A countersunk head is lifted a hair, or the plate would hide it."""
        lift = 0.05 + (d['below'] if d['cut'] else 0.0) if d['flat'] else 0.0
        self.graphics = BU.show_parts(design, [
            (self.body_for(*key),
             [PL.moved(f, lift) for f in frames] if key[0] == 'screw' and lift else frames,
             STEEL if key[0] == 'screw' else NUT_RGB) for key, _i, frames in self._parts(d)])
        return True

    def make(self, design, d):
        failed = BU.countersink([(h['edge'], h['cut']) for h in d['holes'] if h['cut'] > 0])
        parts = self._parts(d)
        parent = None
        if len(d['holes']) > 1 or len(parts) > 1:
            # one line in the browser, not one for every screw
            _occ, parent = BU.new_component(design, 'Screws %s (%d)' % (d['size'], len(d['holes'])))
        for key, (maker, sku, name), frames in parts:
            title = '%s (%s)' % (name, sku) if maker == 'other' else '%s %s' % (sku, name)
            _occ, comp = BU.new_component(design, title, frame=frames[0], parent=parent)
            BU.remember(comp, maker, sku, name)
            BU.add_body(design, comp, BU.copy_body(self.body_for(*key)),
                        'Screw' if key[0] == 'screw' else 'Nut')
            for fr in frames[1:]:
                BU.add_copy(design, comp, fr, parent=parent)
        if failed and self.ui:
            self.ui.messageBox('%d countersink%s could not be cut (too near an edge or another '
                               'hole). The screws were added; the rest of the plate is done.'
                               % (failed, '' if failed == 1 else 's'))


tool = ScrewTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
