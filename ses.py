#!/usr/bin/env python3
"""TV haber kuşağı için akıştaki haberleri seslendirir. Kullanım: python3 ses.py [ek.json ...]
Ses modeli ilk çalışmada GitHub'dan iner (129 MB, Supertonic 3, OpenRAIL-M). Çıktı: ses/<anahtar>.mp3 ve ses.json. Seslendirilmiş haber yeniden seslendirilmez."""
import datetime as dt, hashlib, json, os, re, subprocess, sys, tarfile, time, urllib.request, wave

MODEL = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"
ADRES = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/{MODEL}.tar.bz2"
YER = os.path.join(os.environ.get("HM_SES_MODELI", "/tmp/hm-ses"), MODEL)
# Kendi spikerlerimiz: modelin hazır tonlarının karışımıdır, gerçek bir kişinin sesi değildir. hiz: konuşma hızı.
SPIKER = {
    "ana": {"ad": "Ana haber spikeri (kadın)", "ton": {2: 1}, "hiz": 1.0},
    "sondakika": {"ad": "Son dakika sesi", "ton": {8: 0.5, 9: 0.5}, "hiz": 1.1},
    "ekonomi": {"ad": "Ekonomi sunucusu", "ton": {2: 0.5, 4: 0.5}, "hiz": 1.05},
    "gundem": {"ad": "Gündem ve gün sonu sunucusu", "ton": {0: 0.5, 4: 0.5}, "hiz": 1.03},
}
# Site sahibi en doğal sesin bütün haberleri okumasını istedi. Başka sunucu istenirse konu buraya yazılır: {"Ekonomi": "ekonomi"}
KONU = {}
# Spiker ya da okuma yöntemi değişince artırılır: akıştaki haberler yeni sesle bir kez daha okunur.
SURUM = 2
# Metin birkaç kez okunur, en zayıf cümlesi en doğal çıkan okuma kullanılır. YETER: bu puanı bulunca durur.
DENEME, YETER = 5, 4.0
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
    t = re.sub(r"(?<=\w)'(?=\w)", "", t)  # kesme işareti ekten önce tutukluk yapar: me he pe'li -> me he peli
    t = t.replace("I", "ı")  # model büyük I harfini i okur: Iğdır, Isparta, Irak yanlış çıkar
    return re.sub(r"\s+", " ", t).strip()


def anahtar(h):
    d = lambda s: re.sub(r"\s+", " ", s).strip()
    return hashlib.sha1((d(h["baslik"]) + "|" + d(h["ozet"])[:100]).encode()).hexdigest()[:16]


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


def sinirlar(y, sr, np, uzunluk):
    """Tek solukta okunan metinde cümle aralarını bulur: beklenen yere yakın en uzun sessizlik. Döner: [(bitiş, başlangıç)] saniye."""
    w = int(sr * 0.01)
    n = len(y) // w
    e = np.sqrt((y[: n * w].reshape(n, w) ** 2).mean(1))
    ses_var = np.where(e > 0.06 * np.percentile(e, 95))[0]
    bas, son = ses_var[0], ses_var[-1]
    bos = [(int(p) + 1, int(q)) for p, q in zip(ses_var[:-1], ses_var[1:]) if q - p > 12]
    top, c, alt = sum(uzunluk), 0, bas
    cikti = []
    for u in uzunluk[:-1]:
        c += u
        bek = bas + (son - bas) * c / top
        aday = [(q - p - 0.35 * abs((p + q) / 2 - bek), p, q) for p, q in bos if p > alt and abs((p + q) / 2 - bek) < 0.14 * (son - bas)]
        if not aday:
            raise ValueError("cümle arası bulunamadı")
        _, p, q = max(aday)
        cikti.append((p * 0.01, q * 0.01)); alt = q
    return bas * 0.01, son * 0.01, cikti


_olcer = None


def dogallik(y, sr):
    """Doğallık puanı (1-5, UTMOS22 Strong, MIT lisanslı). Ölçer kurulamazsa None döner, seslendirme ölçümsüz sürer."""
    global _olcer
    if _olcer is None:
        try:
            try:
                import torch, torchaudio  # noqa
            except ImportError:
                subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "torch", "torchaudio"], check=True, timeout=240)
            import torch, torchaudio
            d = os.path.join(os.path.dirname(YER), "SpeechMOS")
            os.makedirs(os.path.dirname(YER), exist_ok=True)
            if not os.path.exists(d + "/utmos.pt"):
                if not os.path.exists(d):
                    subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/tarepan/SpeechMOS", d], check=True, timeout=60)
                subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", d + "/utmos.tmp", "https://github.com/tarepan/SpeechMOS/releases/download/v1.0.0/utmos22_strong_step7459_v1.pt"], check=True, timeout=200)
                os.rename(d + "/utmos.tmp", d + "/utmos.pt")
            sys.path.insert(0, d)
            from speechmos.utmos22.strong.model import UTMOS22Strong
            g = UTMOS22Strong(); g.load_state_dict(torch.load(d + "/utmos.pt", map_location="cpu")); g.eval()
            _olcer = lambda y, sr: float(g(torchaudio.functional.resample(torch.tensor(y)[None], sr, 16000), 16000)[0].detach())
        except Exception as e:
            print(f"Ölçer kurulamadı, ölçümsüz sürüyor: {e}", flush=True)
            _olcer = lambda y, sr: None
    return _olcer(y, sr)


def oku(m, parcalar, kim, cikti):
    """parcalar: [(yazı, başlık mı)]. Metin tek solukta okunur ki tonlama doğal aksın; altyazı zamanları cümle aralarından çıkar. Döner: (süre, altyazı)."""
    np, s, t = m
    v = SPIKER[kim]
    metinler = [x if x[-1] in ".!?" else x + "." for x in (okunus(p) for p, _ in parcalar)]
    metin = " ".join(metinler)
    en, iyi, hata = -1, None, None
    for deneme in range(DENEME):
        g = s.GenerationConfig()
        g.sid, g.speed, g.num_steps, g.silence_scale, g.extra = list(SPIKER).index(kim), v["hiz"], 24, 1.0, {"lang": "tr"}
        a = t.generate(metin, g)
        sr = a.sample_rate
        y = np.array(a.samples, dtype="float32")
        try:
            if not 0.035 <= len(y) / sr / len(metin) <= 0.13:
                raise ValueError(f"süre tuhaf: {len(y) / sr:.1f} sn, {len(metin)} harf")
            bas, son, ara = sinirlar(y, sr, np, [len(x) for x in metinler])
        except ValueError as h:
            hata = h
            continue
        kes = list(zip([bas] + [q for _, q in ara], [p for p, _ in ara] + [son]))
        P = [dogallik(y[int(p * sr) : int(q * sr)], sr) for p, q in kes]
        if None in P:
            iyi = y, bas, son, ara
            break
        if min(P) > en:
            en, iyi = min(P), (y, bas, son, ara)
        if en >= YETER:
            break
    if iyi is None:
        raise hata
    oku.puan = round(en, 2)
    y, bas, son, ara = iyi
    k = max(0.0, bas - 0.15)
    y = y[int(k * sr) : int((son + 0.25) * sr)]
    z = len(y) / sr
    uc = [bas] + [q for _, q in ara]
    bit = [p for p, _ in ara] + [son]
    alt = [[round(float(p - k), 2), round(float(q - k), 2), yazi] for p, q, (yazi, _) in zip(uc, bit, parcalar)]
    P = [y]
    y = np.concatenate(P)
    with wave.open("/tmp/hm-ses.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/hm-ses.wav", "-af", "highpass=f=60,acompressor=threshold=0.18:ratio=1.8:attack=15:release=200,loudnorm=I=-16:TP=-1.5:LRA=11", "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "96k", "-map_metadata", "-1", cikti], check=True)
    return round(z, 1), alt


if __name__ == "__main__":
    os.makedirs("ses", exist_ok=True)
    kayit = json.load(open("ses.json", encoding="utf-8")) if os.path.exists("ses.json") else []
    haber = json.load(open("akis.json", encoding="utf-8"))
    for f in sys.argv[1:]:
        haber += json.load(open(f, encoding="utf-8"))
    # Doğal ses (gemini.py) haber gönderilince GitHub'da kendiliğinden okunur. Çalışıyorsa önce o beklenir, okuyamadığı haber burada okunur.
    if any(k.get("motor") == "gemini" for k in kayit):
        for _ in range(16):
            tamam = {k["anahtar"] for k in kayit if k.get("surum", 0) >= SURUM}
            if all(anahtar(h) in tamam for h in haber):
                break
            time.sleep(30)
            subprocess.run(["git", "pull", "-q", "--rebase", "--autostash"], check=False)
            kayit = json.load(open("ses.json", encoding="utf-8"))
    var, m, n = {k["anahtar"] for k in kayit if k.get("surum", 0) >= SURUM}, None, 0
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
        kayit = [k for k in kayit if k["anahtar"] != a]
        kayit.append({"anahtar": a, "v": hashlib.md5(open(f"ses/{a}.mp3", "rb").read()).hexdigest()[:8], "puan": oku.puan, "baslik": h["baslik"], "sure": s, "spiker": kim, "surum": SURUM, "tarih": simdi.date().isoformat(), "alt": alt})
        var.add(a); n += 1
        json.dump(kayit, open("ses.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print(f"{s:5.1f} sn  doğallık {oku.puan}  {h['baslik'][:60]}", flush=True)
    sinir = (simdi.date() - dt.timedelta(days=8)).isoformat()
    kayit = [k for k in kayit if k["tarih"] >= sinir and os.path.exists(f"ses/{k['anahtar']}.mp3")]
    kalan = {k["anahtar"] + ".mp3" for k in kayit}
    for d in os.listdir("ses"):
        if d not in kalan:
            os.remove("ses/" + d)
    json.dump(kayit, open("ses.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"{n} haber seslendirildi, toplam {len(kayit)} ses var.")
