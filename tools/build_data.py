import json, math, struct, os, sys, glob, random
import numpy as np
from PIL import Image, ImageDraw

RAW = sys.argv[1]
OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)

S, W, N, E = 49.370, 8.630, 49.440, 8.760
LAT0, LON0 = (S + N) / 2, (W + E) / 2
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110574

def proj(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)  # x east, y north

XMIN, YMIN = proj(S, W)
XMAX, YMAX = proj(N, E)
WIDTH, HEIGHT = XMAX - XMIN, YMAX - YMIN
print('extent m', WIDTH, HEIGHT)

# ---------------- terrain ----------------
Z = 14
tiles = {}
for f in glob.glob(os.path.join(RAW, 'tiles', '*.png')):
    x, y = map(int, os.path.basename(f)[:-4].split('_'))
    a = np.asarray(Image.open(f).convert('RGB')).astype(np.float64)
    tiles[(x, y)] = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
txs = sorted({k[0] for k in tiles}); tys = sorted({k[1] for k in tiles})
mos = np.zeros((len(tys) * 256, len(txs) * 256))
for (x, y), a in tiles.items():
    mos[(y - tys[0]) * 256:(y - tys[0] + 1) * 256, (x - txs[0]) * 256:(x - txs[0] + 1) * 256] = a

def elev(lat, lon):
    n = 2 ** Z
    px = ((lon + 180) / 360 * n - txs[0]) * 256
    py = ((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n - tys[0]) * 256
    x0 = np.floor(px).astype(int); y0 = np.floor(py).astype(int)
    fx = px - x0; fy = py - y0
    v = (mos[y0, x0] * (1 - fx) * (1 - fy) + mos[y0, x0 + 1] * fx * (1 - fy)
         + mos[y0 + 1, x0] * (1 - fx) * fy + mos[y0 + 1, x0 + 1] * fx * fy)
    return v

STEP = 20.0
GW = int(WIDTH // STEP) + 1
GH = int(HEIGHT // STEP) + 1
gx = XMIN + np.arange(GW) * STEP
gy = YMAX - np.arange(GH) * STEP  # row 0 = north
GX, GY = np.meshgrid(gx, gy)
LAT = LAT0 + GY / KY
LON = LON0 + GX / KX
H = elev(LAT, LON)
print('terrain grid', GW, GH, H.min(), H.max())

# ---------------- OSM ----------------
els = json.load(open(os.path.join(RAW, 'osm.json')))['elements']

def way_pts(g):
    return [proj(p['lat'], p['lon']) for p in g]

def assemble_rings(members):
    """Join outer way segments of a multipolygon into closed rings."""
    segs = [way_pts(m['geometry']) for m in members if m.get('role') in ('outer', '') and m.get('geometry')]
    segs = [s for s in segs if len(s) > 1]
    rings = []
    while segs:
        ring = segs.pop(0)
        changed = True
        while ring[0] != ring[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == ring[-1]: ring += s[1:]
                elif s[-1] == ring[-1]: ring += s[::-1][1:]
                elif s[-1] == ring[0]: ring = s[:-1] + ring
                elif s[0] == ring[0]: ring = s[::-1][:-1] + ring
                else: continue
                segs.pop(i); changed = True; break
        rings.append(ring)
    return rings

# texture raster space
TEXW = 4096
TEXH = int(round(TEXW * HEIGHT / WIDTH))
SC = TEXW / WIDTH
def tpx(p):
    return ((p[0] - XMIN) * SC, (YMAX - p[1]) * SC)

land = Image.new('RGB', (TEXW, TEXH), (226, 223, 211))
ld = ImageDraw.Draw(land)
mask = Image.new('RGB', (TEXW, TEXH), (0, 0, 0))
md = ImageDraw.Draw(mask)
# separate single-channel layers then merged
roadL = Image.new('L', (TEXW, TEXH), 0); rd = ImageDraw.Draw(roadL)
waterL = Image.new('L', (TEXW, TEXH), 0); wd = ImageDraw.Draw(waterL)
treeL = Image.new('L', (TEXW, TEXH), 0); td = ImageDraw.Draw(treeL)

LANDCOL = {
    'farmland': (228, 224, 190), 'meadow': (210, 221, 178), 'grass': (205, 219, 172),
    'orchard': (200, 214, 160), 'vineyard': (214, 214, 162), 'allotments': (206, 216, 172),
    'cemetery': (196, 208, 170), 'park': (192, 212, 158), 'forest': (134, 160, 112), 'wood': (134, 160, 112),
}
TREEV = {'forest': 255, 'wood': 255, 'park': 110, 'orchard': 90, 'cemetery': 120, 'allotments': 50}
order = ['farmland', 'meadow', 'grass', 'vineyard', 'allotments', 'orchard', 'cemetery', 'park', 'forest', 'wood']

polys = []  # (kind, rings)
waters = []
for e in els:
    t = e.get('tags', {})
    kind = None
    if 'building' in t: continue
    if t.get('natural') == 'water' or t.get('waterway') == 'riverbank': kind = 'water'
    elif t.get('landuse') in LANDCOL: kind = t['landuse']
    elif t.get('natural') == 'wood': kind = 'wood'
    elif t.get('leisure') == 'park': kind = 'park'
    if not kind: continue
    if e['type'] == 'way' and e.get('geometry'):
        pts = way_pts(e['geometry'])
        if len(pts) > 2 and pts[0] == pts[-1]:
            (waters if kind == 'water' else polys).append((kind, [pts]))
    elif e['type'] == 'relation':
        rings = [r for r in assemble_rings(e.get('members', [])) if len(r) > 2]
        if rings: (waters if kind == 'water' else polys).append((kind, rings))

polys.sort(key=lambda p: order.index(p[0]))
for kind, rings in polys:
    for r in rings:
        pp = [tpx(p) for p in r]
        ld.polygon(pp, fill=LANDCOL[kind])
        if kind in TREEV: td.polygon(pp, fill=TREEV[kind])
# inner holes of forests (clearings) for relations
for e in els:
    t = e.get('tags', {})
    if e['type'] == 'relation' and (t.get('landuse') == 'forest' or t.get('natural') == 'wood'):
        for m in e.get('members', []):
            if m.get('role') == 'inner' and m.get('geometry'):
                pp = [tpx(p) for p in way_pts(m['geometry'])]
                if len(pp) > 2:
                    ld.polygon(pp, fill=(212, 220, 180)); td.polygon(pp, fill=0)

for kind, rings in waters:
    for r in rings:
        pp = [tpx(p) for p in r]
        wd.polygon(pp, fill=255)
        ld.polygon(pp, fill=(120, 168, 206))
# waterway lines (streams); river lines widen
river_lines = []
for e in els:
    t = e.get('tags', {})
    ww = t.get('waterway')
    if ww and e['type'] == 'way' and e.get('geometry') and t.get('tunnel') is None and t.get('layer', '0') >= '0':
        pts = way_pts(e['geometry'])
        w = {'river': 0, 'canal': 8, 'stream': 3, 'ditch': 1.5, 'drain': 1.5}.get(ww, 0)
        if ww == 'river' and t.get('name') == 'Neckar': river_lines.append(pts)
        if w > 0:
            pp = [tpx(p) for p in pts]
            wd.line(pp, fill=200, width=max(1, int(w * SC)))
            ld.line(pp, fill=(120, 168, 206), width=max(1, int(w * SC)))

# roads
ROADW = {
    'motorway': (16, 255), 'trunk': (14, 255), 'primary': (12, 245), 'secondary': (11, 230),
    'motorway_link': (8, 220), 'trunk_link': (8, 220), 'primary_link': (8, 220), 'secondary_link': (8, 210),
    'tertiary': (9, 200), 'tertiary_link': (7, 190), 'residential': (7, 160), 'unclassified': (7, 160),
    'living_street': (6, 150), 'pedestrian': (6, 140), 'service': (4, 120),
    'footway': (2.2, 70), 'path': (2.0, 60), 'track': (2.6, 60), 'cycleway': (2.2, 70), 'steps': (2.2, 70),
}
roadways = []
traffic = []
trail_ways = {}
TRAILS = ['Philosophenweg', 'Schlangenweg', 'Himmelsleiter', 'Felsenmeerweg', 'Leinpfad', 'Höhenweg', 'Hirschgasse', 'Friedrichspfad']
for e in els:
    t = e.get('tags', {})
    hw = t.get('highway')
    if e['type'] == 'way' and e.get('geometry'):
        if t.get('name') in TRAILS and hw:
            trail_ways.setdefault(t['name'], []).append(way_pts(e['geometry']))
        if hw in ROADW and t.get('tunnel') not in ('yes', 'building_passage'):
            if t.get('bridge') not in ('yes', 'viaduct'): roadways.append((ROADW[hw], way_pts(e['geometry'])))
            if hw in ('motorway', 'trunk', 'primary', 'secondary', 'tertiary') and len(e['geometry']) > 1:
                traffic.append((hw, way_pts(e['geometry'])))
        if t.get('railway') == 'rail' and t.get('tunnel') != 'yes' and t.get('service') is None and t.get('bridge') not in ('yes', 'viaduct'):
            pp = [tpx(p) for p in way_pts(e['geometry'])]
            ld.line(pp, fill=(150, 146, 140), width=max(1, int(5 * SC)))
roadways.sort(key=lambda r: r[0][1])
for (w, v), pts in roadways:
    rd.line([tpx(p) for p in pts], fill=v, width=max(1, int(round(w * SC))), joint='curve')

# combine mask: R roads, G water, B trees
mask = Image.merge('RGB', (roadL, waterL, treeL))
mask.save(os.path.join(OUT, 'mask.png'), optimize=True)
land.save(os.path.join(OUT, 'land.jpg'), quality=88)
print('textures', TEXW, TEXH)

# ---------------- flatten terrain under water ----------------
wsmall = np.asarray(waterL.resize((GW, GH), Image.BILINEAR)).astype(float) / 255
river = wsmall > 0.35
if river.any():
    # river surface: running minimum along x (Neckar flows mostly west) smoothed
    ry, rx = np.nonzero(river)
    hv = H[ry, rx]
    # bin by column, take 20th percentile
    surf_col = np.full(GW, np.nan)
    for c in range(GW):
        sel = hv[rx == c]
        if len(sel) > 3: surf_col[c] = np.percentile(sel, 20)
    idx = np.arange(GW); ok = ~np.isnan(surf_col)
    surf_col = np.interp(idx, idx[ok], surf_col[ok])
    k = 15
    surf_col = np.convolve(np.pad(surf_col, k, mode='edge'), np.ones(2 * k + 1) / (2 * k + 1), mode='valid')
    # monotone: river flows west -> heights non-decreasing eastward
    surf_col = np.maximum.accumulate(surf_col)
    surf = np.tile(surf_col, (GH, 1))
    near = wsmall > 0.05
    H = np.where(near, np.minimum(H, surf + 3.0 * (1 - wsmall)), H)
    H = np.where(river, surf - 0.5, H)
    water_level = surf_col
else:
    water_level = np.full(GW, H.min())

Hq = np.clip(np.round(H * 10), 0, 65535).astype('<u2')
open(os.path.join(OUT, 'terrain.bin'), 'wb').write(Hq.tobytes())

# ---------------- buildings ----------------
random.seed(7)
def num(s):
    try: return float(str(s).split(';')[0].replace('m', '').replace(',', '.').strip())
    except: return None
KIND = {'house': 1, 'detached': 1, 'semidetached_house': 1, 'terrace': 1, 'residential': 2, 'apartments': 2,
        'church': 3, 'cathedral': 3, 'chapel': 3, 'castle': 4, 'ruins': 4, 'industrial': 5, 'warehouse': 5,
        'commercial': 5, 'retail': 5, 'office': 5, 'supermarket': 5, 'university': 6, 'school': 6, 'hospital': 6,
        'public': 6, 'college': 6, 'civic': 6, 'train_station': 6, 'garage': 7, 'garages': 7, 'shed': 7, 'roof': 7, 'hut': 7, 'carport': 7}
DEFH = {0: 9, 1: 8, 2: 14, 3: 18, 4: 16, 5: 9, 6: 15, 7: 3.2}
buf = []
nb = 0
extra = {}
for f in ('brel.json', 'brel_api.json'):
    fp = os.path.join(RAW, f)
    if os.path.exists(fp):
        for e in json.load(open(fp))['elements']:
            if e['type'] == 'relation': extra[e['id']] = e
print('building relations', len(extra))
def sarea(r): return sum(r[i][0] * r[(i + 1) % len(r)][1] - r[(i + 1) % len(r)][0] * r[i][1] for i in range(len(r))) / 2
def inside(pt, r):
    x, y = pt; c = False
    for i in range(len(r)):
        (x1, y1), (x2, y2) = r[i], r[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1: c = not c
    return c
def items():
    for e in els:
        t = e.get('tags', {})
        if 'building' in t and e['type'] == 'way' and e.get('geometry'):
            if t.get('name') == 'Brückentor': continue
            yield t, e['geometry'], [way_pts(e['geometry'])], []
    for e in extra.values():
        t = e['tags']
        outers = [r for r in assemble_rings(e.get('members', [])) if len(r) > 3 and r[0] == r[-1]]
        inner_m = [dict(m, role='outer') for m in e.get('members', []) if m.get('role') == 'inner' and m.get('geometry')]
        inners = [r for r in assemble_rings(inner_m) if len(r) > 3 and r[0] == r[-1]]
        geom = [g for m in e['members'] for g in (m.get('geometry') or [])]
        if not geom: continue
        for o in outers:
            yield t, geom, [o], [i for i in inners if inside(i[0], o)]
def is_castle(t, geom):
    clat = sum(q['lat'] for q in geom) / len(geom); clon = sum(q['lon'] for q in geom) / len(geom)
    return 49.4093 < clat < 49.4118 and 8.7118 < clon < 8.7178 and (t.get('historic') or t.get('ruins') == 'yes' or t.get('name') in ('Krautturm', 'Altan', 'Westzwinger', 'Zeughaus'))
for t, geom, (pts,), holes in items():
    if is_castle(t, geom): continue
    if len(pts) < 4: continue
    if pts[0] == pts[-1]: pts = pts[:-1]
    if any(not (XMIN < p[0] < XMAX and YMIN < p[1] < YMAX) for p in pts): continue
    b = t['building']
    k = KIND.get(b, 0)
    if t.get('historic') in ('castle', 'ruins') or t.get('castle_type'): k = 4
    if t.get('amenity') == 'place_of_worship' and k == 0: k = 3
    clat = sum(q['lat'] for q in geom) / len(geom); clon = sum(q['lon'] for q in geom) / len(geom)
    if t.get('ruins') == 'yes' or (t.get('historic') and 49.4093 < clat < 49.4118 and 8.7118 < clon < 8.7178): k = 4
    h = num(t.get('height')) if t.get('height') else None
    if h is None and t.get('building:levels'):
        lv = num(t['building:levels'])
        if lv: h = lv * 3.1 + 1.5
    if h is None: h = DEFH[k] * (0.8 + 0.45 * random.random())
    h = max(2.5, min(h, 120))
    a = sarea(pts)
    if a < 0: pts = pts[::-1]
    if abs(a) < 6 or len(pts) > 400: continue
    hs = []
    for hr in holes:
        hr = hr[:-1]
        if len(hr) < 3 or abs(sarea(hr)) < 4: continue
        if sarea(hr) > 0: hr = hr[::-1]  # holes clockwise
        hs.append(hr)
    hs = hs[:15]
    buf += [len(pts), int(h * 10), k | (len(hs) << 4)]
    for p in pts: buf += [int(round(p[0] * 4)), int(round(p[1] * 4))]
    for hr in hs:
        buf.append(len(hr))
        for p in hr: buf += [int(round(p[0] * 4)), int(round(p[1] * 4))]
    nb += 1
open(os.path.join(OUT, 'buildings.bin'), 'wb').write(np.array(buf, dtype='<i2').tobytes())
print('buildings', nb, len(buf) * 2 / 1e6, 'MB')

# ---------------- line data ----------------
def simplify(pts, tol=4.0):
    if len(pts) < 3: return pts
    a, b = np.array(pts[0]), np.array(pts[-1])
    d = b - a; L = np.hypot(*d) or 1e-9
    dists = [abs(d[0] * (a[1] - p[1]) - d[1] * (a[0] - p[0])) / L for p in pts[1:-1]]
    i = int(np.argmax(dists)) + 1
    if dists[i - 1] > tol:
        return simplify(pts[:i + 1], tol)[:-1] + simplify(pts[i:], tol)
    return [pts[0], pts[-1]]

def chain(segs):
    """Greedy join of polylines sharing endpoints."""
    segs = [list(s) for s in segs]
    out = []
    while segs:
        cur = segs.pop(0)
        grown = True
        while grown:
            grown = False
            for i, s in enumerate(segs):
                if s[0] == cur[-1]: cur += s[1:]
                elif s[-1] == cur[-1]: cur += s[::-1][1:]
                elif s[-1] == cur[0]: cur = s[:-1] + cur
                elif s[0] == cur[0]: cur = s[::-1][:-1] + cur
                else: continue
                segs.pop(i); grown = True; break
        out.append(cur)
    return out

def r1(pts): return [[round(p[0], 1), round(p[1], 1)] for p in pts]

traffic_lines = []
for hw, segs in [(c, [p for h2, p in traffic if h2 == c]) for c in ('motorway', 'trunk', 'primary', 'secondary', 'tertiary')]:
    for c in chain(segs):
        c = simplify(c, 2.5)
        L = sum(math.hypot(c[i + 1][0] - c[i][0], c[i + 1][1] - c[i][1]) for i in range(len(c) - 1))
        if L > 250: traffic_lines.append({'c': hw, 'p': r1(c)})
river = chain(river_lines)
river.sort(key=len, reverse=True)
trails = {}
for name, segs in trail_ways.items():
    ch = chain(segs)
    trails[name] = [r1(simplify(c, 1.5)) for c in ch]

meta = {
    'bbox': [S, W, N, E], 'center': [LAT0, LON0], 'kx': KX, 'ky': KY,
    'xmin': XMIN, 'xmax': XMAX, 'ymin': YMIN, 'ymax': YMAX,
    'grid': {'w': GW, 'h': GH, 'step': STEP},
    'tex': {'w': TEXW, 'h': TEXH},
    'traffic': traffic_lines,
    'river': [r1(simplify(r, 3)) for r in river[:3]],
    'trails': trails,
}
json.dump(meta, open(os.path.join(OUT, 'heidelberg.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
print('traffic lines', len(traffic_lines), 'trails', {k: len(v) for k, v in trails.items()})
for f in sorted(os.listdir(OUT)): print(f, os.path.getsize(os.path.join(OUT, f)) // 1024, 'KB')
