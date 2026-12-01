import json, re, sys, meta
cr = json.load(open('img/credits.json'))
P = {'korea': 'k_', 'chernobyl': 'c_', 'gulf': 'g_', 'titanic': 't_', 'suez': 's_'}
def credits(prefix):
    out = []
    for k, c in cr.items():
        if k.startswith(prefix):
            art = re.sub(r'Unknown authorUnknown author( or not provided)?', 'مصوّر غير معروف', c['artist'])[:60] or 'Wikimedia Commons'
            out.append(f"{c['title'].replace('File:', '').replace(' - NARA - 542211.tif', '')} — {art} ({c['license']})")
    return out
e = sys.argv[1]
d = meta.build(e, credits(P[e]))
print(json.dumps(d['long']['description'], ensure_ascii=False))
