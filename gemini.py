#!/usr/bin/env python3
"""Haberleri Google Gemini'nin doğal kadın sesiyle okutur. GitHub'da kendiliğinden çalışır (.github/workflows/seslendir.yml).
Anahtar depoda durmaz, GitHub'ın gizli ayarındadır (GEMINI_API_KEY). Günlük ücretsiz hak 10 istektir. Hak bittiyse haber sessiz kalmaz: ses.py sesiyle hemen okunur, hak yenilenince doğal sesle değiştirilir."""
import base64, io, json, os, re, subprocess, sys, time, urllib.error, urllib.request, wave
import numpy as np
import hak
from ses import anahtar, cumleler, okunus, simdi, sinirlar, sozluk
import datetime as dt

SURUM, SES, MODEL = 3, "Kore", os.environ.get("GEMINI_MODEL") or "gemini-3.8-flash-tts"
# Kısa tutulur: uzun tarif, sesin haberden habere değişmesine yol açar.
TARZ = "Calm professional Turkish TV news anchor, steady pace."
GRUP = 4  # bir istekte okunan haber. Daha kalabalık grupta ses sona doğru kalınlaşıyor (28.12.2026 ölçümü: 216 Hz ile başlayıp 176 Hz ile bitti)


class HakBitti(Exception):
    pass


_modeller = None


def modeller():
    """Aynı sesi (Kore) okuyabilen Google modelleri. Her modelin günlük ücretsiz hakkı ayrıdır; birinin hakkı bitince sıradaki denenir."""
    global _modeller
    if _modeller is None:
        _modeller = [MODEL]
        try:
            r = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000", headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
            l = [m["name"].split("/")[-1] for m in json.load(urllib.request.urlopen(r, timeout=30)).get("models", [])]
            _modeller += sorted((m for m in l if "tts" in m and m != MODEL), key=lambda m: ("flash" not in m, [-int(x) for x in re.findall(r"\d+", m)[:2]]))
        except (OSError, ValueError, KeyError) as e:
            print("Model listesi alınamadı:", e)
        print("Ses modelleri:", ", ".join(_modeller), flush=True)
    return _modeller


def iste(metin):
    """Google'dan ses ister, (dalga, örnek hızı) döner. Hakkı biten ya da çalışmayan model listeden düşer."""
    while modeller():
        try:
            return tek_iste(metin, modeller()[0])
        except (HakBitti, RuntimeError, OSError) as e:
            print(f"{_modeller.pop(0)} kullanılamadı:", str(e)[:260], flush=True)
    raise HakBitti("hiçbir modelde hak kalmadı")


def tek_iste(metin, model):
    if "3.8" not in model:  # eski modeller tarifi ayrı alanda almaz, metnin başında alır
        return eski_iste(metin, model)
    govde = {"model": model, "input": [{"type": "user_input", "content": [{"type": "text", "text": metin, "annotations": [{"type": "speech_metadata", "style": TARZ}]}]}],
             "response_format": {"type": "audio"}, "generation_config": {"speech_config": [{"voice": SES}]}}
    r = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/interactions", json.dumps(govde).encode(), {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    c = gonder(r)
    b = next(x["data"] for s in reversed(c["steps"]) if s.get("type") == "model_output" for x in s["content"] if x.get("type") == "audio")
    return coz(base64.b64decode(b))


def eski_iste(metin, model):
    govde = {"contents": [{"parts": [{"text": "Read aloud in Turkish as a " + TARZ[0].lower() + TARZ[1:] + "\n\n" + metin.replace("<long pause>", "[long pause]")}]}],
             "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": SES}}}}}
    r = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", json.dumps(govde).encode(), {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    c = gonder(r)
    try:
        return coz(base64.b64decode(next(x["inlineData"]["data"] for x in c["candidates"][0]["content"]["parts"] if "inlineData" in x)))
    except (KeyError, IndexError, StopIteration):
        raise RuntimeError("ses gelmedi: " + json.dumps(c)[:200])


def gonder(r):
    for deneme in range(3):
        try:
            return json.load(urllib.request.urlopen(r, timeout=300))
        except urllib.error.HTTPError as e:
            yazi = e.read().decode("utf-8", "replace")[:400]
            if e.code == 429 and (deneme == 2 or "per day" in yazi):
                raise HakBitti(yazi)
            if e.code not in (429, 500, 502, 503, 504) or deneme == 2:
                raise RuntimeError(f"Google {e.code}: {yazi}")
            time.sleep(65)


def coz(b):
    if b[:4] == b"RIFF":
        w = wave.open(io.BytesIO(b))
        y = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels()).mean(1)
        return (y / 32768).astype("float32"), w.getframerate()
    return (np.frombuffer(b[: len(b) // 2 * 2], "<i2") / 32768).astype("float32"), 24000


def bol(y, sr, uzunluk):
    """Birlikte okunan haberleri en uzun sessizliklerden ayırır. Uzunluklar tutmazsa hata verir."""
    if len(uzunluk) == 1:
        return [y]
    w = int(sr * 0.01)
    n = len(y) // w
    e = np.sqrt((y[: n * w].reshape(n, w) ** 2).mean(1))
    v = np.where(e > 0.05 * np.percentile(e, 95))[0]
    ara = sorted(sorted(((q - p, p, q) for p, q in zip(v[:-1], v[1:]) if q - p > 60), reverse=True)[: len(uzunluk) - 1], key=lambda x: x[1])
    if len(ara) != len(uzunluk) - 1:
        raise ValueError("haber araları bulunamadı")
    u = [0] + [(p + q) // 2 * w for _, p, q in ara] + [len(y)]
    p = [y[a:b] for a, b in zip(u, u[1:])]
    hiz = [len(x) / sr / h for x, h in zip(p, uzunluk)]
    if max(hiz) > 1.7 * min(hiz) or not 0.035 < np.median(hiz) < 0.14:
        raise ValueError("haberler karıştı")
    return p


def kaydet(y, sr, okunan, gosterilen, yol):
    """Tek haberi keser, altyazı zamanlarını bulur, MP3 yazar. Döner: (süre, altyazı)."""
    u = [len(x) for x in okunan]
    try:
        bas, son, ara = sinirlar(y, sr, np, u)
    except ValueError:  # cümle arası duyulmuyorsa altyazı cümle uzunluğuna göre bölünür
        bas, son, _ = sinirlar(y, sr, np, u[:1])
        s = [bas + (son - bas) * sum(u[: i + 1]) / sum(u) for i in range(len(u) - 1)]
        ara = [(x, x) for x in s]
    k = max(0.0, bas - 0.15)
    y = y[int(k * sr) : int((son + 0.25) * sr)]
    alt = [[round(float(p - k), 2), round(float(q - k), 2), t] for p, q, t in zip([bas] + [q for _, q in ara], [p for p, _ in ara] + [son], gosterilen)]
    with wave.open("/tmp/g.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/g.wav", "-af", "highpass=f=60,loudnorm=I=-16:TP=-1.5:LRA=11", "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "96k", "-map_metadata", "-1", yol], check=True)
    return round(len(y) / sr, 1), alt


def yaz(a, baslik, sure, alt, motor="gemini", surum=SURUM, istek=None):
    """ses.json içine haberin yeni sesini koyar."""
    l = [k for k in json.load(open("ses.json", encoding="utf-8")) if k["anahtar"] != a]
    l.append({"anahtar": a, "baslik": baslik, "sure": sure, "spiker": "ana", "surum": surum, "motor": motor, "tarih": simdi.date().isoformat(), "alt": alt, **({"istek": istek} if istek else {})})
    json.dump(l, open("ses.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))


def ozel(t):
    for x, z in sozluk().items():
        t = re.sub(rf"(?<!\w){re.escape(x)}(?!\w)", z, t)
    return t if t[-1] in ".!?" else t + "."


def oku(grup):
    try:
        y, sr = iste(" <long pause> ".join(" ".join(ozel(c) for c in p) for _, _, p in grup))
        parca = bol(y, sr, [len(okunus(" ".join(p))) for _, _, p in grup])
    except (ValueError, StopIteration) as e:
        if len(grup) == 1:
            print("OLMADI:", e, grup[0][1][:60]); return 0
        o = len(grup) // 2
        return oku(grup[:o]) + oku(grup[o:])
    n, istek = 0, f"{hak.gun()} {time.time():.0f}"
    for (a, b, p), x in zip(grup, parca):
        try:
            yaz(a, b, *kaydet(x, sr, [okunus(c) for c in p], p, f"ses/{a}.mp3"), istek=istek); n += 1
            print("tamam:", b[:70], flush=True)
        except (ValueError, IndexError) as e:
            print("OLMADI:", e, b[:60])
    return n


def yedek(is_, en_cok=12):
    """Doğal sesin yetişemediği haberleri ses.py modeliyle okur. Sürümü düşük yazılır ki doğal ses gelince yerini alsın."""
    if not is_:
        return 0
    import ses
    ses.DENEME = 3
    m, n = ses.model(), 0
    for a, b, p in is_[:en_cok]:
        try:
            sure, alt = ses.oku(m, [(c, False) for c in p], "ana", f"ses/{a}.mp3")
            yaz(a, b, sure, alt, "yedek", 2); n += 1
            print("yedek sesle okundu:", b[:70], flush=True)
        except Exception as e:  # bir haber okunamazsa ötekiler beklemesin
            print("OLMADI:", e, b[:60])
    return n


if __name__ == "__main__":
    kayit = json.load(open("ses.json", encoding="utf-8"))
    var = {k["anahtar"] for k in kayit if k.get("surum", 0) >= SURUM}
    haberler = json.load(open("akis.json", encoding="utf-8"))
    # Haber bir kez ve tam okunur: ayrıntılı anlatım. Anlatımı olmayan haberde başlık ve özet okunur.
    is_ = []
    for h in haberler:
        if (h.get("yayin") or {}).get("anlatim"):
            is_.append((anahtar({"baslik": h["baslik"], "ozet": h["yayin"]["anlatim"]}), h["baslik"], cumleler(h["yayin"]["anlatim"])))
        else:
            is_.append((anahtar(h), h["baslik"], [h["baslik"].strip(), *cumleler(h["ozet"])]))
    akis = {a for a, _, _ in is_}
    is_ = [x for x in is_ if x[0] not in var][:24]
    n = 0
    # Doğal sesin günde 20 istek hakkı var (iki model, onar istek). Pay güne yayılır: payı varsa tek haber bile hemen
    # doğal sesle okunur, yoksa en az yarım grup birikmesi beklenir ve o sırada haberi yedek ses okur.
    kullanilan = len({k["istek"] for k in kayit if str(k.get("istek", "")).startswith(hak.gun())})
    en_az = 1 if kullanilan < 2 + 17 * hak.pay_orani() else GRUP // 2
    print(f"{len(is_)} haber doğal ses bekliyor, bugün {kullanilan} istek kullanıldı, en az {en_az} haberle istenecek.", flush=True)
    if os.environ.get("GEMINI_API_KEY") and len(is_) >= en_az:
        try:
            for i in range(0, len(is_), GRUP):
                if len(is_) - i < en_az:
                    break
                n += oku(is_[i : i + GRUP])
        except HakBitti as e:
            print("Bugünkü ücretsiz hak bitti.", e)
        except (RuntimeError, OSError) as e:
            print("Doğal ses alınamadı:", e)
    sesli = {k["anahtar"] for k in json.load(open("ses.json", encoding="utf-8")) if k.get("surum", 0) >= 2}
    y = yedek([x for x in is_ if x[0] in akis and x[0] not in sesli])
    print(f"{n} haber doğal sesle, {y} haber yedek sesle okundu.")
