import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from avrupa import google
from avrupa.bot import Bot
from avrupa.depo import Depo
from avrupa.plan import Bacak, bacaklar, kara_yolu, kisi_basi

CFG = json.loads((Path(__file__).parent.parent / "avrupa/config.json").read_text("utf-8"))
CFG["esik_kisi_basi_tl"] = 8500  # testlerdeki fiyatlar bu sınıra göre


def kayit(hy, fiyat, kalkis, varis, bacak=1):
    parca = [None] * 22
    parca[8], parca[10] = kalkis, varis
    return [[None, hy, [parca] * bacak], [[None, fiyat] if fiyat else [], "tok"]]


def sayfa(veri, ek=", sideChannel: {}"):
    return ('<script class="ds:1" nonce="x">AF_initDataCallback({key: \'ds:1\', '
            f"hash: '2', data:{json.dumps(veri)}{ek}}});</script>")


def test_en_populer_bolumu_de_okunur():
    # 24.04.2027 AMS→SAW sayfasında görülen gerçek değerler
    html = sayfa([None, None,
                  [[kayit(["AJet"], 5493, [12, 30], [17, 5])]],
                  [[kayit(["Pegasus"], 15740, [16, 35], [20, 55]),
                    kayit(["Pegasus"], None, [12, 40], [17])]]])
    u = google.ayristir(html)
    assert [(x.tl, x.havayolu) for x in u] == [(5493, "AJet"), (15740, "Pegasus")]
    assert (u[0].kalkis, u[0].varis) == ("12:30", "17:05")


def test_bos_ve_bozuk_sayfa_ayrilir():
    for bos in (sayfa([None, None, None, None]),
                sayfa([], ", errorHasStatus: true"),
                sayfa([None, None, None, [[kayit(["AJet"], None, [8, 40], [11, 35])]]])):
        with pytest.raises(google.BosSayfa):
            google.ayristir(bos)
    with pytest.raises(google.SayfaHatasi):
        google.ayristir("<html>Before you continue</html>")
    with pytest.raises(google.SayfaHatasi):
        google.ayristir(sayfa([None, None, [[["x"]]], None]))


def test_tarih_araligi():
    b = bacaklar(CFG, date(2026, 12, 16))
    gidis = [x.gun for x in b if x.nereden == "IST"]
    donus = [x.gun for x in b if x.nereye == "IST"]
    assert min(gidis) == date(2027, 4, 15) and max(gidis) == date(2027, 6, 30)
    assert min(donus) == date(2027, 4, 23) and max(donus) == date(2027, 7, 10)
    assert {x.nereye for x in b if x.nereden == "SAW"} == {"AMS", "BRU", "CRL", "CDG", "ORY", "CGN"}


def test_kara_yolu_sirasi():
    _, yol = kara_yolu(CFG, "AMS", "CDG")
    assert yol == ("Amsterdam", "Brüksel", "Paris")
    assert kara_yolu(CFG, "AMS", "AMS")[0] > kara_yolu(CFG, "AMS", "CDG")[0]
    for a in CFG["havaalanlari"]:
        for b in CFG["havaalanlari"]:
            _, yol = kara_yolu(CFG, a, b)
            assert set(CFG["gezilecek"]) <= set(yol)


def test_kisi_basi_bagajli():
    assert kisi_basi(CFG, 16833, "Pegasus") == 5611 + 2057  # sitedeki Saver: 7.668
    assert kisi_basi(CFG, 7437, "AJet") == 2479 + 1025
    assert kisi_basi(CFG, 23019, "Turkish Airlines") == 8801  # sitedeki Extrafly


class Dunya:
    """Varsayılan: her uçuş 3 koltuk 18.000 TL (kişi başı bagajlı gidiş-dönüş 16.114)."""

    def __init__(self, tmp_path):
        self.an = datetime(2026, 12, 16, 9)
        self.ozel, self.mesajlar, self.patla = {}, [], False
        self.yol = str(tmp_path / "a.db")

    def sorgula(self, b, cfg):
        if self.patla:
            raise google.SayfaHatasi("engel")
        return google.Ucus(self.ozel.get(b.anahtar, 18000), "Pegasus", 0, "10:00", "12:00")

    def kos(self, **kw):
        bot = Bot(CFG, Depo(self.yol), lambda m: self.mesajlar.append(m) or True,
                  self.sorgula, lambda s: None, lambda: self.an)
        bot.calis(**{"limit": 2000, **kw})
        self.an += timedelta(hours=12)
        return bot


def test_ozet_yalniz_aksam(tmp_path):
    d = Dunya(tmp_path)
    bot = d.kos()                                     # 09:00 ilk koşu
    assert len(bot.taze) == len(bot.bacaklar)
    assert len(d.mesajlar) == 1 and "günün fiyatları" in d.mesajlar[0]
    assert len(d.mesajlar[0]) < 4096
    assert all(8 <= s.gece <= 10 for s in bot.liste())
    d.kos()                                           # 21:00 özet
    assert len(d.mesajlar) == 2
    d.kos()                                           # ertesi 09:00 sessiz
    assert len(d.mesajlar) == 2


def test_alarm(tmp_path):
    d = Dunya(tmp_path)
    d.kos(); d.kos()
    d.kos()
    d.ozel = {"SAW-AMS|2027-04-20": 6000, "CDG-SAW|2027-04-28": 6000,
              "BRU-SAW|2027-04-27": 300}              # 7 gece: geçersiz
    d.kos(limit=2000)                                 # akşam: alarm + özet
    assert len(d.mesajlar) == 4
    assert "altına düştü" in d.mesajlar[2] and "8.114 TL" in d.mesajlar[2]
    assert "günün fiyatları" in d.mesajlar[3]
    d.kos(limit=2000)                                 # 12 saat sonra aynı fiyat: sessiz
    assert len(d.mesajlar) == 4


def test_kaybolan_ucuz_fiyat_bildirilmez(tmp_path):
    d = Dunya(tmp_path)
    d.kos(); d.kos()
    depo = Depo(d.yol)
    for a, b, g in (("SAW", "AMS", 20), ("AMS", "SAW", 28)):
        depo.kaydet(Bacak(a, b, date(2027, 4, g)),
                    google.Ucus(300, "AJet", 0, "1", "2"), d.an - timedelta(hours=1))
    d.kos(limit=1)                                    # yeniden bakınca fiyat gitmiş
    assert len(d.mesajlar) == 2


def test_engellenince_durur_ve_uyarir(tmp_path):
    d = Dunya(tmp_path)
    d.patla = True
    bot = d.kos()
    assert len(bot.hatali) == 8
    assert len(d.mesajlar) == 1 and "okuyamıyor" in d.mesajlar[0]


def test_tek_bos_yanit_ucus_yok_sayilmaz(tmp_path):
    # 15.04.2027 SAW→CDG: canlıda bir kez boş geldi, oysa 12.046 TL'lik AJet vardı
    d = Dunya(tmp_path)
    b = Bacak("SAW", "CDG", date(2027, 4, 15))
    for yanitlar, beklenen in ((["bos"] * 4 + [12046], 12046), (["bos"] * 5, None)):
        kalan = list(yanitlar)

        def sorgula(_b, _c):
            y = kalan.pop(0)
            if y == "bos":
                raise google.BosSayfa("liste boş")
            return google.Ucus(y, "AJet", 0, "08:40", "11:35")

        bot = Bot(CFG, Depo(d.yol), None, sorgula, lambda s: None, lambda: d.an)
        bot.bak(b)
        assert bot.taze == {b.anahtar}
        fiyat = [f.tl for f in bot.depo.fiyatlar(bot.gecerli, d.an, 8)]
        assert fiyat == ([beklenen] if beklenen else [])


def test_sohbet_ilk_ozel_mesajdan_bulunur(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from avrupa.bot import sohbet_bul
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    depo = Depo(str(tmp_path / "a.db"))
    sonuc = [{"message": {"chat": {"id": -5, "type": "group"}}},
             {"message": {"chat": {"id": 42, "type": "private"}}},
             {"message": {"chat": {"id": 99, "type": "private"}}}]
    yanit = lambda r: lambda *a, **k: SimpleNamespace(json=lambda: {"ok": True, "result": r})
    assert sohbet_bul("x", depo, yanit([])) is None
    assert sohbet_bul("x", depo, yanit(sonuc)) == 42
    assert sohbet_bul("x", depo, yanit([])) == 42      # saklandı


def test_fiyat_yukselip_yeniden_inince_alarm(tmp_path):
    d = Dunya(tmp_path)
    ucuz = {"SAW-AMS|2027-04-20": 6000, "CDG-IST|2027-04-28": 6000}
    d.ozel = ucuz
    d.kos()                                           # Sabiha gidiş, İstanbul Hvl. dönüş
    assert "altına düştü" in d.mesajlar[0]
    assert "Amsterdam → Brüksel → Paris" in d.mesajlar[0]
    assert "İstanbul Havalimanı (IST)" in d.mesajlar[0]
    assert "farklı havalimanından" in d.mesajlar[0]
    d.ozel = {}
    d.kos()
    n = len(d.mesajlar)
    d.ozel = ucuz
    d.kos()
    assert any("altına düştü" in m for m in d.mesajlar[n:])


def test_kosu_basina_sorgu_siniri(tmp_path):
    bot = Bot(CFG, Depo(str(tmp_path / "s.db")), None)
    assert len(bot.siradakiler(None)) == CFG["sorgu_sayisi"] < len(bot.bacaklar)


def test_ozet_geciken_kosuda_kaybolmaz(tmp_path):
    an = [datetime(2026, 12, 16, 15, 13)]
    bot = Bot(CFG, Depo(str(tmp_path / "o.db")), None, saat=lambda: an[0])
    assert bot.ozet_zamani()                       # ilk özet hemen
    bot.damgala("son_ozet")
    for zaman, gerekli in [((16, 17), False), ((16, 18), True), ((17, 2), False),
                           ((17, 8), True)]:
        an[0] = datetime(2026, 12, *zaman, 30)
        assert bot.ozet_zamani() is gerekli, zaman
    bot.damgala("son_ozet")                        # sabah gitti
    assert not bot.ozet_zamani()
    an[0] = datetime(2026, 12, 17, 18, 30)         # akşamki yine gider
    assert bot.ozet_zamani()


def test_aviasales_google_kapaliyken_yeter(tmp_path):
    from types import SimpleNamespace

    from avrupa import aviasales

    def k(nereden, nereye, zaman, fiyat, kod, aktarma=0, sure=220):
        return {"origin_airport": nereden, "destination_airport": nereye, "departure_at": zaman,
                "price": fiyat, "airline": kod, "transfers": aktarma, "duration_to": sure}

    veri = {("IST", "PAR", "2027-04"): [
                k("IST", "CDG", "2027-04-20T10:00:00+03:00", 1900, "TK"),
                k("SAW", "ORY", "2027-04-20T08:50:00+03:00", 2000, "PC"),
                k("SAW", "CDG", "2027-04-20T08:40:00+03:00", 100, "JU", aktarma=1, sure=420),  # 7 saat
                k("SAW", "CDG", "2027-04-20T08:40:00+03:00", 100, "VF", aktarma=2, sure=300),
                k("SAW", "CDG", "2027-04-02T08:40:00+03:00", 100, "VF")],   # tarih dışı
            ("AMS", "IST", "2027-04"): [k("AMS", "SAW", "2027-04-29T12:30:00+02:00", 2500, "VF")]}
    istekler = []

    def al(url, headers, timeout, params):
        istekler.append(params)
        ana = params["origin"], params["destination"], params["departure_at"]
        return SimpleNamespace(raise_for_status=lambda: None,
                               json=lambda: {"data": veri.get(ana, [])})

    def engel(b, cfg):
        raise google.SayfaHatasi("engel")

    mesajlar = []
    bot = Bot(CFG, Depo(str(tmp_path / "v.db")), lambda m: mesajlar.append(m) or True, engel,
              lambda s: None, lambda: datetime(2026, 12, 17, 12),
              hazir=lambda liste: aviasales.getir(CFG, liste, "x", al))
    bot.calis()
    assert len(istekler) < 30
    # THY 1900+1128, AJet 2500+1025
    assert "altına düştü" in mesajlar[0] and "6.553 TL" in mesajlar[0]
    assert "10:00–12:40" in mesajlar[0] and "12:30–17:10" in mesajlar[0]
    assert "günün fiyatları" in mesajlar[1] and len(mesajlar) == 2


def test_aktarmali_sure_siniri():
    from avrupa import aviasales

    def k(aktarma, sure, kod="JU"):
        return {"origin_airport": "IST", "destination_airport": "CDG",
                "departure_at": "2027-04-20T07:00:00+03:00", "price": 1000,
                "airline": kod, "transfers": aktarma, "duration_to": sure}

    _, u = aviasales.ayristir(k(1, 330), CFG)
    assert u.havayolu == "Air Serbia (aktarmalı)" and google.uygun_mu(u, CFG)
    _, u = aviasales.ayristir(k(1, 361), CFG)
    assert not google.uygun_mu(u, CFG)
    _, u = aviasales.ayristir(k(0, 230, "TK"), CFG)
    assert u.havayolu == "Turkish Airlines" and google.uygun_mu(u, CFG)
    assert not google.uygun_mu(google.Ucus(1, "X (aktarmalı)", 1, "1", "2"), CFG)  # süre bilinmiyor


def test_koln_yalniz_bir_ucta():
    from avrupa.plan import Fiyat, secenekler
    g = date(2027, 5, 3)
    def f(a, b, gun, tl=3000):
        return Fiyat(Bacak(a, b, gun), tl, "AJet", "10:00", "12:00", "x")
    liste = [f("SAW", "CGN", g), f("CGN", "SAW", g + timedelta(days=9)),
             f("AMS", "SAW", g + timedelta(days=9), 9000)]
    s = secenekler(CFG, liste)
    ciftler = {(x.gidis.bacak.nereye, x.donus.bacak.nereden) for x in s}
    assert ("CGN", "CGN") not in ciftler and ("CGN", "AMS") in ciftler
