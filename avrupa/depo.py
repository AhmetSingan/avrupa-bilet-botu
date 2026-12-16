"""SQLite durum deposu: bacak başına son fiyat, geçmiş ve bildirim bilgisi."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import date, datetime, timedelta

from .plan import Bacak, Fiyat

SEMA = """
CREATE TABLE IF NOT EXISTS bacak (
    anahtar TEXT PRIMARY KEY, nereden TEXT, nereye TEXT, gun TEXT,
    tl INTEGER, havayolu TEXT, kalkis TEXT, varis TEXT, bakildi TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gecmis (anahtar TEXT, tl INTEGER, bakildi TEXT);
CREATE TABLE IF NOT EXISTS meta (ad TEXT PRIMARY KEY, deger TEXT);
"""


class Depo:
    def __init__(self, yol: str):
        if os.path.dirname(yol):
            os.makedirs(os.path.dirname(yol), exist_ok=True)
        self.db = sqlite3.connect(yol)
        self.db.executescript(SEMA)
        # İlk sürüm Google'ın geçici hatasını "uçuş yok" diye kaydediyordu.
        # O kayıtları sil ki ilk koşuda öncelikle yeniden bakılsın.
        self.db.execute("DELETE FROM bacak WHERE tl IS NULL AND bakildi < '2026-12-16T14:00'")
        self.db.commit()

    def oku(self, ad: str, yoksa=None):
        r = self.db.execute("SELECT deger FROM meta WHERE ad=?", (ad,)).fetchone()
        return json.loads(r[0]) if r else yoksa

    def yaz(self, ad: str, deger) -> None:
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)",
                        (ad, json.dumps(deger)))
        self.db.commit()

    def kaydet(self, b: Bacak, ucus, an: datetime) -> None:
        zaman = an.isoformat(timespec="seconds")
        alan = (ucus.tl, ucus.havayolu, ucus.kalkis, ucus.varis) if ucus else (None,) * 4
        self.db.execute("INSERT OR REPLACE INTO bacak VALUES (?,?,?,?,?,?,?,?,?)",
                        (b.anahtar, b.nereden, b.nereye, b.gun.isoformat(), *alan, zaman))
        if ucus:
            self.db.execute("INSERT INTO gecmis VALUES (?,?,?)",
                            (b.anahtar, ucus.tl, zaman))
        self.db.commit()

    def bakilma_zamanlari(self) -> dict[str, str]:
        return dict(self.db.execute("SELECT anahtar, bakildi FROM bacak"))

    def fiyatlar(self, gecerli: set[str], an: datetime, bayat_gun: int) -> list[Fiyat]:
        sinir = (an - timedelta(days=bayat_gun)).isoformat(timespec="seconds")
        return [
            Fiyat(Bacak(r[1], r[2], date.fromisoformat(r[3])), r[4], r[5], r[6], r[7], r[8])
            for r in self.db.execute(
                "SELECT * FROM bacak WHERE tl IS NOT NULL AND bakildi>=?", (sinir,))
            if r[0] in gecerli
        ]
