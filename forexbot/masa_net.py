"""Feed fetching for the news bot (embedded, per-bot; system DNS is never changed).

- TLS: uses the Windows certificate chain via `truststore` (fixes 'unable to get local issuer certificate'),
  falls back to `certifi`, then to the default Python store.
- Blockable hosts (BLOCKABLE): if the system DNS gives a bogus/blocked address or the normal connection fails,
  the address is resolved over DNS-over-HTTPS (Cloudflare, then Google) and the connection is pinned to that IP
  with the real SNI/Host and full certificate verification. If that also fails (e.g. SNI/DPI filter), the host is
  put on a short negative cache (NEG_TTL_H) so every 5-minute run does not wait on it; it is re-probed afterwards.
- Other hosts: normal fetch with one retry.
"""
import gzip, http.client, ipaddress, json, os, socket, ssl, threading, time, urllib.error, urllib.parse, urllib.request

UA = "Mozilla/5.0 (masa-news)"
BLOCKABLE = {"www.fxstreet.com", "fxstreet.com"}
DOH_TTL_H = 6
NEG_TTL_H = 3
CONNECT_TIMEOUT = 12
DOH_ENDPOINTS = ["https://1.1.1.1/dns-query?name={h}&type=A", "https://dns.google/resolve?name={h}&type=A",
                 "https://8.8.8.8/resolve?name={h}&type=A", "https://cloudflare-dns.com/dns-query?name={h}&type=A"]
class Skipped(OSError):
    pass


_LOCK = threading.Lock()
_GATE = threading.Lock()
_SERIAL_HOSTS = {"news.google.com"}
_WARNED = set()
_STATE_PATH = None
_LOG = lambda m: None
_CTX = None


def init(state_dir, log=None):
    global _STATE_PATH, _LOG
    _STATE_PATH = os.path.join(state_dir, "net.json")
    if log:
        _LOG = log


def ctx():
    global _CTX
    if _CTX is None:
        c = None
        try:
            import truststore
            c = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        except Exception:
            try:
                import certifi
                c = ssl.create_default_context(cafile=certifi.where())
            except Exception:
                c = ssl.create_default_context()
        _CTX = c
    return _CTX


def _warn_once(key, msg):
    with _LOCK:
        if key in _WARNED:
            return
        _WARNED.add(key)
    _LOG(msg)


def _load():
    try:
        with open(_STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save(d):
    try:
        tmp = _STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, _STATE_PATH)
    except Exception:
        pass


def _bad_ip(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (ip.startswith("195.175.254.") or a.is_private or a.is_loopback or a.is_link_local
            or a.is_unspecified or a.is_multicast or a.is_reserved)


def _sys_resolve(host):
    try:
        return sorted({x[4][0] for x in socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)})
    except Exception:
        return []


def _doh_resolve(host):
    last = None
    for ep in DOH_ENDPOINTS:
        try:
            req = urllib.request.Request(ep.format(h=host), headers={"accept": "application/dns-json", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=8, context=ctx()) as r:
                j = json.loads(r.read().decode("utf-8"))
            ips = [x["data"] for x in j.get("Answer", []) if x.get("type") == 1 and not _bad_ip(x.get("data", ""))]
            if ips:
                return ips
        except Exception as e:
            last = e
    raise OSError("DoH failed (%s): %s" % (host, type(last).__name__ if last else "no answer"))


class _Pinned(http.client.HTTPSConnection):
    def __init__(self, host, ip, timeout):
        super().__init__(host, 443, timeout=timeout, context=ctx())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def _pinned_get(url, ips, timeout):
    u = urllib.parse.urlsplit(url)
    path = (u.path or "/") + ("?" + u.query if u.query else "")
    last = None
    for ip in ips:
        conn = _Pinned(u.hostname, ip, min(timeout, CONNECT_TIMEOUT))
        try:
            conn.request("GET", path, headers={"User-Agent": UA, "Accept-Encoding": "gzip", "Accept": "*/*"})
            r = conn.getresponse()
            body = r.read()
            if r.status >= 400:
                raise urllib.error.HTTPError(url, r.status, r.reason, r.msg, None)
            if r.getheader("Content-Encoding") == "gzip" or body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            return body
        except urllib.error.HTTPError:
            raise
        except Exception as e:
            last = e
        finally:
            try:
                conn.close()
            except Exception:
                pass
    raise last or OSError("connection failed")


def _plain_get(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip", "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx()) as r:
        b = r.read()
    if b[:2] == b"\x1f\x8b":
        b = gzip.decompress(b)
    return b


def _blockable_get(url, timeout):
    host = urllib.parse.urlsplit(url).hostname
    st = _load()
    h = st.get(host) or {}
    now = time.time()
    if h.get("mode") == "dead" and now - h.get("ts", 0) < NEG_TTL_H * 3600:
        raise Skipped("%s: skipped (blocked, will re-probe later)" % host)
    ips = h.get("ips") if h.get("mode") == "doh" and now - h.get("ts", 0) < DOH_TTL_H * 3600 else None
    if not ips:
        sysips = _sys_resolve(host)
        if sysips and not any(_bad_ip(i) for i in sysips):
            try:
                b = _plain_get(url, timeout)
                st[host] = {"mode": "sys", "ts": now}
                _save(st)
                return b
            except urllib.error.HTTPError:
                raise
            except Exception as e:
                _warn_once("blk:" + host, "access: %s not reachable via system DNS (%s); trying DoH (system DNS unchanged)" % (host, type(e).__name__))
        else:
            _warn_once("blk:" + host, "access: %s system DNS gave blocked/bogus address (%s); using DoH (system DNS unchanged)" % (host, ",".join(sysips) or "unresolved"))
        try:
            ips = _doh_resolve(host)
        except Exception:
            st[host] = {"mode": "dead", "ts": now, "why": "doh"}
            _save(st)
            raise
    try:
        b = _pinned_get(url, ips, timeout)
        st[host] = {"mode": "doh", "ips": ips, "ts": now}
        _save(st)
        _warn_once("ok:" + host, "access: %s fetched via DoH from %s" % (host, ips[0]))
        return b
    except urllib.error.HTTPError:
        raise
    except Exception as e:
        st[host] = {"mode": "dead", "ts": now, "why": type(e).__name__}
        _save(st)
        _warn_once("dead:" + host, "access: %s unreachable even with DoH (%s) - SNI/DPI filter likely; skipping it for %dh" % (host, type(e).__name__, NEG_TTL_H))
        raise


def get(url, timeout=20):
    host = urllib.parse.urlsplit(url).hostname
    if host in BLOCKABLE:
        return _blockable_get(url, timeout)
    last = None
    gate = _GATE if host in _SERIAL_HOSTS else None
    for i in range(3):
        try:
            if gate:
                with gate:           # one request at a time + short gap (Google News rate-limits bursts)
                    time.sleep(1.5)
                    return _plain_get(url, timeout)
            return _plain_get(url, timeout)
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 401, 403, 404, 410):
                break
            time.sleep(4 if e.code == 429 else 1)
        except Exception as e:
            last = e
            time.sleep(1)
    raise last
