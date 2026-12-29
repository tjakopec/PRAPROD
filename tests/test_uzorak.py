import csv, os
def test_uzorak_100():
    put = os.path.join(os.path.dirname(__file__), "..", "uzorak", "uzorak-100.csv")
    with open(put, encoding="utf-8") as f:
        redovi = list(csv.DictReader(f))
    assert len(redovi) == 100
    assert len({r["domena"] for r in redovi}) == 100
    assert all(r["domena"].endswith(".hr") for r in redovi)
    assert len({r["kategorija"] for r in redovi}) == 10
