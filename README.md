# Modelo logístico — APP Galápagos (ALG–D&O)

Modelo del sistema logístico de abastecimiento de Galápagos (Bloque 1, Prefactibilidad y CNI).
Contexto y reglas: [`CLAUDE.md`](CLAUDE.md). **Cadenas logísticas (Javi 16/12/2026):** 4 cadenas × 3 tipos de buque (multipropósito, RoRo, LoLo), 8 casos viables (`data/inputs/network/alternatives.csv`); inputs agrupados en Demanda, Operación, CapEx, OpEx y Calibración y ajustes (`data/inputs/variable_groups.csv`, columna `categoria`). Estado y pendientes al 16/12/2026: [`docs/handoff_2026-12-16.md`](docs/handoff_2026-12-16.md). Especificación: [`docs/model_spec.md`](docs/model_spec.md) v0.2 (arquitectura v5).

## Estado (30/11/2026)

| Bloque | Estado | Qué hace hoy | Qué falta |
|---|---|---|---|
| B1 Demanda | Implementado | Monte Carlo por isla, categoría y mes; calibrado a 2025 (87.563 t) | 4 capas aleatorias apagadas por falta de parámetros (Dirichlet de composición e isla, eventos, crecimiento incierto): los percentiles están condicionados a eso. Remuestreo del histórico solo si existe `data/raw/historicos_sptmf.xlsx` |
| B2 Red | Implementado | Motor de configuraciones, rutas, flujos y dimensionamiento preliminar | Reparto oficial por isla (la Ruta 3 sale +61 % en escalas frente a 2025) |
| Diseño de capacidades | Stub | Solo la demanda de diseño por isla | Patio, muelle y atraques (NaN): llegan con B4 |
| B3 Operación | Parcial | SimPy de un año: rutas 1-2, Ruta 3 y feeder desde el hub; flota y calendario en `fleet_opt` | 5-RORO, 5-LOLO y el feeder de la alternativa 6 sin simular hasta tener los datos de buque y hub RoRo/LoLo; variabilidad de la carga por escala sin calibrar (aproximación por buque y mes) |
| Iteración de flota B2 ↔ B3 | No implementada | El orquestador repite B2 → B3 con el mismo diseño | Criterio de parada y coste (B4) |
| B4 Costes | Con cifras (v1.1, 16/12/2026) | Estructura activa por escenario; cantidades por ratios; CapEx con calendario de obra y reposición; OpEx por tramo con salarios por nivel; lentes sistema y actor. Inversión y coste de operación por alternativa en Resumen, Comparar, Configurar escenario y el Excel exportado (`docs/b4_model_spec.md` §13) | 69 valores propuestos por Claude el 16/12/2026, por validar por ALG (`costes_propuestos_2026-12-16.xlsx`); dragado excluido hasta la batimetría; canon (B5) |
| B5 Financiero, B6 Ambiental | Stub | — | B4, perímetro y precios sombra |
| B7 Decisión | Parcial | Percentiles y abanicos de demanda | Ranking: no se presenta hasta que todas las alternativas tengan la misma cobertura y existan B4 y B5 |

Checks: `python -m gls.checks base` (SKIP = el bloque que da el dato no existe o falta un input; nunca cuenta como aprobado). Semillas: B1 usa la del escenario y B3 la suya (`ops.sim.seed`), y las dos se imprimen al ejecutar `python -m gls.orchestrator`.

## Uso
```bash
pip install -e ".[dev]"
python -m gls.checks base        # o gls-check base; sale con código 1 si hay algún FAIL
python -m gls.orchestrator base  # o gls-run base; resumen de la cadena
python -m gls.reports base       # o gls-forecast base; abanicos de demanda → outputs/demanda_base.xlsx
pytest
```

## Estructura
| Ruta | Contenido |
|---|---|
| `data/inputs/input_registry.csv` | Registro de parámetros (única fuente) |
| `data/inputs/demand_parameters.xlsx` | Libro de parámetros de demanda (se fusiona con el registro) |
| `data/inputs/categories.csv` | Categorías ABG y su driver de demanda |
| `data/templates/historicos_carga_plantilla.xlsx` | Plantilla de históricos (el archivo relleno va a `data/raw/`) |
| `data/inputs/islands.csv`, `vessel_catalog.csv`, `fleet_authorized_2026.csv` | Tablas de dimensiones con fuente y estado |
| `data/scenarios/*.yaml` | Escenarios: alternativas, perímetro, régimen, percentiles, overrides |
| `src/gls/config/` | Carga y validación del registro y los escenarios |
| `src/gls/{demand,network,operations,costs,finance,environment,evaluation}/` | Bloques B1–B7 |
| `src/gls/contracts.py`, `src/gls/orchestrator.py` | Contratos y orquestador |
| `src/gls/checks/` | Checks del registro, del escenario, de la cadena y del modelo |

## Convenciones del registro
- `id` = `<prefijo>.<concepto>[.<isla|categoría>]`. Prefijos: `dem`, `net`, `ops`, `cost`, `fin`, `env`, `chk`; `gov` para el gobierno de percentiles.
- `editable_by`: `cliente` (escenario, editable en el dashboard) o `ALG` (bloqueado). `capex_method`: `paramétrico`, `fijo` o `na` (solo en `costs`).
- Repartos: los ids con `.share.` forman grupos que suman 1. Totales: `<prefijo>.total` se contrasta con la suma por isla.
- Sin rango conocido: `low`/`high` vacíos y `distribution = fixed`. Lo desconocido es NaN o SKIP, nunca cero.
- `data/raw/` no se versiona (confidencialidad).

## Dashboard

Estilo (Javi, 16/12/2026): fondo arena, azul Pacífico, verde palo santo y coral puntual; Instrument Serif en los títulos grandes y Manrope en el resto (fuentes OFL en `app/static/fonts`, sin internet). Tema en `.streamlit/config.toml`; tarjetas, menú lateral y cabecera en `app/lib.py`. La foto de la cabecera sale de `app/static/cabecera/` (ver su `LEEME.md`).

```bash
pip install -e ".[app]"
streamlit run app/Inicio.py
```

En Windows, si Python se queda colgado al arrancar (consulta WMI de `platform` en Python 3.12), usa el lanzador:

```bash
python dashboard.py
```

**Publicar en Streamlit Community Cloud** (share.streamlit.io → Create app → desde GitHub):
repositorio `Jramosve/Galapagos-Logistic-Model`, rama `main`, archivo principal `app/Inicio.py`; en *Advanced settings*,
Python 3.12. Las dependencias salen de `requirements.txt` (la app añade `src/` al `sys.path`, no hace falta instalar `gls`);
el tema, las fuentes y la foto de cabecera salen de `.streamlit/config.toml` y `app/static/`. Sin `data/raw/` (no
versionado) la app arranca igual: las páginas que usan la serie SPTMF lo indican. Los escenarios guardados en la nube
(`outputs/escenarios/`) son comunes a todos los usuarios y se pierden cuando la app se reinicia. Es material de cliente:
restringir el acceso por correo en *Share → Who can view this app* (con el repositorio privado la app nace privada; Community Cloud admite una app privada por cuenta).

Dos vistas (selector en el menú lateral):
- **Estándar** (CAF, MIT, decisores), organizada por decisiones: 1 · Resumen (las cinco preguntas: carga, solución, flota,
  plazos, coste; mapa y avisos), 2 · Configurar escenario (gestor de escenarios con el «Caso base ALG» protegido; supuestos del
  cliente; qué cambia frente al caso base y por qué), 3 · Comparar alternativas (mismas cifras para todas, con su cobertura; sin
  ranking), 4 · Simulador (visor animado), 5 · Datos y fuentes, 6 · Validación, avisos y exportación (Excel con escenario, fecha
  y versión del modelo; limitaciones conocidas).
- **Avanzado** (equipo técnico): añade B1 · Demanda, B2 · Red logística y B3 · Operación.

**Editar datos:** en «Datos y fuentes» todos los valores del registro se pueden cambiar (valor, rango, estado, fuente,
notas); al aplicar, todo el modelo se recalcula con ellos. Los cambios se guardan con el escenario y se descargan en un Excel
que pasa al código base con `python -m gls.config.sources.registry_edits cargar <cambios.xlsx>`. En B2 y B3 (modo avanzado)
la solución propia se puede guardar como escenario para compararla.

Los escenarios se guardan en `outputs/escenarios/` (no versionado): cada uno recoge la solución de B2, la flota de B3 y el
valor de todos los controles, y al cargarlo el dashboard vuelve exactamente a ese estado. Los escenarios protegidos (el caso
base y los que ALG apruebe en modo avanzado) no se pueden sobrescribir ni borrar.

Logos: coloca los archivos oficiales en `app/assets/logos/` (`alg.png`, `caf.png`, `dyo.png`, `galapagos.png`; ver
`LEEME.md`). Las imágenes de satélite (Esri World Imagery) las descarga el navegador: hace falta conexión a internet.
Las coordenadas de los nodos están en `data/inputs/network/nodes.csv` (lat, lon) y las vistas del mapa en `map_views.csv`.
