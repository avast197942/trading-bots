#!/usr/bin/env python3
"""
PumpGlass QQQUSDT (Nasdaq 100 ETF) Liquidation Heatmap yardımcısı.

Ücretsiz, login gerektirmez.
Kaynak: https://pumpglass.com/heatmap/QQQUSDT

Liquidation tahmini + gerçek order book + whale ortalama giriş fiyatı.
Araştırma amaçlıdır, yatırım tavsiyesi değildir.
"""

from __future__ import annotations


PUMPGLASS_QQQ = {
    "source": "PumpGlass",
    "url": "https://pumpglass.com/heatmap/QQQUSDT",
    "instrument": "QQQUSDT (Nasdaq 100 ETF perpetual)",
    "free": True,
    "login_required": False,
    "update_interval": "1 dakika",
    "features": [
        "Tahmini liquidation heatmap",
        "Gerçek order book (limit emirler)",
        "Whale ortalama long/short giriş fiyatı",
        "Çoklu borsa toplamı veya tek borsa görünümü",
    ],
    "notes": "QQQ perpetual üzerinden Nasdaq 100 yönü hakkında fikir verir. Spot/ETF fiyatından farklı olabilir.",
}


def get_heatmap_summary() -> str:
    """Bot raporları ve SS analizi için kısa metin."""
    return (
        "PumpGlass QQQUSDT Liquidation Heatmap (ücretsiz, login yok):\n"
        f"Kaynak: {PUMPGLASS_QQQ['url']}\n"
        "Özellikler: Liquidation + Order Book + Whale entry bir arada.\n"
        "Güncelleme: dakikalık.\n"
        "Nasdaq 100 ETF perpetual üzerinden likidite yoğunluğu gösterir."
    )


def get_link() -> str:
    return PUMPGLASS_QQQ["url"]


if __name__ == "__main__":
    print(get_heatmap_summary())
