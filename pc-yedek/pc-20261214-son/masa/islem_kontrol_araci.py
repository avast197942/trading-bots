"""
title: İşlem Kontrol
description: İşlem ekran görüntüsünü/seviyelerini gerçek veriyle kontrol eder: öneri (AL/SAT, UYGUNDUR, BEKLE, UYGUN DEĞİLDİR), risk seviyesi, günlük/haftalık destek-direnç, muhtemel iğne seviyeleri, DXY. Ücretsiz.
version: 1.0
"""
import asyncio, base64, os, re, sys

MASA = os.path.join(os.path.expanduser("~"), "kaya", "masa")


def _son_resim(messages):
    """Sohbetteki son kullanıcı resmini (data URL) bayt olarak döndürür."""
    for m in reversed(messages or []):
        c = m.get("content") if isinstance(m, dict) else None
        if m.get("role") != "user" or not isinstance(c, list):
            continue
        for p in reversed(c):
            if isinstance(p, dict) and p.get("type") == "image_url":
                u = (p.get("image_url") or {}).get("url", "")
                mm = re.match(r"data:(image/[\w.+-]+);base64,(.+)", u, re.S)
                if mm:
                    return base64.b64decode(mm.group(2)), mm.group(1)
    return None, None


def _son_metin(messages):
    for m in reversed(messages or []):
        if isinstance(m, dict) and m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                return " ".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
    return ""


class Tools:
    def __init__(self):
        pass

    async def islem_kontrol(self, sembol: str = "", yon: str = "", giris: float = 0, sl: float = 0, tp1: float = 0, tp2: float = 0, tp3: float = 0,
                            gorunen_fiyat: float = 0, zaman_dilimi: str = "", __messages__: list = None) -> str:
        """
        Kullanıcının verdiği (veya ekran görüntüsünden okunan) işlemi gerçek fiyat verisiyle kontrol eder. Çıktıyı AYNEN kullanıcıya göster.
        Önce resimden okuyabildiğin alanları ver; görünmeyen alanı boş/0 bırak (uydurma). Resim sohbette varsa ve sembol boşsa araç resmi kendisi okur.
        :param sembol: Enstrüman (XAUUSD, EURUSD, BTCUSDT, NAS100, GER40, USOIL, THYAO, AAPL... her parite/enstrüman olabilir)
        :param yon: long (al/buy) veya short (sat/sell); bilinmiyorsa boş
        :param giris: Giriş (entry) fiyatı; bilinmiyorsa 0
        :param sl: Stop-loss fiyatı; görünmüyorsa 0
        :param tp1: Birinci hedef (take profit) fiyatı; yoksa 0
        :param tp2: İkinci hedef fiyatı; yoksa 0
        :param tp3: Üçüncü hedef fiyatı; yoksa 0
        :param gorunen_fiyat: Grafikteki güncel fiyat etiketi; görünmüyorsa 0
        :param zaman_dilimi: Grafiğin zaman dilimi (15m, 1H, 4H, 1D); bilinmiyorsa boş
        """
        def is_():
            if MASA not in sys.path:
                sys.path.insert(0, MASA)
            os.environ.setdefault("MASA_HOME", MASA)
            import islem_kontrol as K
            img, mime = (None, "image/jpeg")
            notu = ""
            if not (sembol or "").strip():
                img, mime = _son_resim(__messages__)
                notu = _son_metin(__messages__)
            yn = {"long": "long", "al": "long", "buy": "long", "short": "short", "sat": "short", "sell": "short"}.get((yon or "").strip().lower())
            elle = {"sembol": (sembol or "").strip() or None, "yon": yn, "giris": giris or None, "sl": sl or None,
                    "tp": [x for x in (tp1, tp2, tp3) if x], "gorunen_fiyat": gorunen_fiyat or None}
            if not elle["sembol"] and not img and not notu.strip():
                return "İşlem Kontrol: enstrüman bilgisi ya da resim bulunamadı. Lütfen ekran görüntüsünü ekleyin veya sembolü yazın."
            metin, _ = K.kontrol_et(img, mime, notu if not elle["sembol"] else "", elle, log=lambda m: None, llm=True)
            return metin
        try:
            return await asyncio.get_event_loop().run_in_executor(None, is_)
        except Exception as e:
            return f"İşlem Kontrol: analiz yapılamadı ({type(e).__name__}: {str(e)[:150]})."
