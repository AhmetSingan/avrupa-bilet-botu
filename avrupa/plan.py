"""Tek yön bacakların üretimi ve gidiş + dönüş olarak eşleştirilmesi.

Düşük maliyetli havayollarında gidiş-dönüş fiyatı iki tek yönün toplamıdır.
Bu yüzden şehir × tarih × süre kombinasyonlarını tek tek sormak yerine her yön
ayrı taranır, bütün eşleşmeler burada hesaplanır.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from itertools import permutations


@dataclass(frozen=True)
class Bacak:
    nereden: str
    nereye: str
    gun: date

    @property
    def anahtar(self) -> str:
        return f"{self.nereden}-{self.nereye}|{self.gun.isoformat()}"


@dataclass(frozen=True)
class Fiyat:
    bacak: Bacak
    tl: int
    havayolu: str
    kalkis: str
    varis: str
    bakildi: str


def kisi_basi(cfg: dict, tl: int, havayolu: str) -> int:
    """Google'ın bütün koltuklar için verdiği fiyat → kişi başı, 20 kg bagajlı."""
    bagaj = cfg["bagaj_tl"]
    fark = max((v for k, v in bagaj.items() if k in havayolu), default=bagaj["diger"])
    return round(tl / cfg["koltuk"]) + fark


@dataclass(frozen=True)
class Secenek:
    """Bütün tutarlar kişi başıdır."""

    gidis: Fiyat
    donus: Fiyat
    gidis_tl: int
    donus_tl: int
    kara_tl: int
    rota: tuple[str, ...]

    @property
    def ucak_tl(self) -> int:
        return self.gidis_tl + self.donus_tl

    @property
    def toplam(self) -> int:
        return self.ucak_tl + self.kara_tl

    @property
    def gece(self) -> int:
        return (self.donus.bacak.gun - self.gidis.bacak.gun).days


def bacaklar(cfg: dict, bugun: date) -> list[Bacak]:
    ilk = date.fromisoformat(cfg["gidis_ilk"])
    son = date.fromisoformat(cfg["gidis_son"])
    sonuc = []
    for ev, kod in ((e, k) for e, kodlar in cfg["kalkis"].items() for k in kodlar):
        for bas, bit, gidis in (
            (ilk, son, True),
            (ilk + timedelta(days=cfg["gece_min"]),
             son + timedelta(days=cfg["gece_max"]), False),
        ):
            gun = max(bas, bugun + timedelta(days=1))
            while gun <= bit:
                sonuc.append(Bacak(ev, kod, gun) if gidis else Bacak(kod, ev, gun))
                gun += timedelta(days=1)
    return sonuc


def kara_yolu(cfg: dict, inis: str, kalkis: str) -> tuple[int, tuple[str, ...]]:
    """İnişten kalkışa, bütün şehirlere uğrayan en ucuz sıra: (TL, şehirler)."""
    adlar = cfg["havaalanlari"]
    bas, bit = adlar[inis], adlar[kalkis]
    ucret = {frozenset(k.split("-")): v for k, v in cfg["kara_yolu_eur"].items()}
    ara = [s for s in cfg["gezilecek"] if s not in (bas, bit)]

    en_iyi = None
    for sira in permutations(ara):
        yol = (bas, *sira, bit)
        eur = sum(ucret[frozenset(c)] for c in zip(yol, yol[1:]) if c[0] != c[1])
        if en_iyi is None or eur < en_iyi[0]:
            en_iyi = (eur, yol)
    eur, yol = en_iyi
    ek = cfg.get("havaalani_ek_eur", {})
    eur += ek.get(inis, 0) + ek.get(kalkis, 0)
    return round(eur * cfg["eur_try"]), yol


def secenekler(cfg: dict, fiyatlar: list[Fiyat]) -> list[Secenek]:
    """Geçerli bütün gidiş + dönüş eşleşmeleri, toplam maliyete göre sıralı.

    Sabiha'dan gidip İstanbul Havalimanı'na dönmek (ve tersi) de geçerlidir.
    """
    ev = cfg["kalkis"]
    adlar = cfg["havaalanlari"]
    tek_uc = set(cfg.get("tek_uc", []))  # yalnızca bir uçta olabilir (Köln'e gidip Köln'den dönülmez)
    donusler: dict[date, list[Fiyat]] = {}
    for f in fiyatlar:
        if f.bacak.nereye in ev:
            donusler.setdefault(f.bacak.gun, []).append(f)

    kara: dict[tuple[str, str], tuple[int, tuple[str, ...]]] = {}
    sonuc = []
    for g in fiyatlar:
        if g.bacak.nereden not in ev:
            continue
        for gece in range(cfg["gece_min"], cfg["gece_max"] + 1):
            for d in donusler.get(g.bacak.gun + timedelta(days=gece), []):
                cift = (g.bacak.nereye, d.bacak.nereden)
                if adlar[cift[0]] in tek_uc and adlar[cift[1]] in tek_uc:
                    continue
                if cift not in kara:
                    kara[cift] = kara_yolu(cfg, *cift)
                sonuc.append(Secenek(g, d, kisi_basi(cfg, g.tl, g.havayolu),
                                     kisi_basi(cfg, d.tl, d.havayolu), *kara[cift]))
    sonuc.sort(key=lambda s: (s.toplam, s.gidis.bacak.gun, s.gece))
    return sonuc


def cesitli(liste: list[Secenek], adet: int) -> list[Secenek]:
    """Her iniş/kalkış çiftinden yalnızca en ucuzu (ilk 5 hep aynı rota olmasın)."""
    gorulen, sonuc = set(), []
    for s in liste:
        cift = (s.gidis.bacak.nereye, s.donus.bacak.nereden)
        if cift not in gorulen:
            gorulen.add(cift)
            sonuc.append(s)
            if len(sonuc) == adet:
                break
    return sonuc
