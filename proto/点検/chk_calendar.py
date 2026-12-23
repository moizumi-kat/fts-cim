# -*- coding: utf-8 -*-
"""カレンダーマスタ（M20040KB／M20050KO）を実データで確かめる。

     FTSCIM_DRIVER=sqlite python3 点検/chk_calendar.py

  ■ 何を見るか
     1 曜日計算ＳＵＢ … **実データ全件**と突き合わせ
     2 稼働通算日 … 稼働フラグが 0 の日だけを数えた通し番号か（全件）
     3 旬月・旬 … 1-10日→(月,2)／11-20日→(月,3)／21日〜→(翌月,1)（全件）
     4 作成（処理区分1）… 1年分を作り直して、**消す前と同じ中身になるか**
     5 削除（処理区分2）… その年だけ消えるか
     6 画面（M20050KO）… 月の読み込み・稼働フラグのチェック・更新

  ■ 大事なこと
     **書き込みは必ず ROLLBACK する。** 実データは変えない。
"""
import os
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb                                  # noqa: E402
from cim import calendar as cal                              # noqa: E402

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
    gyo = [dict(r) for r in cimdb.q(
        con, 'SELECT * FROM %s ORDER BY %s, %s, %s'
        % (Q(cal.HYO), Q('NEN'), Q('TSUKI'), Q('HIZUKE')))]
    miru('カレンダマスタの行数', len(gyo))
    toshi = sorted(set(_su(x['NEN']) for x in gyo))
    miru('年の範囲', '%d〜%d（%d年分）' % (toshi[0], toshi[-1], len(toshi)))

    print('■ 1 曜日計算ＳＵＢ（仕様書 C1PS13 2/2・ワーク月＝月＋10）')
    chigau = [x for x in gyo
              if cal.youbi(x['NEN'], x['TSUKI'], x['HIZUKE']) != _su(x['YOUBI'])]
    miru('食い違った行', len(chigau), 0)
    miru('曜日コード 0=日 … 6=土', [cal.YOUBI_NA[cal.youbi(2026, 12, d)]
                                    for d in (20, 21, 22)], ['日', '月', '火'])

    print('■ 2 稼働通算日＝稼働フラグ 0 の日だけの通し番号')
    tsu = 0
    chigau = 0
    for x in gyo:
        if str(x['KADOUF']).strip() == '0':
            tsu += 1
        if _su(x['KADOUH']) != tsu:
            chigau += 1
    miru('食い違った行', chigau, 0)

    print('■ 3 旬月・旬')
    chigau = [x for x in gyo
              if cal.jun(x['NEN'], x['TSUKI'], x['HIZUKE'])
              != (_su(x['JTSUKI']), _su(x['JYUN']))]
    miru('食い違った行', len(chigau), 0)

    print('■ 4 作成（処理区分1）＝作り直して元と同じになるか')
    #   ＊稼働フラグは、作成では日曜日だけが休日。実データは人が直したあとなので、
    #     **曜日・旬月・旬・日付の並び**が元どおりかを見る（フラグは下で別に見る）。
    nen = toshi[len(toshi) // 2]
    moto = [x for x in gyo if _su(x['NEN']) == nen]
    cimdb.tr_hajime(con)
    r = cal.M20040KB(con, nen, '1', wsid='TEN01')
    miru('作った年', r['nendo'], nen)
    miru('作った件数', r['tsukutta'], len(moto))
    ato = [dict(x) for x in cimdb.q(
        con, 'SELECT * FROM %s WHERE %s = ? ORDER BY %s, %s'
        % (Q(cal.HYO), Q('NEN'), Q('TSUKI'), Q('HIZUKE')), (nen,))]
    miru('件数が同じ', len(ato), len(moto))
    onaji = all((_su(a['TSUKI']), _su(a['HIZUKE']), _su(a['YOUBI']),
                 _su(a['JTSUKI']), _su(a['JYUN']))
                == (_su(b['TSUKI']), _su(b['HIZUKE']), _su(b['YOUBI']),
                    _su(b['JTSUKI']), _su(b['JYUN']))
                for a, b in zip(ato, moto))
    miru('日付・曜日・旬が元どおり', onaji, True)
    nichi = [a for a in ato if _su(a['YOUBI']) == 0]
    miru('作成直後に休日なのは日曜だけ',
         all(str(a['KADOUF']).strip() == '1' for a in nichi)
         and all(str(a['KADOUF']).strip() == '0' for a in ato
                 if _su(a['YOUBI']) != 0), True)
    miru('通算日は前の年から続く',
         _su(ato[0]['KADOUH']) > r['hajime_tsusan'], True)
    miru('端末ＩＤが入った', str(ato[0]['WSID']).strip(), 'TEN01')
    con.rollback()

    print('■ 5 削除（処理区分2）')
    cimdb.tr_hajime(con)
    r = cal.M20040KB(con, nen, '2')
    miru('消した件数', r['keshita'], len(moto))
    nokori = _su(dict(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s WHERE %s = ?'
        % (Q(cal.HYO), Q('NEN')), (nen,)))['n'])
    miru('その年は空になった', nokori, 0)
    hoka = _su(dict(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s WHERE %s <> ?'
        % (Q(cal.HYO), Q('NEN')), (nen,)))['n'])
    miru('ほかの年は残っている', hoka, len(gyo) - len(moto))
    con.rollback()

    print('■ 5-2 処理区分・処理年度の誤り')
    for kb, nd in (('3', nen), ('', nen), ('1', 'AB'), ('1', '12345')):
        try:
            cal.M20040KB(con, nd, kb)
            miru('区分%r 年度%r を受け付けてしまう' % (kb, nd), False, True)
        except ValueError as e:
            miru('区分%r 年度%r は断る' % (kb, nd), True, True)

    print('■ 6 画面（M20050KO）')
    tsuki = cal.tsuki_yomu(con, nen, 7)
    miru('7月を読めた', tsuki is not None, True)
    miru('   日数', tsuki['kazu'], 31)
    miru('   週の数', len(tsuki['shu']) >= 5, True)
    miru('   1日の置き場所が曜日と合う',
         next(d['youbi'] for w in tsuki['shu'] for d in w
              if d and d['hi'] == 1),
         cal.youbi(nen, 7, 1))
    miru('無い年月は None', cal.tsuki_yomu(con, 1900, 1), None)
    miru('稼働フラグ 0/1 以外は誤り',
         cal.tsuki_shiraberu(nen, 7, {1: '0', 2: '2', 3: 'X'}), [2, 3])
    miru('0/1 だけなら誤り無し',
         cal.tsuki_shiraberu(nen, 7, {1: '0', 2: '1'}), [])
    cimdb.tr_hajime(con)
    moto7 = {d['hi']: d['kadouf'] for w in tsuki['shu'] for d in w if d}
    kae = {d: ('0' if v == '1' else '1') for d, v in moto7.items()}
    r = cal.tsuki_kousin(con, nen, 7, kae, wsid='TEN02')
    miru('更新できた', r['ok'], True)
    miru('   直した件数', r['naoshita'], 31)
    ima = cal.tsuki_yomu(con, nen, 7)
    ima7 = {d['hi']: d['kadouf'] for w in ima['shu'] for d in w if d}
    miru('   全部ひっくり返った', ima7, kae)
    miru('   端末ＩＤ・更新日が入った',
         _su(ima['updday']) > 0, True)
    r = cal.tsuki_kousin(con, nen, 7, {1: '9'})
    miru('誤りのときは書かない', (r['ok'], r['naoshita']), (False, 0))
    miru('   そのメッセージ', r['msg'], cal.MSG['0540'])
    con.rollback()

    print('■ 7 実データは元のまま')
    con2 = cimdb.connect()
    ima_ken = _su(dict(cimdb.q1(con2, 'SELECT COUNT(*) AS n FROM %s'
                                % Q(cal.HYO)))['n'])
    con2.close()
    miru('件数', ima_ken, len(gyo))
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
