#!/usr/bin/env python3
"""
Coinperps XAU (Gold) Liquidation Heatmap yardımcısı.

Ücretsiz, login gerektirmez.
Kaynak: https://www.coinperps.com/gold-liquidation-heatmap

Binance + Bybit + OKX XAU/USDT perpetual tahmini.
Araştırma amaçlıdır, yatırım tavsiyesi değildir.
"""

from __future__ import annotations


COINPERPS_XAU = {
    "source": "Coinperps",
    "url": "https://www.coinperps.com/gold-liquidation-heatmap",
    "instrument": "XAU / XAUUSDT",
    "free": True,
    "login_required": False,
    "update_interval": "kısa / canlı",
    "exchanges": ["Binance", "Bybit", "OKX"],
    "notes": "Tahmini long/short liquidation cluster'ları. Parlak bölgeler potansiyel mıknatıs.",
}


def get_heatmap_summary() -> str:
    return (
        "Coinperps XAU Liquidation Heatmap (ücretsiz, login yok):\n"
        f"Kaynak: {COINPERPS_XAU['url']}\n"
        "Borsalar: Binance + Bybit + OKX.\n"
        "Güncelleme: kısa gecikmeli / canlı.\n"
        "Kullanım: Cluster büyüklükleri ve mesafeleri 1D/4H iğne tahmini için referans."
    )


def get_link() -> str:
    return COINPERPS_XAU["url"]


if __name__ == "__main__":
    print(get_heatmap_summary())
