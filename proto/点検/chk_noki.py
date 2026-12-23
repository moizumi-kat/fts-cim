# -*- coding: utf-8 -*-
"""納期・出荷の読み方を実データで確かめる。

     FTSCIM_DRIVER=sqlite python3 点検/chk_noki.py

  ■ 何を見るか
     1 2本の納期物件管理ファイル（５日締／２０締）の件数と工程状況区分
     2 工程状況区分が NNOKI71S.COB 264-291行の順どおりに付いているか
       （受注ファイルの日付から**この場で同じ判定をやり直して**突き合わせる）
     3 先出納期＝ＢＯＸ納期とＣＨ納期の早いほう（01・02 は完成品納期）
     4 納期移動ファイルの6枠の合計が 0 か
     5 納期移動が「明細／部所計／全社計」の3重になっているか
     6 出荷実績日の未来日（勝手に捨てず印を付けるだけ）
     7 画面の部品（ichiran／hitotsu／syukka／aru）が壊れていないか

  ■ 大事なこと
     読むだけ。**書き込みは一切しない。**
"""
import os
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb                                  # noqa: E402
from cim import noki                                         # noqa: E402

AYAMARI = []


def miru(na, deta, machi=None):
    ok = True if machi is None else (deta == machi)
    print('   %-46s %s%s' % (na, deta, '' if ok else '  ← 期待 %s' % (machi,)))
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

    print('■ 1 納期物件管理ファイル（締が2本）')
    kei = {}
    for cd, hyo, setsu, moto in noki.SHIME:
        n = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s' % Q(hyo)))['n'])
        kei[cd] = n
        miru('%s %s' % (hyo, setsu), '%d件' % n)
    miru('２本は別物（件数が違う）', kei['5'] != kei['20'], True)

    print('■ 2 保存されている中身どうしが原文のとおりか（ファイル内で完結する検査）')
    #    NNOKI71S.COB・NOKIK51S.COB（２０締のほう。**区分の判定は同じ文**）
    #      作図指示   = 作業実績(CJISFP) 作業コード"1402" の完了実績日
    #      承認図２指示 = 同 "1222" ／ 承認図２実績 = 同 "1220"
    #      区分 264-291行、先出納期 295-330行、実先出納期 332-335行。
    #    納期ファイルには 作図指示日・承認図２指示日・承認図２実績日・完成品納期が
    #    **一緒に入っている**ので、区分との辻褄はファイルの中だけで検査できる。
    for cd, hyo, setsu, moto in noki.SHIME:
        gyo = [dict(r) for r in cimdb.q(
            con, 'SELECT %s AS J, %s AS Z, %s AS SI, %s AS JT, %s AS SAK,'
            ' %s AS KAN, %s AS JTS FROM %s'
            % (Q('JYOTAI'), Q('ZUSHIJ'), Q('SYOSIJ'), Q('SYOJIT'),
               Q('SAKINK'), Q('KANNOK'), Q('JTSAKN'), Q(hyo)))]
        ku = kan = jt0 = 0
        for x in gyo:
            j, z, si, jt = _su(x['J']), _su(x['Z']), _su(x['SI']), _su(x['JT'])
            # 03/04/05/06 は保存されている3つの日付だけで決まる
            if j == 3 and not z:
                ku += 1
            elif j == 5 and (z or not jt):
                ku += 1
            elif j == 4 and (z or jt or not si):
                ku += 1
            elif j == 6 and z:
                ku += 1
            # 01・02 は先出納期＝完成品納期（295-305行）
            if j in (1, 2) and _su(x['SAK']) != _su(x['KAN']):
                kan += 1
            # 01 は実先出納期ゼロ（332-335行）
            if j == 1 and _su(x['JTS']):
                jt0 += 1
        miru('%s 行数' % hyo, len(gyo))
        miru('%s 区分03-06と保存日付の辻褄が合わない行' % hyo, ku, 0)
        miru('%s 区分01・02で先出納期≠完成品納期の行' % hyo, kan, 0)
        miru('%s 区分01で実先出納期がゼロでない行' % hyo, jt0, 0)

    print('■ 2-2 いまの受注・作業実績と比べる（ファイルは**締日の写し**なので差が出る）')
    #    差が出ること自体は誤りではない。見るのは**向き**：
    #    日付は 0→値 に埋まるだけで、消えることはない。逆向きが1件でもあれば
    #    読み方が違う。区分も、保存時に必要だった日付が今ゼロなら辻褄が合わない。
    jis = {}
    for r in cimdb.q(con, 'SELECT RTRIM(%s) AS s, %s AS k, %s AS w, %s AS h'
                     ' FROM %s WHERE %s IN (?,?,?)'
                     % (Q('SEIBAN'), Q('KOMOKU'), Q('WORKCD'), Q('KJSKBI'),
                        Q('CJISFP'), Q('WORKCD')), ('1402', '1222', '1220')):
        x = dict(r)
        jis[(x['s'], _su(x['k']), (x['w'] or '').strip())] = _su(x['h'])
    miru('作業実績から拾った 1402/1222/1220 の行', len(jis))

    for cd, hyo, setsu, moto in noki.SHIME:
        sql = ('SELECT RTRIM(n.%s) AS SEIBAN, n.%s AS KOMOKU, n.%s AS JYOTAI,'
               ' n.%s AS ZUSHIJ, n.%s AS SYOSIJ, n.%s AS SYOJIT,'
               ' u.%s AS SEIDAY, u.%s AS SZUDAY'
               ' FROM %s n JOIN %s u'
               '   ON RTRIM(u.%s)=RTRIM(n.%s) AND u.%s=n.%s'
               % (Q('SEIBAN'), Q('KOMOKU'), Q('JYOTAI'),
                  Q('ZUSHIJ'), Q('SYOSIJ'), Q('SYOJIT'),
                  Q('SEIDAY'), Q('SZUDAY'),
                  Q(hyo), Q('AJUKFP'),
                  Q('SEIBAN'), Q('SEIBAN'), Q('JYUKOU'), Q('KOMOKU')))
        mita = umatta = gyaku = todokanai = 0
        for r in cimdb.q(con, sql):
            x = dict(r)
            sb, kb = x['SEIBAN'], _su(x['KOMOKU'])
            ima = (jis.get((sb, kb, '1402'), 0), jis.get((sb, kb, '1222'), 0),
                   jis.get((sb, kb, '1220'), 0))
            hozon = (_su(x['ZUSHIJ']), _su(x['SYOSIJ']), _su(x['SYOJIT']))
            mita += 1
            if hozon != ima:
                if all(p == q or p == 0 for p, q in zip(hozon, ima)):
                    umatta += 1          # ゼロだったところが埋まった＝あとで進んだ
                else:
                    gyaku += 1           # 日付が消えた・変わった＝読み方が違う
            # 保存時の区分に要った日付が、いまゼロになっていないか
            j = _su(x['JYOTAI'])
            if ((j == 3 and not ima[0]) or (j == 4 and not ima[1])
                    or (j == 5 and not ima[2]) or (j == 1 and not _su(x['SEIDAY']))
                    or (j == 2 and not _su(x['SZUDAY']))):
                todokanai += 1
        miru('%s 受注と突き合わせた行' % hyo, mita)
        miru('%s あとで日付が埋まった行（写しなので当然）' % hyo, umatta)
        miru('%s 日付が消えた・ずれた行（0でないと読み方が違う）' % hyo, gyaku, 0)
        miru('%s 保存時の区分に要る日付が今ゼロの行（同上）' % hyo, todokanai, 0)

    print('■ 3 区分ごとの件数・金額の合計が全体と合うか')
    for cd, hyo, setsu, moto in noki.SHIME:
        d = noki.ichiran(cd, kagiri=1)
        miru('%s 区分の件数を足すと全体' % hyo,
             sum(u['ken'] for u in d['uchi']), d['zen'])
        miru('%s 区分の金額を足すと全体' % hyo,
             sum(u['kin'] for u in d['uchi']), d['kin'])

    print('■ 4 納期移動ファイルの6枠は足すと 0')
    s = '(%s)' % '+'.join(Q(c) for c, _m, _t in noki.IDOU)
    r = dict(cimdb.q1(con, 'SELECT COUNT(*) AS n,'
                      ' SUM(CASE WHEN %s=0 THEN 1 ELSE 0 END) AS z,'
                      ' SUM(%s) AS g FROM %s' % (s, s, Q('NOKIIDSF'))))
    miru('納期移動の行数', _su(r['n']))
    miru('6枠の合計が 0 の行', _su(r['z']), _su(r['n']))
    miru('全体の合計', _su(r['g']), 0)

    print('■ 5 同じ動きが3行（明細／部所計／全社計）')
    zen = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                            % Q('NOKIIDSF')))['n'])
    zensha = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s WHERE %s=99'
                               % (Q('NOKIIDSF'), Q('BUSYO'))))['n'])
    miru('全社計（所属99）の行', zensha)
    miru('それ以外はちょうど2倍', zen - zensha, zensha * 2)
    bu = _su(dict(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s WHERE %s<>99 AND %s=99'
        % (Q('NOKIIDSF'), Q('BUSYO'), Q('TANTOU'))))['n'])
    miru('部所計（所属≠99・担当99）の行', bu, zensha)
    for c, _m, _t in noki.IDOU:
        a = _su(dict(cimdb.q1(con, 'SELECT SUM(ABS(%s)) AS s FROM %s WHERE %s=99'
                              % (Q(c), Q('NOKIIDSF'), Q('BUSYO'))))['s'])
        b = _su(dict(cimdb.q1(con, 'SELECT SUM(ABS(%s)) AS s FROM %s WHERE %s<>99'
                              % (Q(c), Q('NOKIIDSF'), Q('BUSYO'))))['s'])
        miru('%s の絶対値：全社計×2＝それ以外' % c, a * 2, b)

    print('■ 6 出荷実績日の未来日（捨てずに印を付けるだけ）')
    kyo = noki.kyou()
    mirai = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s WHERE %s > ?'
                              % (Q('CJSHFP'), Q('SKJDAT')), (kyo,)))['n'])
    zen2 = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                             % Q('CJSHFP')))['n'])
    miru('出荷実績ヘッダーの行数', zen2)
    miru('きょう（%d）より先の日付' % kyo, mirai)
    miru('未来日でも落とさず数に入っている', mirai < zen2, True)
    con.close()

    print('■ 7 画面の部品')
    d = noki.ichiran()
    miru('ichiran の既定は５日締', d['shime'][1], 'NOKIKBSF')
    miru('ichiran の行が出る', len(d['gyo']) > 0, True)
    d2 = noki.ichiran('5', '1')
    miru('工程状況01で絞ると01だけ',
         sorted(set(x['jyotai'] for x in d2['gyo'])), [1])
    sb = d['gyo'][0]['seiban_h']
    h = noki.hitotsu(sb)
    miru('hitotsu(%s) が開く' % sb, h is not None, True)
    miru('hitotsu に納期の行がある', len(h['noki']) > 0, True)
    miru('納期移動の段の印', sorted(set(x['dan'] for x in h['idou'])) or ['(移動なし)'],
         sorted(set(x['dan'] for x in h['idou'])) or ['(移動なし)'])
    for w in ('jisseki', 'shiji', 'torikeshi'):
        s2 = noki.syukka(w, kagiri=5)
        miru('syukka(%s) が開く／行' % w, len(s2['gyo']) > 0, True)
    # 未来日は「捨てる」のではなく「既定では外す」。足すと全部に戻るか見る
    a = noki.syukka('jisseki', kagiri=1)
    b = noki.syukka('jisseki', mirai='dake', kagiri=1)
    c = noki.syukka('jisseki', mirai='all', kagiri=1)
    miru('出荷実績 既定＋未来日だけ＝全部', a['zen'] + b['zen'], c['zen'])
    miru('未来日だけの件数は帯の件数と同じ', b['zen'], a['ayashii'])
    miru('既定の先頭が未来日でない', not a['gyo'][0]['ayashii'], True)
    miru('未来日だけの先頭は未来日', b['gyo'][0]['ayashii'], True)
    miru('aru(存在しない製番)', noki.aru('9-99999'), False)
    miru('hitotsu(存在しない製番)', noki.hitotsu('9-99999'), None)
    miru('日付の整形 0 は空', noki.hi(0), '')
    miru('日付の整形', noki.hi(20261223), '2026/12/23')
    miru('年月の整形', noki.tsuki(202608), '2026/08')

    print()
    print('■ まとめ')
    if AYAMARI:
        print('   誤り %d件' % len(AYAMARI))
        for a in AYAMARI:
            print('     - %s' % a)
        return 1
    print('   誤り 0')
    return 0


if __name__ == '__main__':
    sys.exit(main())
