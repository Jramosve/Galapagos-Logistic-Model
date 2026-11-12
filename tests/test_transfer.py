"""Transfer sheet: la fórmula de la pestaña Montecarlo reproduce el modelo."""
import openpyxl

import gls.transfer as tr


def test_transfer_sheet(tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "PROJECT_ROOT", tmp_path)
    out, blocks = tr.build("000000")
    assert out.exists() and all(b["err"] < 1e-5 for b in blocks)
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames == ["Cover", "Results", "Inputs", "Montecarlo"]
    mc = wb["Montecarlo"]
    assert mc.max_row == 8 + sum(b["sc"].simulation.n_sims for b in blocks)
    assert wb["Results"]["F10"].value.startswith("=_xlfn.PERCENTILE.INC(Montecarlo!")
