#!/usr/bin/env python3
"""Google'ın günlük ücretsiz hakkını bütün güne yayar. Hak her gün 11.00'de (Pasifik saatiyle gece yarısı) yenilenir.
Gündüz ve akşam saatlerine çok, geceye az pay düşer; harcanmayan pay sonraki saatlere kalır."""
import datetime as dt, json, os

YER = os.environ.get("HAK_DOSYA") or "/tmp/hm/hak.json"
GUNLUK = int(os.environ.get("GUNLUK_HAK") or 470)  # sınır 500, küçük bir bölümü yedek kalır


def _an():
    return dt.datetime.now(dt.timezone.utc)


def pay_orani(an=None):
    """Günün hakkının şu ana kadar kullanılabilecek bölümü, 0-1."""
    an = an or _an()
    g = (an - dt.timedelta(hours=8)).hour + an.minute / 60  # yenilenmeden bu yana geçen saat
    agirlik = [0.25 if (h + 11) % 24 < 6 else 1.0 for h in range(24)]
    return (sum(agirlik[: int(g)]) + agirlik[int(g)] * (g % 1)) / sum(agirlik)


def gun(an=None):
    return ((an or _an()) - dt.timedelta(hours=8)).date().isoformat()


def oku():
    try:
        d = json.load(open(YER, encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if d.get("gun") != gun():
        d = {"gun": gun(), "n": 0, "bitti": {}, "olmadi": d.get("olmadi", {})}
    return d


def yaz(d):
    os.makedirs(os.path.dirname(YER), exist_ok=True)
    json.dump(d, open(YER, "w", encoding="utf-8"), ensure_ascii=False)


def say():
    d = oku(); d["n"] += 1; yaz(d)


def kalan():
    """Bu saate kadar düşen paydan geriye kalan istek sayısı. Aşıldıysa eksi olur."""
    # Yenilenince 100 istek hemen açılır: gece ve sabah biriken haberler beklemeden yazılır, kalanı güne yayılır.
    return round(100 + (GUNLUK - 100) * pay_orani() - oku()["n"])


def bitti(model):
    """Günlük hakkı biten model bir saat boyunca yeniden denenmez."""
    d = oku(); d["bitti"][model] = _an().timestamp(); yaz(d)


def acik(model):
    return _an().timestamp() - oku()["bitti"].get(model, 0) > 3600


def olmadi(nolar):
    """Yazılamayan olayın kaynakları altı saat boyunca yeniden denenmez."""
    d, t = oku(), _an().timestamp()
    d["olmadi"] = {k: z for k, z in d["olmadi"].items() if t - z < 21600} | {k: t for k in nolar}
    yaz(d)


def denenmis():
    t = _an().timestamp()
    return {k for k, z in oku()["olmadi"].items() if t - z < 21600}
