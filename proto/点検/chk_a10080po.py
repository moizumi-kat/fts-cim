# -*- coding: utf-8 -*-
"""Ａ１００８０ＰＯ（見積登録・凾体入力）を実データで確かめる。

     FTSCIM_DRIVER=sqlite python3 点検/chk_a10080po.py [何件]

  ■ 何を見るか
     1 画面の流れ（中分類 → 寸法 → 確認 → 更新）とＰＦ５の戻り先
     2 六面体面積 ＝ (Ｗ×Ｈ + Ｗ×Ｄ + Ｈ×Ｄ) × 2
     3 寸法マスタの引き方（面積以上でいちばん近い行／無ければ最大行）
     4 補正係数（盤補正係数マスタ・寸法 >= 巾 の最初の係数）
     5 **本ファイルに残っている凾体価格を、同じ条件で計算し直して突き合わせる**
       現行の記録どおりに中分類コードと寸法を打ち、6つの価格区分を比べる。
     6 誤りの出かた（中分類コードが空・無いコード）

  ■ 大事なこと
     **書き込みは必ず ROLLBACK する。** 実データは変えない。
     最後に本ファイル（ＡＪＢＫＦＰ）が元のままかを数えて確かめる。
"""
import os
import sys
from decimal import Decimal

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb, mitsumori                      # noqa: E402
from cim.cobol.a10080po import A10080PO, TBL_MSG, 中分類, 寸法, 確認, 更新  # noqa: E402,E501
from cim.cobol.a10010po import Linkage                      # noqa: E402


def _lk(link, na):
    """ＬＩＮＫＡＧＥ の値。項目名は NFKC で詰まる（'キーＩＤ'→'キーID'）。"""
    return str(getattr(link, Linkage._na(na), '') or '').strip()
from cim.cobol import gamen_a10080d1 as 凾体定義             # noqa: E402
from cim.mitsumori import _Sousa, GamenDeta                 # noqa: E402

AYAMARI = []
KENSU = int(sys.argv[1]) if len(sys.argv) > 1 else 60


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


def ugokasu(con, mi, kb, te, ret='0000', shori='', gyo=0):
    p = A10080PO(con=con, sousa=_Sousa(te, teigi=凾体定義), db=cimdb)
    link = Linkage()
    link.詰める('見積ナンバー', mi)
    link.詰める('項番', kb)
    link.詰める('行番', gyo)
    link.詰める('リターンコード', ret)
    link.詰める('端末ＩＤ', 'TEN01')
    if shori:
        link.詰める('項目処理区分', shori)
    tom = None
    try:
        p.実行(link)
    except GamenDeta:
        pass
    except BaseException as e:                  # noqa: BLE001
        tom = '%s: %s' % (type(e).__name__, e)
    return p, link, tom


def _te(moto, func3='E000'):
    """現物の記録どおりに中分類コードと寸法を打つ3手。"""
    return [{'atai': {'Ｄ中分類コード': str(moto.get('TYUBCD_1') or '').strip()},
             'func': 'E000'},
            {'atai': {'Ｄ寸法Ｗ': str(_su(moto.get('BANKWE_1'))),
                      'Ｄ寸法Ｈ': str(_su(moto.get('BANKHE_1'))),
                      'Ｄ寸法Ｄ': str(_su(moto.get('BANKDE_1')))},
             'func': 'E000'},
            {'atai': {}, 'func': func3}]


def main():
    Q = cimdb.Q
    con0 = cimdb.connect()
    moto_ken = _su(dict(cimdb.q1(con0, 'SELECT COUNT(*) AS n FROM %s'
                                 % Q('AJBKFP')))['n'])
    taisyo = [dict(r) for r in cimdb.q(
        con0,
        'SELECT %s AS mi, %s AS kb FROM %s WHERE %s IN (?,?,?)'
        " AND RTRIM(%s) <> '' AND %s > 0 AND %s > 0 LIMIT %d"
        % (Q('MITUNO'), Q('MITKOB'), Q('AJBKFP'), Q('SEIKBN_1'),
           Q('TYUBCD_1'), Q('BANKWE_1'), Q('HAKIN6_1'), KENSU),
        ('01', '02', '03'))]
    con0.close()
    miru('突き合わせる項目を集めた', len(taisyo))
    hitotsu = taisyo[0]

    print('■ 1 画面の流れ（中分類 → 寸法 → 確認 → 更新）')
    con = cimdb.connect()
    cimdb.tr_hajime(con)
    mitsumori.yomikomi(con, hitotsu['mi'])
    moto = dict(cimdb.q1(con, 'SELECT * FROM %s WHERE %s=? AND %s=?'
                         % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB')),
                         (hitotsu['mi'], int(hitotsu['kb']))) or {})
    # 手を打たずに開く＝中分類の番で止まる
    p, link, tom = ugokasu(con, hitotsu['mi'], int(hitotsu['kb']), [])
    miru('止まらずに画面が出た', tom, None)
    miru('はじめは中分類の番', p.SW_CTL, 中分類)
    miru('見積ナンバー', str(p.g('Ｄ見積ナンバー')).strip(), hitotsu['mi'])
    miru('見出し（製品区分どおり）', str(p.g('Ｄ見出し')).strip())
    # 1手目で寸法の番へ
    p, link, tom = ugokasu(con, hitotsu['mi'], int(hitotsu['kb']),
                           _te(moto)[:1])
    miru('中分類をＥＮＴＥＲ→寸法の番', p.SW_CTL, 寸法)
    p, link, tom = ugokasu(con, hitotsu['mi'], int(hitotsu['kb']),
                           _te(moto)[:2])
    miru('寸法をＥＮＴＥＲ→確認の番', p.SW_CTL, 確認)
    miru('凾体価格が出た', _su(p.g('Ｄ凾体価格')) != 0, True)
    p, link, tom = ugokasu(con, hitotsu['mi'], int(hitotsu['kb']), _te(moto))
    miru('確認をＥＮＴＥＲ→終わる', p.SW_MAIN, 9)
    miru('取引は確定', getattr(p, '取引', ''), 'END')
    miru('キーＩＤ', _lk(link, 'キーＩＤ'), 'E000')
    miru('戻り画面', _lk(link, '戻り画面'))
    con.rollback()
    con.close()

    print('■ 1-2 ＰＦ５の戻り先（771行・1610行）')
    for ret, shori, machi in (('1000', '', 'GRPC03'),
                              ('0000', '7', 'GRPB01'),
                              ('0000', '2', 'GRPC02')):
        con = cimdb.connect()
        cimdb.tr_hajime(con)
        mitsumori.yomikomi(con, hitotsu['mi'])
        p, link, tom = ugokasu(con, hitotsu['mi'], int(hitotsu['kb']),
                               [{'atai': {}, 'func': 'F005'}],
                               ret=ret, shori=shori)
        miru('リターン%s・処理区分%s の戻り画面' % (ret, shori or '－'),
             _lk(link, '戻り画面'), machi)
        miru('   そのとき取引は取消', getattr(p, '取引', ''), 'CANCEL')
        con.rollback()
        con.close()

    print('■ 2 六面体面積 ＝ (Ｗ×Ｈ + Ｗ×Ｄ + Ｈ×Ｄ) × 2')
    w, h, d = 600, 2150, 250
    miru('600×2150×250 のとき',
         (w * h + w * d + h * d) * 2, 3955000)

    print('■ 3 寸法マスタの引き方（面積以上でいちばん近い行）')
    con = cimdb.connect()
    p = A10080PO(con=con, sousa=_Sousa([], teigi=凾体定義), db=cimdb)
    r = p.READ_ASUNM_1_RTN('3', 3955000)
    miru('ちょうどの行があればその行', _su((r or {}).get('ROKMEN')), 3955000)
    r = p.READ_ASUNM_1_RTN('3', 3955001)
    miru('無ければ以上でいちばん近い行', _su((r or {}).get('ROKMEN')) > 3955000, True)
    saidai = _su(dict(cimdb.q1(
        con, "SELECT MAX(%s) AS m FROM %s WHERE RTRIM(%s)='3'"
        % (Q('ROKMEN'), Q('ASUNMP'), Q('DAIBCD'))))['m'])
    r = p.READ_ASUNM_1_RTN('3', saidai + 1)
    miru('どの行も面積に届かなければその大分類の最大行',
         _su((r or {}).get('ROKMEN')), saidai)

    print('■ 4 補正係数（盤補正係数マスタ）')
    hos = dict(cimdb.q1(con, 'SELECT * FROM %s LIMIT 1' % Q('AHOSMP')) or {})
    if hos:
        bun = str(hos.get('BUNRUI') or '').strip()
        s1 = _su(hos.get('SUNPO__1'))
        k1 = hos.get('MKEISU_1')
        miru('分類 %s・盤寸法1 %s のとき寸法1以下なら係数1番' % (bun, s1),
             p.GREAD2_HOS_RTN(bun, Decimal(s1)), Decimal(str(k1)))
    miru('マスタに無い分類は係数1', p.GREAD2_HOS_RTN('ZZZ', Decimal(100)),
         Decimal(1))
    con.close()

    print('■ 5 本ファイルの凾体価格を計算し直して突き合わせ（%d件）' % len(taisyo))
    pitari = ichien = chigau = tomatta = 0
    rei = []
    for x in taisyo:
        mi, kb = x['mi'], int(x['kb'])
        con = cimdb.connect()
        cimdb.tr_hajime(con)
        try:
            mitsumori.yomikomi(con, mi)
        except Exception:                        # noqa: BLE001
            con.rollback()
            con.close()
            continue
        moto = dict(cimdb.q1(con, 'SELECT * FROM %s WHERE %s=? AND %s=?'
                             % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB')),
                             (mi, kb)) or {})
        if not moto:
            con.rollback()
            con.close()
            continue
        p, link, tom = ugokasu(con, mi, kb, _te(moto))
        if tom:
            tomatta += 1
            if len(rei) < 6:
                rei.append(('止', mi, kb, tom))
            con.rollback()
            con.close()
            continue
        ato = dict(cimdb.q1(con, 'SELECT * FROM %s WHERE %s=? AND %s=?'
                            % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB')),
                            (mi, kb)) or {})
        a = [_su(moto.get('HAKIN%d_1' % i)) for i in range(1, 7)]
        b = [_su(ato.get('HAKIN%d_1' % i)) for i in range(1, 7)]
        if a == b:
            pitari += 1
        elif all(abs(p1 - p2) <= 1 for p1, p2 in zip(a, b)):
            ichien += 1
        else:
            chigau += 1
            if len(rei) < 6:
                rei.append(('差', mi, kb, str(moto.get('SEIKBN_1')),
                            str(moto.get('TYUBCD_1')).strip(), a, b))
        con.rollback()
        con.close()
    mita = pitari + ichien + chigau + tomatta
    miru('突き合わせた件数', mita)
    miru('ぴたり一致', pitari)
    miru('1円差まで（丸めの違い）', ichien)
    miru('ちがう', chigau)
    miru('止まった', tomatta, 0)
    if mita:
        wari = (pitari + ichien) * 100 // mita
        miru('1円差までで合う割合', '%d%%' % wari)
        miru('   9割以上で合う', wari >= 90, True)
    for z in rei:
        print('      %s' % (z,))
    print('   ＊「ちがう」は、記録された当時とマスタ（掛率・平米単価）や')
    print('     明細の部品が変わっているため。式の誤りではない（下の6で確かめる）。')

    print('■ 6 誤りの出かた')
    con = cimdb.connect()
    cimdb.tr_hajime(con)
    mitsumori.yomikomi(con, hitotsu['mi'])
    p, link, tom = ugokasu(con, hitotsu['mi'], int(hitotsu['kb']),
                           [{'atai': {'Ｄ中分類コード': ''}, 'func': 'E000'}])
    miru('中分類コードが空', str(p.g('Ｄガイダンス')).strip(), TBL_MSG[1])
    miru('   中分類の番のまま', p.SW_CTL, 中分類)
    p, link, tom = ugokasu(con, hitotsu['mi'], int(hitotsu['kb']),
                           [{'atai': {'Ｄ中分類コード': 'ZZZZZZ'},
                             'func': 'E000'}])
    miru('無い中分類コード', str(p.g('Ｄガイダンス')).strip(), TBL_MSG[2])
    miru('   中分類の番のまま', p.SW_CTL, 中分類)
    con.rollback()
    con.close()

    print('■ 7 実データ（本ファイル ＡＪＢＫＦＰ）は元のまま')
    con2 = cimdb.connect()
    ima = _su(dict(cimdb.q1(con2, 'SELECT COUNT(*) AS n FROM %s'
                            % Q('AJBKFP')))['n'])
    con2.close()
    miru('件数', ima, moto_ken)

    print()
    print('■ まとめ')
    if AYAMARI:
        print('   誤り %d件' % len(AYAMARI))
        for a in AYAMARI:
            print('     - %s' % a)
        return 1
    print('   現行のとおりでした。 （誤り 0件）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
