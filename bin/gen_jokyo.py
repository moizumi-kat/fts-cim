# -*- coding: utf-8 -*-
"""405工程の「いま何が見られるか」を測って、画面用の一覧に書き出す。

     python3 -I bin/gen_jokyo.py <試作のURL> [出力先]
     例) python3 -I bin/gen_jokyo.py http://127.0.0.1:5000

  ■ なぜ測るのか
    「画面が出るか」は**実際に開いてみないと分からない**（原文があっても
    条件が無くて何も出ないことがある）。静的に当てると実際とずれるので、
    人が触るのと同じ道筋（/ugokasu/<工程番号>）で1本ずつ開いて数える。

  ■ 出力
    proto/data/gamen_jokyo.json
      {'sokutei': '2026-12-19T…', 'gyo': [{no, gamen, tomatta}, …]}
    画面（/jokyo）はこれを読むだけなので、開くのは一瞬。
"""
import json, re, sys, urllib.request, datetime, pathlib, html

MOTO = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:5000'
KOKO = pathlib.Path(__file__).resolve().parent.parent
SAKI = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else KOKO / 'proto' / 'data' / 'gamen_jokyo.json'

ko = json.loads((KOKO / 'proto' / 'data' / 'koutei405.json').read_text(encoding='utf-8'))
gyo = []
for i, p in enumerate(ko, 1):
    try:
        h = urllib.request.urlopen('%s/ugokasu/%d' % (MOTO, p['no']), timeout=900)\
            .read().decode('utf-8', 'replace')
    except Exception as e:
        gyo.append({'no': p['no'], 'gamen': 0, 'tomatta': '★%s' % e}); continue
    g = len(re.findall(r'class="gpaper"', h))
    t = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', h)).split())
    j = t.find('止まりました：')
    tom = t[j+7:j+7+120].split('止まった場所')[0].strip() if j >= 0 else ''
    gyo.append({'no': p['no'], 'gamen': g, 'tomatta': tom})
    print('%3d/%d %3d %-26s 画面%d %s' % (i, len(ko), p['no'], p['nm'][:26], g, tom[:50]),
          flush=True)
SAKI.parent.mkdir(parents=True, exist_ok=True)
SAKI.write_text(json.dumps({'sokutei': datetime.datetime.now().isoformat(timespec='minutes'),
                            'gyo': gyo}, ensure_ascii=False, indent=1), encoding='utf-8')
print('書きました', SAKI, len(gyo), '工程')
