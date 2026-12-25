# -*- coding: utf-8 -*-
"""405工程の「いま何が見られるか」を一覧にする。

茂泉様ご指示（2026-12-19）
  「縮小版メニューを作るまでに全ての画面を出せるようにしたい」

縮小版（要る工程だけを残した版）を決めるには、**どの工程が今どこまで
見られるか**が一目で要る。測定そのものは `bin/gen_jokyo.py` が
人と同じ道筋（/ugokasu/<工程番号>）で1本ずつ開いて数え、
`proto/data/gamen_jokyo.json` に残す。ここはそれを読むだけ。

■ 区分（この5つ）
  画面        … 画面が出る（専用画面があるものを含む）
  帳票        … 画面を持たない紙の処理。条件を入れて中身を出せる
  処理        … 画面を持たない処理。どのファイルを何件さわるかを出せる
  仕様書から  … 呼ぶ先がＣＡＳＥＴ。原文は**元から無い**ので仕様書から作る
  ＣＬの仕事  … 退避・ＦＡＸ送信・クリアなど、呼ぶプログラムが無い仕事

■ ★「原文なし」という区分をやめた（2026-12-22）
  以前は「呼ぶプログラムの原文が手元に無い（村上様へお願い中）」として
  83工程を一括りにしていた。ところが村上様のご指摘で数え直したところ、
    ・判定が **.COB だけ**を見ていて、**.CL を原文として数えていなかった**
    ・ＣＬ が何を実行するかを **ＣＡＬＬ でしか見ていなかった**
      （ＳＴＲＤＰＳＤ・ＳＡＶＦＩＬＥ・ＳＴＲＦＡＸＷ 等を拾えていない）
  の2点が原因で、**手元にある原文を「無い」と報告していた**。
  本当に原文が無いのはＣＡＳＥＴ だけで、それは仕様書から作るものなので
  「お願い中」ではない。区分を実態に合わせて分けた。
"""
import json
import pathlib

from . import koutei, jikkou

_KOKO = pathlib.Path(__file__).resolve().parent
_JSON = _KOKO.parent / 'data' / 'gamen_jokyo.json'

KUBUN = ('画面', '帳票', '処理', '仕様書から', 'ＣＬの仕事')
_SOKUTEI = None


def _sokutei():
    global _SOKUTEI
    if _SOKUTEI is None:
        try:
            _SOKUTEI = json.loads(_JSON.read_text(encoding='utf-8'))
        except Exception:
            _SOKUTEI = {'sokutei': '', 'gyo': []}
    return _SOKUTEI


def _ugoku(p):
    """その工程で**動かせるＣＯＢＯＬ**があるか。"""
    return any(jikkou.genbun_aru(c) for c in jikkou.koutei_pgm(p))


def _kubun_nokori(p):
    """動かせるＣＯＢＯＬ が無い工程を、実態で分ける。

       ■ ★ＣＯＢＯＬ だけで見ていたのが誤報告の元（2026-12-22）
         村上様へ「原文が無い」とお願いした80本のうち **50本は手元にあり、
         50本とも .CL** だった。ＣＯＢＯＬ だけでなくＣＬ も見る。
    """
    yo = jikkou.koutei_pgm(p)
    moto = {ci.get('n'): ci.get('moto') for ci in (p.get('callinfo') or [])}
    nashi = [x for x in yo if not jikkou.genbun_nanika_aru(x)]
    if nashi and all(moto.get(x) == 'caset' for x in nashi):
        return '仕様書から'
    return 'ＣＬの仕事'


def ichiran(kubun=None, q=''):
    """工程の一覧（区分つき）。"""
    s = _sokutei()
    m = {x['no']: x for x in s.get('gyo') or []}
    q = (q or '').strip().lower()
    out = []
    for p in koutei.all():
        x = m.get(p['no']) or {}
        # ★`koichi`＝画面定義体が無く、ＣＯＢＯＬ の項目の並びから起こした
        #   画面（項目の一覧）。2026-12-25 に6工程がこれで点いた
        #   （224・313・314・315・316・323）。詳しくは `gamen_cob.py`。
        if x.get('gamen') or x.get('koichi') or p.get('url'):
            ku = '画面'
        elif x.get('chohyo'):
            # ★帳票定義体を見せている工程（2026-12-25）
            #   紙の形（定義体どおりの位置）が見られる。画面ではない。
            ku = '帳票'
        elif not _ugoku(p):
            ku = _kubun_nokori(p)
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
                    'koichi': x.get('koichi') or 0,
                    'chohyo': x.get('chohyo') or 0,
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
