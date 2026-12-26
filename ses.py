#!/usr/bin/env python3
"""TV haber kuşağı için akıştaki haberleri seslendirir. Kullanım: python3 ses.py [ek.json ...]
Ses modeli ilk çalışmada GitHub'dan iner (129 MB, Supertonic 3, OpenRAIL-M). Çıktı: ses/<anahtar>.mp3 ve ses.json. Seslendirilmiş haber yeniden seslendirilmez."""
import datetime as dt, hashlib, json, os, re, subprocess, sys, tarfile, urllib.request, wave

MODEL = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
ADRES = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{MODEL}.tar.bz2"
YER = os.path.join(os.environ.get("HM_SES_MODELI", "/tmp/hm-ses"), MODEL)
# Kendi spikerlerimiz: modelin hazır tonlarının karışımıdır, gerçek bir kişinin sesi değildir. hiz: konuşma hızı, vurgu: başlığın dB farkı.
SPIKER = {
    "ana": {"ad": "Ana haber spikeri", "ton": {9: 1}, "hiz": 1.04, "vurgu": 1.5},
    "sondakika": {"ad": "Son dakika sesi", "ton": {8: 0.5, 9: 0.5}, "hiz": 1.1, "vurgu": 2.5},
    "ekonomi": {"ad": "Ekonomi sunucusu", "ton": {2: 0.5, 4: 0.5}, "hiz": 1.05, "vurgu": 1.5},
    "gundem": {"ad": "Gündem ve gün sonu sunucusu", "ton": {0: 0.5, 4: 0.5}, "hiz": 1.03, "vurgu": 1.2},
}
# Site sahibi en doğal sesin bütün haberleri okumasını istedi. Başka sunucu istenirse konu buraya yazılır: {"Ekonomi": "ekonomi"}
KONU = {}
# Duraklar (saniye): söz arası, cümle sonu, başlıktan sonra.
DURAK = {"soz": 0.11, "cumle": 0.30, "baslik": 0.42}
simdi = dt.datetime.now(dt.timezone(dt.timedelta(hours=3)))

BIR = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
ON = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
HARF = dict(zip("ABCÇDEFGHIİJKLMNOÖPRSŞTUÜVYZ", "a be ce çe de e fe ge he ı i je ke le me ne o ö pe re se şe te u ü ve ye ze".split()))
KISA = {"IBAN": "iban", "IMF": "i me fe", "TÜRK-İŞ": "Türk iş", "HAK-İŞ": "Hak iş", "DİSK-AR": "Disk ar", "TL": "lira", "SGK": "se ge ka", "KPSS": "ka pe se se", "YKS": "ye ka se", "ÇKS": "çe ka se", "LPG": "el pi ci", "ABD": "a be de", "AB": "a be", "km": "kilometre", "kg": "kilogram", "cm": "santimetre"}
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


def sozluk():
    """okunus.json: yanlış okunan özel adlar için {"yazılışı": "okunuşu"}."""
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "okunus.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def okunus(t):
    """Rakam ve kısaltmaları okunduğu gibi yazar: 17 bin 142 -> on yedi bin yüz kırk iki."""
    for a, b in sozluk().items():
        t = re.sub(rf"(?<!\w){re.escape(a)}(?!\w)", b, t)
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
    t = t.replace("I", "ı")  # model büyük I harfini i okur: Iğdır, Isparta, Irak yanlış çıkar
    return re.sub(r"\s+", " ", t).strip()


def anahtar(h):
    d = lambda s: re.sub(r"\s+", " ", s).strip()
    return hashlib.sha1((d(h["baslik"]) + "|" + d(h["ozet"])[:100]).encode()).hexdigest()[:16]


def akici(y, sr, np, orta=DURAK["soz"], son=0.24):
    """Uzun duraksamaları kısaltır: söz arası ve cümle sonu DURAK ayarına göre."""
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
    b = open(YER + "/voice.bin", "rb").read()
    d = np.frombuffer(b[:48], "<i8")
    n = int(d[0] * d[1] * d[2])
    T, P = np.frombuffer(b[48 : 48 + n * 4], "<f4").reshape(d[:3]), np.frombuffer(b[48 + n * 4 :], "<f4").reshape(d[3:])
    kar = lambda X: np.stack([sum(w * X[i] for i, w in v["ton"].items()) for v in SPIKER.values()]).astype("<f4")
    with open("/tmp/hm-tonlar.bin", "wb") as f:
        f.write(np.array([len(SPIKER), *d[1:3], len(SPIKER), *d[4:]], "<i8").tobytes() + kar(T).tobytes() + kar(P).tobytes())
    c = s.OfflineTtsSupertonicModelConfig(*[f"{YER}/{d}" for d in ("duration_predictor.int8.onnx", "text_encoder.int8.onnx", "vector_estimator.int8.onnx", "vocoder.int8.onnx", "tts.json", "unicode_indexer.bin")], "/tmp/hm-tonlar.bin")
    return np, s, s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(supertonic=c, num_threads=os.cpu_count() or 2)))


def cumleler(t):
    """Metni cümlelere böler; 5.7 gibi sayılarda ve kısaltmalarda bölmez."""
    return [c.strip() for c in re.split(r"(?<=[.!?…])\s+(?=[A-ZÇĞİÖŞÜ0-9“\"])", t.strip()) if c.strip()]


def oku(m, parcalar, kim, cikti):
    """parcalar: [(yazı, başlık mı)]. Her cümle ayrı okunur; altyazı zamanları buradan çıkar. Döner: (süre, altyazı)."""
    np, s, t = m
    v = SPIKER[kim]
    P, alt, z = [], [], 0.15
    for n, (yazi, bas) in enumerate(parcalar):
        metin = okunus(yazi)
        if metin[-1] not in ".!?":
            metin += "."
        for deneme in range(3):
            g = s.GenerationConfig()
            g.sid, g.speed, g.num_steps, g.extra = list(SPIKER).index(kim), v["hiz"] * (0.97 if bas else 1), 24, {"lang": "tr"}
            a = t.generate(metin, g)
            sr = a.sample_rate
            y = akici(np.array(a.samples, dtype="float32"), sr, np)
            if 0.035 <= len(y) / sr / len(metin) <= 0.13:
                break
        else:
            raise ValueError(f"süre tuhaf: {len(y) / sr:.1f} sn, {len(metin)} harf")
        y = y / max(1e-4, np.sqrt((y**2).mean())) * 0.09 * (10 ** (v["vurgu"] / 20) if bas else 1)
        if not P:
            P.append(np.zeros(int(z * sr), "float32"))
        alt.append([round(z, 2), round(z + len(y) / sr, 2), yazi])
        ara = 0 if n == len(parcalar) - 1 else DURAK["baslik"] if bas else DURAK["cumle"]
        P += [y, np.zeros(int(ara * sr), "float32")]
        z += len(y) / sr + ara
    y = np.concatenate(P)
    with wave.open("/tmp/hm-ses.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/hm-ses.wav", "-af", "highpass=f=65,equalizer=f=150:t=q:w=1:g=2,equalizer=f=350:t=q:w=1.2:g=-1.5,equalizer=f=3400:t=q:w=1.1:g=2.5,acompressor=threshold=0.1:ratio=3:attack=6:release=140:makeup=2,loudnorm=I=-16:TP=-1.5:LRA=7", "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "80k", "-map_metadata", "-1", cikti], check=True)
    return round(z, 1), alt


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
        kim = KONU.get(h.get("kategori"), "ana")
        try:
            s, alt = oku(m, [(h["baslik"].strip(), True)] + [(c, False) for c in cumleler(h["ozet"])], kim, f"ses/{a}.mp3")
        except Exception as e:  # bir haber okunamazsa ötekiler beklemesin, sonraki turda yeniden denenir
            print(f"OLMADI ({e}): {h['baslik'][:60]}")
            continue
        kayit.append({"anahtar": a, "baslik": h["baslik"], "sure": s, "spiker": kim, "tarih": simdi.date().isoformat(), "alt": alt})
        var.add(a); n += 1
        json.dump(kayit, open("ses.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"{s:5.1f} sn  {kim:9} {h['baslik'][:60]}", flush=True)
    sinir = (simdi.date() - dt.timedelta(days=8)).isoformat()
    kayit = [k for k in kayit if k["tarih"] >= sinir and os.path.exists(f"ses/{k['anahtar']}.mp3")]
    kalan = {k["anahtar"] + ".mp3" for k in kayit}
    for d in os.listdir("ses"):
        if d not in kalan:
            os.remove("ses/" + d)
    json.dump(kayit, open("ses.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{n} haber seslendirildi, toplam {len(kayit)} ses var.")
