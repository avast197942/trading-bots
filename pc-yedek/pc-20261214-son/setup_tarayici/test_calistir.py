# -*- coding: utf-8 -*-
import os, sys, unittest
ISO = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ISO, os.path.join(ISO, "forexbot", "testler")]
r = unittest.TextTestRunner(verbosity=0).run(unittest.defaultTestLoader.loadTestsFromName("test_setup_skor"))
print("TEST calisan=%d hata=%d basarisiz=%d" % (r.testsRun, len(r.errors), len(r.failures)))
sys.exit(0 if r.wasSuccessful() else 1)

