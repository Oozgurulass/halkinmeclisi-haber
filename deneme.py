import os,json,collections,haber,gercek,hak
print('ANAHTAR', 'var' if os.environ.get('YOUTUBE_KEY') else 'yok',flush=True)
if os.environ.get('YOUTUBE_KEY'):
    v=gercek.videolar();print(collections.Counter(x['kanal'] for x in v.values()),flush=True)
    if gercek._yt:
        gercek.videolar=lambda:v
        hak.kalan=lambda:50
        gercek.EN_COK=8
        gercek.main()
        print('SONUC',json.dumps([[h['no'],h['gercek_video']] for h in json.load(open('akis.json')) if h.get('gercek_video')],ensure_ascii=False))
print('BITTI')
