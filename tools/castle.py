import json, math, sys
sys.path.insert(0, '.')
d = json.load(open('raw/osm.json'))['elements'] + json.load(open('raw/brel.json'))['elements']
S, W, N, E = 49.370, 8.630, 49.440, 8.760
LAT0, LON0 = (S + N) / 2, (W + E) / 2
KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574
proj = lambda la, lo: [round((lo - LON0) * KX, 2), round((la - LAT0) * KY, 2)]
RUIN = {'Ottheinrichsbau', 'Gläserner Saalbau', 'Ludwigsbau', 'Bibliotheksbau', 'Englischer Bau', 'Dicker Turm', 'Glockenturm',
        'Apothekerturm', 'Krautturm', 'Zeughaus', 'Spitzkasematte', 'Wasserkasematte', 'Rondell', 'Westzwinger', 'Altan'}
DEF_H = {'Ottheinrichsbau': 24, 'Bibliotheksbau': 18, 'Krautturm': 22, 'Brunnenhalle': 9, 'Gläserner Saalbau': 22, 'Ludwigsbau': 14}
def num(v):
    try: return float(str(v).split(';')[0].replace('m', '').replace(',', '.'))
    except: return None
out = []
for e in d:
    t = e.get('tags', {})
    if 'building' not in t: continue
    if e['type'] == 'way':
        if not e.get('geometry'): continue
        geom = e['geometry']; ring = geom
    else:
        outs = [m for m in e.get('members', []) if m.get('role') == 'outer' and m.get('geometry')]
        if not outs: continue
        geom = [p for m in outs for p in m['geometry']]; ring = max(outs, key=lambda m: len(m['geometry']))['geometry']
    clat = sum(q['lat'] for q in geom) / len(geom); clon = sum(q['lon'] for q in geom) / len(geom)
    if not (49.4093 < clat < 49.4118 and 8.7118 < clon < 8.7178 and (t.get('historic') or t.get('ruins') == 'yes' or t.get('name') in ('Krautturm', 'Altan', 'Westzwinger', 'Zeughaus'))): continue
    n = t.get('name', '')
    h = num(t.get('height')) or (num(t.get('building:levels')) or 0) * 3.4 + 2 or DEF_H.get(n)
    if n in DEF_H and (not t.get('height')): h = DEF_H[n]
    if not h or h < 2.5: h = 12
    if n == 'Ludwigsbau': h = 14
    if n == 'Ruprechtsbau': h = 20
    pts = [proj(p['lat'], p['lon']) for p in ring]
    if pts[0] == pts[-1]: pts = pts[:-1]
    a = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    if a < 0: pts = pts[::-1]
    ruin = n in RUIN or t.get('ruins') == 'yes'
    # building type and realistic total height (m, including roof) for the main castle parts
    T = {'Friedrichsbau': ('palace', 34), 'Ruprechtsbau': ('palace', 24), 'Fassbau': ('palace', 18), 'Frauenzimmerbau': ('palace', 17),
         'Ökonomiegebäude': ('palace', 14), 'Torhaus': ('palace', 14), 'Brunnenhalle': ('palace', 9),
         'Ottheinrichsbau': ('ruin', 24), 'Englischer Bau': ('ruin', 24), 'Gläserner Saalbau': ('ruin', 20), 'Ludwigsbau': ('ruin', 16),
         'Bibliotheksbau': ('ruin', 18), 'Zeughaus': ('ruin', 14), 'Seltenleer': ('ruin', 12),
         'Torturm': ('tower', 50), 'Glockenturm': ('tower', 38), 'Dicker Turm': ('tower', 28), 'Krautturm': ('tower', 24), 'Apothekerturm': ('tower', 26),
         'Altan': ('terrace', 9), 'Rondell': ('bastion', 7), 'Westzwinger': ('bastion', 5), 'Spitzkasematte': ('bastion', 9), 'Wasserkasematte': ('bastion', 6),
         'Elisabethentor': ('gate', 7)}
    typ, h2 = T.get(n, ('ruin' if ruin else 'palace', h))
    out.append({'n': n, 'p': pts, 'h': h2, 'r': t.get('roof:shape', ''), 't': typ})
import xml.etree.ElementTree as ET
root = ET.parse('raw/castle.osm').getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.iter('node')}
walls = []
for w in root.iter('way'):
    t = {x.get('k'): x.get('v') for x in w.iter('tag')}
    if t.get('barrier') not in ('wall', 'retaining_wall', 'city_wall') and t.get('historic') != 'citywalls': continue
    g = [nodes[nd.get('ref')] for nd in w.iter('nd') if nd.get('ref') in nodes]
    if len(g) < 2: continue
    la = sum(q[0] for q in g) / len(g); lo = sum(q[1] for q in g) / len(g)
    if not (49.4090 < la < 49.4121 and 8.7114 < lo < 8.7182): continue
    L = sum(math.hypot((g[i][1] - g[i-1][1]) * KX, (g[i][0] - g[i-1][0]) * KY) for i in range(1, len(g)))
    if L < 12: continue
    walls.append({'p': [proj(*q) for q in g], 'r': 1 if t.get('barrier') == 'retaining_wall' else 0, 'h': num(t.get('height')) or 0})
print('walls', len(walls))
json.dump({'b': out, 'w': walls}, open(sys.argv[1], 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(out)); [print(o['n'], o['h'], o['t'], len(o['p'])) for o in out]
