#!/bin/bash
# Haber botunu arka arkaya çalıştırır. GitHub'ın zamanlaması gecikse de haber akışı durmaz.
# Her tur: haberleri bul ve yaz, görselleri seç, siteye gönder, 12 dakika bekle.
set -u
git config user.name "Haber botu"; git config user.email "haber-botu@users.noreply.github.com"
gonder() {
  git add akis.json yazilanlar.txt rakamlar.json
  git diff --cached --quiet && { echo "Yeni bir şey yok."; return 0; }
  git commit -q -m "Haberler: $(TZ=Europe/Istanbul date '+%Y-%m-%d %H:%M')"
  for i in 1 2 3 4 5; do
    git push -q origin HEAD:main && { gh workflow run seslendir.yml --ref main; return 0; }
    git pull -q --rebase origin main || { git rebase --abort; break; }
    sleep 4
  done
  echo "Gönderilemedi, sonraki turda yeniden denenir."; return 0
}
for t in 1 2 3 4 5; do
  echo "===== $t. tur, $(TZ=Europe/Istanbul date '+%H:%M') ====="
  git fetch -q origin main && git reset -q --hard origin/main
  python3 haber.py && gonder   # haber önce yayına çıkar, görseli arkadan gelir
  python3 gercek.py && gonder   # olayın kendi videosu: ajans ve kurum kanalları
  python3 gorsel.py && gonder
  [ "$t" -eq 1 ] && python3 rakam_oto.py && gonder   # kira oranı ayda bir
  [ "$t" -lt 5 ] && sleep 720
done
exit 0
