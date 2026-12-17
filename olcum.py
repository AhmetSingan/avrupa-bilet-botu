import collections, json, os, requests, time
H = {"X-Access-Token": os.environ["TRAVELPAYOUTS_TOKEN"].strip()}
U = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
son = []
say = collections.Counter()
for m in ("tr", "ru", "us", "gb", "de", "fr", "nl", "be", "kz", "ua", "es", "it"):
    for s in ("AMS", "BRU", "PAR"):
        ciftler = [("IST", s), (s, "IST")]
        if m in ("tr", "ru"): ciftler += [("SAW", s), (s, "SAW")]
        for a, b in ciftler:
            for ay in ("2027-04", "2027-05", "2027-06", "2027-07"):
                r = requests.get(U, headers=H, timeout=40, params=dict(currency="try", market=m, origin=a,
                    destination=b, departure_at=ay, one_way="true", direct="true", unique="false", sorting="price", limit=1000))
                try: v = r.json().get("data") or []
                except ValueError: v = []
                if r.status_code != 200: print(m, a, b, ay, r.status_code, r.text[:100])
                for k in v:
                    k.pop("link", None); k["market"] = m; k["sorgu"] = f"{a}-{b}"; son.append(k)
                say[m, a, b] += len(v); time.sleep(.12)
for k, n in say.items(): print(*k, n)
json.dump(son, open("veri.json", "w"), ensure_ascii=False)
