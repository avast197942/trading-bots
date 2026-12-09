"""NAS100/US100 için heatmap referansları (Coinfuty + PumpGlass): link + kısa açıklama. Yalnızca standart kütüphane.
Modüller (heatmap_coinfuty.py, heatmap_pumpglass.py) değiştirilmeden okunur; link get_link()'ten, olmazsa sabit yedekten gelir.
Veri çekmez (modüller statiktir). Asla istisna fırlatmaz; hata olursa [] döner."""

_COIN = "https://www.coinfuty.com/liquidation-heatmap/us100"
_PUMP = "https://pumpglass.com/heatmap/QQQUSDT"


def _link(modname, attr, yedek):
    try:
        mod = __import__(modname)
        url = (mod.get_link() or "").strip()
        return url if url.startswith("http") else yedek
    except Exception:
        return yedek


def satirlar(girinti=""):
    try:
        return [
            f"{girinti}Heatmap referansları:",
            f"{girinti}  - Coinfuty US100: tahmini likidasyon yoğunluğu (model; dakikalık, ücretsiz) {_link('heatmap_coinfuty', None, _COIN)}",
            f"{girinti}  - PumpGlass QQQUSDT: likidasyon + order book + whale giriş fiyatı (dakikalık, ücretsiz) {_link('heatmap_pumpglass', None, _PUMP)}",
        ]
    except Exception:
        return []
