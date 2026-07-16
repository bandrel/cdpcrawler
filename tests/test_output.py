from cdpcrawler.models import InventoryItem, Neighbor, ScanError
from cdpcrawler.output import _sanitize, write_csv, write_json, write_xlsx


def test_sanitize_prefixes_formula_triggers():
    assert _sanitize("=cmd|'/c calc'!A1") == "'=cmd|'/c calc'!A1"
    assert _sanitize("+SUM(A1)") == "'+SUM(A1)"
    assert _sanitize("-2+3") == "'-2+3"
    assert _sanitize("@SUM(A1)") == "'@SUM(A1)"


def test_sanitize_leaves_safe_strings():
    assert _sanitize("switch01") == "switch01"
    assert _sanitize("10.0.0.1") == "10.0.0.1"


def test_write_xlsx_roundtrip(tmp_path):
    import openpyxl

    path = tmp_path / "out.xlsx"
    write_xlsx(
        path,
        neighbors=[("switch01", "10.0.0.1", Neighbor("switch02", "10.0.0.2", "WS-C2960X"))],
        inventory=[InventoryItem("switch01", "WS-C2960X", "SN123")],
        errors=[ScanError("10.0.0.9", "Timeout", "SSH")],
    )
    wb = openpyxl.load_workbook(path)
    assert set(wb.sheetnames) == {"Inventory", "Neighbors", "Errors"}
    rows = list(wb["Neighbors"].iter_rows(values_only=True))
    assert rows[1] == ("switch01", "10.0.0.1", "switch02", "10.0.0.2", "WS-C2960X")


def test_write_xlsx_formula_injection_neutralized(tmp_path):
    import openpyxl

    path = tmp_path / "out.xlsx"
    evil = Neighbor("=cmd|'/c calc'!A1", "10.0.0.2", "M")
    write_xlsx(path, neighbors=[("h", "1.1.1.1", evil)], inventory=[], errors=[])
    wb = openpyxl.load_workbook(path)
    row = list(wb["Neighbors"].iter_rows(values_only=True))[1]
    assert row[2].startswith("'=")


def test_write_csv(tmp_path):
    path = tmp_path / "out.csv"
    write_csv(path, neighbors=[("h", "1.1.1.1", Neighbor("n", "2.2.2.2", "M"))])
    content = path.read_text()
    assert "h,1.1.1.1,n,2.2.2.2,M" in content


def test_write_json(tmp_path):
    import json

    path = tmp_path / "out.json"
    write_json(
        path,
        neighbors=[("h", "1.1.1.1", Neighbor("n", "2.2.2.2", "M"))],
        inventory=[InventoryItem("h", "PID", "SN")],
        errors=[],
    )
    data = json.loads(path.read_text())
    assert data["neighbors"][0]["neighbor_ip"] == "2.2.2.2"
    assert data["inventory"][0]["pid"] == "PID"
