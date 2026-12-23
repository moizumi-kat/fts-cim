# -*- coding: utf-8 -*-
"""ＣＡＳＥＴ仕様書から起こした分（マスタメンテ・カレンダー以外）を確かめる。

     FTSCIM_DRIVER=sqlite python3 点検/chk_caset.py

  ■ 何を見るか
     1 M12000KB 運用条件ファイル更新（月次）… ＋1と、12を超えたときの繰り上がり
     2 M30611KP 品名値引テーブル一覧表 … 並び順・改頁・名前の引き方

  ■ 大事なこと
     **書き込みは必ず ROLLBACK する。** 実データは変えない。
"""
import os
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb                                  # noqa: E402
from cim import caset                                        # noqa: E402

AYAMARI = []


def miru(na, deta, machi=None):
    ok = True if machi is None else (deta == machi)
    print('   %-50s %s%s' % (na, deta, '' if ok else '  ← 期待 %s' % (machi,)))
    if not ok:
        AYAMARI.append(na)


def _su(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def main():
    Q = cimdb.Q
    con = cimdb.connect()

    print('■ 1 M12000KB 運用条件ファイル更新（月次）')
    moto = caset.unyo_yomu(con)
    miru('運用条件ファイルが読める', moto is not None, True)
    miru('   いまの処理年度・月度',
         '%d年%d月' % (_su(moto['YY']), _su(moto['MM'])))
    #   仕様書：処理月度を＋1。12より大きくなったら処理年度＋1・処理月度1。
    for mae_n, mae_t, machi_n, machi_t in ((2026, 9, 2026, 10),
                                           (2026, 11, 2026, 12),
                                           (2026, 12, 2027, 1),
                                           (1999, 12, 2000, 1)):
        cimdb.tr_hajime(con)
        cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?'
                 % (Q(caset.UNYO), Q('YY'), Q('MM')), (mae_n, mae_t))
        r = caset.M12000KB(con, wsid='TEN01')
        ima = caset.unyo_yomu(con)
        miru('%d年%d月 →' % (mae_n, mae_t),
             (_su(ima['YY']), _su(ima['MM'])), (machi_n, machi_t))
        if (mae_n, mae_t) == (2026, 12):
            miru('   更新前も戻り値に入っている',
                 (r['mae']['nen'], r['mae']['tsuki']), (mae_n, mae_t))
            miru('   端末ＩＤが入った', str(ima['WSID']).strip(), 'TEN01')
            miru('   更新日が入った', _su(ima['UPDDAY']) > 0, True)
        con.rollback()
    ima = caset.unyo_yomu(con)
    miru('実データは元のまま',
         (_su(ima['YY']), _su(ima['MM'])),
         (_su(moto['YY']), _su(moto['MM'])))

    print('■ 2 M30611KP 品名値引テーブル一覧表')
    d = caset.M30611KP(con)
    miru('帳票ＩＤ', d['na'], 'M30611P1')
    miru('見出し', d['midashi'], '品名値引テーブル一覧表')
    miru('列', list(d['retsu']), ['仕入先名', 'メーカ', '品名', '値引率(%)'])
    hin = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                            % Q(caset.HINNE)))['n'])
    tori = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                             % Q(caset.TORI)))['n'])
    miru('品名値引テーブルマスタの件数', d['kazu'], hin)
    miru('取引先マスタから引いた名前の数', d['tori'] <= tori, True)
    if hin:
        miru('頁は仕入先ごと',
             len(d['pages']),
             _su(dict(cimdb.q1(con, 'SELECT COUNT(DISTINCT %s) AS n FROM %s'
                               % (Q('SIRECD'), Q(caset.HINNE))))['n']))
        narabi = [(p['sirecd'], x['mekacd'], x['hinmei'])
                  for p in d['pages'] for x in p['gyo']]
        miru('並びは ①仕入先 ②メーカ ③品名', narabi == sorted(narabi), True)
    else:
        miru('データが1件も無いので空（取引先は %d件ある）' % tori,
             (d['kazu'], len(d['pages'])), (0, 0))
        print('      ＊ＦＨＮＥＦＰが空なので一覧表も空になる。'
              'データが入れば上の並び・改頁で出る。')

    print('■ 3 工程との結びつき')
    miru('工程234 は M12000KB', caset.KOUTEI[234]['pgm'], 'M12000KB')
    miru('工程396 は M30611KP', caset.KOUTEI[396]['pgm'], 'M30611KP')
    miru('aru(234)', caset.aru(234), True)
    miru('aru(999)', caset.aru(999), False)
    con.close()

    print()
    print('■ まとめ')
    if AYAMARI:
        print('   誤り %d件' % len(AYAMARI))
        for a in AYAMARI:
            print('     - %s' % a)
        return 1
    print('   仕様書のとおりでした。 （誤り 0件）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
