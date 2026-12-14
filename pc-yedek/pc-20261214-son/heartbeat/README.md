# ForexBot "bot durdu" uyarısı (ücretsiz)

- **PC:** `heartbeat_kur.ps1` (yönetici gerekmez) → `%USERPROFILE%\kaya\heartbeat\`, görev **ForexBot Heartbeat** 5 dk'da bir (gizli).
  `heartbeat_gonder.ps1` haber akışını (`logs\masa_news.out` ≤10 dk) ve SS dinleyiciyi (`state\heartbeat_grafik_ss.txt` ≤15 dk) kontrol eder;
  gizli gist'e `hb.json` yazar (sağlıklıysa `son_ok_unix` = şimdi). Anahtar: kullanıcı ortam değişkeni `HEARTBEAT_GH_TOKEN` (gist yetkili).
- **GitHub Actions:** `.github/workflows/bot-durdu-uyarisi.yml` 10 dk'da bir `kontrol.py` çalıştırır. `son_ok_unix` 20 dk'dan eskiyse kurucuya (680205596)
  @avast1979bot ile bir kez "⚠️ ForexBot durmuş görünüyor", sinyal dönünce bir kez "✅ ForexBot tekrar çalışıyor". Durum gist'teki `durum.json`'da.
- İlk PC sinyali gelene kadar (`kurulu: false`) uyarı yok. Secret: `HEARTBEAT_GH_TOKEN`, `TELEGRAM_BOT_TOKEN`. Değişken: `HEARTBEAT_GIST_ID`.
- Test (göndermez): `python heartbeat/test_kontrol.py`. Elle kuru kontrol: workflow'u "gonder=false" ile çalıştırın.
- Kaldırma: `heartbeat_kur.ps1 -Kaldir` ve workflow'u devre dışı bırakın.
