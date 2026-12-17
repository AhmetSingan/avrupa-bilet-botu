#!/usr/bin/env python3
"""Sabiha Gökçen → Amsterdam / Brüksel / Paris / İsviçre bilet takip botu.

    python -m avrupa.bot                  # tara, gerekiyorsa Telegram'a yaz
    python -m avrupa.bot --limit 5 --sessiz   # kısa deneme, mesaj göndermez
    python -m avrupa.bot --rapor          # kayıtlı en iyi seçenekler (ağa çıkmaz)
"""

from __future__ import annotations

import argparse
import html
import json
import logging
import os
import random
import sys
import time
from datetime import date, datetime, timedelta, timezone

import requests

from . import aviasales, google
from .depo import Depo
from .plan import Bacak, Secenek, bacaklar, cesitli, secenekler

log = logging.getLogger("avrupa")
KLASOR = os.path.dirname(os.path.abspath(__file__))
TR = timezone(timedelta(hours=3))
GUNLER = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")
UST_USTE_HATA = 8
DENEME = 5


def simdi() -> datetime:
    return datetime.now(TR).replace(tzinfo=None)


def tl(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " TL"


def gun(d: date) -> str:
    return f"{d:%d.%m.%Y} {GUNLER[d.weekday()]}"


class Bot:
    def __init__(self, cfg: dict, depo: Depo, gonder, sorgula=google.en_ucuz,
                 bekle=time.sleep, saat=simdi, hazir=None, google_acik=True):
        self.cfg, self.depo, self.gonder = cfg, depo, gonder
        self.sorgula, self.bekle, self.saat = sorgula, bekle, saat
        # hazir: bacak listesi alıp {Bacak: Ucus} veren toplu kaynak (Aviasales)
        self.hazir, self.google_acik = hazir, google_acik
        self.bacaklar = bacaklar(cfg, saat().date())
        self.gecerli = {b.anahtar for b in self.bacaklar}
        self.taze: set[str] = set()     # bu koşuda başarıyla bakılanlar
        self.hatali: set[str] = set()   # bu koşuda sorgusu başarısız olanlar
        self.fiyatli = 0
        self.ust_uste = 0
        self.son_hata = ""

    # -- tarama -------------------------------------------------------------

    def siradakiler(self, limit: int | None) -> list[Bacak]:
        """Hiç bakılmamışlar önce (karışık), sonra en eski bakılanlar."""
        bakildi = self.depo.bakilma_zamanlari()
        liste = list(self.bacaklar)
        random.Random(2027).shuffle(liste)
        liste.sort(key=lambda b: bakildi.get(b.anahtar, ""))
        return liste[:self.cfg["sorgu_sayisi"] if limit is None else limit]

    def bak(self, b: Bacak) -> None:
        # Google isteklerin yarısına yakınında doğrulama sayfası ya da "hata
        # durumu" döndürüyor; dolu günlerde de. Her deneme temiz oturumdur.
        # Beşi de boşa çıkar ve çoğu "uçuş yok" derse ancak o zaman inanılır.
        bos, ucus, oldu = 0, None, False
        for deneme in range(1, DENEME + 1):
            try:
                ucus = self.sorgula(b, self.cfg)
                oldu = True
                break
            except google.BosSayfa as exc:
                bos += 1
                self.son_hata = str(exc)
            except Exception as exc:
                self.son_hata = f"{type(exc).__name__}: {exc}"
            log.info("%s deneme %d/%d: %s", b.anahtar, deneme, DENEME, self.son_hata)
            if deneme < DENEME:
                self.bekle(1.5)
        if not oldu and bos < 3:
            if b.anahtar not in self.taze:     # Aviasales fiyatı varsa o geçerli
                self.hatali.add(b.anahtar)
            self.ust_uste += 1
            return
        self.ust_uste = 0
        self.taze.add(b.anahtar)
        self.depo.kaydet(b, ucus, self.saat())
        if ucus:
            self.fiyatli += 1
        log.info("%s -> %s", b.anahtar,
                 f"{tl(ucus.tl)} {ucus.havayolu}" if ucus else "uçuş yok")

    def hazirlari_al(self) -> None:
        for b, ucus in self.hazir(self.bacaklar).items():
            self.depo.kaydet(b, ucus, self.saat())
            self.taze.add(b.anahtar)
            self.fiyatli += 1

    def tara(self, limit: int | None) -> None:
        plan = self.siradakiler(limit)
        log.info("%d tek yön uçuş gününden %d tanesine bakılacak.",
                 len(self.bacaklar), len(plan))
        for b in plan:
            self.bak(b)
            if self.ust_uste >= UST_USTE_HATA:
                log.error("Üst üste %d hata; tarama kesildi.", self.ust_uste)
                return
            self.bekle(random.uniform(*self.cfg["bekleme_sn"]))

    # -- değerlendirme ------------------------------------------------------

    def liste(self) -> list[Secenek]:
        return secenekler(self.cfg, [
            f for f in self.depo.fiyatlar(self.gecerli, self.saat(),
                                          self.cfg["bayat_gun"])
            if f.bacak.anahtar not in self.hatali
        ])

    def taze_liste(self) -> list[Secenek]:
        """İki uçuşuna da bu koşuda bakılmış seçenekler."""
        return [s for s in self.liste()
                if {s.gidis.bacak.anahtar, s.donus.bacak.anahtar} <= self.taze]

    def dogrula(self, olcut) -> Secenek | None:
        """`olcut`e göre en iyinin iki bacağı da bu koşuda görülene dek yeniden sor."""
        for _ in range(self.cfg["dogrulama_turu"]):
            liste = self.liste()
            if not liste:
                return None
            aday = min(liste, key=olcut)
            eski = [f.bacak for f in (aday.gidis, aday.donus)
                    if f.bacak.anahtar not in self.taze]
            if not eski:
                return aday
            if not self.google_acik or self.ust_uste >= UST_USTE_HATA:
                break
            for b in eski:
                self.bak(b)
                self.bekle(random.uniform(*self.cfg["bekleme_sn"]))
        taze = self.taze_liste()
        return min(taze, key=olcut) if taze else None

    def zamani_geldi(self, ad: str, saat: float) -> bool:
        son = self.depo.oku(ad)
        return not son or self.saat() - datetime.fromisoformat(son) >= timedelta(hours=saat)

    def damgala(self, ad: str) -> None:
        self.depo.yaz(ad, self.saat().isoformat(timespec="seconds"))

    def alarm_gerekli(self, s: Secenek) -> bool:
        """Eşiğin altına inince bir kez; sonra ancak %3 daha ucuzlarsa.

        Fiyat eşiğin üstüne çıkarsa sayaç sıfırlanır, yeniden inince haber verilir.
        """
        if s.ucak_tl >= self.cfg["esik_kisi_basi_tl"]:
            self.depo.yaz("son_alarm_tl", None)
            return False
        son = self.depo.oku("son_alarm_tl")
        return son is None or s.ucak_tl <= son * 0.97

    def ozet_zamani(self) -> bool:
        if self.depo.oku("son_ozet") is None:
            return True
        # GitHub koşuları saatlerce geciktirebiliyor: akşamı kaçıran özet,
        # gece yarısı değil sabah 8'den sonraki ilk koşuda gider.
        an = self.saat()
        if an.hour < 8:
            return False
        sinir = an.replace(hour=self.cfg["ozet_saati"], minute=0, second=0, microsecond=0)
        if an < sinir:
            sinir -= timedelta(days=1)
        return datetime.fromisoformat(self.depo.oku("son_ozet")) < sinir

    def calis(self, limit: int | None = None) -> None:
        if self.hazir:
            self.hazirlari_al()
        if self.google_acik:
            self.tara(limit)
        en_ucuz = self.dogrula(lambda s: (s.ucak_tl, s.toplam))
        en_uygun = self.dogrula(lambda s: (s.toplam, s.ucak_tl))
        log.info("Koşu: %d başarılı, %d hatalı, %d fiyatlı.",
                 len(self.taze), len(self.hatali), self.fiyatli)

        sorunlu = self.fiyatli == 0 and (
            not self.google_acik or self.ust_uste >= UST_USTE_HATA
            or len(self.taze) + len(self.hatali) >= 20)
        if sorunlu:
            if self.zamani_geldi("son_uyari", 20) and self.gonder(
                    "⚠️ <b>Avrupa bilet botu fiyat okuyamıyor</b>\n\n"
                    f"Son hata: <code>{html.escape(self.son_hata[:300]) or '-'}</code>\n"
                    "Ne Aviasales'ten ne Google'dan fiyat geldi."):
                self.damgala("son_uyari")
            return
        if en_ucuz:
            log.info("Alarm adayı: %s kişi başı bagajlı (%s / %s)", tl(en_ucuz.ucak_tl),
                     en_ucuz.gidis.bacak.anahtar, en_ucuz.donus.bacak.anahtar)
        if en_ucuz and self.alarm_gerekli(en_ucuz):
            if self.gonder(mesaj(self.cfg, "alarm", en_ucuz, self.taze_liste())):
                self.depo.yaz("son_alarm_tl", en_ucuz.ucak_tl)
        if en_uygun and self.ozet_zamani():
            if self.gonder(mesaj(self.cfg, "ozet", en_uygun, self.taze_liste())):
                self.damgala("son_ozet")


# -- mesaj ------------------------------------------------------------------

BASLIK = {
    "alarm": "🔥 <b>Kişi başı {esik} altına düştü!</b>",
    "ozet": "📊 <b>Avrupa turu: günün fiyatları</b>\nTurunuz için en uygun:",
}


def _bacak(cfg: dict, simge: str, f, kisi_tl: int) -> str:
    adlar = {**cfg["kalkis_adlari"], **cfg["havaalanlari"]}
    b = f.bacak
    return (f"{simge} <b>{gun(b.gun)}</b> {f.kalkis}–{f.varis}\n"
            f"{adlar[b.nereden]} ({b.nereden}) → {adlar[b.nereye]} ({b.nereye})\n"
            f"{html.escape(f.havayolu)}: {tl(kisi_tl)} · "
            f'<a href="{html.escape(google.baglanti(b, cfg))}">Google Flights</a>')


def mesaj(cfg: dict, tur: str, s: Secenek, liste: list[Secenek]) -> str:
    satir = [
        BASLIK[tur].format(esik=tl(cfg["esik_kisi_basi_tl"])), "",
        _bacak(cfg, "🛫", s.gidis, s.gidis_tl), "",
        _bacak(cfg, "🛬", s.donus, s.donus_tl), "",
        f"💰 Kişi başı gidiş-dönüş, bagajlı: <b>{tl(s.ucak_tl)}</b> ({s.gece} gece)",
        f"👨‍👩‍👧 {cfg['koltuk']} koltuk: {tl(s.ucak_tl * cfg['koltuk'])} + bebek ücreti",
        f"🚆 {' → '.join(s.rota)}: kişi başı ~{tl(s.kara_tl)}",
    ]
    if s.gidis.bacak.nereden != s.donus.bacak.nereye:
        satir.append("⚠️ Gidiş ve dönüş İstanbul'da farklı havalimanından.")
    if tur == "ozet":
        cift = (s.gidis.bacak.nereye, s.donus.bacak.nereden)
        diger = [d for d in cesitli(liste, 8)
                 if (d.gidis.bacak.nereye, d.donus.bacak.nereden) != cift][:6]
        if diger:
            satir += ["", "<b>Diğer rotalar</b> (kişi başı bagajlı uçak + kara yolu):"]
            satir += [
                f"• {d.gidis.bacak.nereden}→{d.gidis.bacak.nereye}, "
                f"{d.donus.bacak.nereden}→{d.donus.bacak.nereye}: "
                f"<b>{tl(d.ucak_tl)}</b> + ~{tl(d.kara_tl)} "
                f"({d.gidis.bacak.gun:%d.%m}–{d.donus.bacak.gun:%d.%m})"
                for d in diger
            ]
        ucuz = min(liste, key=lambda x: x.ucak_tl)
        satir += ["", f"En ucuz uçak: {tl(ucuz.ucak_tl)} "
                      f"({ucuz.gidis.bacak.nereden}→{ucuz.gidis.bacak.nereye}, "
                      f"{ucuz.donus.bacak.nereden}→{ucuz.donus.bacak.nereye}). "
                      f"Alarm sınırı: {tl(cfg['esik_kisi_basi_tl'])}."]
    satir += ["", "Fiyat son günlerde yapılan aramalardan olabilir, değişmiş olabilir. "
                  "Bagaj farkı ve kara yolu tahminidir. Kesin fiyatı havayolunda görün; "
                  "gidiş ve dönüş ayrı bilettir."]
    return "\n".join(satir)


def sohbet_bul(anahtar: str, depo: Depo, getir=requests.get):
    """Chat id: secret'ta yoksa bota özelden ilk yazan kişi; bir kez bulunup saklanır."""
    sohbet = os.environ.get("TELEGRAM_CHAT_ID") or depo.oku("sohbet")
    if sohbet:
        return sohbet
    try:
        gelen = getir(f"https://api.telegram.org/bot{anahtar}/getUpdates", timeout=30).json()
    except (requests.RequestException, ValueError) as exc:
        log.error("Telegram'a ulaşılamadı: %s", type(exc).__name__)
        return None
    if not gelen.get("ok"):
        log.error("Telegram token'ı kabul etmedi: %s", gelen.get("description"))
        return None
    for g in gelen.get("result") or []:
        kanal = (g.get("message") or {}).get("chat") or {}
        if kanal.get("type") == "private":
            depo.yaz("sohbet", kanal["id"])
            return kanal["id"]
    try:
        ben = getir(f"https://api.telegram.org/bot{anahtar}/getMe", timeout=30).json()
        ad = (ben.get("result") or {}).get("username", "?")
    except (requests.RequestException, ValueError):
        ad = "?"
    log.warning("@%s botuna henüz kimse özelden yazmamış (%d güncelleme var).",
                ad, len(gelen.get("result") or []))
    return None


def telegram(metin: str, depo: Depo) -> bool:
    anahtar = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    sohbet = sohbet_bul(anahtar, depo) if anahtar else None
    if not sohbet:
        log.warning("Telegram ayarlı değil; mesaj gönderilmedi:\n%s", metin)
        return False
    try:
        r = requests.post(f"https://api.telegram.org/bot{anahtar}/sendMessage", timeout=30,
                          json={"chat_id": sohbet, "text": metin, "parse_mode": "HTML",
                                "disable_web_page_preview": True})
    except requests.RequestException as exc:
        # İstisna metni URL'yi, yani token'ı içerebilir; yalnızca türünü yaz.
        log.error("Telegram'a ulaşılamadı: %s", type(exc).__name__)
        return False
    if not r.ok:
        log.error("Telegram reddetti: %s %s", r.status_code, r.text[:200])
    return r.ok


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int)
    p.add_argument("--sessiz", action="store_true", help="Telegram'a yazma")
    p.add_argument("--rapor", action="store_true")
    p.add_argument("--ozet", action="store_true",
                   help="Taramadan, kayıtlı fiyatlarla özeti hemen gönder")
    p.add_argument("--googlesiz", action="store_true", help="Yalnızca Aviasales'e bak")
    p.add_argument("--db", default=os.path.join(KLASOR, "..", "state", "avrupa.db"))
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)-7s %(message)s")
    logging.getLogger("primp").setLevel(logging.WARNING)

    with open(os.path.join(KLASOR, "config.json"), encoding="utf-8") as fh:
        cfg = json.load(fh)

    depo = Depo(a.db)
    bot = Bot(cfg, depo, (lambda m: False) if a.sessiz else (lambda m: telegram(m, depo)),
              google_acik=not a.googlesiz)
    token = os.environ.get("TRAVELPAYOUTS_TOKEN", "").strip()
    if token:
        bot.hazir = lambda liste: aviasales.getir(cfg, liste, token)
    else:
        log.warning("TRAVELPAYOUTS_TOKEN yok; yalnızca Google taranacak.")

    if a.rapor:
        for s in cesitli(bot.liste(), 20):
            print(f"{tl(s.ucak_tl):>12} + ~{tl(s.kara_tl):<10} "
                  f"{s.gidis.bacak.nereye} {s.gidis.bacak.gun} {s.gidis.havayolu} / "
                  f"{s.donus.bacak.nereden} {s.donus.bacak.gun} {s.donus.havayolu}")
        return 0
    if a.ozet:
        liste = bot.liste()
        if not liste:
            log.error("Kayıtlı fiyat yok.")
            return 1
        if not bot.gonder(mesaj(cfg, "ozet", liste[0], liste)):
            return 1
        log.info("Özet gönderildi.")
        return 0
    bot.calis(a.limit)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
