#!/usr/bin/env python3
"""
XAUUSD retail long/short yoğunlaşma ve VIX yardımcısı.

OANDA ve Titan FX fiyat seviyesi verileri (Position Book tarzı) + 
diğer broker'ların genel yüzdeleri + VIX eşikleri.

Veriler anlık değişir; bot güncel çekim yapmalıdır.
Bu dosya araştırma amaçlıdır, yatırım tavsiyesi değildir.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional


# Güncel örnek veriler (7 Aralık 2026 civarı). Bot bunları güncel kaynaklardan çekmeli.
AGGREGATE_LONG_SHORT = {
    "source": "tradersentiments.com (aggregate)",
    "updated_utc": "2026-12-06T23:56:00Z",
    "average": {"long": 65, "short": 35},
    "brokers": [
        {"name": "OANDA", "long": 78, "short": 22, "bias": "Bearish (extreme)"},
        {"name": "Dukascopy", "long": 72, "short": 28, "bias": "Bearish"},
        {"name": "InstaForex", "long": 70, "short": 30, "bias": "Bearish"},
        {"name": "XM Group", "long": 66, "short": 34, "bias": "Bearish"},
        {"name": "FX Blue", "long": 61, "short": 39, "bias": "Bearish"},
        {"name": "AMarkets", "long": 56, "short": 44, "bias": "Neutral"},
        {"name": "MyFxBook", "long": 53, "short": 47, "bias": "Neutral"},
    ],
}

# OANDA Position Book örneği (kullanıcı ekranından, 07.12.2026 02:45 TSI)
OANDA_POSITION_ZONES = {
    "source": "OANDA Position Book",
    "last_price": 3827.50,
    "timestamp_tsi": "2026-12-07T02:45:00+03:00",
    "short_zones": [
        {"range": "3738.09-3758.09", "pct": 26},
        {"range": "3688.09-3720.09", "pct": 41},
    ],
    "long_zones": [
        {"range": "3738.09-3758.09", "pct": 40},
        {"range": "3726.09-3732.09", "pct": 9},
    ],
    "notes": "Üst tarafta Masa havuzu SHORT, alt tarafta Masa havuzu LONG",
}

# Titan FX örneği (6 Aralık 2026 23:30 UTC)
TITAN_FX_SUMMARY = {
    "source": "Titan FX Order/Position Info",
    "last_price": 3804.04,
    "timestamp_utc": "2026-12-06T23:30:00Z",
    "order_bs": {"buy": 35.7, "sell": 64.3},
    "position_bs": {"buy": 49.5, "sell": 50.5},
    "distribution_range": "3700-3900",
    "url": "https://research.titanfx.com/order-position-info",
}

# VIX
VIX_CURRENT = {
    "value": 21.67,
    "date": "2026-12-04",
    "source": "CBOE close",
    "thresholds": {
        "high_warning": 25,  # >25 pozisyon küçült / stop genişlet
        "low_trend": 15,     # <15 trend takibi güçlenebilir
    },
    "note": "Orta seviye volatilite. Günlük güncellenmeli.",
}


def get_sentiment_summary() -> str:
    """Bot raporları için kısa metin özeti."""
    avg = AGGREGATE_LONG_SHORT["average"]
    lines = [
        f"XAUUSD Retail Long/Short (aggregate): {avg['long']}% Long / {avg['short']}% Short",
        f"OANDA zones (son fiyat {OANDA_POSITION_ZONES['last_price']}):",
        "  SHORT: " + ", ".join(f"{z['range']} (%{z['pct']})" for z in OANDA_POSITION_ZONES["short_zones"]),
        "  LONG: " + ", ".join(f"{z['range']} (%{z['pct']})" for z in OANDA_POSITION_ZONES["long_zones"]),
        f"Titan FX: Order Sell {TITAN_FX_SUMMARY['order_bs']['sell']}% | Position ~50/50 | aralık {TITAN_FX_SUMMARY['distribution_range']}",
        f"VIX: {VIX_CURRENT['value']} (kapanış {VIX_CURRENT['date']}) — {VIX_CURRENT['note']}",
    ]
    return "\n".join(lines)


def vix_alert(vix: float) -> Optional[str]:
    """VIX eşik uyarısı."""
    if vix > VIX_CURRENT["thresholds"]["high_warning"]:
        return f"VIX {vix} > 25: Pozisyon küçült / stop genişlet"
    if vix < VIX_CURRENT["thresholds"]["low_trend"]:
        return f"VIX {vix} < 15: Trend takibi güçlenebilir"
    return None


if __name__ == "__main__":
    print(get_sentiment_summary())
    alert = vix_alert(VIX_CURRENT["value"])
    if alert:
        print("Uyarı:", alert)
    else:
        print("VIX nötr-orta aralıkta.")
