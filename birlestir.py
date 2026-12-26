#!/usr/bin/env python3
"""Başka bir çalışmada hazırlanan yeni sesleri depodakilere ekler. Kullanım: birlestir.py yeni.json ses-klasoru"""
import json, os, shutil, sys

l = json.load(open("ses.json", encoding="utf-8"))
var = {k["anahtar"]: k.get("surum", 0) for k in l}
for k in json.load(open(sys.argv[1], encoding="utf-8")):
    y = f"{sys.argv[2]}/{k['anahtar']}.mp3"
    if k.get("surum", 0) > var.get(k["anahtar"], 0) and k.get("surum", 0) >= 3 and os.path.exists(y):
        shutil.copy(y, "ses/")
        l = [x for x in l if x["anahtar"] != k["anahtar"]] + [k]
json.dump(l, open("ses.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
