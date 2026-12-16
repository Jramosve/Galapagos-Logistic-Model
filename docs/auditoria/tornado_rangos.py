"""Auditoría 16/12/2026. Tornado de los costes que tienen rango (triangular): fija low = high = valor para que el cambio no quede diluido en la media de la triangular. Salida: outputs/auditoria/tornado2_2045.csv
Uso: PYTHONPATH=app:src python docs/auditoria/tornado_rangos.py"""
import sys; sys.argv=['x']; exec(open(__import__('pathlib').Path(__file__).with_name('base_run.py')).read().split('if __name__')[0])
import dataclasses
from gls.config.registry import Registry
_orig = lib.registry_with
FIX = set()
def rw(base, extra):
    r = _orig(base, extra)
    ps = [p.model_copy(update=dict(low=None, high=None, distribution="fixed")) if p.id in FIX else p for p in r.params]
    return Registry(ps, r.path, r.columns)
lib.registry_with = rw
ALTS=['1-MP','2-MP','3-MP','4-MP']
P=[("Margen sobre coste e2e (30 / 40 %)", {"cost.maritime.margin": (0.30, 0.40)}),
   ("Precio del combustible (500 / 1.000 USD/t)", {"cost.opex.OX034": (500, 1000), "cost.opex.OX035": (500, 1000)}),
   ("Muelle nuevo (65.000 / 140.000 USD/m)", {"cost.capex.CX017": (65000, 140000)}),
   ("Recargo insular (30 / 50 %)", {"cost.capex.CX072": (0.30, 0.50)}),
   ("Contingencias (10 / 50 %)", {"cost.capex.CX076": (0.10, 0.50)})]
res=[]
for name, ids in P:
    FIX.clear(); FIX.update(ids)
    for side,j in (("low",0),("high",1)):
        t={i:float(v[j]) for i,v in ids.items()}
        for a in ALTS:
            k=run(a,t); c=k["costs"]
            res.append(dict(param=name, side=side, alt=a, usdt=c["opex_per_t"], capex=c["capex"]/1e6, opex=c["opex"]/1e6))
    print("ok",name,flush=True)
d=pd.DataFrame(res); d.to_csv(OUT / "tornado2_2045.csv",index=False)
print(d.pivot_table(index=['param','side'],columns='alt',values=['usdt','capex']).round(1).to_string())
