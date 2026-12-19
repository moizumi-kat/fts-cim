# -*- coding: utf-8 -*-
"""帳票を**実データで出して、画面で見せる**。

茂泉様ご指示（2026-12-19）「動く画面をもっと増やす」。
405工程のうち **173が帳票**で、これまでは工程を開いても
「最後まで動きました」としか出なかった（紙へ出す処理なので画面が無い）。

■ 中身はどこにあるか
  帳票の見出し・桁・編集は**ＣＯＢＯＬ の中に書かれている**
  （ＨＤ－０１０…ＤＴ－０２０ の FILLER に「※※　生産実績明細表　※※」
    「製品区分」「製番」などがそのまま入っている）。
  写したプログラムは印刷ファイルへ1行ずつ書くので、
  **その中身をそのまま取り出せば紙と同じもの**が出せる。
  （この取り出し方は `点検/chouhyou.py` で裏取りずみ。）

■ なぜ ＣＬ から動かすのか
  帳票のプログラムは、日付や製番などの条件を**ＣＬ から受け取る**。
  工程のプログラムを単独で動かすと条件が空で、1行も出ないことが多い。
  ＣＬ の `PARA ?SJKDAY,…` を読んで**人に入れてもらう**。
  推測で埋めない（方針1-3「迷ったら安全側」）。

■ 書き込みはしない
  必ず ＲＯＬＬＢＡＣＫ する。帳票の作成処理（ワークファイルを作るもの）も
  同じで、現データは変わらない。
"""
import datetime
import pathlib
import re
import threading

from . import db as cimdb
from . import jikkou as _jikkou          # 原文の置き場・ＢＩＮの通し

_MOTO = _jikkou._MOTO
GYOU_KAGIRI = 2000                       # 出す行の上限（画面が重くならないように）


def cl_michi(cl):
    """ＣＬ の原文の在りか。無ければ None。"""
    na = (cl or '').strip()
    if na.upper().endswith('.CL'):
        na = na[:-3]
    if not na:
        return None
    f = _MOTO / ('%s.CL' % na)
    return f if f.exists() else None


def hikisu(cl):
    """ＣＬ が受け取る引数（`PARA ?SJKDAY,STRING*6,IN` の並び）。

       戻り：[{'na': 'SJKDAY', 'kata': 'STRING*6', 'kitei': ''}, …]
       人に入れてもらう欄をこの順で出す。
    """
    f = cl_michi(cl)
    if f is None:
        return []
    out = []
    for ln in f.read_text(encoding='utf-8', errors='replace').splitlines():
        t = ln.strip()
        if t.startswith('*') or not t.upper().startswith('PARA'):
            continue
        bu = [x.strip() for x in t[4:].split(',')]
        if not bu or not bu[0].startswith('?'):
            continue
        kitei = ''
        for x in bu[1:]:
            m = re.match(r'VALUE-[\'"]?([^\'"]*)[\'"]?$', x, re.I)
            if m:
                kitei = m.group(1)
        out.append({'na': bu[0][1:].upper(),
                    'kata': bu[1] if len(bu) > 1 else '',
                    'kitei': kitei})
    return out


def _moji(b):
    """印刷した1行を、人が読める文字にする（ＣＰ９３２）。"""
    try:
        return b.decode('cp932', errors='replace').rstrip()
    except Exception:
        return ''.join(chr(c) if 32 <= c < 127 else '.' for c in b).rstrip()


def dasu(cl, atai=None, byou=90):
    """ＣＬ を動かして、印刷ファイルへ書かれた中身を返す。

       atai … {'SJKDAY': '260908', …}（人が入れた値）
       戻り：{'gyo': [行…], 'fairu': {ファイル名: 行数}, 'tomatta': …,
              'log': [ＣＬが何をしたか], 'kireta': 上限で切ったか}
    """
    kekka = {'gyo': [], 'fairu': {}, 'tomatta': None, 'log': [],
             'kireta': False, 'byou': byou, 'sawatta': {}}
    if cl_michi(cl) is None:
        kekka['tomatta'] = 'ＣＬ の原文（%s.CL）がありません。' % cl
        return kekka
    from .cobol import cl as clmod
    hako = {}

    def _honbun():
        con = cimdb.connect()
        try:
            try:
                cimdb.tr_hajime(con)
            except Exception:
                pass
            # gamen_tome=0 … 帳票は**最後まで印刷させる**。
            #   既定（1枚で止める）のままだと印刷の1行目で止まってしまう。
            j = clmod.Jikkou(con=con, db=cimdb, sousa=_jikkou.Sousa([]),
                             gamen_tome=0,
                             kyou=datetime.datetime.now())
            hako['j'] = j
            na = (cl or '').strip()
            if na.upper().endswith('.CL'):
                na = na[:-3]
            j.hashiru(na, dict(atai or {}))
        except BaseException as e:               # noqa: BLE001
            hako['tomatta'] = '%s: %s' % (type(e).__name__, e)
        finally:
            try:
                con.rollback()
            except Exception:
                pass
            con.close()

    th = threading.Thread(target=_honbun, daemon=True)
    th.start()
    th.join(byou)
    j = hako.get('j')
    if th.is_alive():
        # 止まらないものは**やめてもらう**（jikkou.ugokasu と同じ仕掛け）
        if j is not None:
            j.tomeru = True
            if j.ima is not None:
                j.ima.yamete = True
        th.join(5)
        kekka['tomatta'] = ('%d秒で終わりませんでした。'
                            '条件（引数）が空だと全件を読もうとします。' % byou)
    if hako.get('tomatta'):
        kekka['tomatta'] = hako['tomatta']
    if j is None:
        return kekka
    kekka['log'] = ['%s %s: %s' % (a, b, c) for a, b, c in (j.log or [])][-60:]
    kekka['sawatta'] = dict(sorted((j.sawatta or {}).items(),
                                   key=lambda x: -sum(x[1].values())))
    nami = []
    for f, gyo in (j.kaita or {}).items():
        kekka['fairu'][f] = len(gyo)
        for b in gyo:
            nami.append(_moji(b))
    if len(nami) > GYOU_KAGIRI:
        kekka['kireta'] = True
        nami = nami[:GYOU_KAGIRI]
    kekka['gyo'] = nami
    return kekka
