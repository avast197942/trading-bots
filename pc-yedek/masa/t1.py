import ssl, socket, urllib.request, json
for h in ["www.ecb.europa.eu","www.fxstreet.com"]:
    try: print(h, socket.gethostbyname(h))
    except Exception as e: print(h, e)
for ep in ["https://1.1.1.1/dns-query?name=www.fxstreet.com&type=A","https://dns.google/resolve?name=www.fxstreet.com&type=A"]:
    try:
        r=urllib.request.Request(ep,headers={"accept":"application/dns-json"})
        print(ep[:25], urllib.request.urlopen(r,timeout=8).read()[:300])
    except Exception as e: print(ep[:25], e)
try:
    import certifi; print("certifi", certifi.where())
except Exception as e: print("no certifi", e)
try:
    import truststore; print("truststore")
except Exception as e: print("no truststore")
