"""Eslabón terrestre de la descarga: muelle → centro de desconsolidación en camión (Javi, 15/12/2026, «estilo Jeddah»).

La descarga de una escala va al ritmo del eslabón más lento de la cadena del muelle:
- el medio de descarga del sistema (gabarra en fondeo, grúas del buque en muelle, rampa RoRo), con su productividad
  del registro `ops.prod.<rol>.<nodo>.<opción>.t_per_day`;
- los camiones que llevan las unidades al centro de desconsolidación: cada camión da un ciclo = enganche en el muelle
  + ida + cambio de plataforma en el centro + vuelta, y en el muelle no se puede enganchar más de una unidad cada
  `ops.truck.hook_minutes`.

Camiones: los de hoy (`ops.truck.<isla>.count`) o, si `ops.truck.auto` = 1, los que pida la descarga para no esperar
nunca a un camión (nunca menos que hoy). La carga que se queda en el puerto para un feeder (hub insular) no va en camión.
Horas de trabajo: las del nodo (`ops.work_hours.<nodo>.hours_per_day`) o, si faltan, las de la descarga de hoy en la
isla. Todos los parámetros vienen del registro; lo que falte queda en NaN y la productividad no se toca.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from gls.config.registry import Registry

NAN = float("nan")
AUTO_ID = "ops.truck.auto"
HOOK_ID, DROP_ID, UNIT_ID = "ops.truck.hook_minutes", "ops.truck.drop_minutes", "net.unit.t_per_container"
NODE_ISLAND = {"sc_fondeo": "san_cristobal", "sc_muelle": "san_cristobal",
               "itabaca_fondeo": "santa_cruz", "itabaca_muelle": "santa_cruz"}
ROAD = {"santa_cruz": "itabaca_puerto_ayora", "san_cristobal": "sc_muelle_desconsolidacion"}
WORK_NODE = {"santa_cruz": "itabaca_fondeo", "san_cristobal": "sc_fondeo"}     # horas de la descarga de hoy
SPEED_ROAD = "itabaca_puerto_ayora"                                          # velocidad media de referencia
BINDING = {"equipo": "Medio de descarga", "camiones": "Camiones", "enganche": "Enganche en el muelle"}


@dataclass
class Landside:
    island: str
    node: str
    equip_t_per_day: float      # ritmo del medio de descarga (registro)
    hours: float                # horas de trabajo al día de la descarga
    road_share: float           # fracción de la carga de la escala que sale en camión
    every_min: float            # minutos entre unidades que salen del costado del buque (al ritmo del equipo)
    trip_min: float
    cycle_min: float
    trucks_today: float
    trucks_needed: float        # para que la descarga no espere nunca a un camión
    trucks: float               # los que trabajan en el escenario
    truck_t_per_day: float      # lo que evacuan esos camiones, en t/día de la escala (incluida la carga del feeder)
    t_per_day: float            # ritmo efectivo = mín(equipo, camiones)
    binding: str                # clave de BINDING

    @property
    def binding_label(self) -> str:
        return BINDING.get(self.binding, "")


def _g(reg: Registry, pid: str) -> float:
    if pid in reg and reg.param(pid).base is not None:
        try:
            return float(reg.param(pid).base)
        except (TypeError, ValueError):
            return NAN
    return NAN


def assess(reg: Registry, node: str, islands: list[str], equip_t_per_day: float, annual_t: dict | None = None,
           role: str = "principal") -> Landside | None:
    """Cadena muelle → centro de una escala. None si el nodo no tiene tramo en camión."""
    isl = NODE_ISLAND.get(node)
    if role != "principal" or isl is None or isl not in islands:
        return None
    g = lambda pid: _g(reg, pid)
    hook, drop, t_unit = g(HOOK_ID), g(DROP_ID), g(UNIT_ID)
    trip = g(f"ops.road.{ROAD[isl]}.trip_minutes")
    if trip != trip:
        trip = g(f"ops.road.{ROAD[isl]}.km") * g(f"ops.road.{SPEED_ROAD}.trip_minutes") / g(f"ops.road.{SPEED_ROAD}.km")
    wh = g(f"ops.work_hours.{node}.hours_per_day")
    wh = wh if wh == wh else g(f"ops.work_hours.{WORK_NODE[isl]}.hours_per_day")
    at = annual_t or {}
    tot = sum(at.get(i, NAN) for i in islands)
    share = at.get(isl, NAN) / tot if len(islands) > 1 and tot == tot and tot > 0 else 1.0
    cycle = hook + trip + drop + trip
    units_h = equip_t_per_day * share / t_unit / wh                       # unidades/h que salen en camión
    every = 60 / units_h if units_h == units_h and units_h > 0 else NAN
    needed = math.ceil(cycle / max(every, hook) - 1e-9) if every == every and cycle == cycle else NAN
    today = g(f"ops.truck.{isl}.count")
    auto = g(AUTO_ID) == 1
    n = max(today, needed) if auto and needed == needed else today
    cap_units_h = min(n * 60 / cycle, 60 / hook) if n == n and cycle == cycle else NAN
    truck_t = cap_units_h * t_unit * wh / share if cap_units_h == cap_units_h else NAN
    if truck_t != truck_t or equip_t_per_day != equip_t_per_day:
        eff, bind = equip_t_per_day, "equipo"
    elif truck_t < equip_t_per_day - 1e-6:
        eff = truck_t
        bind = "enganche" if n * 60 / cycle >= 60 / hook - 1e-9 else "camiones"
    else:
        eff, bind = equip_t_per_day, "equipo"
    return Landside(island=isl, node=node, equip_t_per_day=equip_t_per_day, hours=wh, road_share=share, every_min=every,
                    trip_min=trip, cycle_min=cycle, trucks_today=today, trucks_needed=needed, trucks=n,
                    truck_t_per_day=truck_t, t_per_day=eff, binding=bind)


def apply(reg: Registry, stops: list, annual_t: dict | None, role: str) -> None:
    """Pone en cada escala con tramo en camión el ritmo efectivo (mín. de equipo y camiones) y guarda el detalle."""
    for s in stops:
        equip = s.landside.equip_t_per_day if getattr(s, "landside", None) is not None else s.prod_t_per_day   # idempotente
        ls = assess(reg, s.node, s.islands, equip, annual_t, role) if s.islands else None
        if ls is not None:
            s.landside = ls
            s.prod_t_per_day = ls.t_per_day
