# Especificación del modelo logístico — v0.2 (05/11/2026)

Sustituye a la v0.1. Arquitectura v5. Contexto y decisiones de datos: `docs/context_update_2026-11-05.md`.

## 1. Arquitectura v5 (cuatro capas, tres tipos de input)

```mermaid
flowchart TB
  subgraph L1[Inputs y decisiones]
    S[Escenario - editable por el cliente<br/>supuestos de demanda, alternativa logística,<br/>requisitos de contorno y bioseguridad, perímetro]
    G[Inputs ALG bloqueados<br/>tarifas, costes unitarios, ratios y densidades,<br/>factores de emisión]
    P[Calculados por ALG<br/>partidas fijas de CapEx por alternativa:<br/>abrigo, dragado, accesos, rampa Ro-Ro]
  end
  subgraph L2[Cálculo del modelo - bloques]
    B1[B1 Demanda<br/>tipología, isla, mes] --> B2[B2 Alternativas y red<br/>plan de servicio]
    B2 <-->|iteración de flota| B3[B3 Simulación operativa<br/>SimPy, dimensiona]
    B2 --> INT[Resultados intermedios<br/>buques, infra portuaria, intra-islas,<br/>consumos, riesgo de bioseguridad]
    B3 --> INT
    INT --> B4[B4 Costes<br/>unitario x cantidad + partidas fijas]
    B3 --> B4
  end
  subgraph L3[Resultados]
    OP[Operativos<br/>tiempos P50/P90, frecuencia, ocupaciones,<br/>dwell, cumplimiento del contorno]
    AM[Ambientales - B6<br/>GEI y locales, huella, invasoras, derrame]
    FI[Financieros - B5<br/>coste del sistema por t, tarifa de equilibrio,<br/>VAN, TIR, DSCR, Valor por Dinero]
  end
  subgraph L4[Decisión]
    DE[B7 Comparación y decisión<br/>multicriterio y Matriz de Riesgos]
  end
  S --> L2
  G --> L2
  B4 --> FI
  P -. directo a resultados .-> FI
  L2 --> OP
  L2 --> AM
  OP --> DE
  AM --> DE
  FI --> DE
```

**Claves de la v5 respecto a la v4:**
- Tres tipos de input, controlados por el campo `editable_by`: escenario (cliente), inputs ALG bloqueados y calculados por ALG. Las partidas fijas calculadas por ALG van **directamente** a los resultados financieros, sin pasar por la simulación.
- Tarifa ALG como input bloqueado; **tarifa de equilibrio como resultado**; perímetro como selector de escenario.
- CapEx: paramétrico (unitario ALG × cantidad simulada) + fijo por alternativa (calculado por ALG), sin solapamiento.
- **Tres bloques de resultados**: operativos, ambientales y financieros. El nivel de servicio sale de la capa intermedia y pasa a los resultados operativos.
- Cálculo en bloques independientes coordinados por un orquestador (sección 4).

## 2. Siete bloques de código
| # | Bloque | Módulo | Capa |
|---|---|---|---|
| B1 | Demanda | `src/gls/demand/` | Inputs → requisitos |
| B2 | Alternativas y red | `src/gls/network/` | Inputs → servicio |
| B3 | Simulación operativa (SimPy) | `src/gls/operations/` | Intermedios + operativos |
| B4 | Costes | `src/gls/costs/` | Financieros |
| B5 | Financiero | `src/gls/finance/` | Financieros |
| B6 | Ambiental | `src/gls/environment/` | Ambientales |
| B7 | Decisión | `src/gls/evaluation/` | Decisión |
| — | Orquestador | `src/gls/orchestrator.py` | Transversal |
| — | Registro y checks | `src/gls/config/`, `src/gls/checks/` | Transversal |

## 3. Contratos de datos
Todas las salidas llevan la dimensión `sim` (índice Monte Carlo).
- **B1 → `DemandCube`.** [sim, mes, isla, categoría ABG, sentido entrada/salida] en t y m³. Más `PopEq` [sim, mes, isla, segmento].
- **B2 → `ServicePlan`.** [alternativa, iteración]: tramos, escalas, asignación de buques, frecuencia, unidad de carga, factores de conversión t/m³ → unidades, conexión intra-islas.
- **B3 → `OpsResults`.** [sim, alternativa]:
  - *Intermedios (cantidades):* horas de navegación y de puerto por buque, combustible, movimientos por tipo de equipo, número de manipulaciones y transbordos, inventario en patio y tiempos de permanencia, ocupación de muelle.
  - *Operativos:* tiempo de extremo a extremo por etapa e isla, frecuencia y regularidad, ocupaciones, colas de la ABG, cumplimiento de los requisitos de contorno, P(intervalo > autonomía).
- **B4 → `CostFrame`.** [sim, año, partida, actor, CapEx/OpEx, `capex_method`].
- **B5 → `FinResults`.** [sim, alternativa, perímetro]:
  - Lente sistema: coste por t entregada e isla, VAN del sistema.
  - Lente APP: ingresos, VAN, TIR de proyecto y accionista, DSCR, tarifa de equilibrio, brecha, Valor por Dinero frente al comparador.
- **B6 → `EnvResults`.** [sim, alternativa]: GEI y locales, índice de derrame, índice de invasoras, huella y dragado, residuos exportados, banderas de exclusión.
- **B7 → `Decision`.** Percentiles por resultado, ranking multicriterio con pesos editables, robustez del ranking, inputs para la Matriz de Riesgos.

## 4. Reglas del orquestador
1. **Ningún bloque importa ni llama a otro.** Solo el orquestador encadena.
2. **Índice de simulación común:** la simulación *i* de cada bloque consume la simulación *i* del anterior.
3. **Dimensionamiento en dos fases.** La infraestructura se decide una vez, no por simulación (sin previsión perfecta):
   - *Fase de dimensionamiento:* con la distribución de demanda y una ejecución operativa, se fija la capacidad de diseño (patio, muelle, atraques, flota) al percentil de capacidad (`gov.`, P75–P90), con fases y disparadores.
   - *Fase de evaluación:* cada simulación opera con esa infraestructura fija y produce el nivel de servicio, los costes y los resultados.
   - Es la única excepción a la regla 4, y es explícita.
4. **Los percentiles de resultados solo se calculan en la capa de resultados (B7).** Nunca se pasa una demanda P90 a un bloque y una P50 a otro.
5. **Iteración de flota:** el orquestador prueba combinaciones de flota y frecuencia por alternativa (B2 → B3) hasta cumplir los requisitos de contorno al menor coste del sistema.

## 5. Registro de inputs: campos
`id, module, name, description, unit, island, category, base, low, high, distribution, source, year, status (verificado/estimado/supuesto), method, editable_by (cliente/ALG), capex_method (paramétrico/fijo/na), pending_request, updated, notes`.
Sin `source`, `status` o `editable_by`, el check falla.

## 6. Dashboard (por capas)
| # | Pestaña | Contenido |
|---|---|---|
| 0 | Escenario | Selector de alternativa, perímetro, régimen de política, requisitos de contorno, nº de simulaciones |
| 1 | Inputs | Registro: editable (cliente) frente a solo lectura (ALG), semáforo de estado |
| 2 | Demanda | Abanicos por categoría, isla y mes; entradas frente a salidas |
| 3 | Alternativas y red | Plan de servicio, flota, rotaciones, conexión intra-islas |
| 4 | Operación | Resultados intermedios y operativos |
| 5 | Costes | CapEx y OpEx por partida, actor y método; contraste paramétrico frente a ingeniería |
| 6 | Financiero | Lente sistema y lente APP; tarifa ALG frente a tarifa de equilibrio; casos P50 y de financiadores |
| 7 | Ambiental | Indicadores, exclusiones, monetización |
| 8 | Decisión | Comparación de alternativas, multicriterio en vivo, robustez |

## 7. Checks
1. Cumplimiento de contrato en cada interfaz entre bloques.
2. Coherencia del índice de simulación.
3. Percentiles solo en B7 (salvo el dimensionamiento, declarado).
4. Balance de masas por isla; repartos que suman 1; unidades.
5. Calibración: el modelo reproduce las 87.000 t de 2025 por isla y categoría dentro de la tolerancia.
6. Capacidad de diseño ≥ demanda al percentil de capacidad.
7. CapEx sin doble cómputo entre partidas paramétricas y fijas.
8. Fuentes = usos; DSCR frente a covenant.
9. Tasa implícita de crecimiento 2019–2025 frente a la hipótesis del escenario.

## 8. Plan de construcción
**Paso 0 (ahora):** contratos, orquestador, un stub por bloque, cadena completa funcionando, checks 1–3.
Después se sustituyen los stubs en este orden: **B1 → B2 → B3 → B4 → B5 → B6 → B7**.
Cada bloque se entrega con módulo, tests unitarios, notebook de validación, página del dashboard y test de integración. No se cierra sin pasar el test de integración.

## 9. Decisiones abiertas que afectan al código
- Perímetro APP y relación concesionario–OPG.
- Base de pesaje de las 87.000 t.
- Horizonte (por defecto 35 años desde 2027, en supuesto, hasta que D&O confirme el plazo).
- Precios sombra para la monetización ambiental.
- Entrega al cliente: herramienta desplegada o código.
