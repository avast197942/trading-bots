#!/usr/bin/env python3
"""
Coinfuty US100 (Nasdaq 100) Liquidation Heatmap yardımcısı.

Ücretsiz, login gerektirmez.
Kaynak: https://www.coinfuty.com/liquidation-heatmap/us100

Veriler model tahminidir (OI değişimi + fiyat + taker flow).
Araştırma amaçlıdır, yatırım tavsiyesi değildir.
"""

from __future__ import annotations

from typing import Optional


COINFUTY_US100 = {
    "source": "Coinfuty",
    "url": "https://www.coinfuty.com/liquidation-heatmap/us100",
    "instrument": "US100 / Nasdaq 100",
    "free": True,
    "login_required": False,
    "update_interval": "1 dakika",
    "model": "OI değişimi + fiyat aksiyonu + taker flow (3x–100x kaldıraç kohortları)",
    "notes": "Parlak bantlar tahmini likidasyon yoğunluğu gösterir. Long liquidations fiyatın altında, short liquidations üstünde.",
}


def get_heatmap_summary() -> str:
    """Bot raporları ve SS analizi için kısa metin."""
    return (
        "Coinfuty US100 Liquidation Heatmap (ücretsiz, login yok):\n"
        f"Kaynak: {COINFUTY_US100['url']}\n"
        "Güncelleme: dakikalık. Model tahmini (gerçek emir defteri değil).\n"
        "Kullanım: Parlak bölgeler potansiyel likidasyon mıknatısı olabilir.\n"
        "SS atıldığında veya raporda bu bağlantıyı referans olarak kullan."
    )


def get_link() -> str:
    return COINFUTY_US100["url"]


if __name__ == "__main__":
    print(get_heatmap_summary())
