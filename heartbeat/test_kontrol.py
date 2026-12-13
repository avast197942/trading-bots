import kontrol as K
M=60; t0=1_800_000_000
def run(name, hb, d, now, exp):
    e, nd, m = K.karar(hb, d, now, 20)
    print(('OK ' if e==exp else 'FAIL'), name, '->', e, '|', m.replace('\n',' / '))
    return nd
run('kurulmamis', {'kurulu': False}, {'uyari': False}, t0, None)
run('bos', {}, {}, t0, None)
d=run('saglikli', {'kurulu': True,'son_ok_unix': t0-5*M}, {'uyari': False}, t0, None)
d=run('19dk', {'kurulu': True,'son_ok_unix': t0-19*M}, d, t0, None)
d=run('25dk kesinti', {'kurulu': True,'son_ok_unix': t0-25*M,'son_kontrol_unix': t0-2*M,'neden':'PC acik ama: SS dinleyici 30 dk once sinyal verdi'}, d, t0, 'uyari')
d=run('35dk tekrar yok', {'kurulu': True,'son_ok_unix': t0-25*M}, d, t0+10*M, None)
d=run('hala kapali', {'kurulu': True,'son_ok_unix': t0-25*M}, d, t0+300*M, None)
d=run('geri geldi', {'kurulu': True,'son_ok_unix': t0+310*M}, d, t0+311*M, 'toparlanma')
d=run('sonra normal', {'kurulu': True,'son_ok_unix': t0+315*M}, d, t0+316*M, None)
d=run('ikinci kesinti', {'kurulu': True,'son_ok_unix': t0+315*M}, d, t0+340*M, 'uyari')
