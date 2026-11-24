# Modelo logístico — APP Galápagos (ALG–D&O)

Modelo del sistema logístico de abastecimiento de Galápagos (Bloque 1, Prefactibilidad y CNI).
Contexto y reglas: [`CLAUDE.md`](CLAUDE.md). Especificación: [`docs/model_spec.md`](docs/model_spec.md) v0.2 (arquitectura v5).

## Estado: B1 Demanda en construcción (paso 0 de la spec v0.2 cerrado)
- Contratos de datos (`src/gls/contracts.py`), orquestador (`src/gls/orchestrator.py`) y un stub por bloque B1–B7: la cadena completa corre con las 4 alternativas y 1.000 simulaciones.
- B1 Demanda: Monte Carlo en tres capas parametrizado con `data/inputs/demand_parameters.xlsx` (ver `docs/demand_model.md`). Las capas sin parámetros están apagadas y avisadas. B2–B6 siguen en stub (NaN). B7 calcula percentiles y los abanicos de demanda.
- Checks 1–3 (contratos, índice de simulación, percentiles solo en B7) y 4–9 (los que dependen de bloques en stub dan SKIP).

Siguiente: sustituir los stubs en el orden B1 → B2 → B3 → B4 → B5 → B6 → B7.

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

```bash
pip install -e ".[app]"
streamlit run app/Inicio.py
```

En Windows, si Python se queda colgado al arrancar (consulta WMI de `platform` en Python 3.12), usa el lanzador:

```bash
python dashboard.py
```

Páginas (menú lateral): Variables del modelo (diccionario por bloque), Resumen · visor del sistema (un año de operación
animado de una o dos soluciones, con velocidad regulable), B1 · Demanda, B2 · Red logística, B3 · Operación (secciones plegables): alternativas predefinidas o combinaciones propias, con supuestos
de prueba que no se guardan) y Validación (checks, calibración y conciliación con el Excel de demanda del equipo,
`python -m gls.checks.excel_reconciliation`).

Logos: coloca los archivos oficiales en `app/assets/logos/` (`alg.png`, `caf.png`, `dyo.png`, `galapagos.png`; ver
`LEEME.md`). Las imágenes de satélite (Esri World Imagery) las descarga el navegador: hace falta conexión a internet.
Las coordenadas de los nodos están en `data/inputs/network/nodes.csv` (lat, lon) y las vistas del mapa en `map_views.csv`.
