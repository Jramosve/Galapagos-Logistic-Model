"""Checks 1–3 de la spec v0.2: contratos, índice de simulación y percentiles solo en B7."""
from __future__ import annotations

import ast
from pathlib import Path

from gls.contracts import CubeBundle

from .base import CheckResult, Status, from_issues, ok

SRC = Path(__file__).resolve().parents[1]
BLOCKS = ("demand", "network", "operations", "costs", "finance", "environment", "evaluation")
PCT_FUNCS = frozenset({"percentile", "nanpercentile", "quantile", "nanquantile"})


def check_contracts(run) -> CheckResult:
    """Check 1: cumplimiento del contrato en cada interfaz."""
    return from_issues("1.contratos_interfaces", run.interface_issues,
                       ok_message="Todas las interfaces cumplen su contrato")


def check_sim_index(run) -> CheckResult:
    """Check 2: todas las salidas por simulación comparten el mismo índice `sim`."""
    ref = list(range(run.n_sims))
    issues = []
    bundles = [("B1", run.demand)] + [(f"{b}[{a}]", x) for b, d in
               (("B3", run.ops), ("B5", run.fin), ("B6", run.env)) for a, x in d.items()]
    for where, bundle in bundles:
        for name, cube in bundle.cubes().items():
            if "sim" not in cube.dims:
                issues.append(f"{where}.{name}: sin dimensión sim")
            elif cube.coords["sim"] != ref:
                issues.append(f"{where}.{name}: índice sim distinto ({cube.n_sims} frente a {run.n_sims})")
    for a, cf in run.costs.items():
        if len(cf.df) and not set(cf.df["sim"]).issubset(ref):
            issues.append(f"B4[{a}]: simulaciones fuera del índice común")
    return from_issues("2.indice_simulacion", issues, ok_message=f"Índice común de {run.n_sims} simulaciones")


def _imports(tree) -> set[str]:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            out.add(node.module)
    return out


def check_block_isolation(src: Path = SRC) -> CheckResult:
    """Regla 1 del orquestador: ningún bloque importa otro bloque."""
    issues = []
    for b in BLOCKS:
        for f in (src / b).rglob("*.py"):
            for mod in _imports(ast.parse(f.read_text(encoding="utf-8"))):
                parts = mod.split(".")
                if len(parts) >= 2 and parts[0] == "gls" and parts[1] in BLOCKS and parts[1] != b:
                    issues.append(f"{f.relative_to(src)} importa {mod}")
    return from_issues("1b.aislamiento_bloques", issues, ok_message="Ningún bloque importa otro")


class _PctCalls(ast.NodeVisitor):
    def __init__(self):
        self.stack, self.calls = [], []

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
        if name in PCT_FUNCS:
            self.calls.append((self.stack[0] if self.stack else "<módulo>", name, node.lineno))
        self.generic_visit(node)


def check_percentiles_only_in_b7(src: Path = SRC, allowed_sizing: frozenset[str] | None = None) -> CheckResult:
    """Check 3: percentiles solo en B7, salvo las funciones de dimensionamiento declaradas en el orquestador."""
    if allowed_sizing is None:
        from gls.orchestrator import SIZING_FUNCTIONS as allowed_sizing
    issues, declared = [], set()
    for f in sorted(src.rglob("*.py")):
        rel = f.relative_to(src)
        if rel.parts[0] in ("evaluation", "checks"):
            continue
        v = _PctCalls()
        v.visit(ast.parse(f.read_text(encoding="utf-8")))
        for owner, name, line in v.calls:
            if rel.as_posix() == "orchestrator.py" and owner in allowed_sizing:
                declared.add(f"{rel}:{owner}")
            else:
                issues.append(f"{rel}:{owner} línea {line} llama a {name}")
    if issues:
        return CheckResult("3.percentiles_solo_B7", Status.FAIL, "Percentiles fuera de B7", issues)
    msg = "Solo en B7" + (f"; excepción declarada: {', '.join(sorted(declared))}" if declared else "")
    return ok("3.percentiles_solo_B7", msg)


def run(run_result) -> list[CheckResult]:
    return [check_contracts(run_result), check_block_isolation(), check_sim_index(run_result),
            check_percentiles_only_in_b7()]
