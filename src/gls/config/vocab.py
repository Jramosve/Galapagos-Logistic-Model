"""Vocabularios controlados. No son parámetros (no tienen valor ni fuente):
definen qué etiquetas son válidas. Los valores viven en input_registry.csv."""

MODULES = frozenset({"demand", "network", "operations", "costs", "finance", "environment", "checks"})

# Prefijo de id por módulo. `gov.` (gobierno de percentiles) en finance y operations.
ID_PREFIXES = {
    "demand": ("dem.",),
    "network": ("net.",),
    "operations": ("ops.", "gov."),
    "costs": ("cost.",),
    "finance": ("fin.", "gov."),
    "environment": ("env.",),
    "checks": ("chk.",),
}

STATUSES = frozenset({"verificado", "estimado", "supuesto"})
EDITABLE_BY = frozenset({"cliente", "ALG"})
CAPEX_METHODS = frozenset({"paramétrico", "fijo", "na"})

DISTRIBUTIONS = frozenset({"fixed", "triangular", "normal", "lognormal", "empirical"})
DISTRIBUTIONS_NEED_RANGE = frozenset({"triangular", "normal", "lognormal"})

UNITS = frozenset({
    "persons", "t/m2", "visitors/year", "nights/year", "nights/visitor", "t/year", "t/month", "m3/year", "t/m3",
    "containers/month", "fraction", "ratio", "days", "hours", "year", "years", "count", "events/year",
    "percentile", "months", "nm", "m", "knots", "USD", "USD/t", "USD/year", "1/year",
    "t/call", "calls/year", "t/day", "t/h", "t/trip", "TEU/trip", "t/TEU", "containers/trip", "km", "minutes", "m2", "USD/TEU",
    # B4 costes unitarios y equipos
    "USD/m", "USD/m2", "USD/m3", "USD/unit", "USD/lane", "USD/call", "USD/inspection", "USD/l", "USD/m-LOA/day",
    "USD/FTE/month", "USD/post/month", "USD/crew/month", "USD/trip", "moves/h", "h/year", "t/move", "moves/unit", "l/t",
    "trips/t", "USD/vessel", "USD/month",
})

ISLANDS = frozenset({"all", "guayaquil", "santa_cruz", "san_cristobal", "isabela", "floreana"})
DESTINATION_ISLANDS = ("santa_cruz", "san_cristobal", "isabela", "floreana")

# Alternativas de inversión (ALG 11/12/2026): 1 operativa actual, 2 hub en Baltra, 3 mejora en Puertogal,
# 4 Puertogal + adecuación de muelles, 5 Baltra + Puertogal, 6 Puertogal + muelles + transbordo interislas en San Cristóbal. Cada una se combina con un tipo de buque (VESSEL_TYPES) en alternatives.csv.
ALTERNATIVES = ("1", "2", "3", "4", "5", "6")
VESSEL_TYPES = ("multiproposito", "roro", "lolo")
DIRECTIONS = ("in", "out")
VISITOR_SEGMENTS = ("land", "onboard", "friends")

# Ids con `.share.` forman grupos que deben sumar 1.
SHARE_TOKEN = ".share."
