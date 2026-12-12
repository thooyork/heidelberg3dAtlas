# Heidelberg 3D-Atlas

Interaktive 3D-Miniatur von Heidelberg (Three.js, OpenStreetMap, AWS Terrain Tiles).

## Deployen

Reine statische Seite – kein Build-Schritt. Den Ordner so wie er ist auf einen beliebigen
Static-Host legen (GitHub Pages, Netlify, Vercel, Cloudflare Pages, eigener Webserver):

```
index.html
data/        Gelände, Gebäude, Brücken, Schloss, Straßennamen, Texturen
```

Die Seite lädt `data/*` per `fetch`, darum funktioniert sie nicht per Doppelklick (`file://`).
Lokal testen:

```bash
python3 -m http.server 8000
```

Dann http://localhost:8000 öffnen. Three.js und die Schrift Manrope kommen von
cdn.jsdelivr.net bzw. fonts.googleapis.com.

## Daten neu erzeugen

`tools/` enthält die Python-Skripte, mit denen die Dateien in `data/` erstellt wurden
(`build_data.py` für Gelände, Gebäude, Texturen und Wege; `bridges.py`; `castle.py`).
Sie erwarten rohe OpenStreetMap-Exporte (Overpass/OSM-API) in einem Ordner `raw/`,
der hier nicht enthalten ist.

## Quellen

© OpenStreetMap-Mitwirkende (ODbL) · AWS Terrain Tiles / Mapzen · Three.js
