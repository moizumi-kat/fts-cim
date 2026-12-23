# -*- coding: utf-8 -*-
"""Ａ１００９０ＰＯ（見積登録・科目調整）の**入力**を実データで確かめる。

     FTSCIM_DRIVER=sqlite python3 点検/chk_a10090po.py

  ■ 何を見るか
     1 初期表示（科目の名前・金額・出力フラグ）が現物の段落どおりか
     2 第１項目群 ＥＮＴＥＲ … 科目出力フラグの誤り検出と
       科目金額３ ＝ ＷＫ科目金額 ＋ 科目金額２（1005-1009行）
     3 第１項目群 ＰＦ５ … 戻り先（項目処理区分・製品区分・通常部品明細数）
     4 第２項目群 ＥＮＴＥＲ … ファイル更新（鑑・項目）の中身
       見積単価６ ＝ 主材費＋補材費＋鈑金塗装費＋組立費
                   ＋（出力フラグが1の科目だけ）（1264-1273行）
     5 科目出力フラグを変えたときの**項目ファイル再計算**（1126行）
     6 第２項目群 ＰＦ５ … 科目金額３ が元に戻ること

  ■ 大事なこと
     **書き込みは必ず ROLLBACK する。** 実データは変えない。
     最後に本ファイル（ＡＪＢＫＦＰ）が元のままかを数えて確かめる。
"""
import os
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb, mitsumori                      # noqa: E402
from cim.cobol.a10090po import A10090PO, 未実装, MSG, ERR    # noqa: E402
from cim.cobol.a10010po import Linkage                      # noqa: E402
from cim.cobol import gamen_a10090d1 as 科目定義              # noqa: E402
from cim.mitsumori import _Sousa, GamenDeta                 # noqa: E402

MITUNO = '9A360002'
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


def ugokasu(kouban, te, shori='', con=None):
    """科目調整を動かす。te は人の手（{'atai': {...}, 'func': 'E000'}）の並び。"""
    tojiru = con is None
    con = con or cimdb.connect()
    try:
        cimdb.tr_hajime(con)
    except Exception:
        pass
    mitsumori.yomikomi(con, MITUNO)
    so = _Sousa(te, teigi=科目定義)
    p = A10090PO(con=con, sousa=so, db=cimdb)
    link = Linkage()
    link.詰める('見積ナンバー', MITUNO)
    link.詰める('項番', int(kouban))
    link.詰める('端末ＩＤ', 'TEN01')
    if shori:
        link.詰める('項目処理区分', shori)
    tomatta = None
    try:
        p.実行(link)
    except GamenDeta:
        pass
    except BaseException as e:                  # noqa: BLE001
        tomatta = '%s: %s' % (type(e).__name__, e)
    return p, link, con, tomatta, tojiru


def tojiru(con, yes):
    try:
        con.rollback()
    except Exception:
        pass
    if yes:
        con.close()


def main():
    Q = cimdb.Q
    # 対象の項番をさがす（科目金額が入っている項目）
    con0 = cimdb.connect()
    kb = None
    for r in cimdb.q(con0, 'SELECT %s AS k FROM %s WHERE %s = ?'
                     ' AND %s < 999999 ORDER BY %s'
                     % (Q('MITKOB'), Q('AJBKFP'), Q('MITUNO'),
                        Q('MITKOB'), Q('MITKOB')), (MITUNO,)):
        kb = _su(dict(r)['k'])
        break
    moto_ken = _su(dict(cimdb.q1(con0, 'SELECT COUNT(*) AS n FROM %s'
                                 % Q('AJBKFP')))['n'])
    con0.close()
    miru('使う見積ナンバー・項番', '%s / %s' % (MITUNO, kb))

    print('■ 1 初期表示')
    p, link, con, tom, tj = ugokasu(kb, [])
    miru('止まらずに画面が出た', tom, None)
    miru('見積ＮＯ', str(p.g('見積ＮＯ')).strip(), MITUNO)
    miru('項番', _su(p.g('項番')), kb)
    miru('ファンクション', str(p.g('ファンクション')).strip(), MSG[2].strip())
    miru('SW-CTL は G1', p.SW_CTL, 'G1')
    na1 = [str(p.g('科目名称１(%d)' % i)).strip() for i in range(1, 5)]
    na2 = [str(p.g('科目名称２(%d)' % i)).strip() for i in range(1, 6)]
    miru('科目名称（9つ）', '／'.join(na1 + na2))
    kin1 = [_su(p.g('科目金額１(%d)' % i)) for i in range(1, 5)]
    kin2 = [_su(p.g('科目金額２(%d)' % i)) for i in range(1, 6)]
    kin3 = [_su(p.g('科目金額３(%d)' % i)) for i in range(1, 6)]
    flg = [_su(p.g('科目出力Ｆ(%d)' % i)) for i in range(1, 6)]
    miru('科目金額１（主材・補材・鈑金塗装・組立）', kin1)
    miru('科目金額２（検査・設計・工場・運賃・販管）', kin2)
    miru('科目金額３（鑑の科目金額 − 項目の額）', kin3)
    miru('科目出力フラグ', flg)
    miru('ＷＫフラグに控えてある', p.WK_FLAG, flg)
    miru('ＷＫ科目金額に控えてある', [_su(x) for x in p.WK_KAMKIN], kin3)
    tojiru(con, tj)

    print('■ 2 第１項目群 ＥＮＴＥＲ')
    # 科目出力フラグに 2 を入れると誤り（ERR3）
    te = [{'atai': {'科目出力Ｆ(1)': '2'}, 'func': 'E000'}]
    p, link, con, tom, tj = ugokasu(kb, te)
    miru('フラグ 2 は誤りになる',
         str(p.g('メッセージ')).strip(), ERR[3].strip())
    miru('誤りのときは G1 のまま', p.SW_CTL, 'G1')
    tojiru(con, tj)

    # 正しいフラグで次へ
    te = [{'atai': {}, 'func': 'E000'}]
    p, link, con, tom, tj = ugokasu(kb, te)
    miru('そのままＥＮＴＥＲで G2 へ', p.SW_CTL, 'G2')
    miru('メッセージ', str(p.g('メッセージ')).strip(), MSG[1].strip())
    miru('ファンクション', str(p.g('ファンクション')).strip(), MSG[3].strip())
    kin3b = [_su(p.g('科目金額３(%d)' % i)) for i in range(1, 6)]
    machi = [a + b for a, b in zip([_su(x) for x in p.WK_KAMKIN], kin2)]
    miru('科目金額３＝ＷＫ科目金額＋科目金額２', kin3b, machi)
    tojiru(con, tj)

    print('■ 3 第１項目群 ＰＦ５（戻り先）')
    #   ＊現物は 1033-1061行で
    #       IF 項目処理区分 = "8"  → GRPB01
    #       IF 項目処理区分 = "7"  → GRPD01   （93.05.08 追加）
    #       IF 項目処理区分 NOT= "8" → 製品区分で GRPD01／GRPC02
    #     の3本が**続けて**書いてあり、3本目に "7" を外す条件が無い。
    #     そのため **"7" でも3本目に上書きされる**。現行のとおり写してある。
    for shori, machi in (('8', 'GRPB01'), ('7', None)):
        p, link, con, tom, tj = ugokasu(
            kb, [{'atai': {}, 'func': 'F005'}], shori=shori)
        saki = str(getattr(link, '戻り画面', '')).strip()
        if machi is None:
            miru('項目処理区分 7 は3本目に上書きされる（現行のとおり）',
                 saki in ('GRPD01', 'GRPC02'), True)
            miru('   そのときの戻り画面', saki)
        else:
            miru('項目処理区分 %s の戻り画面' % shori, saki, machi)
        miru('項目処理区分 %s で終わる' % shori, p.SW_END, 'END')
        miru('項目処理区分 %s は取消扱い' % shori, p.取引, 'CANCEL')
        tojiru(con, tj)

    print('■ 4 第２項目群 ＥＮＴＥＲ（ファイル更新）')
    te = [{'atai': {}, 'func': 'E000'}, {'atai': {}, 'func': 'E000'}]
    p, link, con, tom, tj = ugokasu(kb, te)
    miru('止まらずに終わった', tom, None)
    miru('SW-CTL は G0', p.SW_CTL, 'G0')
    miru('終わりの印', p.SW_END, 'END')
    miru('取引は確定', p.取引, 'END')
    g = dict(cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ?'
                      % (Q('AWKGFP'), Q('MITUNO')), (MITUNO,)))
    k = dict(cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ? AND %s = ?'
                      % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB')),
                      (MITUNO, kb)))
    miru('鑑の科目出力フラグ', [_su(g['SUTFLG_%d' % i]) for i in range(1, 6)],
         flg)
    miru('鑑の科目金額', [_su(g['KAMKIN_%d' % i]) for i in range(1, 6)], kin3b)
    miru('項目の主材費Ｋ', _su(k['SYUZIK_1']), kin1[0])
    miru('項目の補材費Ｋ', _su(k['HOZAIK_1']), kin1[1])
    miru('項目の鈑金塗装費Ｋ', _su(k['BANTOK_1']), kin1[2])
    miru('項目の組立費', _su(k['KUMI___1']), kin1[3])
    miru('項目の検査費', _su(k['KENSA__1']), kin2[0])
    miru('項目の販管費', _su(k['HANKAN_1']), kin2[4])
    machi_tan = sum(kin1) + sum(kin2[i] for i in range(5) if flg[i] == 1)
    miru('見積単価６＝４科目＋フラグ1の科目（1264-1273行）',
         _su(k['MITAN6_1']), machi_tan)
    miru('更新日が入った', _su(k['UPDDAY']) > 0, True)
    miru('端末ＩＤが入った', str(k['WSID']).strip(), 'TEN01')
    tojiru(con, tj)

    print('■ 5 科目出力フラグを変えると項目ぜんぶを計算し直す')
    kaeru = {'科目出力Ｆ(%d)' % i: ('0' if flg[i - 1] else '1')
             for i in range(1, 6)}
    te = [{'atai': kaeru, 'func': 'E000'}, {'atai': {}, 'func': 'E000'}]
    p, link, con, tom, tj = ugokasu(kb, te)
    miru('止まらずに終わった', tom, None)
    atarashii = [1 - f for f in flg]
    gyo = [dict(r) for r in cimdb.q(
        con, 'SELECT * FROM %s WHERE %s = ? AND %s < 999999 ORDER BY %s'
        % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB'), Q('MITKOB')), (MITUNO,))]
    mita = chigau = tobashi = 0
    for x in gyo:
        if str(x.get('DELFLG') or '').strip() != '':
            tobashi += 1
            continue
        if str(x.get('KOMKBN_1') or '').strip() not in ('1', '2'):
            tobashi += 1
            continue
        moto = (x['KENSA__1'], x['SEKEI__1'], x['KOJOKE_1'],
                x['UNTIN__1'], x['HANKAN_1'])
        tasu = sum(_su(moto[i]) for i in range(5) if atarashii[i] == 1)
        machi = (_su(x['SYUZIK_1']) + _su(x['HOZAIK_1'])
                 + _su(x['BANTOK_1']) + _su(x['KUMI___1']) + tasu)
        mita += 1
        if _su(x['MITAN6_1']) != machi:
            chigau += 1
        elif _su(x['KMKIN6_1']) != machi * _su(x['SURYO__1']):
            chigau += 1
    miru('計算し直した項目', mita)
    miru('対象外で飛ばした項目', tobashi)
    miru('式と合わない項目', chigau, 0)
    tojiru(con, tj)

    print('■ 6 第２項目群 ＰＦ５（元に戻る）')
    te = [{'atai': {}, 'func': 'E000'}, {'atai': {}, 'func': 'F005'}]
    p, link, con, tom, tj = ugokasu(kb, te)
    miru('G1 に戻る', p.SW_CTL, 'G1')
    miru('科目金額３がＷＫ科目金額に戻る',
         [_su(p.g('科目金額３(%d)' % i)) for i in range(1, 6)],
         [_su(x) for x in p.WK_KAMKIN])
    miru('ファンクション', str(p.g('ファンクション')).strip(), MSG[2].strip())
    tojiru(con, tj)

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
