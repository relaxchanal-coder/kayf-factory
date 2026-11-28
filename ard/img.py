"""معلومات الأرض: يجلب صوراً حرّة الترخيص من Wikimedia Commons لكل مفتاح في ard/img/<id>.json
ويحفظ imgout/<key>_<n>.jpg (حتى 3 مرشّحين) و imgout/credits.json (العنوان والترخيص والمؤلف)."""
import glob, json, os, re, time, urllib.parse, urllib.request

UA = 'EarthInfoBot/1.0 (https://github.com/relaxchanal-coder/kayf-factory; educational videos)'
OK = re.compile(r'public domain|^pd|cc0|cc by(-sa)? ?[1234]', re.I)


def get(url, tries=6):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:
            print('retry', i, e)
            time.sleep(10 * (i + 1))
    return None


os.makedirs('imgout', exist_ok=True)
cred = json.load(open('imgout/credits.json')) if os.path.exists('imgout/credits.json') else {}
for req in sorted(glob.glob('ard/img/*.json')):
    for key, q in json.load(open(req)).items():
        if os.path.exists(f'imgout/{key}_0.jpg'):
            continue
        if q.startswith('File:'):
            api = ('https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo&iiprop=url|extmetadata|size'
                   '&iiurlwidth=1920&titles=' + urllib.parse.quote(q))
        else:
            api = ('https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6&gsrlimit=12'
                   '&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=1920&gsrsearch=' + urllib.parse.quote(q + ' filetype:bitmap'))
        raw = get(api)
        if not raw:
            continue
        pages = sorted(json.loads(raw).get('query', {}).get('pages', {}).values(), key=lambda p: p.get('index', 0))
        n = 0
        for p in pages:
            if 'imageinfo' not in p:
                continue
            ii = p['imageinfo'][0]
            m = ii.get('extmetadata', {})
            lic = m.get('LicenseShortName', {}).get('value', '')
            if not OK.search(lic) or ii.get('width', 0) < 1000:
                continue
            data = get(ii.get('thumburl') or ii['url'])
            if not data:
                continue
            open(f'imgout/{key}_{n}.jpg', 'wb').write(data)
            art = re.sub('<[^>]+>', '', m.get('Artist', {}).get('value', '')).strip()[:120]
            cred[f'{key}_{n}'] = {'title': p['title'], 'license': lic, 'artist': art, 'page': ii.get('descriptionurl', '')}
            print(key, n, p['title'], lic)
            n += 1
            time.sleep(1.5)
            if n >= 3:
                break
        time.sleep(2)
json.dump(cred, open('imgout/credits.json', 'w'), ensure_ascii=False, indent=1)
