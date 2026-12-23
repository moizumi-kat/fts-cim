# -*- coding: utf-8 -*-
"""作図指示の読み方を実データで確かめる。

     FTSCIM_DRIVER=sqlite python3 点検/chk_sakuzu.py

  ■ 何を見るか
     1 作図指示ＮＯは「指示書1枚」か（行数と番号の数・1枚の中の指示日）
     2 連携ファイルの中身を **原文どおりに作り直して**突き合わせる
       （SAKZU1CF.COB 400-460行：件名・作業略名称・製品名・仕様名・営業担当者名）
     3 設計工数＝作業コードで選んだ 原価(1)＝標準（同 466-481行）
     4 先出納期＝ＢＯＸ・ＣＨ・ダクトの早いほうの**下6桁**（同 482-523行・141行）
     5 作図指示状況照会ファイルの対象（SAKUZ1CF.COB 196-203行）
     6 画面の部品（ichiran／shijisho／hitotsu／aru）

  ■ 大事なこと
     読むだけ。**書き込みは一切しない。**
"""
import os
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb                                  # noqa: E402
from cim import sakuzu                                       # noqa: E402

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


def _mo(v):
    return (v or '').replace('\u3000', '').strip() if isinstance(v, str) else v


def main():
    Q = cimdb.Q
    con = cimdb.connect()

    print('■ 1 作図指示ＮＯは「指示書1枚」')
    r = dict(cimdb.q1(con, 'SELECT COUNT(*) AS n, COUNT(DISTINCT %s) AS u FROM %s'
                      % (Q('SAKSNO'), Q('CZSJFP'))))
    miru('作図指示ファイルの行数', _su(r['n']))
    miru('作図指示ＮＯの種類＝指示書の枚数', _su(r['u']))
    miru('1枚が何行かまとめている（行数＞枚数）', _su(r['n']) > _su(r['u']), True)
    ooi = dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s GROUP BY %s'
                        ' ORDER BY n DESC' % (Q('CZSJFP'), Q('SAKSNO'))))
    miru('いちばん大きい指示書の行数', _su(ooi['n']))
    # 1枚の中で指示日がいくつあるか
    futatsu = 0
    for x in cimdb.q(con, 'SELECT %s AS no, COUNT(DISTINCT %s) AS h FROM %s'
                     ' GROUP BY %s' % (Q('SAKSNO'), Q('SIJDAT'), Q('CZSJFP'),
                                       Q('SAKSNO'))):
        if _su(dict(x)['h']) > 1:
            futatsu += 1
    #   1枚の中で指示日が割れることはある（実測38枚）＝誤りではない。
    #   指示書は「同じ番号でまとめて出す」単位で、同じ日に閉じる決まりではない。
    miru('指示日が2つ以上ある指示書（割れることはある）', futatsu)

    print('■ 2-4 連携ファイルを原文どおりに作り直して突き合わせ')
    #   SAKZU1CF.COB は ＷＫ作図指示を読んでマスタ・受注・原価から組み立てる。
    #   ここでは出来上がった連携ファイルの各項目を、同じ元から引き直して比べる。
    sag = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS ry FROM %s'
                     % (Q('WORKCD'), Q('RYAKU'), Q('CSAGMP'))):
        x = dict(r)
        sag[(x['cd'] or '').strip()] = _mo(x['ry'])
    siyo = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS nm FROM %s'
                     % (Q('SIYOCD'), Q('SIYONA'), Q('ASIYMP'))):
        x = dict(r)
        siyo[(x['cd'] or '').strip()] = _mo(x['nm'])
    sosiki = {}
    for r in cimdb.q(con, 'SELECT %s AS b, %s AS t, %s AS nm FROM %s'
                     % (Q('BSYOCD'), Q('TANCD'), Q('TANNAM'), Q('ASOSMP'))):
        x = dict(r)
        sosiki[((x['b'] or '').strip(), (x['t'] or '').strip())] = _mo(x['nm'])
    kagami = {}
    for r in cimdb.q(con, 'SELECT RTRIM(%s) AS s, %s AS k, %s AS s1, %s AS s2,'
                     ' %s AS b, %s AS t, %s AS up FROM %s'
                     % (Q('SEIBAN'), Q('KENMEI'), Q('SIYOU1'), Q('SIYOU2'),
                        Q('BSYOCD'), Q('KKRICD'), Q('UPDDAY'), Q('AJUGFP'))):
        x = dict(r)
        kagami[x['s']] = x
    meisai = {}
    for r in cimdb.q(con, 'SELECT RTRIM(%s) AS s, %s AS k, %s AS nm, %s AS n1,'
                     ' %s AS su, %s AS kin, %s AS tk, %s AS kan,'
                     ' %s AS box, %s AS ch, %s AS dct,'
                     ' %s AS g, %s AS na, %s AS tb, %s AS so, %s AS up FROM %s'
                     % (Q('SEIBAN'), Q('JYUKOU'), Q('SEIMEI'), Q('NAISU1'),
                        Q('SURYO'), Q('JYOTEI'), Q('TKENBI'), Q('KANNOK'),
                        Q('BOXNOK'), Q('CHNOKI'), Q('DCTNOK'),
                        Q('GAIMEN'), Q('NAIMEN'), Q('TOBURA'), Q('SONOTA'),
                        Q('UPDDAY'), Q('AJUKFP'))):
        x = dict(r)
        meisai[(x['s'], _su(x['k']))] = x
    genka = {}
    for r in cimdb.q(con, 'SELECT RTRIM(%s) AS s, %s AS k, %s AS u, %s AS y,'
                     ' %s AS ss FROM %s'
                     % (Q('SEIBAN'), Q('KOMOKU'), Q('IUSEKO_1'),
                        Q('IYSEKO_1'), Q('ISSEKO_1'), Q('AGEKFP'))):
        x = dict(r)
        genka[(x['s'], _su(x['k']))] = x
    miru('引いたマスタ（作業／仕様／組織）', '%d／%d／%d'
         % (len(sag), len(siyo), len(sosiki)))
    miru('引いた受注（鑑／明細）・原価', '%d／%d／%d'
         % (len(kagami), len(meisai), len(genka)))

    #   ＊連携ファイルは**ＰＣへ渡したときの写し**。受注をあとで直せば差が出る。
    #     そこで「受注（鑑・明細）の更新日が指示日より前のまま」の行だけを
    #     ぴたり一致で検査し、あとで直された行は**別に数える**。
    KOU = ['件名', '作業略名称', '製品名', '仕様名１', '仕様名２', '営業担当者名',
           '数量', '受注金額', '立会検査日', '完成品納期', '外面',
           '設計工数', '先出納期']
    chigai = {k: 0 for k in KOU}          # 受注が直されていないのに違う＝誤り
    ato = {k: 0 for k in KOU}             # 指示日のあとで受注が直された＝写しのぶん
    mita = nai = 0
    for r in cimdb.q(con, 'SELECT * FROM %s' % Q('SAKZPCSF')):
        x = dict(r)
        sb = (x.get('SEIBAN') or '').strip()
        kb = _su(x.get('KOMOKU'))
        w = (x.get('SAGCOD') or '').strip()
        g = kagami.get(sb)
        m = meisai.get((sb, kb))
        if not g or not m:
            nai += 1
            continue
        mita += 1
        sij = _su(x.get('SHIJIB'))
        g_ato = _su(g['up']) >= sij        # 鑑があとで直された
        m_ato = _su(m['up']) >= sij        # 明細があとで直された

        def kuraberu(na, moto_ato, a, b):
            if a == b:
                return
            if moto_ato:
                ato[na] += 1
            else:
                chigai[na] += 1

        kuraberu('件名', g_ato, _mo(x.get('KENMEI')), _mo(g['k']))
        kuraberu('作業略名称', False, _mo(x.get('SAGMEI')), sag.get(w, ''))
        kuraberu('製品名', m_ato, _mo(x.get('SEIMEI')), _mo(m['nm']))
        kuraberu('仕様名１', g_ato, _mo(x.get('SIMEI1')),
                 siyo.get((g['s1'] or '').strip(), ''))
        kuraberu('仕様名２', g_ato, _mo(x.get('SIMEI2')),
                 siyo.get((g['s2'] or '').strip(), ''))
        kuraberu('営業担当者名', g_ato, _mo(x.get('ETANME')),
                 sosiki.get(((g['b'] or '').strip(), (g['t'] or '').strip()), ''))
        kuraberu('数量', m_ato, _su(x.get('SURYOU')), _su(m['su']))
        kuraberu('受注金額', m_ato, _su(x.get('KINGAK')), _su(m['kin']))
        kuraberu('立会検査日', m_ato, _su(x.get('KENSAB')), _su(m['tk']))
        kuraberu('完成品納期', m_ato, _su(x.get('KANSEI')), _su(m['kan']))
        kuraberu('外面', m_ato, _mo(x.get('GAIMEN')), _mo(m['g']))
        # 設計工数（466-481行）＝作業コードで選んだ 原価(1)＝標準
        ge = genka.get((sb, kb))
        for cds, retsu, _na in sakuzu.KOSU_MOTO:
            if w in cds:
                machi_k = float(ge[{'IUSEKO_1': 'u', 'IYSEKO_1': 'y',
                                    'ISSEKO_1': 'ss'}[retsu]] or 0) if ge else 0.0
                if abs(float(x.get('SETKOS') or 0) - machi_k) > 0.05:
                    (ato if m_ato else chigai)['設計工数'] += 1
                break
        # 先出納期（482-523行）＝ＢＯＸ・ＣＨ・ダクトの早いほうの下6桁
        box, ch, dct = _su(m['box']), _su(m['ch']), _su(m['dct'])
        if not box and not ch and not dct:
            machi_n = 0
        elif not box and not ch:
            machi_n = dct                       # 496行だけ8桁のまま
        else:
            n = min(v for v in (box, ch) if v) % 1000000
            if dct:
                n = min(n, dct % 1000000)
            machi_n = n
        kuraberu('先出納期', m_ato, _su(x.get('SAKIDS')), machi_n)

    miru('突き合わせた連携の行', mita)
    miru('受注が無くて比べられなかった行', nai)
    print('   ── 受注が直されていないのに違う行（0でないと読み方が違う）──')
    for k in KOU:
        miru('%s の食い違い' % k, chigai[k], 0)
    print('   ── 指示日のあとで受注が直された行（写しなので当然・誤りではない）──')
    for k in KOU:
        if ato[k]:
            miru('%s があとで直された行' % k, ato[k])

    print('■ 4-2 先出納期は6桁（ＹＹＭＭＤＤ）＝ 77 CH-NOUKI PIC 9(06)')
    r = dict(cimdb.q1(con, 'SELECT COUNT(*) AS n,'
                      ' SUM(CASE WHEN %s > 0 AND %s < 10000000 THEN 1 ELSE 0 END) AS m,'
                      ' SUM(CASE WHEN %s >= 10000000 THEN 1 ELSE 0 END) AS y FROM %s'
                      % (Q('SAKIDS'), Q('SAKIDS'), Q('SAKIDS'), Q('SAKZPCSF'))))
    miru('連携の行数', _su(r['n']))
    miru('先出納期が6桁の行', _su(r['m']))
    miru('先出納期が8桁の行（ダクトだけの経路）', _su(r['y']), 0)
    for c in ('SHIJIB', 'SYUZBI', 'KENSAB', 'KANSEI'):
        rr = dict(cimdb.q1(con, 'SELECT SUM(CASE WHEN %s > 0 AND %s < 10000000'
                           ' THEN 1 ELSE 0 END) AS m FROM %s'
                           % (Q(c), Q(c), Q('SAKZPCSF'))))
        miru('%s は8桁のまま（6桁の行）' % c, _su(rr['m']), 0)

    print('■ 5 作図指示状況照会ファイルの対象（SAKUZ1CF.COB 196-203行）')
    #   削除区分が空・製品区分 01/02/03・受注の削除フラグが空
    sql = ('SELECT z.%s AS W, RTRIM(z.%s) AS S, z.%s AS K, z.%s AS N,'
           ' u.%s AS KIN FROM %s z JOIN %s u'
           '  ON RTRIM(u.%s)=RTRIM(z.%s) AND u.%s=z.%s'
           " WHERE RTRIM(z.%s)='' AND z.%s IN ('01','02','03')"
           " AND RTRIM(u.%s)=''"
           % (Q('WORKCD'), Q('SEIBAN'), Q('SEIKBN'), Q('SAKSNO'),
              Q('JYOTEI'), Q('CZSJFP'), Q('AJUKFP'),
              Q('SEIBAN'), Q('SEIBAN'), Q('JYUKOU'), Q('KOMOKU'),
              Q('DELKBN'), Q('SEIKBN'), Q('DELFLG')))
    matome = {}
    for r in cimdb.q(con, sql):
        x = dict(r)
        k = ((x['W'] or '').strip(), x['S'], (x['K'] or '').strip(),
             (x['N'] or '').strip())
        matome[k] = matome.get(k, 0) + _su(x['KIN'])
    miru('原文の条件でまとめ直した組の数', len(matome))
    jyo = {}
    for r in cimdb.q(con, 'SELECT %s AS W, RTRIM(%s) AS S, %s AS K, %s AS N,'
                     ' %s AS KIN FROM %s'
                     % (Q('WORKCD'), Q('SEIBAN'), Q('SEIKBN'), Q('SHIJIN'),
                        Q('KINGAK'), Q('SAKUZUYF'))):
        x = dict(r)
        jyo[((x['W'] or '').strip(), x['S'], (x['K'] or '').strip(),
             (x['N'] or '').strip())] = _su(x['KIN'])
    miru('作図指示状況照会ファイルの行', len(jyo))
    miru('状況にあって条件に合わない組', len([k for k in jyo if k not in matome]), 0)
    con.close()

    print('■ 6 画面の部品')
    d = sakuzu.ichiran()
    miru('ichiran の既定は消していない行だけ',
         all(not g['keshita'] for g in d['gyo']), True)
    miru('指示書の枚数', d['mai'], 320)
    miru('消した行の件数', d['kazu']['keshita'], 55)
    miru('消していない＋消した＝全部',
         d['kazu']['ikiteru'] + d['kazu']['keshita'], d['kazu']['zen'])
    d2 = sakuzu.ichiran(keshita='dake')
    miru('消した行だけにすると全部が消した行',
         all(g['keshita'] for g in d2['gyo']), True)
    d3 = sakuzu.ichiran(workcd='1402')
    miru('作業1402で絞ると1402だけ',
         sorted(set(g['workcd'] for g in d3['gyo'])), ['1402'])
    d4 = sakuzu.ichiran(seikbn='01')
    miru('製品区分01で絞ると配電盤だけ',
         sorted(set(g['seikbn_na'] for g in d4['gyo'])), ['配電盤'])
    no = d['gyo'][0]['sakusno']
    s = sakuzu.shijisho(no)
    miru('shijisho(%s) が開く' % no, s is not None, True)
    miru('1枚の中の製番がそろっている', len(s['seiban']) >= 1, True)
    sb = d['gyo'][0]['seiban_h']
    h = sakuzu.hitotsu(sb)
    miru('hitotsu(%s) が開く' % sb, h is not None, True)
    miru('hitotsu に指示の行がある', len(h['gyo']) > 0, True)
    miru('shijisho(無い番号)', sakuzu.shijisho('ZZZZZZ'), None)
    miru('hitotsu(無い製番)', sakuzu.hitotsu('9-99999'), None)
    miru('aru(無い製番)', sakuzu.aru('9-99999'), False)
    miru('先出納期 6桁を世紀つきで読む', sakuzu.hi6(251001).split('（')[0],
         '2025/10/01')
    miru('先出納期 8桁もそのまま読む', sakuzu.hi6(20251001), '2025/10/01')
    miru('先出納期 0 は空', sakuzu.hi6(0), '')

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
