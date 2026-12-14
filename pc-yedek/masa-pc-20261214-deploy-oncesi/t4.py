import ssl, socket
def t(ip,sni):
    try:
        s=socket.create_connection((ip,443),8); c=ssl._create_unverified_context(); ss=c.wrap_socket(s,server_hostname=sni); print(ip,sni,"handshake OK"); ss.close()
    except Exception as e: print(ip,sni,type(e).__name__,str(e)[:60])
t("104.20.32.3","www.fxstreet.com"); t("104.20.32.3","www.cloudflare.com"); t("104.20.32.3",None); t("213.14.227.50","www.fxstreet.com"); t("1.1.1.1","one.one.one.one")
