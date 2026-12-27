#!/usr/bin/env python3
"""Yeni haberleri denetler ve akis.json dosyasına ekler. Kullanım: python3 ekle.py yeni.json"""
import datetime as dt, json, re, sys
from urllib.parse import urlparse

KAT = ["Türkiye", "Dünya", "Siyaset", "Ekonomi", "Eğitim", "Sağlık", "Teknoloji", "Spor", "Yerel"]
SIMGE = ["para", "dunya", "araba", "kalp", "takvim", "belge", "top", "kep", "yuzde", "arti", "kisi", "simsek", "ev", "terazi", "fabrika", "ilac", "kopru", "kart", "bebek", "pompa", "altin", "sut", "tabak", "gunes", "yagmur", "sepet", "kar", "otobus", "agac", "telefon", "megafon", "basak"]
YASAK = ("trthaber.com", "trt.net.tr", "tbmm.gov.tr")
bugun = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).date()
yeni = json.load(open(sys.argv[1], encoding="utf-8"))
akis = json.load(open("akis.json", encoding="utf-8"))
yazilan = open("yazilanlar.txt", encoding="utf-8").read().splitlines()


def kok(t):
    t = t.lower().replace("i̇", "i")
    return {w[:5] for w in re.findall(r"\w+", t) if len(w) > 3}


def benzer(a, b):
    a, b = kok(a), kok(b)
    return len(a & b) / max(1, min(len(a), len(b)))


site = lambda u: re.sub(r"^(www|m|amp)\.", "", (urlparse(u).hostname or "").lower())
hata, nolar = [], {x["no"] for x in akis}
for i, h in enumerate(yeni):
    ad = f"{i + 1}. haber ({str(h.get('baslik'))[:45]})"
    e = []
    for k in ("no", "baslik", "ozet", "metin", "kategori", "olay_tarihi"):
        if not isinstance(h.get(k), str) or not h[k].strip():
            e.append(f"{k} boş")
    if not e:
        if not re.fullmatch(r"[a-z0-9-]{6,80}", h["no"]) or h["no"] in nolar:
            e.append("no geçersiz ya da kullanılmış")
        if not 20 <= len(h["baslik"]) <= 110: e.append("başlık 20-110 karakter olmalı")
        if not 40 <= len(h["ozet"]) <= 260: e.append("özet 40-260 karakter olmalı")
        if not 450 <= len(h["metin"]) <= 4500: e.append("metin 450-4500 karakter olmalı")
        if h["kategori"] not in KAT: e.append("kategori listede yok")
        if "—" in h["baslik"] + h["ozet"] + h["metin"]: e.append("uzun çizgi kullanma")
        if re.search(r"https?://", h["metin"]): e.append("metinde adres olmaz")
        try:
            if not 0 <= (bugun - dt.date.fromisoformat(h["olay_tarihi"])).days <= 2: e.append("olay son 2 günde olmalı")
        except ValueError:
            e.append("olay_tarihi YYYY-AA-GG olmalı")
        g = h.get("son_gun")
        if g is not None:
            try:
                if dt.date.fromisoformat(g) < bugun: e.append("son_gun geçmiş")
            except (TypeError, ValueError):
                e.append("son_gun YYYY-AA-GG ya da null olmalı")
        if h.get("son_dakika") not in (None, True, False): e.append("son_dakika true ya da false olmalı")
        if h.get("son_dakika") and h["olay_tarihi"] != bugun.isoformat(): e.append("son dakika haberi bugün olmuş olmalı")
        f = h.get("foto_ara")
        if f is not None and not (isinstance(f, list) and 1 <= len(f) <= 3 and all(isinstance(x, str) and 3 < len(x) <= 80 for x in f)):
            e.append('foto_ara eksik: haberin resmi Wikimedia Commons\'ta bu sözlerle aranır. 1-3 sözlük liste yaz, en belirgini başta, yer ve nesne adıyla, çoğunlukla İngilizce. Örnek: ["Mudurnu street view", "Mudurnu"], ["Istanbul fire engine"]. Yanlış anlaşılacak resim çıkaracak söz yazma (maç haberine kupa kutlaması gibi), kişi adı yazma')
        if not h.get("video"): e.append("video yok: gerçek haber videosu olmayan haber yayınlanmaz")
        v = h.get("video")
        if v is not None and not (isinstance(v, str) and re.fullmatch(r"https://(www\.youtube\.com/watch\?v=|youtu\.be/)[\w-]{11}", v)): e.append("video YouTube adresi ya da null olmalı")
        r = h.get("gorsel")
        if not isinstance(r, dict) or not all(isinstance(r.get(k), str) and r[k].strip() for k in ("buyuk", "kucuk", "simge")):
            e.append("gorsel eksik: buyuk, kucuk, simge")
        else:
            if len(r["buyuk"]) > 14: e.append("gorsel.buyuk en çok 14 karakter")
            if not 8 <= len(r["kucuk"]) <= 42: e.append("gorsel.kucuk 8-42 karakter olmalı")
            if r["simge"] not in SIMGE: e.append("gorsel.simge listede yok: " + ", ".join(SIMGE))
        s = {site(u) for u in h.get("kaynaklar") or [] if isinstance(u, str) and u.startswith("http")}
        if h.get("kaynak_adlari"): s = {str(x) for x in h["kaynak_adlari"]}
        if len(s) < 2: e.append("iki ayrı siteden kaynak gerekli")
        if any(x.endswith(YASAK) for x in s): e.append("bu kaynak kullanılmaz")
        es = next((b for b in yazilan if benzer(b, h["baslik"]) >= 0.6), None)
        if es: e.append("bu haber yazılmış: " + es)
        nolar.add(h["no"]); yazilan.append(h["baslik"])
    if e: hata.append(ad + ": " + ", ".join(e))
if sum(bool(h.get("son_dakika")) for h in yeni) > 2: hata.append("bir turda en çok 2 haber son dakika olabilir")
if hata:
    print("EKLENMEDİ\n" + "\n".join(hata)); sys.exit(1)
sinir = (bugun - dt.timedelta(days=4)).isoformat()
akis = yeni + [x for x in akis if x["olay_tarihi"] >= sinir]
json.dump(akis, open("akis.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
open("yazilanlar.txt", "w", encoding="utf-8").write("\n".join(yazilan[-400:]) + "\n")
print(f"{len(yeni)} haber eklendi, akışta {len(akis)} haber var.")
