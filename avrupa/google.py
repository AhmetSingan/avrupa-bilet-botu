"""Google Flights tek yön sorgusu ve sayfa ayrıştırıcısı.

fast-flights'ın kendi ayrıştırıcısı KULLANILMIYOR: yalnızca "Diğer uçuşlar"
listesini (payload[3]) okuyor, en ucuz uçuşların sık sık bulunduğu "En popüler
uçuşlar" listesini (payload[2]) atlıyor. Burada ikisi de okunur.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .plan import Bacak, kisi_basi


class SayfaHatasi(Exception):
    """Sayfa geldi ama beklenen veri yok (engel, onay sayfası, biçim değişikliği)."""


class BosSayfa(Exception):
    """Sayfa düzgün ama uçuş yok. Geçici de olabiliyor; çağıran taraf teyit eder."""


@dataclass(frozen=True)
class Ucus:
    tl: int
    havayolu: str
    aktarma: int
    kalkis: str
    varis: str
    sure_dk: int | None = None   # aktarma beklemesi dahil toplam süre


def etiket(havayolu: str, aktarma: int) -> str:
    """Aktarmalı uçuş mesajlarda ayrıca görünsün diye adına eklenir."""
    return f"{havayolu} (aktarmalı)" if aktarma else havayolu


def uygun_mu(u: "Ucus", cfg: dict) -> bool:
    """Aktarma sınırı; aktarmalıda toplam süre de bilinmeli ve sınırı aşmamalı."""
    if u.aktarma > cfg["max_aktarma"]:
        return False
    return u.aktarma == 0 or (u.sure_dk is not None and u.sure_dk <= cfg["max_sure_dk"])


def sorgu(bacak: Bacak, cfg: dict):
    from fast_flights import FlightQuery, Passengers, create_query

    return create_query(
        flights=[FlightQuery(date=bacak.gun.isoformat(),
                             from_airport=bacak.nereden,
                             to_airport=bacak.nereye,
                             max_stops=cfg["max_aktarma"])],
        trip="one-way",
        seat="economy",
        # Çocuk da yetişkin koltuğu gibi sorulur: 3 kişinin aynı fiyattan
        # sığdığı tarihler görünsün. Kucaktaki bebek sorguya katılmaz, çünkü
        # Google sayfası onu tam yolcu fiyatıyla çarpıyor.
        passengers=Passengers(adults=cfg["koltuk"]),
        currency="TRY",
        language="tr",
        max_stops=cfg["max_aktarma"],
    )


def baglanti(bacak: Bacak, cfg: dict) -> str:
    return sorgu(bacak, cfg).url() + "&gl=TR"


def indir(bacak: Bacak, cfg: dict) -> str:
    from primp import Client

    istemci = Client(impersonate="chrome_145", impersonate_os="macos",
                     referer=True, cookie_store=True, timeout=45)
    yanit = istemci.get("https://www.google.com/travel/flights",
                        params={**sorgu(bacak, cfg).params(), "gl": "TR"})
    if yanit.status_code != 200:
        raise SayfaHatasi(f"HTTP {yanit.status_code}")
    return yanit.text


def _saat(deger) -> str:
    # Google sıfır olan parçaları atar: [17] = 17:00, [None, 5] = 00:05
    saat, dakika = ([*(deger or []), None, None])[:2]
    return f"{saat or 0:02d}:{dakika or 0:02d}"


def ayristir(html: str) -> list[Ucus]:
    blok = re.search(r'<script[^>]*class="ds:1"[^>]*>(.*?)</script>', html, re.S)
    if not blok or "data:" not in blok.group(1):
        raise SayfaHatasi("sayfada uçuş verisi (ds:1) yok")
    govde = blok.group(1).split("data:", 1)[1]
    try:
        veri, son = json.JSONDecoder().raw_decode(govde.lstrip())
    except ValueError as exc:
        raise SayfaHatasi(f"uçuş verisi okunamadı: {exc}") from exc
    if "errorHasStatus: true" in govde.lstrip()[son:]:
        raise BosSayfa("Google hata durumu döndürdü")
    if not isinstance(veri, list) or len(veri) < 4:
        raise SayfaHatasi("uçuş verisinin biçimi değişmiş")

    ucuslar, satir, bozuk = [], 0, 0
    for bolum in (veri[2], veri[3]):
        for kayit in (bolum[0] if bolum else None) or []:
            satir += 1
            try:
                ucus, fiyat = kayit[0], kayit[1][0]
                tl = fiyat[1] if len(fiyat) > 1 else None
                if not tl:
                    continue  # satışta ama fiyatı gösterilmiyor
                parcalar = ucus[2]
                aktarma = len(parcalar) - 1
                sure = ucus[9] if len(ucus) > 9 and isinstance(ucus[9], int) else None
                ucuslar.append(Ucus(
                    tl=int(tl),
                    havayolu=etiket(", ".join(ucus[1]), aktarma),
                    aktarma=aktarma,
                    kalkis=_saat(parcalar[0][8]),
                    varis=_saat(parcalar[-1][10]),
                    sure_dk=sure,
                ))
            except (IndexError, TypeError, ValueError):
                bozuk += 1
    if satir and bozuk == satir:
        raise SayfaHatasi("uçuş satırlarının biçimi değişmiş")
    if not ucuslar:
        raise BosSayfa("liste boş" if not satir else f"{satir} uçuş var, fiyat yok")
    return ucuslar


def en_ucuz(bacak: Bacak, cfg: dict) -> Ucus | None:
    uygun = [u for u in ayristir(indir(bacak, cfg)) if uygun_mu(u, cfg)]
    return min(uygun, key=lambda u: kisi_basi(cfg, u.tl, u.havayolu)) if uygun else None
