import ast,glob,sys
bad=[]
for f in glob.glob(r'C:\Users\ad\kaya\masa\*.py'):
    try: ast.parse(open(f,encoding='utf-8').read())
    except Exception as e: bad.append(f)
print('SOZDIZIMI py=%d hatali=%d' % (len(glob.glob(r'C:\Users\ad\kaya\masa\*.py')), len(bad)))
