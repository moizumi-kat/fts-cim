# -*- coding: utf-8 -*-
"""文字の列が「桁いっぱいまで半角空白で埋まっている」かを実データ全件で確かめる。

     python3 -I 点検/kuhaku_shiraberu.py

  ■ なぜ要るか（2026-11-29）
    キーの比較を `RTRIM(列) = ?` から `列 = ?`（右辺を空白で埋める）へ
    変えた。索引が使えるようになり、1件取るのが 10〜18ミリ秒から
    0.2ミリ秒以下になった（生産実績明細表が2時間半→2分半）。
    ただしこれは**文字の列が必ず桁ぴったりに空白詰めされている**
    ことが前提。そこが崩れていれば答えが変わるので、全件で確かめる。
"""
import sys, re, pathlib
ここ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ここ))
from cim import db
from cim.schema_gen import TABLES

con = db.connect()
warui, mita, hyo_kazu = [], 0, 0
for t, v in TABLES.items():
    try:
        zen = con.execute('SELECT COUNT(*) FROM [%s]' % t).fetchone()[0]
    except Exception:
        continue
    if not zen:
        continue
    hyo_kazu += 1
    for c in v['cols']:
        m = re.match(r'n?char\((\d+)\)', str(c[1] or ''), re.I)
        if not m:
            continue
        k = int(m.group(1))
        mita += 1
        n = con.execute(
            'SELECT COUNT(*) FROM [%s] WHERE [%s] IS NOT NULL AND LENGTH([%s])<>?'
            % (t, c[0], c[0]), (k,)).fetchone()[0]
        if n:
            warui.append((t, c[0], k, zen, n))
print('中身のある表 %d／調べた文字の列 %d' % (hyo_kazu, mita))
print('桁が揃っていない列: %d' % len(warui))
for t, c, k, zen, n in warui[:40]:
    print('   %-10s %-10s char(%2d) 全%8d件 ちがう%7d件' % (t, c, k, zen, n))
