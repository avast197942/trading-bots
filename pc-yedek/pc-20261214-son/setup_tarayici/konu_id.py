import json, os
try: print(json.load(open(os.path.join(os.environ.get('MASA_HOME', r'C:\Users\ad\kaya\masa'), 'state', 'konular.json'), encoding='utf-8'))['konular']['setup_tarayici'])
except Exception: pass
