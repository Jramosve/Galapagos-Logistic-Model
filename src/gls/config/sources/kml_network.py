"""Lectura del KML de la red (Google Earth, ALG 23/11/2026) para el mapa del dashboard y las distancias.

`data/inputs/network/kml/PPP_CAF.kml`: polígonos de los puertos de Guayaquil, carretera PuertoGal–Caraguay,
derrotas Caraguay–fondeaderos (F1 San Cristóbal, F2 Santa Cruz/Itabaca, F3 Floreana, F4 Isabela),
interconexiones entre fondeaderos, Baltra (M5) – F2 y el cruce del canal M6–M2, y los muelles M1–M6.

`map_geometry_spec.csv` dice qué derrotas del KML (y en qué sentido) forman el trazado de cada par de nodos.
Cada trazado se orienta solo (empieza en el extremo más cercano al nodo de salida: el KML puede estar dibujado al
revés). Con `join = proyeccion`, el nodo de salida no está en el trazado (p. ej. la terminal nueva de PuertoGal
sobre la derrota de Caraguay): el trazado arranca en el punto de la derrota más cercano al nodo, aguas abajo.
Uso: python -m gls.config.sources.kml_network  → regenera data/inputs/network/map_geometry.csv e imprime longitudes.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from gls.config.paths import DATA_DIR

NET = DATA_DIR / "inputs" / "network"
KML = NET / "kml" / "PPP_CAF.kml"
NS = "{http://www.opengis.net/kml/2.2}"
NM_KM = 1.852


def _pts(text: str) -> list[tuple[float, float]]:
    return [(float(c.split(",")[1]), float(c.split(",")[0])) for c in text.split()]


def read_kml(path: Path | str = KML) -> dict[str, dict]:
    """{nombre: {"kind": line|polygon|point, "pts": [(lat, lon), …]}}."""
    out = {}
    for pm in ET.parse(path).iter(f"{NS}Placemark"):
        name = pm.find(f"{NS}name").text.strip()
        for kind, tag in (("line", "LineString"), ("polygon", "Polygon"), ("point", "Point")):
            el = pm.find(f".//{NS}{tag}//{NS}coordinates") if kind == "polygon" else pm.find(f".//{NS}{tag}/{NS}coordinates")
            if el is not None:
                out[name] = {"kind": kind, "pts": _pts(el.text)}
                break
    return out


def haversine_km(a, b) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(h))


def length_nm(pts) -> float:
    return sum(haversine_km(a, b) for a, b in zip(pts, pts[1:])) / NM_KM


def centroid(pts) -> tuple[float, float]:
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def compose(kml: dict, parts: str) -> list[tuple[float, float]]:
    """'A;B:rev' → polilínea A seguida de B invertida (sin repetir el punto de unión)."""
    pts: list = []
    for part in parts.split(";"):
        name, _, flag = part.partition(":")
        seg = list(kml[name]["pts"])
        if flag == "rev":
            seg = seg[::-1]
        pts += seg if not pts else seg[1:]
    return pts


def _project(p, a, b):
    """Punto más cercano a p en el segmento a-b (aproximación plana, válida a escala de puerto) y su fracción."""
    k = math.cos(math.radians(p[0]))
    ax, ay, bx, by, px, py = a[1] * k, a[0], b[1] * k, b[0], p[1] * k, p[0]
    dx, dy = bx - ax, by - ay
    f = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), f


def join_at(node, pts):
    """Trazado desde `node` hasta su proyección sobre la polilínea y, de ahí, el resto de la polilínea."""
    best = min(((haversine_km(node, _project(node, a, b)[0]), i, _project(node, a, b)[0])
                for i, (a, b) in enumerate(zip(pts, pts[1:]))), key=lambda x: x[0])
    _, i, q = best
    return [node, q] + pts[i + 1:]


def orient(node, pts):
    """Empieza en el extremo más cercano al nodo de salida."""
    return pts[::-1] if node and haversine_km(node, pts[-1]) < haversine_km(node, pts[0]) else pts


def node_coords() -> dict[str, tuple[float, float]]:
    n = pd.read_csv(NET / "nodes.csv", dtype=str, keep_default_na=False)
    return {r.id: (float(r.lat), float(r.lon)) for r in n.itertuples() if r.lat and r.lon}


def trace(kml: dict, r, xy: dict) -> list[tuple[float, float]]:
    pts = orient(xy.get(r.from_node), compose(kml, r.parts))
    if str(getattr(r, "join", "")) == "proyeccion":
        pts = join_at(xy[r.from_node], pts)
    return pts


def build_geometry(path: Path | str = KML) -> pd.DataFrame:
    kml = read_kml(path)
    spec = pd.read_csv(NET / "map_geometry_spec.csv", dtype=str, keep_default_na=False)
    xy = node_coords()
    rows = []
    for r in spec.itertuples():
        pts = trace(kml, r, xy)
        for i, (la, lo) in enumerate(pts):
            rows.append({"from": r.from_node, "to": r.to_node, "seq": i, "lat": round(la, 6), "lon": round(lo, 6)})
    return pd.DataFrame(rows)


def main() -> int:
    kml = read_kml()
    spec = pd.read_csv(NET / "map_geometry_spec.csv", dtype=str, keep_default_na=False)
    xy = node_coords()
    for r in spec.itertuples():
        print(f"{r.from_node:>18} – {r.to_node:<22} {length_nm(trace(kml, r, xy)):7.1f} nm")
    g = build_geometry()
    g.to_csv(NET / "map_geometry.csv", index=False)
    print("Escrito:", NET / "map_geometry.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
