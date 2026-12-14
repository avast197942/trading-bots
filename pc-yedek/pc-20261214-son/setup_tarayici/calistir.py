# -*- coding: utf-8 -*-
# Setup Tarayici baslatici: forexbot paketini izole klasorden yukler (masa\forexbot.py ile cakismasin diye), sonra setup_tarayici.py'yi calistirir.
import os, sys, runpy
ISO = os.path.dirname(os.path.abspath(__file__))
MASA = os.environ.get("MASA_HOME") or os.path.join(os.path.expanduser("~"), "kaya", "masa")
os.environ["MASA_HOME"] = MASA
sys.path.insert(0, ISO)
import forexbot  # izole paket (sys.modules'a girer; masa\forexbot.py gölgelemez)
sys.path.append(MASA)  # masa_lib, masa_ind, ekonomik_takvim icin
sys.argv[0] = os.path.join(ISO, "forexbot", "setup_tarayici.py")
runpy.run_path(sys.argv[0], run_name="__main__")

