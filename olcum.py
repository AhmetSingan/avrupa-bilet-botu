import json, logging
from datetime import date
from avrupa.bot import Bot
from avrupa.depo import Depo
logging.basicConfig(level=logging.INFO)
cfg = json.load(open("avrupa/config.json"))
cfg["kalkis"] = "IST"
import avrupa.bot as B; B.UST_USTE_HATA = 25
bot = Bot(cfg, Depo("ist.db"), None)
gunler = {date(2027,4,20), date(2027,4,29), date(2027,5,4), date(2027,5,13), date(2027,5,25),
          date(2027,6,3), date(2027,6,8), date(2027,6,17), date(2027,6,23)}
bot.bacaklar = [b for b in bot.bacaklar if b.gun in gunler
                and not {b.nereden, b.nereye} & {"CRL", "BSL"}]
print(len(bot.bacaklar))
bot.tara(len(bot.bacaklar))
