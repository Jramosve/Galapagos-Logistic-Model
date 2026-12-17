from gls.config.sources import cost_structure as cs


def test_cost_structure_is_valid():
    assert cs.validate() == []


def test_opex_has_three_legs_and_five_items():
    ox = cs.load()["opex"]
    assert {"continente", "maritimo", "islas"} <= set(ox["tramo"])
    for leg in ("continente", "maritimo", "islas"):
        assert set(ox.loc[(ox["tramo"] == leg) & (ox["bloque"] == "COGS"), "partida"]) == set(cs.OPEX_PARTIDAS[:4])


def test_template(tmp_path):
    import openpyxl
    wb = openpyxl.load_workbook(cs.template(tmp_path / "b4.xlsx"))
    assert {"Instrucciones", "CapEx", "OpEx", "Emplazamientos"} <= set(wb.sheetnames)


def test_no_fleet_capex_and_margin_on_own_services():
    t = cs.load()
    assert "Flota" not in set(t["capex"]["categoria"])
    ox = t["opex"]
    m = ox[ox["bloque"] == "Margen"]
    assert list(m["tramo"]) == ["general"]
    # margen solo sobre servicios propios (Javi 17/12/2026): ni subcontratas, ni Estado, ni ABG, ni transferencias
    sin = set(ox.loc[ox["margen"] == "0", "id"])
    assert {"OX063", "OX064", "OX065", "OX066", "OX081", "OX017", "OX018"} <= sin
    assert {"OX026", "OX034", "OX035", "OX030", "OX001"} <= set(ox.loc[ox["margen"] == "1", "id"])
    assert not any(s in ("isa", "flo") for v in t["capex"]["sitios"] for s in v.split(";"))
