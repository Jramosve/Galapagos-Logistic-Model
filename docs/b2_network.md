# B2 — Mapa de la red logística (D1)

Generado con `python -m gls.network` el 25/11/2026 a partir de `data/inputs/network/`. Trazo grueso: buque principal; discontinuo: Ruta 3; nodos en rojo: infraestructura nueva.

## Red completa (todas las opciones)

```mermaid
flowchart LR
    storeocean["Muelle de StoreOcean"]
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_fondeo["Fondeo de San Cristóbal"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    itabaca_fondeo["Fondeo del canal de Itabaca"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    gye_terminal_nueva["Terminal nueva en PuertoGal (RoRo o multipropósito)"]
    floreana_fondeo["Fondeo de Floreana"]
    caraguay["Puerto de Caraguay"]
    baltra_hub["Hub logístico de Baltra"]
    baltra_canal["Muelle de Baltra en el canal de Itabaca (M6)"]
    ORIGEN["Guayaquil (origen según la opción)"]
    puertogal -->|terrestre| caraguay
    puertogal -->|terrestre| gye_terminal_nueva
    ORIGEN ==>|principal| sc_fondeo
    ORIGEN ==>|principal| sc_muelle
    sc_fondeo ==>|principal| itabaca_fondeo
    sc_muelle ==>|principal| itabaca_muelle
    sc_fondeo ==>|principal| itabaca_muelle
    sc_muelle ==>|principal| itabaca_fondeo
    itabaca_fondeo ==>|principal| ORIGEN
    itabaca_muelle ==>|principal| ORIGEN
    sc_fondeo -->|gabarra| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    itabaca_fondeo -->|gabarra| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    ORIGEN -.->|ruta3| isabela_fondeo
    isabela_fondeo -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| ORIGEN
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_fondeo ==>|principal| isabela_fondeo
    ORIGEN ==>|principal| baltra_hub
    baltra_hub ==>|principal| ORIGEN
    baltra_hub -->|feeder| sc_fondeo
    baltra_hub -->|feeder| sc_muelle
    baltra_hub -->|feeder| isabela_fondeo
    baltra_hub -->|feeder| floreana_fondeo
    isabela_fondeo ==>|principal| floreana_fondeo
    floreana_fondeo ==>|principal| ORIGEN
    ORIGEN ==>|principal| itabaca_fondeo
    ORIGEN ==>|principal| itabaca_muelle
    sc_fondeo ==>|principal| ORIGEN
    sc_muelle ==>|principal| ORIGEN
    baltra_hub -->|terrestre| baltra_canal
    baltra_canal -->|cruce_canal| itabaca_muelle
    ORIGEN -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -.->|ruta3| ORIGEN
    puertogal -->|terrestre| storeocean
    classDef nuevo fill:#fde9d9,stroke:#c0504d
    class baltra_canal,baltra_hub,gye_terminal_nueva nuevo
```

## A: Comparador: configuración actual sin inversiones

Estado: **viable**. guayaquil = G0; buque_principal = convencional; itinerario = mixto; op_sc = offshore_actual; op_sz = offshore_actual; infra_sc = ninguna; infra_sz = ninguna; hub = ninguno; ruta3 = actual_paletizada; origen_ruta3 = mismo_terminal; flota_transbordo = gabarras_actuales

```mermaid
%% A
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_fondeo["Fondeo de San Cristóbal"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    itabaca_fondeo["Fondeo del canal de Itabaca"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    floreana_fondeo["Fondeo de Floreana"]
    caraguay["Puerto de Caraguay"]
    puertogal -->|terrestre| caraguay
    caraguay ==>|principal| sc_fondeo
    sc_fondeo -->|gabarra| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    caraguay -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_fondeo ==>|principal| caraguay
    isabela_fondeo -.->|ruta3| caraguay
    sc_fondeo ==>|principal| itabaca_fondeo
    itabaca_fondeo -->|gabarra| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    caraguay ==>|principal| itabaca_fondeo
    sc_fondeo ==>|principal| caraguay
```

## A1: Comparador optimizado

Estado: **condicionado_inversion**. guayaquil = G3; buque_principal = convencional; itinerario = mixto; op_sc = offshore_optimizado; op_sz = offshore_optimizado; infra_sc = ninguna; infra_sz = ninguna; hub = ninguno; ruta3 = actual_paletizada; origen_ruta3 = mismo_terminal; flota_transbordo = gabarras_nuevas

```mermaid
%% A1
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_fondeo["Fondeo de San Cristóbal"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    itabaca_fondeo["Fondeo del canal de Itabaca"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    floreana_fondeo["Fondeo de Floreana"]
    caraguay["Puerto de Caraguay"]
    puertogal -->|terrestre| caraguay
    caraguay ==>|principal| sc_fondeo
    sc_fondeo -->|gabarra| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    caraguay -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_fondeo ==>|principal| caraguay
    isabela_fondeo -.->|ruta3| caraguay
    sc_fondeo ==>|principal| itabaca_fondeo
    itabaca_fondeo -->|gabarra| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    caraguay ==>|principal| itabaca_fondeo
    sc_fondeo ==>|principal| caraguay
```

## A2: Comparador, cota: todos los viajes a una sola isla

Estado: **viable**. guayaquil = G0; buque_principal = convencional; itinerario = punto_a_punto; op_sc = offshore_actual; op_sz = offshore_actual; infra_sc = ninguna; infra_sz = ninguna; hub = ninguno; ruta3 = actual_paletizada; origen_ruta3 = mismo_terminal; flota_transbordo = gabarras_actuales

```mermaid
%% A2
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_fondeo["Fondeo de San Cristóbal"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    itabaca_fondeo["Fondeo del canal de Itabaca"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    floreana_fondeo["Fondeo de Floreana"]
    caraguay["Puerto de Caraguay"]
    puertogal -->|terrestre| caraguay
    caraguay ==>|principal| sc_fondeo
    sc_fondeo -->|gabarra| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    caraguay -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_fondeo ==>|principal| caraguay
    isabela_fondeo -.->|ruta3| caraguay
    caraguay ==>|principal| itabaca_fondeo
    itabaca_fondeo -->|gabarra| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    sc_fondeo ==>|principal| caraguay
```

## A3: Comparador, cota: todos los viajes a las dos islas

Estado: **viable**. guayaquil = G0; buque_principal = convencional; itinerario = multiescala; op_sc = offshore_actual; op_sz = offshore_actual; infra_sc = ninguna; infra_sz = ninguna; hub = ninguno; ruta3 = actual_paletizada; origen_ruta3 = mismo_terminal; flota_transbordo = gabarras_actuales

```mermaid
%% A3
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_fondeo["Fondeo de San Cristóbal"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    itabaca_fondeo["Fondeo del canal de Itabaca"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    floreana_fondeo["Fondeo de Floreana"]
    caraguay["Puerto de Caraguay"]
    puertogal -->|terrestre| caraguay
    caraguay ==>|principal| sc_fondeo
    sc_fondeo -->|gabarra| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    sc_fondeo ==>|principal| itabaca_fondeo
    itabaca_fondeo -->|gabarra| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    caraguay -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_fondeo ==>|principal| caraguay
    isabela_fondeo -.->|ruta3| caraguay
```

## B1: Terminal multipropósito en Guayaquil con offshore optimizado

Estado: **requiere_estudio, condicionado_inversion**. guayaquil = G2; buque_principal = multiproposito; itinerario = multiescala; op_sc = offshore_optimizado; op_sz = offshore_optimizado; infra_sc = ninguna; infra_sz = ninguna; hub = ninguno; ruta3 = actual_paletizada; origen_ruta3 = mismo_terminal; flota_transbordo = gabarras_nuevas

- S05: Ubicación disponibilidad de suelo y licencia ambiental de la terminal nueva en Guayaquil

```mermaid
%% B1
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_fondeo["Fondeo de San Cristóbal"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    itabaca_fondeo["Fondeo del canal de Itabaca"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    gye_terminal_nueva["Terminal nueva en PuertoGal (RoRo o multipropósito)"]
    floreana_fondeo["Fondeo de Floreana"]
    puertogal -->|terrestre| gye_terminal_nueva
    gye_terminal_nueva ==>|principal| sc_fondeo
    sc_fondeo -->|gabarra| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    sc_fondeo ==>|principal| itabaca_fondeo
    itabaca_fondeo -->|gabarra| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    gye_terminal_nueva -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_fondeo ==>|principal| gye_terminal_nueva
    isabela_fondeo -.->|ruta3| gye_terminal_nueva
    classDef nuevo fill:#fde9d9,stroke:#c0504d
    class gye_terminal_nueva nuevo
```

## B: RoRo en Guayaquil y rampas RoRo en las islas

Estado: **requiere_estudio, condicionado_inversion**. guayaquil = G1; buque_principal = roro; itinerario = multiescala; op_sc = roro_rampa; op_sz = roro_rampa; infra_sc = rampa_roro; infra_sz = rampa_roro; hub = ninguno; ruta3 = actual_paletizada; origen_ruta3 = caraguay; flota_transbordo = gabarras_actuales

- S01: Obras marinas en San Cristóbal: batimetría (Bloque 2) y autorización DPNG / Reserva Marina
- S02: Obras marinas en Santa Cruz: ubicación batimetría y autorización DPNG / Reserva Marina
- S05: Ubicación disponibilidad de suelo y licencia ambiental de la terminal nueva en Guayaquil

```mermaid
%% B
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    gye_terminal_nueva["Terminal nueva en PuertoGal (RoRo o multipropósito)"]
    floreana_fondeo["Fondeo de Floreana"]
    caraguay["Puerto de Caraguay"]
    puertogal -->|terrestre| gye_terminal_nueva
    puertogal -->|terrestre| caraguay
    gye_terminal_nueva ==>|principal| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    sc_muelle ==>|principal| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    caraguay -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_muelle ==>|principal| gye_terminal_nueva
    isabela_fondeo -.->|ruta3| caraguay
    classDef nuevo fill:#fde9d9,stroke:#c0504d
    class gye_terminal_nueva nuevo
```

## C: Hub logístico en Baltra con distribución feeder

Estado: **requiere_estudio, condicionado_inversion**. guayaquil = G2; buque_principal = multiproposito; itinerario = multiescala; op_sc = offshore_optimizado; op_sz = cruce_desde_hub; infra_sc = ninguna; infra_sz = ninguna; hub = baltra_multiproposito; ruta3 = feeder_desde_hub; origen_ruta3 = mismo_terminal; flota_transbordo = gabarras_nuevas

- S03: Hub en Baltra (actual puerto de combustibles): viabilidad ambiental, uso del suelo (FAE), convivencia con carga peligrosa, bioseguridad y cruce del canal de Itabaca
- S05: Ubicación disponibilidad de suelo y licencia ambiental de la terminal nueva en Guayaquil

```mermaid
%% C
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_fondeo["Fondeo de San Cristóbal"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    gye_terminal_nueva["Terminal nueva en PuertoGal (RoRo o multipropósito)"]
    floreana_fondeo["Fondeo de Floreana"]
    baltra_hub["Hub logístico de Baltra"]
    baltra_canal["Muelle de Baltra en el canal de Itabaca (M6)"]
    puertogal -->|terrestre| gye_terminal_nueva
    gye_terminal_nueva ==>|principal| baltra_hub
    baltra_hub -->|feeder| sc_fondeo
    sc_fondeo -->|gabarra| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    baltra_hub -->|terrestre| baltra_canal
    baltra_canal -->|cruce_canal| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    baltra_hub -->|feeder| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    baltra_hub -->|feeder| floreana_fondeo
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    baltra_hub ==>|principal| gye_terminal_nueva
    classDef nuevo fill:#fde9d9,stroke:#c0504d
    class baltra_canal,baltra_hub,gye_terminal_nueva nuevo
```

## D: Mixta: infraestructura selectiva

Estado: **requiere_estudio, condicionado_inversion**. guayaquil = G2; buque_principal = multiproposito; itinerario = multiescala; op_sc = directo_muelle; op_sz = offshore_optimizado; infra_sc = mejora_muelle; infra_sz = ninguna; hub = ninguno; ruta3 = actual_paletizada; origen_ruta3 = mismo_terminal; flota_transbordo = gabarras_nuevas

- S01: Obras marinas en San Cristóbal: batimetría (Bloque 2) y autorización DPNG / Reserva Marina
- S05: Ubicación disponibilidad de suelo y licencia ambiental de la terminal nueva en Guayaquil

```mermaid
%% D
flowchart LR
    sc_muelle["Muelle de Puerto Baquerizo Moreno"]
    sc_desconsolidacion["Zona de desconsolidación de San Cristóbal"]
    puertogal["PuertoGal"]
    puerto_villamil["Puerto Villamil"]
    puerto_velasco_ibarra["Puerto Velasco Ibarra"]
    puerto_ayora["Zona de desconsolidación de Puerto Ayora (Santa Cruz)"]
    itabaca_muelle["Zona de descarga de Itabaca (Santa Cruz)"]
    itabaca_fondeo["Fondeo del canal de Itabaca"]
    isabela_fondeo["Fondeo de Puerto Villamil"]
    gye_terminal_nueva["Terminal nueva en PuertoGal (RoRo o multipropósito)"]
    floreana_fondeo["Fondeo de Floreana"]
    puertogal -->|terrestre| gye_terminal_nueva
    gye_terminal_nueva ==>|principal| sc_muelle
    sc_muelle -->|terrestre| sc_desconsolidacion
    sc_muelle ==>|principal| itabaca_fondeo
    itabaca_fondeo -->|gabarra| itabaca_muelle
    itabaca_muelle -->|terrestre| puerto_ayora
    gye_terminal_nueva -.->|ruta3| floreana_fondeo
    floreana_fondeo -.->|ruta3| isabela_fondeo
    isabela_fondeo -->|gabarra| puerto_villamil
    floreana_fondeo -->|gabarra| puerto_velasco_ibarra
    itabaca_fondeo ==>|principal| gye_terminal_nueva
    isabela_fondeo -.->|ruta3| gye_terminal_nueva
    classDef nuevo fill:#fde9d9,stroke:#c0504d
    class gye_terminal_nueva nuevo
```
