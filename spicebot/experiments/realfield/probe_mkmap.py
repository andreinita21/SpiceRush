# ruff: noqa  (probe kept from the analysis session; run with python3 -I, see docs/apex/realfield.md)
import csv, json, sys
from pathlib import Path
src, name, title, note, out = sys.argv[1:6]
db = Path(src) / "db"
rows = lambda f: list(csv.DictReader(open(db / f, encoding="utf-8")))
members = {}
for r in rows("zone_stores.csv"):
    members.setdefault(int(r["ZONE_ID"]), []).append(int(r["STORE_ID"]))
zones = [{"id": int(z["ID"]), "name": z["NAME"], "population": int(z["POPULATION"]), "stores": sorted(members.get(int(z["ID"]), []))}
         for z in sorted(rows("zones.csv"), key=lambda z: int(z["ID"]))]
stores = [{"id": int(s["ID"]), "name": s["NAME"], "capacity": int(s["SHELF_CAPACITY"])} for s in sorted(rows("stores.csv"), key=lambda s: int(s["ID"]))]
sups = [{"id": int(s["ID"]), "name": s["NAME"], "price": int(s["PRICE_PER_UNIT"]), "capacity": int(s["CAPACITY_PER_TICK"])}
        for s in sorted(rows("suppliers.csv"), key=lambda s: int(s["ID"]))]
data = {"name": title, "source": note, "zones": zones, "stores": stores, "suppliers": sups}
text = json.dumps(data, indent=1, ensure_ascii=False)
Path(out).write_text(text + "\n", encoding="utf-8")
two = sum(1 for s in stores if sum(s["id"] in z["stores"] for z in zones) == 2)
print(name, len(zones), "zones", len(stores), "stores (", two, "in two zones)", len(sups), "suppliers; population", sum(z["population"] for z in zones),
      "; supplier prices", [s["price"] for s in sups], "capacity", sum(s["capacity"] for s in sups))
