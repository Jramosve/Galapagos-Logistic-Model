"""B1 Demanda."""
from .block import run
from .population import (
    equivalent_population, intensity_by_driver, intensity_per_equivalent_resident, residents_by_island,
)

__all__ = ["run", "equivalent_population", "intensity_by_driver", "intensity_per_equivalent_resident",
           "residents_by_island"]
