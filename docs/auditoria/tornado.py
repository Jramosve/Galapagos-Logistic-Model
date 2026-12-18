"""Auditoría 16/12/2026. Tornado de un factor cada vez (parámetros con valor fijo). Salida: outputs/auditoria/tornado_2045.csv
Uso: PYTHONPATH=app:src python docs/auditoria/tornado.py"""
import sys; sys.argv=['x']; exec(open(__import__('pathlib').Path(__file__).with_name('base_run.py')).read().split('if __name__')[0])
import json, itertools
ALTS = ['1-MP','2-MP','3-MP','4-MP']
P = [  # (nombre, {id: (low, high)})
 ("Frecuencia de salida (13 d → 7 / 18)", {"ops.contour.max_headway_days": (7, 18)}),
 ("Margen sobre coste e2e (35 % → 30 / 40)", {"cost.maritime.margin": (0.30, 0.40)}),
 ("Precio del combustible (700 → 500 / 1.000 USD/t)", {"cost.opex.OX034": (500, 1000), "cost.opex.OX035": (500, 1000)}),
 ("Consumo en navegación (7,5 → 5 / 10 t/d)", {"ops.fuel.sea_t_per_day": (5, 10)}),
 ("Consumo en puerto (2 → 1 / 3 t/d)", {"ops.fuel.port_t_per_day": (1, 3)}),
 ("Velocidad de los buques (10 → 8 / 12 kn)", {"net.vessel.multiproposito.speed_kn": (8, 12), "net.vessel.ruta3.speed_kn": (8, 12), "net.vessel.roro.speed_kn": (8, 12), "net.vessel.lolo.speed_kn": (8, 12)}),
 ("Muelle nuevo (70.000 → 65.000 / 140.000 USD/m)", {"cost.capex.CX017": (65000, 140000)}),
 ("Recargo insular (40 % → 30 / 50 %)", {"cost.capex.CX072": (0.30, 0.50)}),
 ("Contingencias (20 % → 10 / 50 %)", {"cost.capex.CX076": (0.10, 0.50)}),
 ("Gabarras (1 → 0,5 / 1,5 M USD/año)", {"cost.opex.OX036": (5e5, 1.5e6)}),
 ("Residuos: ratio de retorno (0,10 → 0,05 / 0,15)", {"cost.ratio.waste_t_per_t_in": (0.05, 0.15)}),
 ("Exportación de residuos (150 → 100 / 200 USD/t)", {"cost.opex.OX065": (100, 200)}),
 ("Salario base (781 → 625 / 940 USD/mes)", {"cost.wage.base_gye": (625, 940)}),
 ("Ventana de recepción (7 → 5 / 10 d)", {"ops.recv.window_days": (5, 10)}),
 ("Descarga en muelle directo (1.325 → 930 / 1.720 t/d)", {"ops.prod.principal.sc_muelle.directo_muelle.t_per_day": (930, 1720), "ops.prod.principal.itabaca_muelle.directo_muelle.t_per_day": (930, 1720)}),
 ("Productividad del hub de Baltra (1.656 → 1.160 / 2.150 t/d)", {"ops.prod.principal.baltra_hub.baltra_multiproposito.t_per_day": (1160, 2150), "ops.loadprod.feeder.baltra_hub.baltra_multiproposito.t_per_day": (1160, 2150)}),
 ("Factor de carga máx. de diseño (0,85 → 0,75 / 0,95)", {"ops.design.max_load_factor": (0.75, 0.95)}),
 ("Cruce del canal de Itabaca (capacidad 800 → 560 / 1.040 t/d)", {"ops.crossing.itabaca.capacity_t_day": (560, 1040)}),
]
def summ(k):
    c=k["costs"]; return dict(opex=c["opex"]/1e6, capex=c["capex"]/1e6, usdt=c["opex_per_t"], e2e=k["e2e_mean"], dem=k["demand_p50"],
        fleet=sum(k["fleet"].values()) if k["fleet"] else np.nan)
res=[]
for a in ALTS:
    res.append(dict(param="BASE", side="base", alt=a, **summ(run(a))))
for sc in ["restringido","high_case"]:
    for a in ALTS:
        res.append(dict(param="Escenario de demanda (Restringido / High case)", side="low" if sc=="restringido" else "high", alt=a, **summ(run(a, sc=sc))))
for name, ids in P:
    for side, j in (("low",0),("high",1)):
        t={i:float(v[j]) for i,v in ids.items()}
        for a in ALTS:
            try: res.append(dict(param=name, side=side, alt=a, **summ(run(a, t))))
            except Exception as e: print("ERR", name, side, a, repr(e)[:200], flush=True)
    print("ok", name, flush=True)
pd.DataFrame(res).to_csv(OUT / "tornado_2045.csv", index=False)
