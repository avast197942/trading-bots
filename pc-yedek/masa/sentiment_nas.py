#!/usr/bin/env python3
"""
NAS100 / US100 retail long/short yoğunlaşma yardımcısı.

Aggregate broker oranları + OANDA/Titan FX fiyat seviyesi notları.
Veriler anlık değişir; bot güncel çekim yapmalıdır.
Araştırma amaçlıdır, yatırım tavsiyesi değildir.
"""

from __future__ import annotations

from typing import Optional


# Güncel örnek (tradersentiments.com, 6 Aralık 2026 ~10:36 UTC)
AGGREGATE_LONG_SHORT = {
    "source": "tradersentiments.com (aggregate)",
    "updated_utc": "2026-12-06T10:36:00Z",
    "average": {"long": 61, "short": 39},
    "brokers": [
        {"name": "AMarkets", "long": 64, "short": 36, "bias": "Bearish"},
        {"name": "Dukascopy", "long": 53, "short": 47, "bias": "Neutral"},
    ],
    "notes": "Diğer brokerlar da sayfada mevcut; ortalama %61 Long.",
}

# OANDA Position Book (kullanıcı SS attığında doldurulacak)
OANDA_POSITION_ZONES = {
    "source": "OANDA Position Book (NAS100USD / US100)",
    "last_price": None,  # SS'den güncellenecek
    "timestamp": None,
    "short_zones": [],   # örn. [{"range": "26800-26900", "pct": 30}]
    "long_zones": [],
    "notes": "OANDA tool'dan fiyat seviyesi çekilebilir.",
}

# Titan FX notu
TITAN_FX_NOTE = {
    "source": "Titan FX Order/Position Info",
    "available": True,
    "url": "https://research.titanfx.com/order-position-info",
    "notes": "NAS100 seçilerek order/position B/S oranları ve dağılım görülebilir.",
}


def get_sentiment_summary() -> str:
    """Bot raporları ve SS analizi için kısa metin."""
    avg = AGGREGATE_LONG_SHORT["average"]
    lines = [
        f"NAS100 Retail Long/Short (aggregate): {avg['long']}% Long / {avg['short']}% Short",
        f"Kaynak: {AGGREGATE_LONG_SHORT['source']} ({AGGREGATE_LONG_SHORT['updated_utc']})",
        "Broker örnekleri: " + ", ".join(
            f"{b['name']} {b['long']}/{b['short']}" for b in AGGREGATE_LONG_SHORT["brokers"]
        ),
        "OANDA Position Book: Fiyat seviyesi zonları SS veya tool'dan güncellenebilir.",
        "Titan FX: NAS100 seçilerek order/position oranları görülebilir.",
    ]
    return "\n".join(lines)


def update_oanda_zones(last_price: float, short_zones: list, long_zones: list, timestamp: str = None):
    """SS'den gelen OANDA zonlarını günceller."""
    OANDA_POSITION_ZONES["last_price"] = last_price
    OANDA_POSITION_ZONES["short_zones"] = short_zones
    OANDA_POSITION_ZONES["long_zones"] = long_zones
    OANDA_POSITION_ZONES["timestamp"] = timestamp


if __name__ == "__main__":
    print(get_sentiment_summary())
