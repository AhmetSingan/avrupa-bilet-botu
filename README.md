# Avrupa turu bilet botu

Sabiha Gökçen ve İstanbul Havalimanı'ndan Amsterdam, Brüksel (BRU, CRL), Paris'e
(CDG, ORY) veya Köln'e (CGN) gidiş; dönüş bu şehirlerin herhangi birinden. Köln yalnızca bir uçta olabilir (Köln'e gidip Köln'den dönüş sayılmaz). Bütün havayolları; aktarmasız ya da tek aktarmalı (aktarma dahil en fazla 6 saat, mesajda "aktarmalı" yazar), 8–10 gece, gidiş 15 Nisan – 30 Haziran 2027.

- **Alarm:** kişi başı gidiş-dönüş, 20 kg bagajlı fiyat 7.000 TL'nin altına düşünce.
- **Özet:** her akşam günün fiyatları.
- **Fiyat kaynağı:** Travelpayouts/Aviasales veri servisi (son aramalarda görülen fiyatlar,
  her tarihte yok), açık olduğunda Google Flights.
- Aviasales günde 6, Google 2 koşuda (GitHub geciktirebilir), GitHub Actions. Durum `bot-state` dalında.

Her yön ayrı taranır, gidiş + dönüş eşleşmeleri yerelde hesaplanır. Alarm ve özetten
önce seçilen iki uçuş yeniden sorgulanır.

## Ayarlar (`avrupa/config.json`)

| Ayar | Anlamı |
|---|---|
| `koltuk` | Koltuk alan yolcu (2 yetişkin + 1 çocuk = 3) |
| `bagaj_tl` | Tek yön, kişi başı bagajlı paket farkı (tahmin) |
| `kara_yolu_eur` | Şehirler arası kişi başı tren/otobüs (tahmin) |
| `esik_kisi_basi_tl` | Alarm sınırı |
| `ozet_saati` | Özet bu saatten sonraki ilk koşuda gider |

## Kurulum

1. Telegram'da bota bir mesaj gönder (chat id buradan kendiliğinden bulunur).
2. Settings → Secrets and variables → Actions: `TELEGRAM_BOT_TOKEN` ve
   `TRAVELPAYOUTS_TOKEN` (Travelpayouts → Profile → API token).

`TELEGRAM_CHAT_ID` isteğe bağlıdır; verilirse o kullanılır.

```bash
pip install -r requirements.txt pytest
python -m pytest -q
python -m avrupa.bot --limit 5 --sessiz   # deneme
python -m avrupa.bot --rapor              # kayıtlı en iyi seçenekler
```
