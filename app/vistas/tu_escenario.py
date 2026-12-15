"""0 · Tu escenario: primera vista al entrar en el modelo (Javi 15/12/2026).

Monta el escenario de partida de forma visual, en tres pasos con imágenes: demanda (Base por defecto), buque (RoRo,
LoLo o multipropósito) y alternativa de inversión. «Ver resultados» aplica la elección como solución activa y abre el
Resumen; desde ahí se prueban otros escenarios en «Configurar escenario». Las ilustraciones son SVG propios (sin
internet en la reunión); la foto de cabecera es la de la portada (app/assets/portada).
"""
import base64
import io

import lib
import numpy as np
import streamlit as st

lib.header("", "")
tb = lib.tables()
alts = tb.alternatives.set_index("config_id")
ss = st.session_state
sol0 = lib.solution()
ss.setdefault("ini:sc", "base")
ss.setdefault("ini:buque", str(alts.loc[sol0["preset"], "buque"]) if sol0.get("preset") in alts.index else "multiproposito")
ss.setdefault("ini:alt", str(alts.loc[sol0["preset"], "alternativa"]) if sol0.get("preset") in alts.index else "4")

B, N, T, A, P = lib.BLUE, lib.NAVY, lib.TEAL, lib.AMBER, lib.PALE


# ------------------------------------------------------------------ cabecera con foto
@st.cache_data
def hero_b64() -> str:
    """Foto de la portada reducida a 1800 px (la original es de 3840 px)."""
    from PIL import Image

    f = lib.ASSETS / "portada" / "03_arco_darwin.jpg"
    if not f.exists():
        return ""
    im = Image.open(f).convert("RGB")
    im.thumbnail((1800, 1800))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


img = hero_b64()
bg = f"url(data:image/jpeg;base64,{img}) center 40%/cover" if img else N
st.markdown(f"""<style>
.ini-hero {{border-radius:14px; overflow:hidden; background:{bg}; min-height:230px; position:relative; margin:4px 0 18px 0;}}
.ini-hero .ov {{position:absolute; inset:0; background:linear-gradient(90deg, rgba(10,47,92,.88) 0%, rgba(10,47,92,.55) 55%, rgba(10,47,92,.05) 100%);}}
.ini-hero .tx {{position:relative; padding:34px 40px; color:#fff; max-width:640px;}}
.ini-hero h1 {{color:#fff !important; font-size:2.4rem !important; font-weight:700; margin:0 0 8px 0; line-height:1.1;}}
.ini-hero p {{color:#E6EEF7; font-size:1.02rem; margin:0;}}
.ini-step {{display:flex; align-items:center; gap:12px; margin:22px 0 8px 0;}}
.ini-step .n {{width:34px; height:34px; border-radius:50%; background:{N}; color:#fff; font-weight:700; display:flex;
              align-items:center; justify-content:center; font-size:1.05rem;}}
.ini-step b {{color:{N}; font-size:1.15rem;}}
.ini-step span {{color:#5A6B80; font-size:.9rem;}}
.ini-card-t {{text-align:center; font-weight:700; color:{N}; font-size:1.02rem; margin:4px 0 0 0;}}
.ini-card-s {{text-align:center; color:#5A6B80; font-size:.82rem; min-height:2.6em; margin:2px 0 6px 0;}}
.ini-svg svg {{width:100%; height:auto; display:block; border-radius:10px;}}
div[class*="st-key-ini-sel-"] {{border:2px solid {B} !important; background:{P}; box-shadow:0 4px 14px rgba(0,112,192,.18);}}
div[class*="st-key-ini-off-"] {{opacity:.42;}}
.ini-on {{text-align:center; background:{B}; color:#fff; font-weight:700; border-radius:8px; padding:7px 0; font-size:.92rem;}}
.ini-sum {{background:{P}; border-radius:12px; padding:14px 18px; color:{N}; font-size:1rem; text-align:center; margin:18px 0 10px 0;}}
</style>
<div class="ini-hero"><div class="ov"></div><div class="tx"><h1>Monta tu escenario</h1>
<p>Elige cuánta carga, con qué buque y con qué red logística. El modelo dimensiona la flota y calcula los plazos;
después puedes probar otros escenarios y compararlos.</p></div></div>""", unsafe_allow_html=True)


def step(n: int, title: str, note: str) -> None:
    st.markdown(f'<div class="ini-step"><div class="n">{n}</div><div><b>{title}</b><br><span>{note}</span></div></div>',
                unsafe_allow_html=True)


def card(col, key: str, selected: bool, enabled: bool, svg: str, title: str, sub: str, state_key: str, value: str):
    k = f"ini-{'sel' if selected else ('off' if not enabled else 'opt')}-{key}"
    with col.container(border=True, key=k):
        st.markdown(f'<div class="ini-svg">{svg}</div><div class="ini-card-t">{title}</div><div class="ini-card-s">{sub}</div>',
                    unsafe_allow_html=True)
        if selected:
            st.markdown('<div class="ini-on">✓ Elegido</div>', unsafe_allow_html=True)
        elif st.button("Elegir" if enabled else "No disponible", key=f"b-{key}", width="stretch", disabled=not enabled):
            ss[state_key] = value
            st.rerun()


# ------------------------------------------------------------------ ilustraciones
SEA = f"""<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#EAF3FB"/><stop offset="1" stop-color="#FFFFFF"/></linearGradient>
<linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5B9BD5"/><stop offset="1" stop-color="#0A2F5C"/></linearGradient></defs>
<rect width="320" height="180" fill="url(#sky)"/>"""
WAVES = """<rect y="128" width="320" height="52" fill="url(#sea)"/>
<path d="M0 132 q10 -4 20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0 t20 0" fill="none" stroke="#FFFFFF" stroke-opacity=".55" stroke-width="1.5"/>
<path d="M0 150 q12 -3 24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0 t24 0" fill="none" stroke="#FFFFFF" stroke-opacity=".25" stroke-width="1.2"/>"""
BOX_COLORS = ["#0070C0", "#D9822B", "#00A99D", "#0A2F5C", "#C0392B", "#5B9BD5", "#2E9E6B", "#F0A04B"]


def boxes(x0, x1, y_base, rows, w=18, h=10, seed=0):
    out, k = "", seed
    for r in range(rows):
        x = x0
        while x + w <= x1:
            out += f'<rect x="{x}" y="{y_base - (r + 1) * h}" width="{w - 1}" height="{h - 1}" fill="{BOX_COLORS[k % len(BOX_COLORS)]}" rx="1"/>'
            k += 3 if r % 2 else 5
            x += w
    return out


def bridge(x, y_deck, w=36, h=34):
    win = "".join(f'<rect x="{x + 4 + i * 8}" y="{y_deck - h + 6}" width="5" height="4" fill="#0A2F5C"/>' for i in range(int((w - 6) / 8)))
    return (f'<rect x="{x}" y="{y_deck - h}" width="{w}" height="{h}" fill="#FFFFFF" stroke="#0A2F5C" stroke-width="1.2"/>{win}'
            f'<rect x="{x + 8}" y="{y_deck - h - 12}" width="9" height="12" fill="#D9822B"/>'
            f'<rect x="{x - 3}" y="{y_deck - h - 2}" width="{w + 6}" height="3" fill="#0A2F5C"/>')


def hull(color="#0A2F5C", deck=100):
    return (f'<path d="M14 {deck} L306 {deck} L290 136 L30 136 Z" fill="{color}"/>'
            f'<path d="M24 126 L296 126 L290 136 L30 136 Z" fill="#B03A2E"/>'
            f'<rect x="14" y="{deck - 3}" width="292" height="3" fill="#FFFFFF" opacity=".8"/>')


def ship_mp() -> str:
    cranes = ""
    for cx in (130, 215):
        cranes += (f'<rect x="{cx - 3}" y="58" width="6" height="42" fill="#F0A04B"/>'
                   f'<line x1="{cx}" y1="62" x2="{cx + 46}" y2="40" stroke="#F0A04B" stroke-width="4" stroke-linecap="round"/>'
                   f'<line x1="{cx + 44}" y1="41" x2="{cx + 44}" y2="70" stroke="#26364A" stroke-width="1"/>'
                   f'<rect x="{cx + 40}" y="70" width="9" height="6" fill="#D9822B"/>')
    return (f'<svg viewBox="0 0 320 180" xmlns="http://www.w3.org/2000/svg">{SEA}{hull()}{boxes(84, 300, 100, 2, seed=1)}'
            f'{bridge(30, 100)}{cranes}{WAVES}</svg>')


def ship_lolo() -> str:
    gantry = ('<rect x="0" y="30" width="5" height="100" fill="#26364A"/><rect x="0" y="30" width="120" height="6" fill="#26364A"/>'
              '<line x1="90" y1="36" x2="90" y2="54" stroke="#26364A" stroke-width="1.2"/><rect x="83" y="54" width="15" height="8" fill="#00A99D"/>')
    return (f'<svg viewBox="0 0 320 180" xmlns="http://www.w3.org/2000/svg">{SEA}{hull()}{boxes(80, 302, 100, 4, seed=2)}'
            f'{bridge(44, 100, 34, 46)}{gantry}{WAVES}</svg>')


def ship_roro() -> str:
    win = "".join(f'<rect x="{x}" y="72" width="7" height="5" fill="#0A2F5C"/>' for x in range(60, 282, 13))
    truck = ('<g transform="translate(2,104) rotate(-14)"><rect x="0" y="0" width="30" height="13" fill="#0070C0"/>'
             '<rect x="30" y="4" width="10" height="9" fill="#0A2F5C"/><circle cx="7" cy="15" r="3" fill="#26364A"/>'
             '<circle cx="33" cy="15" r="3" fill="#26364A"/></g>')
    return (f'<svg viewBox="0 0 320 180" xmlns="http://www.w3.org/2000/svg">{SEA}'
            '<path d="M40 56 L292 56 L306 100 L290 136 L40 136 Z" fill="#FFFFFF" stroke="#0A2F5C" stroke-width="1.5"/>'
            '<path d="M40 120 L296 120 L290 136 L40 136 Z" fill="#0A2F5C"/><path d="M40 128 L293 128 L290 136 L40 136 Z" fill="#B03A2E"/>'
            f'{win}<rect x="236" y="40" width="50" height="16" fill="#FFFFFF" stroke="#0A2F5C" stroke-width="1.5"/>'
            '<rect x="242" y="45" width="38" height="5" fill="#0A2F5C"/><rect x="250" y="26" width="10" height="14" fill="#D9822B"/>'
            '<path d="M40 104 L8 126 L12 130 L42 112 Z" fill="#8A9BB0"/>'
            f'{truck}{WAVES}</svg>')


VESSELS = [("roro", "RoRo", "Carga rodada: camiones y remolques entran y salen por la rampa", ship_roro),
           ("lolo", "LoLo · portacontenedores", "Contenedores sin grúas propias: los mueve la grúa del muelle", ship_lolo),
           ("multiproposito", "Multipropósito", "Contenedores y carga general con grúas propias, como la flota actual", ship_mp)]

# esquema de la red (no geográfico): Guayaquil a la derecha
XY = {"gye": (238, 74), "sc": (152, 92), "sz": (96, 64), "baltra": (100, 30), "isa": (30, 74), "flo": (96, 120)}
ISL = {"sc": ("San Cristóbal", 22, 12), "sz": ("Santa Cruz", 20, 14), "isa": ("Isabela", 14, 22), "flo": ("Floreana", 11, 8)}


def net_svg(fam: str) -> str:
    def seg(a, b, color, dash=""):
        (x1, y1), (x2, y2) = XY[a], XY[b]
        d = f' stroke-dasharray="{dash}"' if dash else ""
        return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="3"{d} stroke-linecap="round"/>'

    land = "".join(f'<ellipse cx="{XY[k][0]}" cy="{XY[k][1]}" rx="{rx}" ry="{ry}" fill="#E9DFC7" stroke="#C9B994"/>'
                   for k, (_, rx, ry) in ISL.items())
    labels = "".join(f'<text x="{XY[k][0]}" y="{XY[k][1] + ry + 11}" font-size="9" text-anchor="middle" fill="#26364A">{n}</text>'
                     for k, (n, rx, ry) in ISL.items())
    lines, marks = "", ""
    trunk, r3, feed = B, A, T
    if fam in ("1", "3", "4"):
        lines = seg("gye", "sc", trunk) + seg("sc", "sz", trunk) + seg("gye", "flo", r3, "6 4") + seg("flo", "isa", r3, "6 4")
    elif fam in ("2", "5"):
        lines = (seg("gye", "baltra", trunk) + seg("baltra", "sc", feed, "4 3") + seg("sc", "flo", feed, "4 3")
                 + seg("flo", "isa", feed, "4 3") + seg("baltra", "sz", "#8A9BB0", "2 2"))
        marks += f'<rect x="{XY["baltra"][0] - 7}" y="{XY["baltra"][1] - 7}" width="14" height="14" fill="{T}" rx="3"/>'
        marks += f'<text x="{XY["baltra"][0]}" y="{XY["baltra"][1] - 11}" font-size="9" text-anchor="middle" fill="{N}" font-weight="700">Hub Baltra</text>'
    elif fam == "6":
        lines = seg("gye", "sc", trunk) + seg("sc", "sz", trunk) + seg("sc", "isa", feed, "4 3") + seg("isa", "flo", feed, "4 3")
        marks += f'<rect x="{XY["sc"][0] - 6}" y="{XY["sc"][1] - 6}" width="12" height="12" fill="{T}" rx="3"/>'
    if fam in ("4", "6"):
        for k in ("sc", "sz"):
            marks += f'<rect x="{XY[k][0] - 4}" y="{XY[k][1] - 4}" width="8" height="8" fill="{N}"/>'
    new_t = fam in ("3", "4", "5", "6")
    gx, gy = XY["gye"]
    gye = (f'<circle cx="{gx}" cy="{gy}" r="9" fill="{N if new_t else "#FFFFFF"}" stroke="{N}" stroke-width="2"/>'
           f'<text x="{gx}" y="{gy + 22}" font-size="9.5" text-anchor="middle" fill="{N}" font-weight="700">Guayaquil</text>'
           f'<text x="{gx}" y="{gy + 33}" font-size="8.5" text-anchor="middle" fill="#5A6B80">{"terminal nueva" if new_t else "como hoy"}</text>')
    return (f'<svg viewBox="0 0 270 150" xmlns="http://www.w3.org/2000/svg"><rect width="270" height="150" fill="#EAF3FB"/>'
            f'{land}{lines}{marks}{labels}{gye}</svg>')


ALT_TXT = {
    "1": ("Operativa actual", "Caraguay, fondeo con gabarras y Ruta 3 aparte"),
    "2": ("Hub en Baltra", "Una escala en Baltra y feeder a las islas"),
    "3": ("Mejora en PuertoGal", "Terminal nueva en Guayaquil; islas como hoy"),
    "4": ("PuertoGal + muelles", "Terminal nueva y atraque directo en San Cristóbal y Santa Cruz"),
    "5": ("Baltra + PuertoGal", "Terminal nueva y hub en Baltra con feeder"),
    "6": ("Troncal directo + hub insular", "Atraque en San Cristóbal y Santa Cruz; feeder a Isabela y Floreana"),
}


def p50(sc: str) -> tuple[np.ndarray, list]:
    """Carga P50 por año del escenario de demanda (mismos ajustes que el resto de páginas del cliente)."""
    s = lib.demand_summary(sc, 1000, tuple(sorted({"dem.visitors.stay_nights": 8.0, "dem.int.sigma_level": 0.084,
                                                    "dem.vis.noise_sd": 0.079}.items())))
    return np.percentile(s["total"], 50, axis=0), list(s["years"])


def demand_svg(sc: str, ymin: float, ymax: float) -> str:
    y, years = p50(sc)
    n = len(y)
    pts = [(20 + 280 * i / (n - 1), 150 - 120 * (v - ymin) / (ymax - ymin)) for i, v in enumerate(y)]
    poly = " ".join(f"{x:.1f},{yy:.1f}" for x, yy in pts)
    color = {"base": B, "high_case": A, "restringido": T}.get(sc, B)
    return (f'<svg viewBox="0 0 320 180" xmlns="http://www.w3.org/2000/svg"><rect width="320" height="180" fill="#F7FAFD"/>'
            f'<polygon points="20,150 {poly} 300,150" fill="{color}" fill-opacity=".14"/>'
            f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="3.5" stroke-linejoin="round"/>'
            f'<line x1="20" y1="150" x2="300" y2="150" stroke="#C9D3DE"/>'
            f'<text x="20" y="168" font-size="11" fill="#5A6B80">2025</text>'
            f'<text x="300" y="168" font-size="11" fill="#5A6B80" text-anchor="end">{years[-1]}</text>'
            f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="5" fill="{color}"/>'
            f'<text x="{pts[-1][0] - 8:.1f}" y="{pts[-1][1] - 10:.1f}" font-size="13" font-weight="700" fill="{N}" text-anchor="end">'
            f'{lib.fmt(y[-1] / 1000)} mil t</text>'
            f'<text x="26" y="{pts[0][1] - 10:.1f}" font-size="12" fill="#26364A">{lib.fmt(y[0] / 1000)} mil t</text></svg>')


# ------------------------------------------------------------------ 1 · demanda
step(1, "¿Cuánta carga llegará a las islas?", "El tráfico base es el escenario de referencia: residentes y turistas con un crecimiento limitado.")
scens = lib.scenarios()
ymax = max(p50(s)[0].max() for s in scens) * 1.04
ymin = min(p50(s)[0].min() for s in scens) * 0.85
SC_TXT = {"base": ("Tráfico base", "Crecimiento limitado del turismo"), "high_case": ("High case", "Crecimiento orgánico del turismo"),
          "restringido": ("Restringido", "Crecimiento mínimo del turismo")}
cols = st.columns(len(scens))
for c, s in zip(cols, scens):
    t, sub = SC_TXT.get(s, (lib.SCENARIO_LABEL.get(s, s), ""))
    card(c, f"sc-{s}", ss["ini:sc"] == s, True, demand_svg(s, ymin, ymax), t, sub, "ini:sc", s)

# ------------------------------------------------------------------ 2 · buque
step(2, "¿Con qué buque?", "El tipo de buque decide qué muelles hacen falta y cómo se descarga en las islas.")
cols = st.columns(3)
for c, (v, t, sub, fn) in zip(cols, VESSELS):
    card(c, f"v-{v}", ss["ini:buque"] == v, True, fn(), t, sub, "ini:buque", v)

# ------------------------------------------------------------------ 3 · red logística
viable = {str(a): f"{a}-{ {'multiproposito': 'MP', 'roro': 'RORO', 'lolo': 'LOLO'}[ss['ini:buque']] }" in tb.menu_ids
          for a in sorted(alts["alternativa"].astype(str).unique())}
if not viable.get(ss["ini:alt"], False):
    ss["ini:alt"] = "4" if viable.get("4") else next(a for a, ok in viable.items() if ok)
step(3, "¿Con qué red logística?", "Qué se construye y cómo llega la carga a cada isla. "
     + ("Con RoRo o LoLo hacen falta muelles: sin ellos no se puede descargar en fondeo." if ss["ini:buque"] != "multiproposito" else ""))
alt_ids = list(viable)
for i in range(0, len(alt_ids), 3):
    cols = st.columns(3)
    for c, a in zip(cols, alt_ids[i:i + 3]):
        t, sub = ALT_TXT.get(a, (a, ""))
        card(c, f"a-{a}", ss["ini:alt"] == a, viable[a], net_svg(a), f"{a} · {t}", sub, "ini:alt", a)

# ------------------------------------------------------------------ aplicar
cid = f"{ss['ini:alt']}-{ {'multiproposito': 'MP', 'roro': 'RORO', 'lolo': 'LOLO'}[ss['ini:buque']] }"
vlab = next(t for v, t, _, _ in VESSELS if v == ss["ini:buque"])
st.markdown(f'<div class="ini-sum">Tu escenario: <b>{SC_TXT.get(ss["ini:sc"], (ss["ini:sc"],))[0]}</b> · buque <b>{vlab}</b> · '
            f'<b>{ss["ini:alt"]} · {ALT_TXT[ss["ini:alt"]][0]}</b></div>', unsafe_allow_html=True)
c = st.columns([1, 1, 1])
if c[1].button("Ver resultados →", type="primary", width="stretch", key="ini:go"):
    ss["solucion"] = {"preset": cid, "cfg": dict(tb.preset(cid)), "family": tb.preset_family(cid), "tests": {}, "changed": [],
                      "sc": ss["ini:sc"], "name": tb.preset_label(cid)}
    ss.pop("flota", None)            # la flota la dimensiona el modelo (gestion.default_fleet)
    st.switch_page("vistas/cliente_resumen.py")
st.markdown('<div class="gls-note" style="text-align:center">El modelo dimensiona la flota para la carga de cada año y calcula '
            "los plazos hasta cada isla. Después puedes ajustar los supuestos en «Configurar escenario» y comparar todas las "
            "alternativas en «Comparar alternativas».</div>", unsafe_allow_html=True)
