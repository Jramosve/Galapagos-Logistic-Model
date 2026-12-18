# Auditoría del modelo SLAG y paquete de revisión (16/12/2026)

> **Para otra IA o un revisor nuevo.** Este archivo basta para entender, ejecutar y auditar el modelo. Orden de lectura:
> este archivo → `CLAUDE.md` (reglas y decisiones con fecha; manda en caso de conflicto) → la especificación del bloque que
> revises (`docs/demand_model.md`, `docs/b2_model_spec.md`, `docs/b3_model_spec.md`, `docs/b4_model_spec.md`).
> `docs/context_prompt.md` y el README están desfasados (hablan de 6 alternativas). Cifras obtenidas sobre `main`
> (commit eb107f3) el 16/12/2026.

## 0. Corregido el 17/12/2026 (Javi)

Hallazgos 3, 4, 8 (en parte), 9, 12, 13 y la parte de flota de 2: días en puerto sin doble cómputo; margen solo sobre
servicios propios (columna `margen`); consumo de combustible según tamaño y velocidad del buque; flota dimensionada para
2045 también en el orquestador (las 8 alternativas se simulan y costean; solo queda pendiente el canon, transferencia);
valores fijos de demanda quitados de la app; validador y tests del margen al día; simulación de toda la concesión año a
año (`gls.orchestrator.run_horizon`, sección «Toda la concesión» de Comparar). Las cifras de §3 y §5 son anteriores a
estas correcciones. Base 2045 tras corregir (USD/t de operación): cadena 1 = 119, 2 = 120, 3 = 108, 4 = 92. Toda la
concesión sin descontar (operación + inversión y reposiciones, USD/t): 1 = 123, 2 = 134, 3 = 138, 4 = 117.

## 1. Qué es

Modelo del sistema logístico de abastecimiento de Galápagos para una APP (cliente CAF y MIT de Ecuador; asesores ALG y
Durán y Osorio). Fase de prefactibilidad: discriminar alternativas y dimensionar con rangos defendibles. Nombre de cara al
cliente: «Modelo SLAG». Python + Streamlit; SimPy para la operación.

**Cadena de cálculo** (ningún bloque importa a otro; el orquestador y `app/lib.py` los encadenan):

| Bloque | Código | Qué hace | Estado |
|---|---|---|---|
| B1 Demanda | `src/gls/demand` | Población estática (residentes + turistas × 8/365 × 1,1) × consumo por habitante (2,35 t, constante en el nivel de 2025). Monte Carlo de nivel persistente, incertidumbre en cono (σ 8,4 % al final del horizonte). Salida t por isla, categoría y mes | Implementado; 3 capas aleatorias apagadas |
| B2 Red | `src/gls/network` | Motor de configuración: decisiones → rutas, escalas, flujos por tramo. Casos en `data/inputs/network/alternatives.csv` | Implementado |
| B3 Operación | `src/gls/operations` | SimPy de un año: zarpes, escalas, colas, descarga = mín(equipo, camiones), feeder sincronizado, recepción por tipo de carga, consolidación. Plazo hasta el patio por isla | Implementado para las 8 alternativas viables |
| Flota | `app/gestion.py` (`auto_fleet`, `default_fleet`) | Misma frecuencia en todas las líneas (13 d); buque «a medida» para la carga P50 del año; buques = rotación ÷ frecuencia | Solo en la app (el orquestador no lo hace) |
| B4 Costes | `src/gls/costs` | CapEx por partidas (cantidades por ratios de t/día de diseño) y OpEx por tramo (Guayaquil, marítimo, Galápagos) + margen 35 % sobre todo el OpEx; costes unitarios con triangular si tienen rango | Con cifras; 69 costes propuestos por Claude sin validar |
| B5 Financiero, B6 Ambiental, B7 Decisión | `src/gls/finance`, `environment`, `evaluation` | Solo IPC (`finance/prices.py`) | Sin hacer |

**Cuatro cadenas (Javi 16/12/2026), 12 casos, 8 viables:** 1 operativa actual (fondeo + gabarras; solo MP); 2 hub en
Baltra con Guayaquil como hoy (solo MP); 3 Baltra + terminal nueva en PuertoGal (MP, RoRo, LoLo); 4 PuertoGal + muelles
de San Cristóbal y Santa Cruz con hub en San Cristóbal y feeder a Isabela y Floreana (MP, RoRo, LoLo).

## 2. Cómo ejecutarlo

```bash
pip install simpy plotly streamlit openpyxl && pip install -e .
python -m pytest -q                       # ~3 min: 209 pasan, 2 fallan (ver §4, hallazgo 12), 2 se saltan sin data/raw
python -m gls.checks base                 # 29 PASS, 15 WARN, 0 FAIL, 5 SKIP
PYTHONPATH=app:src python docs/auditoria/base_run.py 2045        # cifras de «Comparar» y desglose por partida (~30 s)
PYTHONPATH=app:src python docs/auditoria/tornado.py              # tornado de 19 parámetros (~5 min)
PYTHONPATH=app:src python docs/auditoria/tornado_rangos.py       # tornado de costes con rango, sin diluir (~2 min)
streamlit run app/Inicio.py                                      # dashboard
```

Las funciones de `app/` usan `st.cache_data`; fuera de Streamlit funcionan con avisos. Los históricos del cliente
(`data/raw/`) no están versionados: sin ellos algunos tests se saltan y la serie SPTMF no se dibuja, pero las cifras de
este documento no dependen de ellos.

## 3. Resultados de referencia (Base, 2045, P50, 13 d, USD reales de 2026)

| Cadena | Buques | Días hasta el patio | Inversión (M USD) | Operación (M USD/año) | Operación (USD/t) | + inversión anualizada 8 %, 35 años (USD/t) |
|---|---|---|---|---|---|---|
| 1 · Actual · MP | 2 + 2 | 11,9 | 12 | 16,7 | 163 | 173 |
| 2 · Hub Baltra · MP | 2 + 1 | 10,8 | 51 | 14,4 | 140 | 183 |
| 3 · Baltra + PuertoGal · MP | 1 + 1 | 9,6 | 87 | 13,2 | 128 | 201 |
| 4 · PuertoGal + muelles · MP | 1 + 1 | 8,4 | 70 | 11,5 | 112 | 170 |

Demanda total (kt): 2025 = 87,6 en los tres escenarios; 2045 P50 = 100,6 (Restringido) / 102,6 (Base) / 113,8 (High
case); P10–P90 Base 2045 = 96,4–108,8.

Desglose del OpEx 2045 de la cadena 4 (11,5 M): margen 3,0; transporte terrestre en la isla 1,6; exportación de
residuos 1,5; combustible en navegación 1,0 y en puerto 0,9; residuos en Guayaquil 0,6; resto < 0,4 cada partida.
Archivo completo: `docs/auditoria/desglose_por_partida_2045.csv`.

## 4. Hallazgos de la auditoría

### Críticos (cambian qué cadena sale mejor)
1. **El USD/t que se enseña no incluye la inversión.** Anualizando la inversión (8 %, 35 años) la brecha 1–4 pasa de
   51 a 3 USD/t; a 6 % la 4 gana por 12; a 10 % la 1 gana por 8. Propuesta: `fin.discount_rate` en el registro y
   coste total anualizado (o VAN de costes) en B4 y en Comparar.
2. **La flota no tiene coste de capital.** El margen del 35 % hace de fletamento, pero no depende de nº ni tamaño de
   buques: el buque a medida crece gratis, el feeder de la cadena 4 trabaja el 10 % del año sin coste, la frecuencia de
   7 d añade un buque gratis. Con `cost.vessel_value.*` a 8 % y 25 años: 2,8 M USD/año en la cadena 1 (30 M de flota) y
   1,6 M en las 3 y 4 (17 M).
3. **Error de doble cómputo de días en puerto.** `src/gls/operations/block.py` l. 119–121: `port_h` de cada isla suma
   todas las escalas de los viajes que la sirven (`nodes_i`), así que un viaje que sirve a dos islas cuenta sus escalas
   dos veces; `costs/quantities.py` (`ops.port_days`) suma por isla. Prueba: cadena 1 = 1.959 días-buque/año con 4
   buques (máximo 1.460). Corregido en local (sumar cada escala una vez): combustible en puerto de la cadena 1 2,25 →
   1,64 M USD, USD/t 163 → 155, cadena 4 112 → 110, brecha 51 → 45. Añadir check días-buque ≤ buques × 365.
4. **Margen del 35 % sobre todo el OpEx** (OX047, `costs/block.py` l. 237): incluye servicios ya subcontratados
   (transporte terrestre, residuos) y la verificación de la ABG. Doble margen y solapa con la rentabilidad de B5.

### Importantes
5. **Plazo asimétrico:** PuertoGal usa `ops.recv.window_days` = 7 (ejemplo de Javi, sin validar) y Caraguay
   `ops.reception.principal.caraguay.G0.days` = 10,25 (itinerario). Con 10 d en PuertoGal la ventaja de la cadena 4
   en plazo cae de 3,6 a 0,6 días. El plazo empieza al abrir la ventana, no cuando el cliente tiene la carga.
6. **Demanda poco dispersa:** los tres escenarios solo cambian turistas (~19 % de la población equivalente); 2045 se
   mueve entre 100,6 y 113,8 kt. Histórico 2019–2025 +4,7 %/año frente a 0,8 % del modelo (check 9 en WARN);
   `dem.growth.intensity` = 0 en todos; Dirichlet de composición e isla, eventos y crecimiento incierto apagados.
7. **Costes comunes que dominan el nivel:** residuos (OX024 60 + OX065 150 USD/t sobre `cost.ratio.waste_t_per_t_in`
   = 0,10 supuesto) 2,2 M y transporte terrestre 1,6 M, iguales en todas las cadenas. Separar común y diferencial.
8. **Parámetros sin efecto:** `ops.crossing.itabaca.capacity_t_day` no cambia el plazo de Santa Cruz en cadenas 2–3
   (¿no conectado a SimPy?); `ops.design.max_load_factor` no cambia la flota (el buque a medida lo absorbe);
   `ops.hub.abg_check_days` no existe en el registro (la cadena 4 lo toma como 0).
9. **Valores fijos en la app:** `app/gestion.py` (`key_results`, `auto_fleet`, `service`) llama a
   `lib.demand_summary` con estancia 8, σ 0,084 y ruido 0,079 escritos en el código y sin los `tests` del usuario: si se
   edita la demanda, la flota y el USD/t no lo recogen.
10. **Triangulares:** `costs/block.py` `draw()` sortea con triangular(low, base, high), así que el resultado usa la
    media, no la base: contingencias 20 % (10–50) → 26,7 %; muelle 70.000 USD/m (65.000–140.000) → 91.700. Además,
    cambiar solo la base de un coste con rango mueve el resultado un tercio de lo esperado.
11. **69 costes «Propuesta de Claude (16/12/2026)»** con estado `supuesto`, presentados como válidos en la vista
    cliente (regla de Javi del 14/12). Gabarras 1 M/año: Javi dijo euros, se tomó USD.

### Menores
12. Fallan 2 tests de `tests/test_cost_structure.py` (margen en el tramo general); corregidos en la rama
    `claude/project-thread-7boqxa`, sin fusionar a 16/12.
13. El orquestador y los checks no dimensionan la flota de las cadenas nuevas (WARN `B4.cobertura`): la línea de
    comandos y la app no dan los mismos totales.
14. Documentación desfasada: README (6 alternativas), `CLAUDE.md` (rampa 36 años hasta 2061; registro 37 hasta 2062),
    texto del check `B4.estructura` («margen solo marítimo»).

## 5. Sensibilidades (Base 2045; cambio frente al caso base, bajo / alto)

Base: cadena 4 = 112 USD/t, 8,4 d, 70 M USD; cadena 1 = 163 USD/t; brecha 1–4 = 51 USD/t.

| Parámetro (bajo / alto) | USD/t cadena 4 | USD/t cadena 1 | Brecha 1–4 | Días cadena 4 | Inversión cadena 4 (M) |
|---|---|---|---|---|---|
| Tasa para anualizar la inversión (6 / 10 %), coste total | 159 / 182 | 171 / 175 | +12 / −8 | — | — |
| Frecuencia (7 / 18 d) | +23 / −3 | +28 / −5 | 56 / 49 | −0,7 / +0,6 | ±0,4 |
| Precio del combustible (500 / 1.000 USD/t) | −8 / +9 | −17 / +20 | 42 / 62 | 0 | 0 |
| Ratio de residuos (0,05 / 0,15) | −14 / +14 | −14 / +14 | 51 / 51 | 0 | 0 |
| Consumo en puerto (1 / 3 t/d) | −6 / +6 | −15 / +15 | 43 / 60 | 0 | 0 |
| Consumo en navegación (5 / 10 t/d) | −5 / +5 | −8 / +8 | 48 / 55 | 0 | 0 |
| Exportación de residuos (100 / 200 USD/t) | −7 / +7 | −7 / +7 | 51 / 51 | 0 | 0 |
| Gabarras (0,5 / 1,5 M USD/año) | 0 | −7 / +7 | 45 / 58 | 0 | 0 |
| Escenario de demanda (Restringido / High case) | +1 / −5 | +2 / −10 | 52 / 46 | 0 / +0,2 | −0,4 / +2,2 |
| Margen (30 / 40 %) | −4 / +4 | −6 / +6 | 49 / 53 | 0 | 0 |
| Salario base (625 / 940 USD/mes) | −3 / +3 | −4 / +4 | 50 / 52 | 0 | 0 |
| Velocidad (8 / 12 kn) | +2 / −2 | +4 / −3 | 53 / 50 | +0,7 / −0,5 | 0 |
| Ventana de recepción PuertoGal (5 / 10 d) | 0 | 0 | 51 / 51 | −1,4 / +3,0 | −0,8 / 0 |
| Descarga con grúas del buque (930 / 1.720 t/d) | +0,6 / −0,3 | 0 | 51 / 52 | +0,6 / −0,3 | 0 |
| Contingencias (10 / 50 %) | 0 | 0 | 51 / 51 | 0 | −8 / +11 |
| Muelle nuevo (65.000 / 140.000 USD/m) | 0 / +0,4 | 0 | 51 / 51 | 0 | −4 / +7 (cadena 3: −9 / +17) |
| Recargo insular (30 / 50 %) | 0 | 0 | 51 / 51 | 0 | ±2 |
| Productividad del hub de Baltra (−30 / +30 %) | 0 | 0 | — | cadenas 2–3: +0,9 / −0,5 | 0 |
| Factor de carga máx. (0,75 / 0,95); cruce de Itabaca (560 / 1.040 t/d) | 0 | 0 | 51 / 51 | 0 | 0 |

Datos: `tornado_2045.csv` (todas las cadenas y métricas) y `tornado_rangos_2045.csv` (costes con rango, fijados).

## 6. Qué debería comprobar un revisor

1. **Coherencia de unidades de tiempo:** días-buque (navegación + puerto + espera) ≤ buques × 365 por línea.
2. **Comparabilidad del plazo:** mismo punto de inicio del plazo en todas las cadenas (`operations/sim.py` l. 59–60 y
   106; `operations/patterns.py` l. 190).
3. **Margen y transferencias:** qué líneas de `data/inputs/costs/opex_structure.csv` llevan margen y cuáles son
   transferencias (columna `naturaleza`).
4. **Flota:** `gestion.auto_fleet` → `fleet_opt.solve_for_calls`; el buque a medida no tiene límite de tamaño salvo
   calado y eslora de los puertos (`net.node.*`).
5. **Demanda:** calibración 2025 (`demand/calibration.py`), sendas de turistas (`demand_parameters.xlsx`, hoja
   `sendas`) y por qué la intensidad es constante (decisión ALG 12/11/2026, `CLAUDE.md`).
6. **Registro:** `data/inputs/input_registry.csv` (CRLF, ~390 filas, columnas `base/low/high/distribution/status/
   source`); filtrar `status == supuesto` y `source` que empiece por «Propuesta de Claude».
7. **Reglas del proyecto** (`CLAUDE.md`, «Reglas de rigor»): cero valores fijos en `src/` y `app/`; lo desconocido es
   NaN; cara al cliente no se muestra el estado de los datos.

## 7. Datos pendientes que más cambiarían el resultado

Tasa de descuento y plazo de la concesión (D&O, CAF); coste de fletamento o valor de los buques; precio del
combustible marino en Guayaquil; ventana de recepción real de PuertoGal y de Caraguay; ratio y coste de residuos de
retorno; reparto oficial de la carga por isla; base de pesaje (neto o bruto); batimetría (dragado excluido hoy);
validación de los 69 costes propuestos.
