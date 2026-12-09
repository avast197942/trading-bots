import ssl, socket, time, truststore
host="www.fxstreet.com"
def fetch(ip, split):
    ctx=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    s=socket.create_connection((ip,443),10); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY,1)
    inc,out=ssl.MemoryBIO(),ssl.MemoryBIO()
    o=ctx.wrap_bio(inc,out,server_hostname=host)
    first=True
    while True:
        try:
            o.do_handshake(); break
        except ssl.SSLWantReadError:
            d=out.read()
            if d:
                if first and split:
                    s.sendall(d[:split]); time.sleep(0.15); s.sendall(d[split:]); first=False
                else: s.sendall(d); first=False
            r=s.recv(65536)
            if not r: raise OSError("eof")
            inc.write(r)
    d=out.read()
    if d: s.sendall(d)
    req=f"GET /rss/news HTTP/1.1\r\nHost: {host}\r\nUser-Agent: Mozilla/5.0\r\nAccept: */*\r\nConnection: close\r\n\r\n".encode()
    o.write(req); s.sendall(out.read())
    buf=b""
    while True:
        try:
            c=o.read(65536)
            if not c: break
            buf+=c
        except ssl.SSLWantReadError:
            d=out.read()
            if d: s.sendall(d)
            r=s.recv(65536)
            if not r: break
            inc.write(r)
        except ssl.SSLZeroReturnError: break
    return buf
for split in (0,1,2,5,40):
    try:
        b=fetch("104.20.32.3",split); print(split,"OK",len(b),b[:60])
    except Exception as e: print(split,type(e).__name__,str(e)[:80])
