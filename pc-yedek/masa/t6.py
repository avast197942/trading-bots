import json,time
st=json.load(open(r"state\news.json",encoding="utf-8"))
rows=[(v.get("t",0),v.get("message_id"),v.get("source"),v.get("title","")[:70]) for v in st["seen"].values() if isinstance(v,dict) and v.get("sent")]
rows.sort()
for r in rows[-14:]: print(time.strftime("%H:%M",time.localtime(r[0])),r[1:])
print(len(st["seen"]), st.get("feeds_seen"))
print([ (u.get("message_id"),u["source"],u["title"][:50]) for u in st.get("unconfirmed",[])])
