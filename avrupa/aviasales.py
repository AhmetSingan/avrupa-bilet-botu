"""Travelpayouts (Aviasales) veri servisi: son aramalarda görülen tek yön fiyatlar.

Canlı fiyat değildir; servis kullanıcı aramalarını birkaç gün saklar. Az aranan
günler boş gelir. Fiyat bir yolcu içindir, depoya koltuk sayısıyla çarpılıp yazılır.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from .google import Ucus
from .plan import Bacak, kisi_basi

log = logging.getLogger("avrupa")
ADRES = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
SEHIR = {"AMS": "AMS", "BRU": "BRU", "CRL": "BRU", "CDG": "PAR", "ORY": "PAR"}
HAVAYOLU = {"PC": "Pegasus", "VF": "AJet", "TK": "Turkish Airlines", "TO": "Transavia",
            "HV": "Transavia", "KL": "KLM", "AF": "Air France", "SN": "Brussels Airlines"}


def ayristir(kayit: dict, cfg: dict) -> tuple[Bacak, Ucus]:
    kalkis = datetime.fromisoformat(kayit["departure_at"])
    nereye = kayit["destination_airport"]
    dilim = "Europe/Istanbul" if nereye in cfg["kalkis"] else "Europe/Paris"
    sure = kayit.get("duration_to") or kayit.get("duration") or 0
    varis = (kalkis + timedelta(minutes=sure)).astimezone(ZoneInfo(dilim))
    kod = kayit["airline"]
    return (Bacak(kayit["origin_airport"], nereye, kalkis.date()),
            Ucus(int(kayit["price"]) * cfg["koltuk"], HAVAYOLU.get(kod, kod),
                 int(kayit.get("transfers") or 0), f"{kalkis:%H:%M}", f"{varis:%H:%M}"))


def getir(cfg: dict, bacaklar: list[Bacak], token: str, al=requests.get) -> dict[Bacak, Ucus]:
    """İstenen bacaklardan serviste fiyatı olanlar; her biri için bagajlı en ucuzu."""
    ev, istenen = cfg["kalkis"], set(bacaklar)
    # "IST" bu serviste İstanbul şehridir; Sabiha'yı da kapsar.
    sorgular = sorted({
        ("IST", SEHIR[b.nereye], f"{b.gun:%Y-%m}") if b.nereden in ev
        else (SEHIR[b.nereden], "IST", f"{b.gun:%Y-%m}") for b in istenen})
    sonuc: dict[Bacak, Ucus] = {}
    for nereden, nereye, ay in sorgular:
        try:
            r = al(ADRES, headers={"X-Access-Token": token}, timeout=40, params={
                "origin": nereden, "destination": nereye, "departure_at": ay,
                "one_way": "true", "direct": "true", "unique": "false",
                "sorting": "price", "currency": "try", "market": "tr", "limit": 1000})
            r.raise_for_status()
            kayitlar = r.json().get("data") or []
        except (requests.RequestException, ValueError) as exc:
            log.error("Aviasales %s-%s %s: %s", nereden, nereye, ay, type(exc).__name__)
            continue
        for k in kayitlar:
            try:
                b, u = ayristir(k, cfg)
            except (KeyError, TypeError, ValueError):
                continue
            if b not in istenen or u.aktarma > cfg["max_aktarma"]:
                continue
            eski = sonuc.get(b)
            if eski is None or (kisi_basi(cfg, u.tl, u.havayolu)
                                < kisi_basi(cfg, eski.tl, eski.havayolu)):
                sonuc[b] = u
    log.info("Aviasales: %d uçuş gününün %d tanesinde fiyat var.", len(istenen), len(sonuc))
    return sonuc
