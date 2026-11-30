# Masa özeti (kimlikler olmadan)

Bu belge, yerel `desk.md` kaydının public özetidir. Bot ve sohbet kimlikleri,
anahtarlar ve onay kayıtları çıkarılmıştır.

## Amaç

Hyperliquid piyasaları için araştırma masası. Üretilen çıktı öneridir; kullanıcı
son sözü söyler. Otomatik emir yoktur.

## Roller

Çerçeveden gelen uzman roller:

- Desk Lead
- Market Analyst
- Research Analyst
- Strategist
- Risk Manager
- Execution Trader
- Trade Reviewer

Dış araştırma danışmanları (çoklu varlık bağlamı: döviz, altın, hisse, haber,
duygu, temel analiz):

- Trading Portföy Yöneticisi — son AL / SAT / BEKLE öneri katmanı
- Trading Teknik Analist
- Trading Haber ve Duygu Analisti
- Trading Temel Analist

## İş akışı (araştırma)

1. Market Analyst, Research Analyst, Strategist ve Risk Manager kanıt hazırlar.
2. Uygunsa Risk boyutlandırılmış bir bilet veya REJECT üretir.
3. Desk Lead, bu girdileri ve danışman raporlarını Portföy Yöneticisi'ne iletir.
4. Portföy Yöneticisi AL, SAT veya BEKLE önerisini gerekçesiyle döner.
5. Desk Lead öneriyi kullanıcıya iletir.

Bu öneri Risk PASS, kullanıcı onayı veya borsa emri değildir. Execution Trader
yalnızca Risk PASS ve kullanıcının bilet kimliğiyle verdiği açık onaydan sonra
gönderim yapabilir. Bu masada API cüzdanı tanımlanmadığı için gönderim yolu
kapalıdır.

Trading Floor grubu üye sınırındadır; Portföy Yöneticisi oraya oturtulmaz,
iletişim Desk Lead üzerinden yürür.

## Durum (son yerel kayıt)

- Etkileşim düzeyi: research
- Hesap: yok
- Risk limitleri: henüz yazılmamış
- Kalıcı onaylar: yok
- Borsa onay kapısı: doğrulanmamış; API cüzdan anahtarı tanımlanmadan önce gerekir
- Durum: yalnızca araştırma; API cüzdanı yok
