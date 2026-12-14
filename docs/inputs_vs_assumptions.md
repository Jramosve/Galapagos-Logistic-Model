# Inputs frente a Assumptions ALG (14/12/2026)

Separación pedida por Javi el 14/12/2026. Un **Input** es un dato de partida que viene de fuera (series históricas,
fuentes oficiales, la red y la flota de hoy). Un **Assumption ALG** es un criterio, benchmark o coste unitario que
fija ALG. La etiqueta vive en `data/inputs/variable_groups.csv` (columna `tipo`, por prefijo; gana el más largo) y
se ve en la columna «Tipo» de «Datos y fuentes» y en la hoja «Inputs» del Excel exportado.

Los inputs se cuentan por **fuente de datos**, no por parámetro: una serie anual o una tabla de distancias es un
solo input.

## Inputs (15 fuentes de datos)

### Demanda (7)
1. **Tráfico histórico**: carga ingresada SPTMF-MTOP 2012–2025 por buque y mes (2025 = 87.563 t).
2. **Turismo histórico**: llegadas DPNG 2012–2025 (2025 = 290.404).
3. **Población residente**: INEC 2025–2035 (30.265 en 2025), con reparto por isla.
4. **PIB de Ecuador**: senda Oxford Economics 2026–2060.
5. **Reparto de la carga por isla**: SPTMF.
6. **Composición por tipo de carga**: OIM 2019.
7. **Estacionalidad mensual**: OIM 2019 (contenedores por mes).

El **consumo por habitante** (2,35 t por habitante equivalente en 2025) no es un input independiente: se calcula
con 1, 2 y 3 (carga 2025 / población estática 2025).

### Operación (6)
8. **Flota actual**: buques, capacidad, eslora y velocidad (fichas y SPTMF).
9. **Itinerarios SPTMF**: intervalos, ventanas de recepción, días de carga y de escala (rutas 1-2 y 3).
10. **Distancias marítimas y terrestres**: derrotas y carreteras del KML de ALG.
11. **Medios actuales en las islas**: gabarras, camiones, ciclos (lámina 1.1.A, Seporgalsa).
12. **Infraestructura actual en Guayaquil**: PuertoGal (superficie, porteo).
13. **Requisitos de servicio**: intervalo máximo y plazo máximo (los fija el cliente).

### Costes (2)
14. **Salario medio de referencia**: INEC (781,4 USD/mes).
15. **Tarifa de acarreo PuertoGal–Caraguay**: Seporgalsa.

## Assumptions ALG

- **Demanda**: estancia media 8 noches; factor de consumo del turista 1,1; consumo por habitante constante;
  elasticidades de los tres escenarios de turistas (1,83 / 0,80 / 0,5 × PIB; 0,5 × objetivo nacional hasta 2029);
  reparto por alojamiento; Floreana 125 residentes; incertidumbre del Monte Carlo.
- **Operación**: calados y esloras admisibles (hasta la batimetría), productividades de las terminales nuevas, del hub
  y del feeder, criterios de diseño de la flota (ocupación 85 %, punta 1,28), disponibilidad de buques, cruce de Itabaca.
- **CapEx**: costes unitarios y recargos (39 partidas), productividades de equipos, vida útil, muelle = eslora × 1,25.
- **OpEx**: costes unitarios (37 partidas), mantenimiento, niveles salariales y recargo de Galápagos, plantillas,
  margen del armador.
- **Calibración y ajustes**: horizonte, percentiles, tolerancias, semillas (ocultos por defecto).
