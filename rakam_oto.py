#!/usr/bin/env python3
"""Kira artış sınırını ayda bir kendisi bulur. TÜİK oranı ayın 3'ünde açıklar; iki ayrı yayın aynı oranı yazınca kaydedilir."""
import collections, json, re, subprocess, sys
import haber


def bul(v):
    say = collections.defaultdict(set)
    for x in v.values():
        t = haber.kucult(x["baslik"] + " " + x["not"])
        if not re.search(r"kira (artış|zam)", t) or not re.search(r"belli oldu|açıklandı|tüik|oldu", t):
            continue
        for a, b in re.findall(r"(?:yüzde|%)\s?(\d{1,3})[.,](\d{1,2})\b", t):
            say[f"{a}.{b}"].add(x["kanal"])
    s = sorted(((len(k), d) for d, k in say.items() if len(k) >= 2), reverse=True)
    # Yıllık enflasyon da aynı haberde geçer; iki oran eşit sayıda yayında geçiyorsa yazılmaz.
    return s[0][1] if s and (len(s) < 2 or s[0][0] > s[1][0]) else None


def main():
    ay = json.load(open("rakamlar.json", encoding="utf-8")).get("kira", {}).get("tarih", "")[:7]
    if ay == f"{haber.simdi:%Y-%m}" or haber.simdi.day < 3:
        print("Kira oranı güncel."); return
    d = bul(haber.siteler())
    print("Kira oranı:", d or "henüz iki yayında bulunamadı")
    if d:
        subprocess.run([sys.executable, "rakam.py", f"kira={d}"])


if __name__ == "__main__":
    main()
