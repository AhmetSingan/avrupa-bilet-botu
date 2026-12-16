import json, re, sys, time
from datetime import date
sys.path.insert(0, "/tmp"); 
from avrupa import google
from avrupa.plan import Bacak
from primp import Client
cfg = json.load(open("avrupa/config.json"))
import base64
def tip(a,b,d):
    ap=lambda t,x: bytes([t,7,8,1,0x12,3])+x.encode()
    leg=b'\x12\x0a'+d.encode()+b'\x28\x00'+ap(0x6a,a)+ap(0x72,b)
    m=b'\x08\x1c\x10\x02\x1a'+bytes([len(leg)])+leg+b'\x40\x01'*3+b'\x48\x01\x98\x01\x02'
    return base64.urlsafe_b64encode(m).decode().rstrip("=")
def bak(ad, yol, p):
    for i in range(5):
        r = Client(impersonate="chrome_145", impersonate_os="macos", referer=True,
                   cookie_store=True, timeout=45).get("https://www.google.com/travel/"+yol, params=p)
        t = r.text
        m = re.search(r'<script[^>]*class="ds:1"[^>]*>(.*?)</script>', t, re.S)
        s = m.group(1) if m else ""
        try: f = google.ayristir(t); sonuc = f"{len(f)} ucus, min {min(x.tl for x in f)}"
        except Exception as e: sonuc = repr(e)
        print(ad, i, r.status_code, len(t), "ds:", re.findall(r'class="(ds:\d+)"', t), sonuc)
        if m: print("   ", s[:300].replace("\n"," "), "...", s[-120:].replace("\n"," "))
        time.sleep(1)
ort = {"hl":"tr","curr":"TRY","gl":"TR"}
for a,b,d in [("SAW","CDG",date(2027,4,20)),("IST","CDG",date(2027,4,20))]:
    bak(f"{a}-{b} bot", "flights", {**google.sorgu(Bacak(a,b,d),cfg).params(),"gl":"TR"})
    bak(f"{a}-{b} tipli", "flights/search", {"tfs":tip(a,b,d.isoformat()),**ort})
bak("q", "flights", {"q":"Flights to CDG from SAW on 2027-04-20 oneway",**ort})
