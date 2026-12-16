# -*- coding: utf-8 -*-
import os
from dataclasses import dataclass, field
from datetime import timedelta, timezone
from typing import Tuple

TSI = timezone(timedelta(hours=3))

def _env(key, default=""): return os.environ.get(key, default)
def _env_float(key, default=0.0):
    try: return float(os.environ.get(key, str(default)))
    except: return default
def _env_int(key, default=0):
    try: return int(os.environ.get(key, str(default)))
    except: return default

@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str = field(default_factory=lambda: _env("TELEGRAM_BOT_TOKEN"))
    forexbot_kanal_id: str = field(default_factory=lambda: _env("FOREXBOT_KANAL_ID"))
    forexbot_ana_grup_id: str = field(default_factory=lambda: _env("FOREXBOT_ANA_GRUP_ID"))
    forexbot_yetkili_id: str = field(default_factory=lambda: _env("FOREXBOT_YETKILI_ID"))
    setup_chat_id: str = field(default_factory=lambda: _env("SETUP_CHAT_ID"))
    
    setup_canli_gonderim: bool = field(default_factory=lambda: os.environ.get("SETUP_CANLI_GONDERIM", "1") == "1")
    setup_yon_esik: float = field(default_factory=lambda: _env_float("SETUP_YON_ESIK", 0.7))
    setup_skor_esik: float = field(default_factory=lambda: _env_float("SETUP_SKOR_ESIK", 0.7))
    setup_tarama_dk: int = field(default_factory=lambda: _env_int("SETUP_TARAMA_DK", 15))
    setup_guncelleme_saat: int = field(default_factory=lambda: _env_int("SETUP_GUNCELLEME_SAAT", 4))
    setup_tekrar_engel_saat: int = field(default_factory=lambda: _env_int("SETUP_TEKRAR_ENGEL_SAAT", 2))
    masa_dryrun: bool = field(default_factory=lambda: os.environ.get("MASA_DRYRUN", "0") == "1")
    masa_home: str = field(default_factory=lambda: _env("MASA_HOME"))

    SETUP_SEMBOLLER: Tuple[str, ...] = ("USDJPY", "XAUUSD", "EURUSD", "CADCHF", "AUDCAD", "US100", "GER40")

settings = Settings()
