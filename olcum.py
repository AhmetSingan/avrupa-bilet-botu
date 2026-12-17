import json, os, requests
H = {"X-Access-Token": os.environ["TRAVELPAYOUTS_TOKEN"].strip()}
U = "https://api.travelpayouts.com/aviasales/v3/"
son = {}
def al(ad, yol, **p):
    r = requests.get(U + yol, headers=H, params={"currency": "try", "market": "tr", **p}, timeout=40)
    try: d = r.json()
    except ValueError: d = {"metin": r.text[:200]}
    v = d.get("data") or []
    kay = list(v.values()) if isinstance(v, dict) else v
    for k in kay: k.pop("link", None)
    print(ad, r.status_code, len(kay), d.get("error") or "")
    son[ad] = kay
for s in ("AMS", "BRU", "PAR"):
    for a, b in (("IST", s), (s, "IST")):
        for ay in ("2027-04", "2027-05", "2027-06", "2027-07"):
            for dr in ("true", "false"):
                al(f"pfd {a}-{b} {ay} {dr}", "prices_for_dates", origin=a, destination=b, departure_at=ay,
                   one_way="true", direct=dr, unique="false", sorting="price", limit=1000)
            al(f"grup {a}-{b} {ay}", "grouped_prices", origin=a, destination=b, departure_at=ay,
               group_by="departure_at", direct="true")
al("kontrol", "prices_for_dates", origin="IST", destination="AMS", departure_at="2027-01", one_way="true",
   direct="true", unique="false", sorting="price", limit=1000)
json.dump(son, open("veri.json", "w"), ensure_ascii=False)
