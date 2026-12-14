"""Undo the river flattening wherever it hit small ponds and basins away from the Neckar.
build_data.py lowered every water patch to river level, which left deep holes on the hills
(Königstuhl, Stift Neuburg). Cells lowered by the flattening that are not part of the one big
connected river corridor get their real elevation back from the terrain tiles."""
import base64, glob, math, os, sys
from collections import deque
import numpy as np
from PIL import Image
RAW, DATA = sys.argv[1], sys.argv[2]
S, W, N, E = 49.370, 8.630, 49.440, 8.760
LAT0, LON0 = (S + N) / 2, (W + E) / 2
KX = 111320 * math.cos(math.radians(LAT0)); KY = 110574
proj = lambda lat, lon: ((lon - LON0) * KX, (lat - LAT0) * KY)
XMIN, YMIN = proj(S, W); XMAX, YMAX = proj(N, E)
Z = 14; tiles = {}
for f in glob.glob(os.path.join(RAW, 'tiles', '*.png')):
    x, y = map(int, os.path.basename(f)[:-4].split('_'))
    a = np.asarray(Image.open(f).convert('RGB')).astype(np.float64)
    tiles[(x, y)] = a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768
txs = sorted({k[0] for k in tiles}); tys = sorted({k[1] for k in tiles})
mos = np.zeros((len(tys) * 256, len(txs) * 256))
for (x, y), a in tiles.items(): mos[(y - tys[0]) * 256:(y - tys[0] + 1) * 256, (x - txs[0]) * 256:(x - txs[0] + 1) * 256] = a
def elev(lat, lon):
    n = 2 ** Z; px = ((lon + 180) / 360 * n - txs[0]) * 256; py = ((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n - tys[0]) * 256
    x0 = np.floor(px).astype(int); y0 = np.floor(py).astype(int); fx = px - x0; fy = py - y0
    return mos[y0, x0] * (1 - fx) * (1 - fy) + mos[y0, x0 + 1] * fx * (1 - fy) + mos[y0 + 1, x0] * (1 - fx) * fy + mos[y0 + 1, x0 + 1] * fx * fy
STEP = 20.0; GW = int((XMAX - XMIN) // STEP) + 1; GH = int((YMAX - YMIN) // STEP) + 1
gx = XMIN + np.arange(GW) * STEP; gy = YMAX - np.arange(GH) * STEP
GX, GY = np.meshgrid(gx, gy)
H0 = elev(LAT0 + GY / KY, LON0 + GX / KX)
path = os.path.join(DATA, 'terrain.b64.txt')
H = np.frombuffer(base64.b64decode(open(path).read()), dtype='<u2').astype(float).reshape(GH, GW) / 10
low = (H0 - H) > 1.5
def components(m):
    lab = np.zeros(m.shape, int); sizes = [0]; cur = 0
    for sy, sx in zip(*np.nonzero(m)):
        if lab[sy, sx]: continue
        cur += 1; lab[sy, sx] = cur; q = deque([(sy, sx)]); n = 0
        while q:
            y, x = q.popleft(); n += 1
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < GH and 0 <= xx < GW and m[yy, xx] and not lab[yy, xx]: lab[yy, xx] = cur; q.append((yy, xx))
        sizes.append(n)
    return lab, sizes
# the Neckar: largest connected water patch of the mask (green channel), widened by 3 cells
wat = np.asarray(Image.open(os.path.join(DATA, 'mask.png')).convert('RGB').getchannel(1).resize((GW, GH), Image.BILINEAR)).astype(float) / 255 > .05
wl, ws = components(wat); neckar = wl == int(np.argmax(ws))
for _ in range(3): neckar = neckar | np.roll(neckar, 1, 0) | np.roll(neckar, -1, 0) | np.roll(neckar, 1, 1) | np.roll(neckar, -1, 1)
lab, sizes = components(low)
touch = set(np.unique(lab[neckar & low]))
fix = low & ~np.isin(lab, list(touch))
print('grid', GW, GH, 'neckar cells', int(neckar.sum()), 'lowered', int(low.sum()), 'components', len(sizes) - 1, 'kept at river', len(touch), 'restored', int(fix.sum()), 'max depth fixed', round(float((H0 - H)[fix].max()), 1), 'max depth kept', round(float((H0 - H)[low & ~fix].max()), 1))
H = np.where(fix, H0, H)
# ponds keep a flat water surface of their own: the lower quarter of their real ground level
wcore = np.asarray(Image.open(os.path.join(DATA, 'mask.png')).convert('RGB').getchannel(1).resize((GW, GH), Image.BILINEAR)).astype(float) / 255 > .35
for c in np.unique(lab[fix]):
    pond = fix & (lab == c) & wcore
    if pond.sum() >= 2: H[pond] = np.percentile(H0[pond], 25)
Hq = np.clip(np.round(H * 10), 0, 65535).astype('<u2')
open(path, 'w').write(base64.b64encode(Hq.tobytes()).decode())
