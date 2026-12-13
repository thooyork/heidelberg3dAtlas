import json, math, sys
d = json.load(open('raw/osm.json'))['elements']
S, W, N, E = 49.370, 8.630, 49.440, 8.760
LAT0, LON0 = (S + N) / 2, (W + E) / 2
KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574
proj = lambda la, lo: [round((lo - LON0) * KX, 2), round((la - LAT0) * KY, 2)]
WID = {'motorway': 12, 'trunk': 13, 'primary': 14, 'secondary': 12, 'tertiary': 10, 'residential': 8, 'living_street': 8,
       'unclassified': 8, 'service': 6, 'pedestrian': 6, 'footway': 4, 'path': 4, 'cycleway': 4, 'steps': 3,
       'primary_link': 8, 'secondary_link': 8, 'motorway_link': 8, 'trunk_link': 8, 'tertiary_link': 7}
out = []
for e in d:
    t = e.get('tags', {})
    if e['type'] != 'way' or not e.get('geometry') or t.get('bridge') not in ('yes', 'viaduct'): continue
    hw, rw = t.get('highway'), t.get('railway')
    if not (hw in WID or rw in ('rail', 'tram', 'light_rail')): continue
    pts = [proj(p['lat'], p['lon']) for p in e['geometry']]
    L = sum(math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]) for i in range(1, len(pts)))
    if L < 1.5: continue
    k = 'old' if t.get('name') == 'Alte Brücke' else 'rail' if rw else 'foot' if hw in ('footway', 'path', 'cycleway', 'steps', 'pedestrian') else 'road'
    try: w = float(t.get('width', '').replace('m', '').strip())
    except:
        w = WID.get(hw, 7)
        try:
            ln = int(t.get('lanes', '').split(';')[0])
            w = ln * 3.3 + (1.2 if t.get('oneway') == 'yes' else 4.5)
        except: pass
        if rw: w = 5.5 if rw in ('tram', 'light_rail') else 6.5
    if k == 'old': w = 8
    out.append({'p': pts, 'w': round(max(3, w), 1), 'k': k, 'n': t.get('name', ''), 'a': e['nodes'][0], 'b': e['nodes'][-1], 'L': L})
# Theodor-Heuss-Bruecke: one modern slab-girder bridge (240 m, 30.8 m wide) replaces its separate OSM ways
thb = [b for b in out if b['n'] == 'Theodor-Heuss-Brücke']
if thb:
    P = [q for b in thb for q in b['p']]
    A, B = max(((a, b) for a in P for b in P), key=lambda ab: math.hypot(ab[0][0] - ab[1][0], ab[0][1] - ab[1][1]))
    ux, uy = B[0] - A[0], B[1] - A[1]; L = math.hypot(ux, uy); ux /= L; uy /= L
    cx, cy = sum(q[0] for q in P) / len(P), sum(q[1] for q in P) / len(P)
    A2 = [round(cx - ux * 120, 2), round(cy - uy * 120, 2)]; B2 = [round(cx + ux * 120, 2), round(cy + uy * 120, 2)]
    def near(b):
        for q in b['p']:
            t = (q[0] - A2[0]) * ux + (q[1] - A2[1]) * uy
            if t < -15 or t > 255: return False
            if abs(-(q[0] - A2[0]) * uy + (q[1] - A2[1]) * ux) > 20: return False
        return True
    out = [b for b in out if not near(b)]
    out.append({'p': [A2, B2], 'w': 30.8, 'k': 'thb', 'n': 'Theodor-Heuss-Brücke'})
gate = None
for e in d:
    if e['type'] == 'way' and e.get('tags', {}).get('name') == 'Brückentor' and e.get('geometry'):
        gate = [proj(p['lat'], p['lon']) for p in e['geometry']]
# group ordinary bridges into connected structures (OSM splits one bridge into many short ways)
special = [b for b in out if b['k'] in ('old', 'thb')]
normal = [b for b in out if b['k'] not in ('old', 'thb')]
deg = {}
for b in normal:
    for n in (b['a'], b['b']): deg[n] = deg.get(n, 0) + 1
parent = list(range(len(normal)))
def find(i):
    while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
    return i
byNode = {}
for i, b in enumerate(normal):
    for n in (b['a'], b['b']): byNode.setdefault(n, []).append(i)
for n, ids in byNode.items():
    for j in ids[1:]: parent[find(j)] = find(ids[0])
groups = {}
for i, b in enumerate(normal): groups.setdefault(find(i), []).append(b)
comps = []
for g in groups.values():
    if sum(b['L'] for b in g) < 12: continue
    nid = {}
    for b in g:
        for n in (b['a'], b['b']): nid.setdefault(n, len(nid))
    ways = [{'p': b['p'], 'w': b['w'], 'k': b['k'], 'n': b['n'], 'a': nid[b['a']], 'b': nid[b['b']]} for b in g]
    grounded = sorted({nid[n] for b in g for n in (b['a'], b['b']) if deg[n] == 1})
    comps.append({'ways': ways, 'g': grounded})
for b in special:
    for k in ('a', 'b', 'L'): b.pop(k, None)
print('components', len(comps), 'ways', sum(len(c['ways']) for c in comps))
out = special
json.dump({'bridges': out, 'comps': comps, 'gate': gate}, open(sys.argv[1], 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(out), sum(1 for b in out if b['k'] == 'old'), 'gate pts', len(gate or []))
