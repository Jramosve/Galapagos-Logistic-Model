"""Portada tipo página web: imágenes que se deslizan solas y dos accesos directos, «El proyecto» y «El modelo»
(Javi 14/12/2026). Todo va embebido (sin internet en la reunión):

- Costas: Natural Earth 1:10m (dominio público) vía el paquete world-atlas (ISC), en app/assets/portada/costas.json.
- Fotos opcionales: cualquier .jpg, .jpeg, .png o .webp de app/assets/portada/ entra como diapositiva, en orden
  alfabético, antes de las ilustraciones. El crédito se lee de app/assets/portada/creditos.csv (archivo,credito).
"""
import base64
import json

import lib
import pandas as pd
import streamlit as st

from gls.config.scenario import load_scenario

DIR = lib.ASSETS / "portada"
reg = load_scenario("base").resolved_registry()
tb = lib.tables()
nodes = pd.read_csv(tb.path / "nodes.csv").set_index("id")
cargo = reg.get("dem.cargo.in.2025.total")
res = reg.get("dem.pop.res.total")
vis = reg.get("dem.visitors.total.2025")
dist = reg.get("net.dist.caraguay.sc_fondeo.nm")
start_year = int(reg.get("fin.horizon.start_year"))
end_year = int(reg.get("fin.horizon.start_year") + reg.get("fin.horizon.years") - 1)
n_alt = tb.alternatives["alternativa"].nunique()
coast = json.loads((DIR / "costas.json").read_text())


# ------------------------------------------------------------------ ilustraciones (SVG, proyección equirectangular)
def proj(box, w=1300, h=900):
    lon0, lon1, lat0, lat1 = box
    k = min(w / (lon1 - lon0), h / (lat1 - lat0))
    ox = (w - k * (lon1 - lon0)) / 2
    oy = (h - k * (lat1 - lat0)) / 2
    return lambda lon, lat: (ox + (lon - lon0) * k, oy + (lat1 - lat) * k)


def path(polys, p):
    out = []
    for poly in polys:
        if len(poly) < 3:
            continue
        pts = [p(x, y) for x, y in poly]
        out.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) + " Z")
    return " ".join(out)


def town(p, nid, label, anchor="start", dx=14, dy=5):
    x, y = p(nodes.loc[nid, "lon"], nodes.loc[nid, "lat"])
    return (f'<circle cx="{x:.0f}" cy="{y:.0f}" r="7" fill="#FFFFFF" stroke="{lib.TEAL}" stroke-width="3"/>'
            f'<text x="{x + {"start": dx, "end": -dx}.get(anchor, 0):.0f}" y="{y + dy:.0f}" text-anchor="{anchor}" '
            f'class="lbl">{label}</text>')


SVG_STYLE = (f'<style>.lbl{{font:600 30px Manrope,Arial,sans-serif;fill:#FFFFFF;paint-order:stroke;'
             f'stroke:rgba(6,40,74,.55);stroke-width:6px}} .route{{animation:dash 2.5s linear infinite}}'
             f'@keyframes dash{{to{{stroke-dashoffset:-52}}}}</style>')


def as_bg(svg: str) -> str:
    """SVG como imagen de fondo en base64 (st.html limpia el SVG en línea)."""
    svg = svg.replace('<svg viewBox', '<svg xmlns="http://www.w3.org/2000/svg" viewBox', 1).replace("</defs>", "</defs>" + SVG_STYLE, 1)
    return f'<div class="bg" style="background-image:url(data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()})"></div>'


def svg_archipelago() -> str:
    p = proj((-94.8, -88.0, -2.3, 1.4))
    towns = (town(p, "puerto_ayora", "Santa Cruz", "middle", 0, 48) + town(p, "sc_muelle", "San Cristóbal", "middle", 0, -48)
             + town(p, "puerto_villamil", "Isabela", "end") + town(p, "puerto_velasco_ibarra", "Floreana", "end", 14, 22))
    return (f'<svg viewBox="0 0 1300 900" preserveAspectRatio="xMidYMid slice">'
            f'<defs><radialGradient id="sea1" cx="55%" cy="45%" r="80%"><stop offset="0" stop-color="#1B7FA6"/>'
            f'<stop offset=".55" stop-color="#0D4E7A"/><stop offset="1" stop-color="#06284A"/></radialGradient></defs>'
            f'<rect width="1300" height="900" fill="url(#sea1)"/>'
            + "".join(f'<path d="M0,{y} C330,{y - 18} 650,{y + 18} 1300,{y - 6}" stroke="rgba(255,255,255,.05)" stroke-width="2" fill="none"/>'
                      for y in range(60, 900, 70))
            + f'<path d="{path(coast["galapagos"], p)}" fill="#E8DDBF" stroke="#FFFFFF" stroke-width="2.5" stroke-linejoin="round"/>'
            + towns + "</svg>")


def svg_route() -> str:
    p = proj((-93.0, -78.6, -6.5, 3.5))
    o = p(nodes.loc["puertogal", "lon"], nodes.loc["puertogal", "lat"])
    a = p(nodes.loc["sc_muelle", "lon"], nodes.loc["sc_muelle", "lat"])
    b = p(nodes.loc["puerto_ayora", "lon"], nodes.loc["puerto_ayora", "lat"])
    mx, my = (o[0] + a[0]) / 2, max(o[1], a[1]) + 120
    return (f'<svg viewBox="0 0 1300 900" preserveAspectRatio="xMidYMid slice">'
            f'<defs><linearGradient id="sea2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0B3D66"/>'
            f'<stop offset="1" stop-color="#0E6E8C"/></linearGradient></defs>'
            f'<rect width="1300" height="900" fill="url(#sea2)"/>'
            f'<path d="{path(coast["mainland"], p)}" fill="#D9CFB2" stroke="#FFFFFF" stroke-width="2"/>'
            f'<path d="{path(coast["galapagos"], p)}" fill="#E8DDBF" stroke="#FFFFFF" stroke-width="1.5"/>'
            f'<path class="route" d="M{o[0]:.0f},{o[1]:.0f} Q{mx:.0f},{my:.0f} {a[0]:.0f},{a[1]:.0f} L{b[0]:.0f},{b[1]:.0f}" '
            f'stroke="#FFD166" stroke-width="5" fill="none" stroke-dasharray="14 12"/>'
            f'<circle cx="{o[0]:.0f}" cy="{o[1]:.0f}" r="10" fill="#FFFFFF" stroke="#FFD166" stroke-width="4"/>'
            f'<text x="{o[0] - 18:.0f}" y="{o[1] - 18:.0f}" text-anchor="end" class="lbl">Guayaquil</text>'
            f'<text x="{a[0] + 10:.0f}" y="{a[1] + 52:.0f}" class="lbl">Galápagos</text></svg>')


def svg_figures() -> str:
    p = proj((-94.8, -88.0, -2.3, 1.4))
    return (f'<svg viewBox="0 0 1300 900" preserveAspectRatio="xMidYMid slice">'
            f'<defs><linearGradient id="sea3" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#062A4D"/>'
            f'<stop offset="1" stop-color="#2C7384"/></linearGradient></defs>'
            f'<rect width="1300" height="900" fill="url(#sea3)"/>'
            f'<path d="{path(coast["galapagos"], p)}" fill="rgba(255,255,255,.10)" stroke="rgba(255,255,255,.35)" stroke-width="2"/></svg>')


def photo_slides() -> list[tuple[str, str]]:
    cred = {}
    f = DIR / "creditos.csv"
    if f.exists():
        c = pd.read_csv(f, keep_default_na=False)
        cred = dict(zip(c["archivo"], c["credito"]))
    out = []
    for img in sorted(DIR.iterdir()):
        mime = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}.get(img.suffix.lower())
        if mime:
            out.append((f"data:image/{mime};base64,{base64.b64encode(img.read_bytes()).decode()}", cred.get(img.name, "")))
    return out


# ------------------------------------------------------------------ diapositivas
def photo_bg(src: str) -> str:
    return f'<div class="bg photo" style="background-image:url({src})"></div>'


# Fotos de app/assets/portada/ (orden alfabético): la 1.ª sustituye a la ilustración del archipiélago y la 2.ª a la
# de las cifras; la ruta Guayaquil–Galápagos se mantiene siempre. Las fotos adicionales se añaden al final.
photos = photo_slides()
texts = [
    ("Cuatro islas habitadas",
     f"Santa Cruz, San Cristóbal, Isabela y Floreana: {lib.fmt(res)} residentes y {lib.fmt(vis)} visitantes en 2025"),
    (f"{lib.fmt(dist)} millas desde Guayaquil",
     "Toda la carga llega por mar: recepción en PuertoGal, buque, fondeo y gabarras"),
    (f"{lib.fmt(cargo)} toneladas en 2025",
     f"{n_alt} alternativas de inversión para abastecer las islas hasta {end_year}"),
]
drawn = [svg_archipelago, svg_route, svg_figures]
slides = []
for i, (title, sub) in enumerate(texts):
    if i != 1 and photos:
        src, credit = photos.pop(0)
        slides.append((photo_bg(src), title, sub, credit))
    else:
        slides.append((as_bg(drawn[i]()), title, sub, ""))
for src, credit in photos:
    slides.append((photo_bg(src), "Galápagos", "Islas habitadas que dependen del mar para abastecerse", credit))
N = len(slides)
T = 7                                    # segundos por diapositiva
dur = N * T
vis_pct = 100 / N
fade = vis_pct * 0.18

css = f"""
<style>
  [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stHeader"],
  [data-testid="stToolbar"], [data-testid="stDecoration"] {{display: none !important;}}
  [data-testid="stMainBlockContainer"], .block-container {{padding: 0 !important; max-width: 100% !important;}}
  [data-testid="stMain"], [data-testid="stAppViewContainer"] {{padding: 0 !important; margin: 0 !important;}}
  .land {{position: relative; height: 100vh; min-height: 560px; overflow: hidden;
          background: {lib.NAVY}; font-family: {lib.FONT};}}
  .slide {{position: absolute; inset: 0; opacity: 0; animation: show {dur}s infinite;}}
  .slide .bg {{position: absolute; inset: 0; animation: drift {dur}s infinite; animation-delay: inherit;}}
  .slide .bg {{background-size: cover; background-position: center;}}
  .slide .lbl {{font: 600 30px {lib.FONT}; fill: #FFFFFF; paint-order: stroke; stroke: rgba(6,40,74,.55); stroke-width: 6px;}}
  .slide .route {{animation: dash 2.5s linear infinite;}}
  .slide .shade {{position: absolute; inset: 0; background: linear-gradient(90deg, rgba(14,36,42,.80) 0%, rgba(14,36,42,.38) 42%, rgba(14,36,42,0) 62%);}}
  .slide .cap {{position: absolute; left: 6%; bottom: calc(26% + 56px); color: #FFFFFF; max-width: 46%; animation: capin {dur}s infinite; animation-delay: inherit;}}
  .slide .cap h2 {{color: #FFFFFF; font-family: {lib.SERIF}; font-size: 2.8rem; font-weight: 400; border: none; margin: 0 0 8px 0; padding: 0; line-height: 1.15;}}
  .slide .cap p {{color: rgba(255,255,255,.88); font-size: 1.05rem; margin: 0;}}
  .slide .credit {{position: absolute; right: 16px; bottom: 66px; color: rgba(255,255,255,.7); font-size: .7rem;}}
  @keyframes show {{0% {{opacity: 0}} {fade:.2f}% {{opacity: 1}} {vis_pct:.2f}% {{opacity: 1}} {vis_pct + fade:.2f}% {{opacity: 0}} 100% {{opacity: 0}}}}
  @keyframes drift {{0% {{transform: scale(1.0)}} {vis_pct + fade:.2f}% {{transform: scale(1.08)}} 100% {{transform: scale(1.08)}}}}
  @keyframes capin {{0% {{opacity: 0}} {fade * 1.6:.2f}% {{opacity: 1}} {vis_pct - fade * 0.3:.2f}% {{opacity: 1}} {vis_pct:.2f}% {{opacity: 0}} 100% {{opacity: 0}}}}
  .top {{position: absolute; left: 6%; top: 9%; z-index: 5; color: #FFFFFF; max-width: 60%;}}
  .top .k {{font-size: .95rem; font-weight: 600; letter-spacing: 3px; text-transform: uppercase; color: rgba(255,255,255,.85);}}
  .top h1 {{color: #FFFFFF; font-family: {lib.SERIF}; font-size: 3.8rem; font-weight: 400; line-height: 1.02; margin: 12px 0 0 0; padding: 0;}}
  .go {{position: absolute; left: 6%; bottom: calc(9% + 56px); z-index: 6; display: flex; gap: 14px; width: min(640px, 60%);}}
  .go a {{flex: 1;}}
  .go a {{display: block; text-decoration: none !important; background: rgba(255,255,255,.95); color: {lib.NAVY} !important;
          border-radius: 16px; padding: 18px 22px; box-shadow: 0 10px 30px rgba(0,0,0,.25); transition: transform .15s, background .15s;}}
  .go a:hover {{transform: translateY(-3px); background: #FFFFFF;}}
  .go a b {{display: block; font-size: 1.25rem; color: {lib.NAVY};}}
  .go a span {{display: block; font-size: .86rem; color: #47555A; margin-top: 2px;}}
  .go a.alt {{background: {lib.BLUE}; }} .go a.alt b, .go a.alt span {{color: #FFFFFF;}}
  .dots {{position: absolute; right: 5%; bottom: calc(9% + 56px); z-index: 5; display: flex; gap: 8px;}}
  .dots i {{width: 26px; height: 4px; border-radius: 2px; background: rgba(255,255,255,.3); position: relative; overflow: hidden;}}
  .dots i::after {{content: ""; position: absolute; inset: 0; background: #FFFFFF; opacity: 0; animation: show {dur}s infinite; animation-delay: inherit;}}
  .foot {{position: absolute; left: 0; right: 0; bottom: 0; height: 56px; z-index: 7; display: flex; align-items: center;
          justify-content: space-between; padding: 0 6%; background: rgba(255,255,255,.94);}}
  .foot img {{height: 30px; margin-right: 22px;}} .foot img.tall {{height: 42px;}} .foot img.wide {{height: 22px;}}
  .foot span {{font-size: .74rem; color: #67737A;}}
  @media (max-width: 900px) {{ .go {{left: 6%; right: 6%; width: auto; bottom: 22%;}} .slide .cap {{max-width: 88%; bottom: 46%;}}
                              .top h1 {{font-size: 2.6rem;}} .top {{max-width: 88%;}} }}
  @media (prefers-reduced-motion: reduce) {{ .slide, .slide .bg, .dots i::after, .slide .route {{animation: none;}} .slide:first-of-type {{opacity: 1;}} }}
</style>"""

html = '<div class="land">'
for i, (bg, title, sub, credit) in enumerate(slides):
    html += (f'<div class="slide" style="animation-delay:{i * T}s">{bg}<div class="shade"></div>'
             f'<div class="cap"><h2>{title}</h2><p>{sub}</p></div>'
             + (f'<div class="credit">{credit}</div>' if credit else "") + "</div>")
html += ('<div class="top"><div class="k">Modelo SLAG</div>'      # titular de Javi (16/12/2026)
         '<h1>Para que la vida en las islas<br>nunca se detenga</h1></div>'
         '<div class="go">'
         '<a href="contexto" target="_self"><b>El proyecto →</b><span>Objetivo, contexto, demanda y alternativas</span></a>'
         '<a class="alt" href="tu_escenario" target="_self"><b>El modelo →</b><span>Monta tu escenario y mira los resultados</span></a>'
         "</div>"
         '<div class="dots">' + "".join(f'<i style="animation-delay:{i * T}s"></i>' for i in range(N)) + "</div>")
logos = lib._logo("alg", "ALG") + lib._logo("caf", "CAF", "tall") + lib._logo("galapagos", "Galápagos", "wide")
html += (f'<div class="foot"><div>{logos}</div><span>SLAG · Sistema Logístico de Abastecimiento de Galápagos · horizonte {start_year}–{end_year} · versión preliminar</span></div></div>')
st.html(css + html)
