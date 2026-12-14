"""Exports the footprints and street furniture of the hand-modelled landmarks to data/landmarks.json:
Heiliggeistkirche, Alte Universität, Bismarckplatz, the Königstuhl transmitter towers,
Hauptbahnhof, Stift Neuburg, the Karlstor, the Thingstätte and the theatre."""
import json, math, sys, xml.etree.ElementTree as ET
S, W, N, E = 49.370, 8.630, 49.440, 8.760
LAT0, LON0 = (S + N) / 2, (W + E) / 2
KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574
proj = lambda la, lo: [round((lo - LON0) * KX, 2), round((la - LAT0) * KY, 2)]
nodes, ways, ntags = {}, {}, {}
for f in ('raw/hgk.osm', 'raw/auni.osm', 'raw/bism.osm', 'raw/towers.osm', 'raw/hbf.osm', 'raw/neuburg.osm', 'raw/karlstor.osm', 'raw/thing.osm', 'raw/theater.osm', 'raw/altstadt.osm'):
    r = ET.parse(f).getroot()
    for n in r.iter('node'):
        nodes[n.get('id')] = (float(n.get('lat')), float(n.get('lon')))
        t = {x.get('k'): x.get('v') for x in n.iter('tag')}
        if t: ntags[n.get('id')] = t
    for w in r.iter('way'):
        ways[w.get('id')] = ([n.get('ref') for n in w.iter('nd')], {x.get('k'): x.get('v') for x in w.iter('tag')})
def poly(wid):
    refs = ways[wid][0]; pts = [proj(*nodes[r]) for r in refs]
    if pts[0] == pts[-1]: pts = pts[:-1]
    a = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    return pts if a > 0 else pts[::-1]
line = lambda wid: [proj(*nodes[r]) for r in ways[wid][0]]
def inbox(la, lo, bb): return bb[0] < la < bb[2] and bb[1] < lo < bb[3]
out = {}
out['hgk'] = {'p': poly('1186298822'), 'hall': poly('1186294175'), 'tower': poly('263333782')}
out['auni'] = {'p': poly('35465057'), 'turret': poly('1185802201'), 'fountain': poly('1185803778')}
out['towers'] = [
    {'n': 'Fernmeldeturm', 'k': 'fmt', 'p': poly('123530057'), 'h': 102},
    {'n': 'Fernsehturm', 'k': 'swr', 'p': poly('123528725'), 'h': 82},
    {'n': 'Sendemast', 'k': 'mast', 'p': poly('123530446'), 'h': 80},
]
BB = (49.4083, 8.6905, 49.4106, 8.6955)   # Bismarckplatz area
bp = {'square': poly('565322208'), 'park': poly('131478144'), 'shelters': [], 'edges': [], 'trees': [], 'lamps': [], 'bus': []}
for wid, (refs, t) in ways.items():
    if t.get('public_transport') == 'platform' and t.get('name') == 'Bismarckplatz':
        pts = [proj(*nodes[r]) for r in refs]
        (bp['shelters'] if len(refs) > 2 else bp['edges']).append({'p': pts, 's': t.get('shelter') == 'yes'})
for i, t in ntags.items():
    la, lo = nodes[i]
    if not inbox(la, lo, BB): continue
    if t.get('natural') == 'tree': bp['trees'].append(proj(la, lo))
    elif t.get('highway') == 'street_lamp': bp['lamps'].append(proj(la, lo))
    elif t.get('highway') == 'bus_stop' and t.get('shelter') == 'yes': bp['bus'].append(proj(la, lo))
    elif t.get('name') == 'Bismarck' and t.get('historic') == 'memorial': bp['bust'] = proj(la, lo)
    elif t.get('name') == 'Dulger-Brunnen': bp['column'] = proj(la, lo)
    elif t.get('amenity') == 'clock': bp.setdefault('clocks', []).append(proj(la, lo))
BT = (49.4086, 8.6912, 49.4102, 8.6950)   # tram tracks through the stop
bp['tram'] = []
for wid, (refs, t) in ways.items():
    if t.get('railway') == 'tram' and refs[0] in nodes:
        g = [nodes[r] for r in refs if r in nodes]
        if any(inbox(la, lo, BT) for la, lo in g): bp['tram'].append([proj(la, lo) for la, lo in g])
# paved stop area: convex hull of the platforms and tracks near them, widened by 7 m
pts = [q for sh in bp['shelters'] for q in sh['p']] + [q for e in bp['edges'] if e['s'] for q in e['p']]
cx = sum(q[0] for q in pts) / len(pts); cy = sum(q[1] for q in pts) / len(pts)
cloud = [[x + 7 * math.cos(k * math.pi / 8), y + 7 * math.sin(k * math.pi / 8)] for x, y in pts for k in range(16)]
def hull(P):
    P = sorted(map(tuple, P)); cr = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in P:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0: lo.pop()
        lo.append(q)
    for q in reversed(P):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0: up.pop()
        up.append(q)
    return [[round(x, 2), round(y, 2)] for x, y in lo[:-1] + up[:-1]]
bp['pave'] = hull(cloud)
out['bism'] = bp
# Hauptbahnhof: 1955 station hall, the footbridge over the tracks and the platform canopies (building=roof)
HB = (49.4015, 8.6735, 49.4060, 8.6790)
def centre(refs): g = [nodes[r] for r in refs if r in nodes]; return sum(q[0] for q in g) / len(g), sum(q[1] for q in g) / len(g)
roofs = [poly(w) for w, (refs, t) in ways.items() if t.get('building') == 'roof' and len(refs) > 3 and inbox(*centre(refs), HB)]
out['hbf'] = {'p': poly('27117025'), 'court': poly('27117026'), 'bridge': poly('312561930'), 'roofs': roofs}   # station hall (outline of relation 33949), its courtyard, the footbridge over the tracks
# Stift Neuburg: abbey wings, abbey church, round wall towers and the enclosure walls
out['neuburg'] = {'abtei': poly('171811793'), 'church': poly('171811814'), 'towers': [poly('171811821'), poly('171811823')],
                  'walls': [line(w) for w in ('171812001', '171812009', '171812011', '171812013')]}
out['karlstor'] = {'p': poly('87436457')}
# Theater und Orchester Heidelberg: outline of relation 17424857 with its light court; the historic houses
# Theaterstraße 8 (1853 auditorium front) and 10 (Blums Hof); the hall blocks where the stage tower and rehearsal cube rise
out['theater'] = {'p': poly('917858163'), 'court': poly('1268813913'), 'h8': poly('147143984'), 'h10': poly('147143980'),
                  'hall': poly('147144018'), 'reh': poly('147144007'), 'wings': [poly('402034495'), poly('147144025')]}
out['thing'] = {'p': poly('24693208'), 'seats': poly('1078425540'), 'stage': poly('280162387')}   # Thingstätte amphitheatre on the Heiligenberg
# generic buildings whose centre falls inside these outlines are replaced by the hand-built models
# Old town: the paved Hauptstraße (pedestrian area) and the Universitätsplatz with their lamps, benches and trees
def _pip(x, y, P):
    c = False
    for i in range(len(P)):
        (xi, yi), (xj, yj) = P[i], P[i - 1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: c = not c
    return c
def _dist(x, y, P):
    best = 1e9
    for i in range(len(P)):
        (ax, ay), (bx, by) = P[i - 1], P[i]; dx, dy = bx - ax, by - ay; l2 = dx * dx + dy * dy or 1
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / l2)); best = min(best, math.hypot(ax + dx * t - x, ay + dy * t - y))
    return best
uni, haupt = poly('14327307'), poly('236229954')
inside = lambda x, y, d=2.5: any(_pip(x, y, P) or _dist(x, y, P) < d for P in (uni, haupt))
hl = [line(w) for w, (refs, t) in ways.items() if t.get('name') == 'Hauptstraße' and t.get('highway') in ('pedestrian', 'residential') and all(r in nodes for r in refs)]
hl = [L for L in hl if L[0] != L[-1] and any(inside(x, y, 1) for x, y in L)]   # centre lines only, not the area outline
def nodes_with(pred):
    res = []
    for nid, t in ntags.items():
        if pred(t):
            x, y = proj(*nodes[nid])
            if inside(x, y): res.append([x, y])
    return res
out['alt'] = {'uni': uni, 'haupt': haupt, 'lines': hl,
              'lamps': nodes_with(lambda t: t.get('highway') == 'street_lamp'),
              'benches': nodes_with(lambda t: t.get('amenity') == 'bench'),
              'trees': nodes_with(lambda t: t.get('natural') == 'tree')}
out['excl'] = [out['hgk']['p'], out['auni']['p']] + [t['p'] for t in out['towers']] + [out['hbf']['p'], out['hbf']['bridge']] + roofs + [out['neuburg']['abtei'], out['neuburg']['church'], out['karlstor']['p'], out['thing']['stage'], out['theater']['p']]
json.dump(out, open(sys.argv[1], 'w'), separators=(',', ':'))
print({k: (len(v) if isinstance(v, list) else {kk: len(vv) if isinstance(vv, list) else vv for kk, vv in v.items()}) for k, v in out.items()})
