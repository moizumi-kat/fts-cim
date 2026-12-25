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
    # ★画面と帳票を分けて数える（2026-12-25）
    #   `gamen_mei` は XMDLIB の定義体を画面・帳票の区別なく返すので、
    #   以前は**帳票定義体を見せている36工程も「画面」と数えていた**。
    #   紙の形が見られること自体は値打ちがあるが、画面ではない。
    g = len(re.findall(r'class="card g_gamen"', h))
    cho = len(re.findall(r'class="card g_chohyo"', h))
    # ■ 定義体が無い画面（項目の一覧）も数える（2026-12-25）
    #   ＦＺＳＬＩＢ のコピー原文／原文の中の 01 集団項目から起こした画面。
    #   `gpaper`（定義体どおりの絵）では出ないので、別の印で数える。
    ko_ichi = len(re.findall(r'class="scroll koichi"', h))
    t = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', h)).split())
    j = t.find('止まりました：')
    tom = t[j+7:j+7+120].split('止まった場所')[0].strip() if j >= 0 else ''
    # ■ ＣＡＳＥＴ（仕様書から起こした画面）も見る（2026-12-25）
    #   原文が元から無いので `/ugokasu/` には出ない。別の道筋。
    cs = 0
    try:
        # 起こしてある工程だけが 200。起こしていない工程は 404。
        urllib.request.urlopen('%s/caset/%d' % (MOTO, p['no']), timeout=900).read()
        cs = 1
    except Exception:
        cs = 0
    gyo.append({'no': p['no'], 'gamen': g, 'chohyo': cho, 'koichi': ko_ichi,
                'caset': cs, 'tomatta': tom})
    print('%3d/%d %3d %-26s 画面%d 帳票%d 項目一覧%d 仕様書%d %s'
          % (i, len(ko), p['no'], p['nm'][:26], g, cho, ko_ichi, cs, tom[:50]),
          flush=True)
SAKI.parent.mkdir(parents=True, exist_ok=True)
SAKI.write_text(json.dumps({'sokutei': datetime.datetime.now().isoformat(timespec='minutes'),
                            'gyo': gyo}, ensure_ascii=False, indent=1), encoding='utf-8')
print('書きました', SAKI, len(gyo), '工程')
