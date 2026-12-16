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
    gidis = [x.gun for x in b if x.nereden == "SAW"]
    donus = [x.gun for x in b if x.nereye == "SAW"]
    assert min(gidis) == date(2027, 4, 15) and max(gidis) == date(2027, 6, 30)
    assert min(donus) == date(2027, 4, 23) and max(donus) == date(2027, 7, 10)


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
        bot.calis(**kw)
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
    d.ozel = {"SAW-BSL|2027-04-20": 300, "BSL-SAW|2027-04-28": 300}
    d.ozel |= {"SAW-CGN|2027-04-20": 300, "CGN-SAW|2027-04-28": 300}
    d.kos(limit=2000)                                 # İsviçre ve Köln-Köln: alarm yok
    assert len(d.mesajlar) == 2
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


def test_koln_gelis_duraktan_donus_alarm_verir(tmp_path):
    d = Dunya(tmp_path)
    d.ozel = {"SAW-CGN|2027-04-20": 6000, "CDG-SAW|2027-04-28": 6000}
    d.kos()
    assert "altına düştü" in d.mesajlar[0]
    assert "Köln → Amsterdam → Brüksel → Paris" in d.mesajlar[0]
    d.ozel = {}
    d.kos(limit=2000)                                 # fiyat yükseldi
    n = len(d.mesajlar)
    d.ozel = {"SAW-CGN|2027-04-20": 6000, "CDG-SAW|2027-04-28": 6000}
    d.kos(limit=2000)                                 # yeniden indi
    assert len(d.mesajlar) == n + 1 and "altına düştü" in d.mesajlar[-1]


def test_pegasus_kampanya_raporu(tmp_path):
    from avrupa import pegasus
    ana, dp = Depo(str(tmp_path / "a.db")), Depo(str(tmp_path / "p.db"))
    an, ozel, mesajlar = [datetime(2026, 12, 16, 18)], {}, []
    ana.kaydet(Bacak("CDG", "SAW", date(2027, 4, 28)),
               google.Ucus(13000, "AJet", 0, "12:35", "17:10"), an[0])

    def sorgula(b, cfg):
        assert cfg["hava_yolu"] == ["PC"]
        assert not {b.nereden, b.nereye} & {"BRU", "CDG"}
        return google.Ucus(ozel.get(b.anahtar, 18000), "Pegasus", 0, "10:00", "12:00")

    def kos(gonder):
        pegasus.calis(CFG, dp, ana, gonder, sorgula=sorgula, bekle=lambda s: None,
                      saat=lambda: an[0])

    yolla = lambda m: mesajlar.append(m) or True
    kos(None)                                          # akşam: taban, mesaj yok
    assert mesajlar == []
    an[0] = datetime(2026, 12, 17, 6, 30)
    ozel["SAW-AMS|2027-04-20"] = 1500
    kos(yolla)
    m = mesajlar[0]
    assert "1 uçuş belirgin ucuzlamış" in m and "500 TL</b> (dün 6.000 TL)" in m
    # Pegasus gidiş 500+2057, AJet dönüş 4333+1025
    assert "7.915 TL" in m and len(m) < 4096
    kos(yolla)                                         # yedek koşu: ikinci mesaj yok
    assert len(mesajlar) == 1
    an[0] = datetime(2026, 12, 18, 6, 30)
    kos(yolla)
    assert "yansımamış" in mesajlar[1]
    assert len(ana.fiyatlar({"CDG-SAW|2027-04-28"}, datetime(2026, 12, 17), 4)) == 1
