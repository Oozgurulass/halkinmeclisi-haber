#!/usr/bin/env python3
"""Günün rakamlarını denetleyip rakamlar.json dosyasına yazar.
Kullanım: python3 rakam.py benzin=79.40 motorin=91.30 [kira=31.13]
Benzin ve motorin bugünün, kira içinde bulunulan ayın rakamıdır."""
import datetime as dt, json, sys

SINIR = {"benzin": (10, 1000, 0.15), "motorin": (10, 1000, 0.15), "kira": (1, 200, 0.25)}
KAYNAK = {"benzin": "Petrol Ofisi Sivas listesi", "motorin": "Petrol Ofisi Sivas listesi", "kira": "TÜİK on iki aylık ortalama"}
bugun = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
v = json.load(open("rakamlar.json", encoding="utf-8"))
hata = []
for a in sys.argv[1:]:
    k, _, d = a.partition("=")
    try:
        d = float(d)
        az, cok, oran = SINIR[k]
    except (ValueError, KeyError):
        hata.append(f"{a}: anlaşılmadı, örnek: benzin=79.40"); continue
    e = v.get(k, {}).get("deger")
    if not az <= d <= cok or (e and abs(d - e) / e > oran):
        hata.append(f"{k}: {d} eski rakamdan ({e}) çok farklı, yazılmadı. Yeniden kontrol et"); continue
    v[k] = {"deger": d, "tarih": (bugun.replace(day=1) if k == "kira" else bugun).isoformat(), "kaynak": KAYNAK[k]}
if hata or len(sys.argv) < 2:
    print("YAZILMADI\n" + "\n".join(hata)); sys.exit(1)
json.dump(v, open("rakamlar.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("Rakamlar yazıldı.")
