import ssl, socket, urllib.request, http.client
import truststore, certifi
def mk(kind):
    if kind=="ts": return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if kind=="cf": return ssl.create_default_context(cafile=certifi.where())
    return ssl.create_default_context()
for kind in ["def","cf","ts"]:
    for url in ["https://www.ecb.europa.eu/rss/press.html","https://1.1.1.1/dns-query?name=www.fxstreet.com&type=A","https://www.cnbc.com/id/20910258/device/rss/rss.html"]:
        try:
            r=urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","accept":"application/dns-json"}),timeout=15,context=mk(kind))
            print(kind,url[:40],"OK",len(r.read()))
        except Exception as e: print(kind,url[:40],type(e).__name__,str(e)[:90])
# fxstreet pinned
for kind in ["cf","ts"]:
  for ip in ["104.20.32.3","172.66.173.131"]:
    try:
        s=socket.create_connection((ip,443),10); ss=mk(kind).wrap_socket(s,server_hostname="www.fxstreet.com")
        c=http.client.HTTPSConnection("www.fxstreet.com"); c.sock=ss
        c.request("GET","/rss/news",headers={"User-Agent":"Mozilla/5.0","Host":"www.fxstreet.com"}); r=c.getresponse(); b=r.read()
        print("fx",kind,ip,r.status,len(b),r.getheader("content-type"),b[:80])
    except Exception as e: print("fx",kind,ip,type(e).__name__,str(e)[:90])
