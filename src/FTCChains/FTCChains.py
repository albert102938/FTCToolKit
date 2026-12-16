"""FTC Chain Generator (Fusion 360 add-in).

A closed roller chain (goBILDA 8 mm steel or plastic, #25, #35) around two
sprockets:
give the chain length in links, or the centre distance you would like and it
picks the nearest number of links (even for steel chain). The chain is laid
out tight at the exact centre distance for its length, every link one pitch
long and every roller in a sprocket seat. Steel chain is modelled with
rollers, inner and outer link plates and pins; goBILDA plastic chain as its
moulded links, each with a narrow end, a joggle and a wide end. It can make
both sprockets too. Pick two shafts in the design and the drive is built on
them (at their distance apart, the nearest chain at or above it), with an
arrow to slide it along the shafts.
"""

import math
import os

from .ftccad import addin, build as BU, parts, sprockets as SP

HERE = os.path.dirname(os.path.abspath(__file__))
CHAINS = [(c.key, c.label) for c in SP.CHAINS]
MODES = [('links', 'Chain length (links)'), ('center', 'Centre distance')]


class ChainTool(addin.Tool):
    CMD_ID = 'FTCChainGeneratorCmd'
    NAME = 'FTC Chain Generator'
    TIP = ('A closed goBILDA 8 mm (steel or plastic) / #25 / #35 chain around two sprockets at the exact '
           'centre distance, with rollers, plates and pins, optionally with the sprockets.')
    DEFAULTS = dict(addin.Tool.BORE_DEFAULTS, chain='05b', n1=14, n2=28, mode='links', links=60,
                    center=100.0, sprockets=True, thickness=2.6, seat=0.05, chamfer=True,
                    preview=True)

    def build_inputs(self, inputs, d):
        self.shaft_inputs(inputs)
        self.choice(inputs, 'chain', 'Chain', CHAINS, d['chain'])
        g = inputs.addGroupCommandInput('g_drive', 'Drive')
        g.isExpanded = True
        c = g.children
        self.integer(c, 'n1', 'Sprocket 1 teeth', 6, 200, d['n1'])
        self.integer(c, 'n2', 'Sprocket 2 teeth', 6, 200, d['n2'])
        self.choice(c, 'mode', 'Size by', MODES, d['mode'],
                    'Chain length: the centre distance follows. Centre distance: the nearest '
                    'number of links at or above it is used (even for steel chain), at its exact '
                    'centre distance.')
        self.integer(c, 'links', 'Chain links', 10, 1000, d['links'],
                     'Steel chain: even numbers only, an odd one needs an offset (half) link. '
                     'Plastic chain: any number, every link is the same.')
        self.length(c, 'center', 'Centre distance', d['center'])
        p = inputs.addGroupCommandInput('g_sprockets', 'Sprockets')
        p.isExpanded = True
        pc = p.children
        self.check(pc, 'sprockets', 'Also make both sprockets', d['sprockets'])
        self.length(pc, 'thickness', 'Tooth width', d['thickness'],
                    'About 2.6 mm for 8 mm chain, 2.8 mm for #25, 4.3 mm for #35. The chain is '
                    'centred on it.')
        self.length(pc, 'seat', 'Seat clearance', d['seat'],
                    'Extra room around each roller (on the radius).')
        self.check(pc, 'chamfer', 'Tooth side profile', d['chamfer'],
                   'Round the teeth off towards the tip on both faces (ANSI tooth section).')
        self.bore_inputs(inputs, d, hub=False)
        self.check(inputs, 'preview', 'Live preview', d['preview'])

    def read(self, inputs):
        d = {}
        d['chain'] = self.key_of(inputs.itemById('chain'), CHAINS)
        d['n1'] = inputs.itemById('n1').value
        d['n2'] = inputs.itemById('n2').value
        d['mode'] = self.key_of(inputs.itemById('mode'), MODES)
        d['links'] = inputs.itemById('links').value
        d['center'] = self.mm(inputs, 'center')
        d['sprockets'] = inputs.itemById('sprockets').value
        d['thickness'] = self.mm(inputs, 'thickness')
        d['seat'] = self.mm(inputs, 'seat')
        d['chamfer'] = inputs.itemById('chamfer').value
        self.read_bore(inputs, d)
        d['preview'] = inputs.itemById('preview').value
        self.read_shafts(inputs, d)
        return d

    def on_input(self, inputs, changed_id):
        self.bore_changed(inputs, changed_id)
        self.shafts_changed(inputs, changed_id)
        if changed_id == 'chain':
            ch = SP.BY_KEY[self.key_of(inputs.itemById('chain'), CHAINS)]
            inputs.itemById('thickness').value = ch.width * addin.MM

    def update_visibility(self, inputs, d):
        free = self.placed(d) is None      # on picked shafts their distance sets the chain
        inputs.itemById('mode').isVisible = free
        inputs.itemById('links').isVisible = free and d['mode'] == 'links'
        inputs.itemById('center').isVisible = free and d['mode'] == 'center'
        self.shaft_visibility(inputs, d)
        for k in ('seat', 'chamfer', 'g_bore'):
            inputs.itemById(k).isVisible = d['sprockets']
        self.bore_visibility(inputs, d)

    # -- the chain -------------------------------------------------------------
    def links_for(self, d):
        ch = SP.BY_KEY[d['chain']]
        fr = self.placed(d)
        if d['mode'] == 'links' and not fr:
            return int(d['links'])
        want = fr['dist'] if fr else d['center']
        exact = SP.chain_links(ch, d['n1'], d['n2'], max(want, 1e-3))
        n = int(math.ceil(exact - 1e-9))
        return n if ch.plastic else n + (n % 2)

    def layout(self, d):
        """(links, centre distance, phase 1, phase 2, rollers) or Nones."""
        ch = SP.BY_KEY[d['chain']]
        links = self.links_for(d)
        lay = SP.chain_layout(ch, d['n1'], d['n2'], links)
        if lay is None:
            return links, None, 0.0, 0.0, None
        return (links,) + tuple(lay)

    def validate(self, d):
        ch = SP.BY_KEY[d['chain']]
        if self.place_problem(d):
            return self.place_problem(d)
        if d['thickness'] <= 0:
            return 'Tooth width must be greater than zero.'
        if d['thickness'] > ch.inner - 0.1:
            return 'The teeth are wider than the gap between the chain plates (%.2f mm).' % ch.inner
        links, C, _a, _b, _r = self.layout(d)
        if links % 2 and not ch.plastic:
            return 'Use an even number of links (an odd steel chain needs an offset link).'
        if C is None or C < SP.outer_radius(ch, d['n1']) + SP.outer_radius(ch, d['n2']) + 2:
            if self.placed(d):
                return 'The shafts are too close together for these sprockets.'
            return 'That chain is too short for these sprockets (they would touch).'
        if d['sprockets']:
            room = SP.pitch_radius(ch, min(d['n1'], d['n2'])) - ch.roller / 2.0 - 1.5
            return self.bore_problem(d, room)
        return ''

    def info(self, d):
        ch = SP.BY_KEY[d['chain']]
        try:
            links, C, a, _b, _r = self.layout(d)
        except Exception:
            return ''
        if C is None:
            return ''
        lines = ['<b>%d links</b> (%.1f mm of chain): centre distance <b>%.3f mm</b>'
                 % (links, links * ch.pitch, C)]
        fr = self.placed(d)
        if fr:
            lines.append('The shafts are <b>%.3f mm</b> apart: the chain is %.3f mm longer than '
                         'that (slack to take up with a tensioner or by moving a shaft).'
                         % (fr['dist'], C - fr['dist']))
        if d['mode'] == 'center' or fr:
            want = fr['dist'] if fr else d['center']
            exact = SP.chain_links(ch, d['n1'], d['n2'], want)
            step = 1 if ch.plastic else 2
            lo = int(math.floor(exact))
            lo -= lo % step
            opts = []
            for k in (lo, lo + step):
                lay = SP.chain_layout(ch, d['n1'], d['n2'], k)
                if lay:
                    opts.append('%d links at %.2f mm' % (k, lay[0]))
            lines.append('%.2f mm needs %.2f links; nearest %schains: %s'
                         % (want, exact, '' if ch.plastic else 'even ', ', '.join(opts)))
        lines.append('Pitch Ø %.3f / %.3f mm'
                     % (2 * SP.pitch_radius(ch, d['n1']), 2 * SP.pitch_radius(ch, d['n2'])))
        lines.append('Ratio %d:%d = %.3f' % (d['n2'], d['n1'], d['n2'] / float(d['n1'])))
        # rollers seated on the smaller sprocket
        R1, R2 = SP.pitch_radius(ch, d['n1']), SP.pitch_radius(ch, d['n2'])
        phi = math.asin(max(-1.0, min(1.0, (R1 - R2) / C)))
        small = min(d['n1'], d['n2'])
        wrap = math.pi - 2 * abs(phi)
        engaged = small * wrap / (2 * math.pi)
        lines.append('Teeth engaged on the smaller sprocket: %.1f%s'
                     % (engaged, ' (5+ recommended)' if engaged < 5 else ''))
        for n in sorted(set((d['n1'], d['n2']))):
            lines.extend(SP.check(ch, n))
        return '<br>'.join(lines)

    # -- building --------------------------------------------------------------
    def make(self, design, d):
        ch = SP.BY_KEY[d['chain']]
        links, C, a, b, rollers = self.layout(d)
        fr = self.placed(d)
        # on picked shafts: sprocket 2 on shaft 2, the drive centred on the
        # plane of the move arrow
        x2 = fr['dist'] if fr else C
        zs = -d['thickness'] / 2.0 if fr else 0.0
        if d.get('light'):        # dragging the move arrow: sprockets as discs, rollers only
            if d['sprockets']:
                for k, (n_k, x) in enumerate(((d['n1'], 0.0), (d['n2'], x2))):
                    parts.stand_in(design, 'Sprocket %d' % (k + 1), SP.pitch_radius(ch, n_k),
                                   d['thickness'], x=x, z=zs, frame=fr)
            build_rollers(design, ch, rollers, zs + d['thickness'] / 2.0, frame=fr)
            return
        if d['sprockets']:
            parts.build_sprocket(design, d, d['n1'], z=zs, phase=a, frame=fr)
            parts.build_sprocket(design, d, d['n2'], x=x2, z=zs, phase=b, frame=fr)
        build_chain(design, ch, rollers, zs + d['thickness'] / 2.0, links, frame=fr)


def build_rollers(design, ch, rollers, zc, frame=None):
    """Just the rollers of the chain: the stand-in while it is being moved."""
    from .ftccad import shapes as S
    _occ, comp = BU.new_component(design, 'Chain', frame=frame)
    sk = BU.Sketch(comp, zc - ch.inner / 2.0, 'Rollers')
    for c in rollers:
        sk.draw([S.Circle(c, ch.roller / 2.0)])
    BU.extrude_all(comp, sk, ch.inner, BU.NEW)
    return comp


def build_chain(design, ch, rollers, zc, links, frame=None):
    """Rollers, inner plates, outer plates and pins of a chain whose roller
    centres are ``rollers`` (in order round the loop), centred on z = zc."""
    from .ftccad import shapes as S
    name = '%s chain %d links' % (ch.label.split(' (')[0], links)
    _occ, comp = BU.new_component(design, name, frame=frame)
    n = len(rollers)
    wi, pt = ch.inner, ch.plate_t
    z_roll = zc - wi / 2.0

    def circles(r, z, label):
        sk = BU.Sketch(comp, z, label)
        for c in rollers:
            sk.draw([S.Circle(c, r)])
        return sk

    def plates(first, z, label):
        sk = BU.Sketch(comp, z, label)
        for i in range(first, n, 2):
            sk.draw(SP.link_plate(ch, rollers[i], rollers[(i + 1) % n]))
        return sk

    if ch.plastic:
        build_plastic(comp, ch, rollers, zc, circles)
        return comp
    BU.extrude_all(comp, circles(ch.roller / 2.0, z_roll, 'Rollers'), wi, BU.NEW)
    BU.extrude_all(comp, plates(0, z_roll + wi, 'Inner plates (top)'), pt, BU.JOIN)
    BU.extrude_all(comp, plates(0, z_roll - pt, 'Inner plates (bottom)'), pt, BU.JOIN)
    BU.extrude_all(comp, plates(1, z_roll + wi + pt, 'Outer plates (top)'), pt, BU.JOIN)
    BU.extrude_all(comp, plates(1, z_roll - 2 * pt, 'Outer plates (bottom)'), pt, BU.JOIN)
    head = 0.3
    BU.extrude_all(comp, circles(ch.pin / 2.0, z_roll - 2 * pt - head, 'Pins'),
                   wi + 4 * pt + 2 * head, BU.JOIN)
    return comp


def build_plastic(comp, ch, rollers, zc, circles):
    """goBILDA plastic chain: every link the same moulded piece, a narrow
    end round the roller, a Z-shaped joggle and a wide end round the next
    link (SP.plastic_link), with a Ø3 mm hole where the next link's pins go.
    The pins are a little thinner than the holes, so every link is its own
    body. One sketch per layer holds that layer of every link, so the whole
    chain is ten extrusions."""
    n = len(rollers)
    links = [SP.plastic_link(ch, rollers[i], rollers[(i + 1) % n]) for i in range(n)]
    lay = SP.plastic_layers(ch)
    z0, z1 = lay['roller']
    BU.extrude_all(comp, circles(ch.roller / 2.0, zc + z0, 'Rollers'), z1 - z0, BU.NEW)
    for part, k in (('narrow', 0), ('joggle', 1), ('wide', 2)):
        z0, z1 = lay[part]
        for side, zs in (('top', zc + z0), ('bottom', zc - z1)):
            sk = BU.Sketch(comp, zs, '%s plates (%s)' % (part.capitalize(), side))
            for link in links:
                sk.draw(link[k])
            BU.extrude_all(comp, sk, z1 - z0, BU.JOIN)
    z0, z1 = lay['wide']
    for side, zs in (('top', zc + z0), ('bottom', zc - z1)):
        BU.extrude_all(comp, circles(ch.pin / 2.0, zs, 'Link holes (%s)' % side), z1 - z0, BU.CUT)
    z0, z1 = lay['pin']
    BU.extrude_all(comp, circles(SP.plastic_pin(ch) / 2.0, zc + z0, 'Pins'), z1 - z0, BU.JOIN)


tool = ChainTool(HERE)


def run(context):
    tool.run(context)


def stop(context):
    tool.stop(context)
