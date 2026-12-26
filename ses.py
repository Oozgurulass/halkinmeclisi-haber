#!/usr/bin/env python3
"""TV haber kuşağı için akıştaki haberleri seslendirir. Kullanım: python3 ses.py [ek.json ...]
Ses modeli ilk çalışmada GitHub'dan iner (129 MB, Supertonic 3, OpenRAIL-M). Çıktı: ses/<anahtar>.mp3 ve ses.json. Seslendirilmiş haber yeniden seslendirilmez."""
import datetime as dt, hashlib, json, os, re, subprocess, sys, tarfile, urllib.request, wave

MODEL = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
ADRES = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{MODEL}.tar.bz2"
YER = os.path.join(os.environ.get("HM_SES_MODELI", "/tmp/hm-ses"), MODEL)
KADIN, ERKEK = 0, 8
simdi = dt.datetime.now(dt.timezone(dt.timedelta(hours=3)))

BIR = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
ON = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
HARF = dict(zip("ABCÇDEFGHIİJKLMNOÖPRSŞTUÜVYZ", "a be ce çe de e fe ge he ı i je ke le me ne o ö pe re se şe te u ü ve ye ze".split()))
KISA = {"TÜRK-İŞ": "Türk iş", "HAK-İŞ": "Hak iş", "DİSK-AR": "Disk ar", "TL": "lira", "SGK": "se ge ka", "KPSS": "ka pe se se", "YKS": "ye ka se", "ÇKS": "çe ka se", "LPG": "el pi ci", "ABD": "a be de", "AB": "a be", "km": "kilometre", "kg": "kilogram", "cm": "santimetre"}
SOZCUK = {"AFAD", "TÜİK", "TOKİ", "BAĞKUR", "NATO", "TOBB", "TEDAŞ", "ÇEDAŞ", "ANA", "AKOM", "ASKİ", "İSKİ", "BOTAŞ"}


def sayi(x):
    x = int(x)
    if not x:
        return "sıfır"
    s = ""
    for b, a in ((10**12, "trilyon"), (10**9, "milyar"), (10**6, "milyon"), (1000, "bin")):
        if x >= b:
            q = x // b
            s += ("" if a == "bin" and q == 1 else sayi(q) + " ") + a + " "
            x %= b
    if x >= 100:
        s += ("" if x // 100 == 1 else BIR[x // 100] + " ") + "yüz "
        x %= 100
    return re.sub(r"\s+", " ", s + ON[x // 10] + " " + BIR[x % 10]).strip()


def okunus(t):
    """Rakam ve kısaltmaları okunduğu gibi yazar: 17 bin 142 -> on yedi bin yüz kırk iki."""
    t = t.replace("’", "'").replace("“", "").replace("”", "").replace('"', "").replace("…", "")
    t = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", t)
    t = re.sub(r"%\s?(?=\d)", "yüzde ", t)
    t = re.sub(r"\b([01]?\d|2[0-3])[.:]([0-5]\d)\b", lambda m: sayi(m[1]) + ("" if m[2] == "00" else " " + sayi(m[2])), t)
    t = re.sub(r"(\d+),(\d+)", lambda m: sayi(m[1]) + " virgül " + ("sıfır " if m[2][0] == "0" and len(m[2]) > 1 else "") + sayi(m[2]), t)
    t = re.sub(r"(\d)-(?=\d)", r"\1 ", t)
    t = re.sub(r"(\d+)'?", lambda m: sayi(m[1]), t)
    t = re.sub(r"\b([A-ZÇĞİÖŞÜ]) (?=sınıfı|grubu|plaka)", lambda m: HARF.get(m[1], m[1]) + " ", t)
    for a, b in KISA.items():
        t = re.sub(rf"\b{a}\b", b, t)
    t = re.sub(r"\b[A-ZÇĞİÖŞÜ]{2,5}\b", lambda m: m[0].replace("I", "ı").replace("İ", "i").lower().capitalize() if m[0] in SOZCUK else (" ".join(HARF.get(h, h) for h in m[0]) if len(m[0]) <= 4 else m[0]), t)
    return re.sub(r"\s+", " ", t).strip()


def anahtar(h):
    d = lambda s: re.sub(r"\s+", " ", s).strip()
    return hashlib.sha1((d(h["baslik"]) + "|" + d(h["ozet"])[:100]).encode()).hexdigest()[:16]


def akici(y, sr, np, orta=0.09, son=0.24):
    """Uzun duraksamaları kısaltır: söz arası en çok 0,09, cümle sonu en çok 0,24 saniye."""
    w = int(sr * 0.01)
    n = len(y) // w
    e = np.sqrt((y[: n * w].reshape(n, w) ** 2).mean(1))
    s = e < 0.012 * max(e.max() / 0.25, 0.6)
    p, i = [], 0
    while i < n:
        j = i
        while j < n and s[j] == s[i]:
            j += 1
        x, u = y[i * w : j * w], (j - i) * 0.01
        if s[i]:
            m = int((0.04 if i == 0 or j == n else (min(u, orta) if u < 0.34 else son)) * sr)
            if len(x) > m:
                a, f = m // 2, int(0.012 * sr)
                x = np.concatenate([x[:a], x[len(x) - (m - a) :]]).copy()
                f = min(f, a)
                r = np.linspace(0, 1, f)
                x[a - f : a] *= r[::-1]
                x[a : a + f] *= r[: len(x[a : a + f])]
        p.append(x)
        i = j
    return np.concatenate(p)


def model():
    try:
        import numpy, sherpa_onnx  # noqa
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "numpy", "sherpa-onnx"], check=True)
    import numpy as np, sherpa_onnx as s
    if not os.path.exists(YER + "/vocoder.int8.onnx"):
        os.makedirs(os.path.dirname(YER), exist_ok=True)
        subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", YER + ".tar.bz2", ADRES], check=True)
        tarfile.open(YER + ".tar.bz2").extractall(os.path.dirname(YER), filter="data")
    c = s.OfflineTtsSupertonicModelConfig(*[f"{YER}/{d}" for d in ("duration_predictor.int8.onnx", "text_encoder.int8.onnx", "vector_estimator.int8.onnx", "vocoder.int8.onnx", "tts.json", "unicode_indexer.bin", "voice.bin")])
    return np, s, s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(supertonic=c, num_threads=os.cpu_count() or 2)))


def oku(m, metin, kim, cikti):
    np, s, t = m
    g = s.GenerationConfig()
    g.sid, g.speed, g.num_steps, g.extra = kim, 1.1, 24, {"lang": "tr"}
    a = t.generate(metin, g)
    y = akici(np.array(a.samples, dtype="float32"), a.sample_rate, np)
    sure = len(y) / a.sample_rate
    if not 0.04 <= sure / len(metin) <= 0.11:
        raise ValueError(f"süre tuhaf: {sure:.1f} sn, {len(metin)} harf")
    with wave.open("/tmp/hm-ses.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(a.sample_rate)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/hm-ses.wav", "-af", "highpass=f=75,equalizer=f=200:t=q:w=1:g=1.5,equalizer=f=3500:t=q:w=1.2:g=2,acompressor=threshold=0.12:ratio=3:attack=8:release=150:makeup=2,loudnorm=I=-16:TP=-1.5", "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "64k", "-map_metadata", "-1", cikti], check=True)
    return round(sure, 1)


if __name__ == "__main__":
    os.makedirs("ses", exist_ok=True)
    kayit = json.load(open("ses.json", encoding="utf-8")) if os.path.exists("ses.json") else []
    haber = json.load(open("akis.json", encoding="utf-8"))
    for f in sys.argv[1:]:
        haber += json.load(open(f, encoding="utf-8"))
    var, m, n = {k["anahtar"] for k in kayit}, None, 0
    for h in reversed(haber):
        a = anahtar(h)
        if a in var:
            continue
        m = m or model()
        b = h["baslik"].strip().rstrip(".")
        metin = okunus(b + ("" if b[-1] in "?!" else ".") + " " + h["ozet"])
        ilk = ERKEK if kayit and kayit[-1]["spiker"] == "kadın" else KADIN
        for kim in (ilk, KADIN if ilk == ERKEK else ERKEK):
            try:
                s = oku(m, metin, kim, f"ses/{a}.mp3")
                kayit.append({"anahtar": a, "baslik": h["baslik"], "sure": s, "spiker": "kadın" if kim == KADIN else "erkek", "tarih": simdi.date().isoformat()})
                var.add(a); n += 1
                print(f"{s:5.1f} sn  {h['baslik'][:70]}")
                break
            except Exception as e:  # bir haber okunamazsa ötekiler beklemesin
                print(f"OLMADI ({e}): {h['baslik'][:60]}")
    sinir = (simdi.date() - dt.timedelta(days=8)).isoformat()
    kayit = [k for k in kayit if k["tarih"] >= sinir and os.path.exists(f"ses/{k['anahtar']}.mp3")]
    kalan = {k["anahtar"] + ".mp3" for k in kayit}
    for d in os.listdir("ses"):
        if d not in kalan:
            os.remove("ses/" + d)
    json.dump(kayit, open("ses.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{n} haber seslendirildi, toplam {len(kayit)} ses var.")
