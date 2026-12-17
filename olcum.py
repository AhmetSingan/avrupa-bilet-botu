import base64, json, re, time, collections
from datetime import date
from avrupa import google
from avrupa.plan import Bacak
from primp import Client
cfg = json.load(open("avrupa/config.json"))
D = "2027-04-20"
ap = lambda t, x, ty=1, f2=2: bytes([t, 4+len(x), 8, ty, 0x12, len(x)]) + x.encode()
def tfs(a, b, tip=1, bas=b"\x08\x1c\x10\x02", son=b"\x40\x01\x48\x01\x70\x01\x82\x01\x0b\x08"+b"\xff"*9+b"\x01\x98\x01\x02", stop=b""):
    leg = b"\x12\x0a" + D.encode() + stop + ap(0x6a, a, tip) + ap(0x72, b, tip)
    return base64.urlsafe_b64encode(bas + b"\x1a" + bytes([len(leg)]) + leg + son).decode().rstrip("=")
ort = {"hl": "tr", "curr": "TRY", "gl": "TR"}
bot = {**google.sorgu(Bacak("SAW", "CDG", date(2027,4,20)), cfg).params(), "gl": "TR"}
V = {
 "bot": ("flights", bot),
 "bot search": ("flights/search", bot),
 "tarayici bicimi": ("flights/search", {"tfs": tfs("SAW","CDG"), **ort}),
 "tarayici flights": ("flights", {"tfs": tfs("SAW","CDG"), **ort}),
 "tfu": ("flights/search", {"tfs": tfs("SAW","CDG"), "tfu": "EgYIABAAGAA", **ort}),
 "stop0": ("flights/search", {"tfs": tfs("SAW","CDG", stop=b"\x28\x00"), **ort}),
 "ingilizce": ("flights/search", {"tfs": tfs("SAW","CDG"), "hl": "en", "curr": "TRY"}),
 "q ingilizce": ("flights", {"q": f"Flights from SAW to CDG on {D} one way", "hl": "en", "curr": "TRY"}),
 "sade": ("flights/search", {"tfs": tfs("SAW","CDG")}),
 "JFK-LAX": ("flights/search", {"tfs": tfs("JFK","LAX"), "hl": "en"}),
}
for ad, (yol, p) in V.items():
    c = collections.Counter(); url = ""
    for i in range(8):
        r = Client(impersonate="chrome_145", impersonate_os="macos", referer=True, cookie_store=True,
                   timeout=45).get("https://www.google.com/travel/" + yol, params=p)
        t = r.text; url = r.url
        try: s = f"OK {len(google.ayristir(t))}"
        except Exception as e: s = repr(e)
        m = re.search(r"<title>(.*?)</title>", t, re.S)
        c[(s[:60], (m.group(1) if m else "")[:60])] += 1
        time.sleep(1)
    print(ad, "|", p.get("tfs", p.get("q")))
    for k, n in c.most_common(): print("    ", n, k)
