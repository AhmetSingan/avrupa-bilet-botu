"""Pegasus kampanya taraması: yalnızca Pegasus uçuşları, önceki taramayla karşılaştırmalı.

Ana veritabanına yazmaz; orada her uçuş günü için bütün havayollarının en ucuzu
durur, Pegasus fiyatı onu ezmemeli.
"""

from __future__ import annotations

import html
import logging

from . import google
from .bot import Bot, _bacak, gun, tl
from .depo import Depo
from .plan import secenekler

log = logging.getLogger("avrupa")
# Sabiha'dan aktarmasız Pegasus uçuşu görülen havaalanları (BRU ve CDG'de yok).
HAVAALANLARI = ("AMS", "CRL", "ORY", "ZRH", "BSL", "CGN", "DUS")
INDIRIM = 0.75   # önceki fiyatın bu oranına inen gün "ucuzlamış" sayılır


def ayar(cfg: dict) -> dict:
    return {**cfg, "hava_yolu": ["PC"],
            "havaalanlari": {k: v for k, v in cfg["havaalanlari"].items()
                             if k in HAVAALANLARI}}


def rapor(cfg: dict, pegasus: list, ana: list, eski: dict[str, int], bot: Bot,
          hatali: int) -> str:
    """`bot` ana ayarlarla kurulmuş olmalı; alarm kuralı ondan gelir."""
    koltuk = cfg["koltuk"]
    adlar = {cfg["kalkis"]: "Sabiha", **cfg["havaalanlari"]}
    satir = ["🟡 <b>Pegasus kampanya taraması</b>", f"{bot.saat():%d.%m.%Y %H:%M}", ""]

    dusen = sorted((f for f in pegasus if f.bacak.anahtar in eski
                    and f.tl <= eski[f.bacak.anahtar] * INDIRIM), key=lambda f: f.tl)
    if not eski:
        satir.append("Karşılaştıracak önceki tarama yok. En ucuz uçuşlar:")
        liste = sorted(pegasus, key=lambda f: f.tl)[:8]
    elif dusen:
        satir.append(f"🔥 <b>{len(dusen)} uçuş belirgin ucuzlamış</b> "
                     "(tek yön, kişi başı, bagajsız):")
        liste = dusen[:8]
    else:
        satir.append("Kampanya bu tarihlere ve şehirlere <b>yansımamış görünüyor</b>. "
                     "En ucuz Pegasus uçuşları (tek yön, kişi başı, bagajsız):")
        liste = sorted(pegasus, key=lambda f: f.tl)[:5]
    for f in liste:
        onceki = eski.get(f.bacak.anahtar)
        fark = f" (dün {tl(round(onceki / koltuk))})" if f in dusen else ""
        satir.append(f"• {adlar[f.bacak.nereden]} → {adlar[f.bacak.nereye]} "
                     f"{gun(f.bacak.gun)}: <b>{tl(round(f.tl / koltuk))}</b>{fark}")

    taze = {id(f) for f in pegasus}
    hepsi = [s for s in secenekler(cfg, pegasus + ana) if bot.alarma_uygun(s)]
    pgs = [s for s in hepsi if id(s.gidis) in taze or id(s.donus) in taze]
    if pgs:
        s = min(pgs, key=lambda x: (x.ucak_tl, x.toplam))
        simge = "🔥 " if s.ucak_tl < cfg["esik_kisi_basi_tl"] else ""
        satir += ["", f"{simge}<b>Pegasus'lu en ucuz gidiş-dönüş</b>",
                  _bacak(cfg, "🛫", s.gidis, s.gidis_tl),
                  _bacak(cfg, "🛬", s.donus, s.donus_tl),
                  f"💰 Kişi başı, 20 kg bagajlı: <b>{tl(s.ucak_tl)}</b> ({s.gece} gece), "
                  f"tren ~{tl(s.kara_tl)}"]
    diger = [s for s in hepsi if id(s.gidis) not in taze and id(s.donus) not in taze]
    if diger:
        satir.append(f"Karşılaştırma, kampanyasız en ucuz: "
                     f"{tl(min(s.ucak_tl for s in diger))}")
    if hatali:
        satir += ["", f"{hatali} uçuş gününe bakılamadı."]
    satir += ["", "Yalnızca uygulamaya özel fiyatlar Google'da görünmeyebilir; "
                  "Pegasus uygulamasından da bakın."]
    return "\n".join(satir)


def calis(cfg: dict, depo: Depo, ana: Depo, gonder, **kw) -> None:
    """`gonder` None ise yalnızca fiyatları kaydeder (karşılaştırma tabanı)."""
    ana_bot = Bot(cfg, ana, None, **kw)
    bugun = ana_bot.saat().date().isoformat()
    if gonder and depo.oku("rapor_gunu") == bugun:
        log.info("Bugünün Pegasus raporu gönderilmiş; atlanıyor.")
        return

    bot = Bot(ayar(cfg), depo, None, **kw)
    an = bot.saat()
    eski = {f.bacak.anahtar: f.tl
            for f in depo.fiyatlar(bot.gecerli, an, cfg["bayat_gun"])}
    bot.tara(len(bot.bacaklar))
    taze = [f for f in depo.fiyatlar(bot.gecerli, bot.saat(), cfg["bayat_gun"])
            if f.bacak.anahtar in bot.taze]
    log.info("Pegasus: %d fiyat, %d hatalı.", len(taze), len(bot.hatali))
    if not gonder:
        return
    if not taze:
        metin = ("⚠️ <b>Pegasus taraması fiyat okuyamadı</b>\n"
                 f"Son hata: {html.escape(bot.son_hata[:200])}\n"
                 "Pegasus uygulamasından kontrol edin.")
    else:
        # Pegasus'u ana listeden çıkar: yukarıda tazesi var, dünkü fiyatı yanıltır.
        digerleri = [f for f in ana.fiyatlar(ana_bot.gecerli, bot.saat(), cfg["bayat_gun"])
                     if "Pegasus" not in f.havayolu]
        metin = rapor(cfg, taze, digerleri, eski, ana_bot,
                      len(bot.bacaklar) - len(bot.taze))
    if gonder(metin):
        depo.yaz("rapor_gunu", bugun)
