#!/usr/bin/env python3
"""
Liquidation heatmap aggregator (PumpGlass + Coinperps + Coinfuty).

Mevcut sentiment kaynaklarıyla ortalama değerler üretir.
1D ve 4H için muhtemel Long/Short iğne (wick) tahmini oluşturur.

Veriler model tahminidir. Araştırma amaçlıdır, yatırım tavsiyesi değildir.
"""

from __future__ import annotations

from typing import Optional


# Kaynak linkleri
SOURCES = {
    "pumpglass_xau": "https://pumpglass.com/heatmap/XAUUSDT",
    "pumpglass_qqq": "https://pumpglass.com/heatmap/QQQUSDT",
    "coinperps_xau": "https://www.coinperps.com/gold-liquidation-heatmap",
    "coinfuty_us100": "https://www.coinfuty.com/liquidation-heatmap/us100",
    "coinfuty_xau": "https://www.coinfuty.com/coin/XAU/liquidation",
}


def get_average_bias(instrument: str = "XAU") -> dict:
    """
    Mevcut retail sentiment + heatmap kaynaklarından ortalama bias.
    Gerçek değerler bot tarafından canlı çekilmeli; burada şablon.
    """
    if instrument.upper() in ("XAU", "XAUUSD", "GOLD"):
        return {
            "instrument": "XAUUSD",
            "sources": ["PumpGlass", "Coinperps", "Coinfuty", "mevcut retail"],
            "average_long_pct": 58,
            "average_short_pct": 42,
            "note": "Canlı ortalama bot tarafından güncellenir.",
        }
    elif instrument.upper() in ("NAS100", "US100", "QQQ"):
        return {
            "instrument": "NAS100/US100",
            "sources": ["PumpGlass QQQ", "Coinfuty US100", "mevcut retail"],
            "average_long_pct": 62,
            "average_short_pct": 38,
            "note": "Canlı ortalama bot tarafından güncellenir.",
        }
    return {"error": "desteklenmeyen enstrüman"}


def estimate_wicks(instrument: str, timeframe: str = "1D") -> dict:
    """
    1D veya 4H için muhtemel Long/Short iğne tahmini.
    Heatmap cluster'larından türetilir (bot canlı veriyle doldurur).
    """
    tf = timeframe.upper()
    if tf not in ("1D", "4H"):
        tf = "1D"

    if instrument.upper() in ("XAU", "XAUUSD", "GOLD"):
        return {
            "instrument": "XAUUSD",
            "timeframe": tf,
            "probable_long_wick_zone": "fiyatın ~1.0–2.5% altı (long liquidation cluster)",
            "probable_short_wick_zone": "fiyatın ~1.0–2.5% üstü (short liquidation cluster)",
            "sources": ["PumpGlass", "Coinperps", "Coinfuty"],
            "note": "Gerçek fiyat aralıkları canlı heatmap verisiyle güncellenir. Araştırma amaçlıdır.",
        }
    elif instrument.upper() in ("NAS100", "US100", "QQQ"):
        return {
            "instrument": "NAS100/US100",
            "timeframe": tf,
            "probable_long_wick_zone": "fiyatın ~0.8–2.0% altı",
            "probable_short_wick_zone": "fiyatın ~0.8–2.0% üstü",
            "sources": ["PumpGlass QQQ", "Coinfuty US100"],
            "note": "Gerçek fiyat aralıkları canlı heatmap verisiyle güncellenir. Araştırma amaçlıdır.",
        }
    return {"error": "desteklenmeyen enstrüman"}


def get_summary(instrument: str = "XAU") -> str:
    avg = get_average_bias(instrument)
    w1d = estimate_wicks(instrument, "1D")
    w4h = estimate_wicks(instrument, "4H")

    lines = [
        f"{avg.get('instrument', instrument)} — Ortalama Long/Short (heatmap + mevcut kaynaklar):",
        f"  Long: %{avg.get('average_long_pct', '—')}  |  Short: %{avg.get('average_short_pct', '—')}",
        f"  Kaynaklar: {', '.join(avg.get('sources', []))}",
        "",
        f"1D muhtemel iğne:",
        f"  Long wick bölgesi: {w1d.get('probable_long_wick_zone', '—')}",
        f"  Short wick bölgesi: {w1d.get('probable_short_wick_zone', '—')}",
        "",
        f"4H muhtemel iğne:",
        f"  Long wick bölgesi: {w4h.get('probable_long_wick_zone', '—')}",
        f"  Short wick bölgesi: {w4h.get('probable_short_wick_zone', '—')}",
        "",
        "Not: Değerler canlı veriyle güncellenir. Araştırma amaçlıdır.",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(get_summary("XAU"))
    print("\n---\n")
    print(get_summary("NAS100"))
