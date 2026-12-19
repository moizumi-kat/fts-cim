# -*- coding: utf-8 -*-
"""405工程の「いま何が見られるか」を一覧にする。

茂泉様ご指示（2026-12-19）
  「縮小版メニューを作るまでに全ての画面を出せるようにしたい」

縮小版（要る工程だけを残した版）を決めるには、**どの工程が今どこまで
見られるか**が一目で要る。測定そのものは `bin/gen_jokyo.py` が
人と同じ道筋（/ugokasu/<工程番号>）で1本ずつ開いて数え、
`proto/data/gamen_jokyo.json` に残す。ここはそれを読むだけ。

■ 区分（この4つだけ）
  画面      … 画面が出る（専用画面があるものを含む）
  帳票      … 画面を持たない紙の処理。条件を入れて中身を出せる
  処理      … 画面を持たない処理。どのファイルを何件さわるかを出せる
  原文なし  … 呼ぶプログラムの原文が手元に無い（村上様へお願い中）
"""
import json
import pathlib

from . import koutei, jikkou

_KOKO = pathlib.Path(__file__).resolve().parent
_JSON = _KOKO.parent / 'data' / 'gamen_jokyo.json'

KUBUN = ('画面', '帳票', '処理', '原文なし')
_SOKUTEI = None


def _sokutei():
    global _SOKUTEI
    if _SOKUTEI is None:
        try:
            _SOKUTEI = json.loads(_JSON.read_text(encoding='utf-8'))
        except Exception:
            _SOKUTEI = {'sokutei': '', 'gyo': []}
    return _SOKUTEI


def ichiran(kubun=None, q=''):
    """工程の一覧（区分つき）。"""
    s = _sokutei()
    m = {x['no']: x for x in s.get('gyo') or []}
    q = (q or '').strip().lower()
    out = []
    for p in koutei.all():
        x = m.get(p['no']) or {}
        if x.get('gamen') or p.get('url'):
            ku = '画面'
        elif not any(jikkou.genbun_aru(c) for c in jikkou.koutei_pgm(p)):
            ku = '原文なし'
        elif p['kind'] == '帳票':
            ku = '帳票'
        else:
            ku = '処理'
        if kubun and ku != kubun:
            continue
        if q and q not in (p['nm'] + p.get('cl', '') + p['dai'] + p['chu']).lower():
            continue
        out.append({'p': p, 'kubun': ku,
                    'gamen': x.get('gamen') or 0,
                    'tomatta': x.get('tomatta') or '',
                    'url': p.get('url') or ''})
    return out, s.get('sokutei') or ''


def kazu():
    """区分ごとの工程数と、大分類ごとの内訳。"""
    zen, _ = ichiran()
    ku = {k: 0 for k in KUBUN}
    dai = {}
    for x in zen:
        ku[x['kubun']] += 1
        d = dai.setdefault(x['p']['dai'], {k: 0 for k in KUBUN})
        d[x['kubun']] += 1
    return ku, dai, len(zen)
