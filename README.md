# Avrupa turu bilet botu

Sabiha Gökçen'den Amsterdam, Brüksel (BRU, CRL), Paris (CDG, ORY), Köln,
Düsseldorf, Zürih veya Basel'e gidiş; dönüş bu şehirlerin herhangi birinden. Bütün havayolları,
aktarmasız, 8–10 gece, gidiş 15 Nisan – 30 Haziran 2027.

- **Alarm:** kişi başı gidiş-dönüş, 20 kg bagajlı fiyat 7.000 TL'nin altına düşünce
  (Amsterdam, Brüksel, Paris; bir uç Köln ya da Düsseldorf olabilir).
- **Özet:** her akşam günün fiyatları.
- Günde 4 koşu (08:41, 14:41, 20:41, 02:41 TR), GitHub Actions. Durum `bot-state` dalında.

Her yön ayrı taranır, gidiş + dönüş eşleşmeleri yerelde hesaplanır. Alarm ve özetten
önce seçilen iki uçuş yeniden sorgulanır.

## Ayarlar (`avrupa/config.json`)

| Ayar | Anlamı |
|---|---|
| `koltuk` | Koltuk alan yolcu (2 yetişkin + 1 çocuk = 3) |
| `bagaj_tl` | Tek yön, kişi başı bagajlı paket farkı (tahmin) |
| `kara_yolu_eur` | Şehirler arası kişi başı tren/otobüs (tahmin) |
| `esik_kisi_basi_tl` | Alarm sınırı |
| `alarm_sehirleri` | Alarmda en az bir ucun olması gereken şehirler |
| `alarm_tek_uc` | Alarmda öbür uç olabilecek şehirler |
| `ozet_saati` | Özet bu saatten sonraki ilk koşuda gider |

## Kurulum

1. Telegram'da bota bir mesaj gönder (chat id buradan kendiliğinden bulunur).
2. Settings → Secrets and variables → Actions: `TELEGRAM_BOT_TOKEN`.

`TELEGRAM_CHAT_ID` isteğe bağlıdır; verilirse o kullanılır.

```bash
pip install -r requirements.txt pytest
python -m pytest -q
python -m avrupa.bot --limit 5 --sessiz   # deneme
python -m avrupa.bot --rapor              # kayıtlı en iyi seçenekler
```
