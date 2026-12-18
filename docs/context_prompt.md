# Contexto: modelo logístico de la APP del sistema de abastecimiento de Galápagos (actualizado 30/11/2026)

> **Desfasado (30/11/2026).** El estado al 16/12/2026 (4 cadenas, costes con cifras, IPC, qué queda) está en
> `docs/handoff_2026-12-16.md`: léelo primero y usa este texto solo para el encargo, las reglas y B1.
>
> Pega este texto al inicio de una conversación con otra IA. Resume todo lo construido hasta el 26/11/2026: encargo,
> reglas, datos, decisiones de modelización, estado de cada bloque, herramientas y puntos abiertos. Si hay conflicto,
> manda el repositorio: `docs/context_update_*.md` más reciente > `CLAUDE.md` > `docs/model_spec.md`.

## 1. Tu papel
Eres asesor senior y modelizador del equipo ALG–D&O. Trabajas con Javi (Senior Consultant de ALG, ingeniero naval).
Desafía las hipótesis débiles y señala incoherencias entre demanda, solución técnica, CapEx/OpEx, bioseguridad,
financiero, riesgos y contrato; no te limites a validar. Conversación en español; materiales para inversores en inglés.
En cada decisión da recomendación, alternativa principal y trade-off. Cierra cada sesión con un bloque «Para el registro
del proyecto» (decisiones, hipótesis, datos solicitados, próximos pasos).

## 2. Encargo
- **Cliente:** CAF y el MIT de Ecuador (Entidad Delegante a través de la SPTMF). **Asesores:** ALG (técnico, demanda,
  financiero) y Durán y Osorio (jurídico, contractual, Concurso).
- **Proyecto RNAPP (15/08/2025):** terminales comerciales multipropósito del sistema logístico de abastecimiento de
  Galápagos (diseño, financiación, construcción, equipamiento, operación y mantenimiento), con instalaciones portuarias y
  de bioseguridad en Guayaquil y en las islas y el servicio de transporte y logística a las islas.
- **Fase:** Bloque 1, Prefactibilidad y CNI; Informe 02 en el mes 6. Discriminar alternativas y dimensionar con rangos
  defendibles, no precisión de factibilidad.
- **Actores:** armadores autorizados por la SPTMF (abril 2026: Isla de la Plata de Transnave, Fusión 3, RS Pioneer, Paola,
  Isabella); Operador Portuario de Galápagos (Res. MIT-SPTM-2026-0119-R; hoy Seporgalsa, permiso hasta el 31/12/2026;
  separación vertical OPG–navieras); concesionario APP (futuro). **Perímetro abierto** (hipótesis: sistema completo);
  pendiente con el MIT y D&O si el concesionario absorbe el OPG o le cobra canon.
- **Horizonte:** 35 años desde 2027 (supuesto hasta que D&O confirme el plazo).

## 3. Reglas de rigor (innegociables)
- Cada cifra con fuente y año; distinguir **verificado**, **estimado** (con método) y **supuesto**.
- **Nunca rellenar huecos con cifras plausibles: lo desconocido es NaN o SKIP, nunca cero ni PASS.** Un total con una
  partida desconocida sale NaN.
- Todo parámetro vive en el registro `data/inputs/input_registry.csv` (campos: id, módulo, nombre, unidad, base, bajo,
  alto, distribución fixed/triangular, fuente, año, estado, método, `editable_by` cliente/ALG, `capex_method`, notas)
  más el libro de demanda `data/inputs/demand_parameters.xlsx`. Un id no puede estar en los dos. **Cero valores fijos en
  `src/`.** Toda variable nueva necesita grupo en `data/inputs/variable_groups.csv`. El registro se escribe con CRLF.
- Datos brutos del cliente solo en `data/raw/` y resultados en `outputs/` (no versionados). No subir documentos de la CAF
  o el MIT. Repositorio privado.
- Si cambia un input, decir qué bloques y productos quedan afectados.
- Cada bloque: módulo, tests unitarios, notebook de validación, página del dashboard y test de integración.
- En las fuentes, «ALG», no nombres de personas.

## 4. Datos de partida
| Dato | Valor | Fuente |
|---|---|---|
| Carga de entrada 2025 | **87.563 t** (base oficial; base de pesaje neto/bruto pendiente) | SPTMF-MTOP, serie mensual por buque 2012–sep. 2026 |
| Residentes 2025 | 30.265; INEC hasta 2035 (+0,66 %/año); extensión ALG a 2050 y del modelo a 2061 | INEC (`Demand_Forecast.xlsx` de ALG) |
| Turistas 2025 | 290.404; serie 2012–2025 (pico 329.475 en 2023) | DPNG |
| PIB de Ecuador | Senda 2026–2060 (2061 = tasa de 2060) | Oxford Economics (BCE), licencia ALG, uso interno |
| Estancia y consumo de turistas | 8 noches; consumo y residuos +10 % (factor 1,1) | ALG |
| Población estática 2025 | 30.265 + 290.404 × 8 × 1,1 / 365 = **37.267** | Cálculo |
| Consumo por habitante 2025 | 87.563 / 37.267 = **2,35 t** | Cálculo |
| Composición (ABG 2019, bruto) | Cemento 24 %, víveres 16 %, ferretería 13 %, bebidas 12 %, balanceado 8 %, legumbres 7 %, gas (GLP en cilindros) 6 %, otros 15 % | OIM, LISS 01 (2021) |
| Reparto por isla (provisional) | Santa Cruz 59,6 %, San Cristóbal 31,7 %, Isabela 8,5 %, Floreana 0,2 % | Propuesta; input pendiente |
| Referencia OIM | 77.000 / 84.300 / 92.500 / 101.600 t en 2025 / 2030 / 2035 / 2040 (proyección, no dato) | OIM, LISS 01 |
| Porteo PuertoGal–Caraguay | 4,5 km; 25 USD/TEU y 50 USD/FEU | Seporgalsa (lámina ALG) |

Serie SPTMF: TCAC 2012–2019 1,3 %; 2019–2025 4,7 %; 2022–2025 11 %. El consumo por habitante sube un 24 % en 2019–2025
(entrada de RS Pioneer en sept. 2023 y Vertom Thea en nov. 2023: posible demanda reprimida). Estacionalidad débil; los
picos mensuales (1,2–1,6) vienen de la irregularidad de las escalas. Descarga actual 12–15 días por buque (sin verificar).

## 5. Arquitectura del modelo
Paquete Python `gls` (repositorio privado `Jramosve/Galapagos-Logistic-Model`, rama de trabajo `claude/zen-bell-64xcv2`;
`main` solo tiene el esqueleto). Cuatro capas: inputs y decisiones → bloques B1–B7 → resultados → decisión. Un
orquestador (`gls.orchestrator`) y contratos de datos (`gls.contracts`); ningún bloque importa a otro. Índice de
simulación común (1.000 simulaciones). Percentiles solo en B7, salvo el dimensionamiento.

| Bloque | Estado (26/11/2026) |
|---|---|
| B1 Demanda | Implementado y calibrado |
| B2 Red | v0.1: motor de configuración por decisiones |
| B3 Operación | v0.1: SimPy; simulado el comparador; resto pendiente de datos de diseño |
| B4 Costes | Cerrado (v1.0): cantidades por ratios, calendario de inversión, salarios por nivel; faltan 29 datos imprescindibles |
| B5 Financiero, B6 Ambiental | Stub |
| B7 Decisión | Percentiles y abanicos de demanda; ranking bloqueado hasta tener B4–B5 con la misma cobertura en todas las alternativas |

Comandos: `python -m gls.checks base` (29 PASS, 12 WARN, 0 FAIL, 5 SKIP); `python -m gls.orchestrator base`;
`python -m gls.reports base`; `pytest` (157 tests); `streamlit run app/Inicio.py`.

## 6. B1 Demanda (cerrado en su primera versión)
**Tráfico = población estática × consumo por habitante.**
1. Residentes: senda INEC.
2. Turistas, tres escenarios de demanda (no se sortean; Javi 11/12/2026: **High case** = orgánico, **Base** = limitado, **Restringido** = restringido; YAML `high_case`, `base`, `restringido`): **orgánico** 0,5 × objetivo nacional (12,9 %/año) hasta 2029 y después
   1,83 × crecimiento del PIB; **limitado** 0,80 × PIB desde 2026; **restringido** 0,5 × PIB desde 2026.
3. Consumo por habitante constante en 2,35 t. Las regresiones con el PIB solo como sensibilidades (con 2023:
   y = 1,6163x − 0,0085, R² 0,62; sin 2023 ni 2024: y = 1,6277x − 0,0247, R² 0,77), porque cambian la demanda de 2061
   hasta un 78 % según un solo año.
4. Desagregación: mes (perfil SPTMF común), categoría (composición 2019, todas con la misma senda), isla (provisional).

**Monte Carlo:** nivel persistente por simulación (ρ = 1) y rampa lineal de la incertidumbre de 0 en 2025 a completa en
2061 (abanico en cono). σ consumo 8,4 %, σ turistas 7,9 % (residuos de una recta sobre el LN de la serie sin COVID).
Cuatro capas aleatorias apagadas por falta de parámetros (Dirichlet de composición e isla, eventos, crecimiento
incierto): los percentiles subestiman la incertidumbre.

| Escenario | 2030 P50 | 2045 P50 | 2061 P10 / P50 / P90 (t/año) |
|---|---|---|---|
| Orgánico | 95.400 | 114.000 | 114.100 / 129.100 / 144.100 |
| Bajo | 91.400 | 102.600 | 100.300 / 113.200 / 125.900 |
| Limitado | 90.800 | 100.600 | 97.900 / 110.500 / 122.800 |

## 7. B2 Red logística (motor de configuración)
- Tablas en `data/inputs/network/` (nodos, enlaces, decisiones, rutas, reglas de inviabilidad, tipos de buque,
  alternativas). Coordenadas y distancias del KML de ALG (`PPP_CAF.kml`); un muelle usa la derrota de su fondeo en la
  misma bahía (alias de bahía). Lo desconocido da NaN y va a `data_requests.csv`.
- **Alternativas (ALG 11/12/2026):** 6 alternativas de inversión × 3 buques = 18 casos en `alternatives.csv`
  (`1-MP` … `6-LOLO`), 12 viables: 1 operativa actual, 2 hub en Baltra con Guayaquil como hoy y 3 mejora en PuertoGal
  solo con multipropósito; 4 PuertoGal + muelles de San Cristóbal y Santa Cruz y 5 Baltra + PuertoGal y 6 (troncal directo con hub insular: Isabela y Floreana por feeder desde San Cristóbal, Itabaca o Puerto Ayora; 1 o 2 buques en el troncal, `ops.trunk.vessels`) con los tres buques.
  Multipropósito = tipo de la flota actual (el «convencional» se fusiona con él).
- **Decisiones que quedan en B2:** `guayaquil` (G0 actual, G1 RoRo y G2 multipropósito/LoLo en PuertoGal),
  `buque_principal` (multipropósito, LoLo, RoRo), `itinerario` (multiescala), `op_sc`/`op_sz` (offshore actual, atraque
  directo, rampa RoRo, cruce desde el hub), `infra_sc`/`infra_sz` (mejora de muelle, rampa RoRo, muelle con grúa), `hub`,
  `ruta3` (paletizada o feeder desde el hub), `origen_ruta3` (mismo terminal o Caraguay, regla R13), `flota_transbordo`
  (gabarras actuales). Eliminados G3, StoreOcean, gabarras nuevas, offshore optimizado, punto a punto, mixto y Ruta 3
  integrada.
- **Inputs:** categoría en `variable_groups.csv` (Demanda, Operación, CapEx, OpEx y Calibración y ajustes).
- La terminal nueva está en PuertoGal (sin porteo). Toda la carga que sale de Caraguay se portea desde
  PuertoGal (flujo terrestre del enlace de acceso). La carga va a la zona de desconsolidación de cada isla (Puerto Ayora
  en Santa Cruz).
- El feeder desde el hub es **un solo feeder que triangula** por las islas (vuelta más corta).

## 8. B3 Operación (SimPy)
- Un año de operación por simulación de demanda; líneas en paralelo (rutas 1-2, Ruta 3, feeder) con acoplamiento del
  stock del hub (lotes FIFO). Carga en Guayaquil = carga acumulada ÷ productividad de carga, limitada por la capacidad;
  el resto espera. Traza por etapas para el diagrama de Gantt y el visor animado.
- **Flota actual (ALG, 24/11/2026):** Fusión e Isla de la Plata en las rutas 1-2, rotación Guayaquil – San Cristóbal –
  Santa Cruz – Guayaquil **sin escala de vacíos**; Isabella y Paola en la Ruta 3. El itinerario SPTMF del 12/11/2026
  (3 buques con RS Pioneer y escala de vacíos en San Cristóbal) es el objetivo de calibración (`ops.itin.*`): rotación
  38,4 frente a 39 d. La espera de ~13 d en Guayaquil es una ineficiencia actual.
- **Dimensionamiento de flota (`gls.operations.fleet_opt`):** cuatro modos — flota actual (`evaluate_fleet`), mínima
  espera (`solve_min_wait`), buque fijado (`solve_for_vessel`) y escalas fijadas (`solve_for_calls`: el buque se dimensiona
  con la carga acumulada en x días). Capacidad necesaria = carga por escala × (1 + z·CV) ÷ ocupación máxima (0,85).
  Comprueba calado y eslora en cada puerto (`port_fit`). Si no hay candidato en el catálogo, buque «a medida» teórico.
- **Modo estándar del dashboard:** el usuario elige buques de hoy o nuevos, y salida cada x días (rutas 1-2 y feeder; Ruta
  3 aparte) o servicio mínimo (intervalo máximo del requisito). Mismo cálculo que el modo avanzado.
- Variabilidad de la carga por escala: aproximación sin calibrar (check `B3.variabilidad_por_escala`).
- Simulado solo el comparador; A1, B1, B, C y D esperan sus datos de diseño (productividades, buques candidatos).

## 9. B4 Costes (arquitectura implementada el 26/11/2026; `docs/b4_model_spec.md`)
**Estructura (decisiones ALG 26/11/2026), en `data/inputs/costs/`:**
- **OpEx en tres tramos** (continente, marítimo, islas), cada uno con COGS = Personnel expenses, Repair and maintenance,
  Utilities & fuel (combustible como sublínea), Other operating expenses; **Overheads por sociedad** (concesionario,
  armador), no por tramo. Cada línea: fija/semifija/variable con driver, y **coste real o transferencia** (canon, tasas
  portuarias y permisos cobrados por otro actor no se suman en la lente de sistema). 87 líneas.
- **CapEx** con el desglose de ALG: Infraestructura (infraestructura general: dragado, abrigo, balizamiento, accesos,
  redes, ambiental; atraques: muelle, refuerzo para grúa, rampa RoRo, duques de alba, pantalán de gabarras, M6 de Baltra;
  superficies por tipo de carga: preparación, pavimento, consolidación en Guayaquil, reefers, zona de GLP, viales,
  vallado; edificios: CFS, frío, ABG, administración, taller, residuos), Equipamiento (grúa móvil, reach stackers,
  carretillas, tractoras, MAFI, camiones, tomas reefer, escáner, TOS…, gabarras y empujadores), Terreno y Costes
  indirectos (% de ingeniería, supervisión, recargo insular, seguros, contingencias). 76 partidas. Reposición según vida útil.
- **Sin CapEx de flota:** tramo marítimo = coste del armador × (1 + `cost.maritime.margin`, 30–40 %, base 35 %
  supuesto), que cubre fletamento o amortización. Riesgo: un margen fijo no crece con el precio del buque; contrastar con
  la anualidad de un buque nuevo cuando haya precio.
- **Sin inversión en Isabela ni Floreana** (carga mínima, calados reducidos). **Cemento ensacado** (sin silos).
  Combustibles líquidos fuera del perímetro. Bioseguridad en obra, en la pestaña de bioseguridad. Limpieza de casco
  desagregada en el mantenimiento del buque.

**Cálculo (`gls.costs`):**
1. `structure.active_items`: partidas activas según las decisiones de B2 (emplazamiento activo + capacidad en el nodo o
   condición). El comparador A no lleva CapEx; PuertoGal (centro de consolidación) queda «por decidir».
2. CapEx = coste unitario (`cost.capex.<partida>[.<sitio>]`) × cantidad (ingeniería `cost.qty.<partida>.<sitio>`, o
   fórmula: patio = t/día × permanencia × punta / (densidad × utilización) × bruto/neto; muelle = eslora × 1,25 ×
   atraques; gabarras del registro). Indirectos como % de su base. Todo en el año anterior a la operación hasta tener
   el calendario (`cost.capex.phasing.*`).
3. OpEx = coste unitario (`cost.opex.<línea>`) × driver [sim, año]: escalas, días de mar y puerto, transbordos y flota
   de B3 (escalados con la demanda de cada año), t de B1, TEU porteados y flujos de B2, % de CapEx u OpEx, margen.
4. Costes unitarios sorteados por simulación (fixed o triangular) con `cost.mc.seed`.
5. `CostFrame`: `lines` + `values[sim, año, línea]` en USD; `total(kind, lens='sistema'|'actor', **filtros)`.
Hoy solo tiene coste el porteo (A: ~199.000 USD en 2027). Pendientes de driver: horas de equipo, kWh, agua, tratamientos
ABG, residuos, km de camión. Cantidades que aún se piden a ingeniería: potencia, edificios, número de equipos.

**Cierre de B4 (27–30/11/2026):** ALG redujo la estructura a 39 partidas de CapEx y 37 de OpEx con costes unitarios y
rangos; salarios = 781,4 USD/mes (media del sector privado, INEC I-trim. 2025) × nivel (operativo 1,0; técnico 1,3;
tripulación 1,5; supervisión 1,7) × 1,5 en Galápagos; cruce del canal 50 USD por camión de 15 t; 6 tripulantes por buque;
relevos 15 % de los salarios; ingeniería y supervisión dentro de las contingencias (20 %); recargo insular 30 %.
Cantidades por ratios por t/día de diseño; el CapEx inicial se reparte en los años de obra. Pendiente: hoja «Pendientes»
de `docs/b4_costes_unitarios.xlsx`.

## 10. Dashboard (Streamlit, `app/`)
- **Modo estándar:** 1 · Resumen, 2 · Configurar escenario (alternativa o configuración propia; flota y servicio),
  3 · Comparar alternativas (métricas del sistema en blanco si la cobertura es parcial), 4 · Simulador (visor animado con
  Leaflet), 5 · Datos y fuentes (los 415 parámetros editables con recálculo y Excel de cambios), 6 · Validación, avisos
  y exportación (Excel de resultados con limitaciones conocidas).
- **Modo avanzado:** además B1 · Demanda, B2 · Red logística (decisiones; cadena logística; mapa con el triángulo del
  feeder), B3 · Operación (líneas en paralelo, modos de flota, secuencia de carga), B4 · Costes (partidas activas,
  cobertura de datos, CapEx y OpEx por tramo).
- **Gestor de escenarios** (`app/gestion.py`): guardar, renombrar, bloquear, aplicar; caso base ALG bloqueado;
  explicación de qué cambia frente a la base; diagnóstico en tres niveles; versión del modelo.

## 11. Herramientas de datos (Excel ↔ registro)
| Archivo | Para qué | Carga |
|---|---|---|
| `docs/datos_diseno_opciones.xlsx` | Criterios de diseño, límites de puerto, buques candidatos (el tamaño del buque es un resultado) | `python -m gls.config.sources.design_data cargar` |
| `docs/b4_estructura_costes.xlsx` | Estructura de CapEx y OpEx para revisión | `python -m gls.config.sources.cost_structure` (genera) |
| `docs/b4_costes_unitarios.xlsx` | Costes unitarios, cantidades de ingeniería, vidas útiles, consumos, parámetros de patio y muelle, con las alternativas en que se usa cada id | `python -m gls.config.sources.cost_inputs cargar` |
| Excel de cambios del dashboard | Cambios hechos en «Datos y fuentes» | `python -m gls.config.sources.registry_edits cargar` |

## 12. Revisión crítica (26/11/2026)
**Puntos fuertes:** demanda estructural calibrada al dato oficial con incertidumbre en cono y percentiles por uso;
red como combinación libre de decisiones con reglas de inviabilidad; operación simulada por eventos y calibrada;
geografía real (KML); gobierno de datos auditable (fuente y estado por parámetro, NaN en lugar de ceros, checks,
caso base bloqueado, explicabilidad); un solo motor para el modo estándar y el avanzado.
**Debilidades, por prioridad:** (1) aún no decide: B4 sin costes unitarios y B5–B6 en stub; (2) base de datos frágil:
de unos 225 parámetros, 7 verificados y unos 80 supuestos; reparto por isla provisional; pesaje sin aclarar; capacidades
de Isla de la Plata, Isabella y Paola desconocidas; catálogo sin buques candidatos; (3) la bioseguridad de la ABG no está
modelada como proceso (colas en NaN); (4) flujos de retorno (vacíos, residuos) en NaN; (5) cuatro capas de incertidumbre
de la demanda apagadas; (6) la flota no se optimiza por coste y no hay faseado; (7) calibración pendiente y cinco
incoherencias abiertas en los datos de diseño; (8) perímetro sin resolver; (9) todo en español, sin informe en PDF.

## 13. Puntos abiertos y datos pendientes
1. **Datos de diseño de ALG (incoherencias por confirmar):** productividades de la terminal nueva (450/300 t/d) por
   debajo de las actuales (545); calado del fondeo de San Cristóbal (5 m) frente al Fusión (6,24 m); atraque directo con
   el mismo ritmo que el fondeo; gabarras nuevas con el ritmo actual (calculado: 1.133 t/d SC y 399 t/d SZ); calado de
   Villamil (2 m).
2. **Flota:** buques candidatos por tipo (capacidad, velocidad, calado, eslora); capacidades de Isla de la Plata,
   Isabella y Paola; papel de RS Pioneer y Vertom Thea; si existe la escala de vacíos en San Cristóbal; manifiestos por escala.
3. **B4:** costes unitarios (`docs/b4_costes_unitarios.xlsx`, en preparación por ALG); revisión de la estructura;
   calendario de inversión; si las gabarras son CapEx del concesionario; inversión en el centro de consolidación de
   PuertoGal; recargo salarial insular (D&O); precios de combustible y electricidad en las islas; precio de buque nuevo
   para contrastar el margen.
4. **Demanda:** desglose por isla y por categoría (SPTMF, ABG); base de pesaje; fuente del objetivo nacional del 12,9 %
   (MINTUR); coeficientes de salida (vacíos, residuos); escenarios alto y bajo de consumo por habitante, propuestos y no
   decididos.
5. **Contrato y valoración:** plazo de la concesión (D&O); perímetro APP frente al OPG; precios sombra ambientales (MEF o CAF).
6. **Siguientes pasos de modelo:** cargar los costes unitarios; calcular en B4 las cantidades de diseño que faltan y los
   drivers de energía, equipos, ABG y residuos; simular A1–D con sus datos de diseño; B5 (tarifa de equilibrio, lentes
   sistema y APP, perímetro); optimización de flota por coste del sistema; B6; B7 con ranking.

## 14. Forma de trabajar
- Antes de cambiar algo que el usuario ha pedido validar, valídalo primero y espera su confirmación.
- Los Excel para el usuario: instrucciones en una hoja, columnas a rellenar en amarillo, carga con un comando que escribe
  en el registro con fuente, año y estado.
- Comprobar siempre con tests (`pytest`) y checks (`python -m gls.checks base`) antes de entregar.
