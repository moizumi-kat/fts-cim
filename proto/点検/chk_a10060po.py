# -*- coding: utf-8 -*-
"""Ａ１００６０ＰＯ（見積登録・項目）を実データで動かして確かめる。

     python3 点検/chk_a10060po.py

  ■ 何を見るか
     表示（15行の並び・単位・金額）と、入力の8区分
       1 追加／2 修正／3 削除／4 移動／5 挿入／6 複写／7 函体修正／8 科目修正
     それに前後項目（ＰＦ５／ＰＦ６）・スクロール（↑↓）・誤りメッセージ。

  ■ 大事なこと
     **書き込みは必ず ROLLBACK する。** 実データは変えない。
     最後に本ファイル（ＡＪＢＫＦＰ）が元のままかを照合して確かめる。
"""
import os
import sqlite3
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb, mitsumori                      # noqa: E402
from cim.cobol.a10060po import A10060PO, 未実装              # noqa: E402
from cim.cobol.a10010po import Linkage                      # noqa: E402
from cim.cobol import gamen_a10060d1 as 画面定義             # noqa: E402
from cim.mitsumori import _Sousa, GamenDeta                 # noqa: E402

MITUNO = '9A360002'          # 項目28・明細35件。最終項番 2800
AYAMARI = []


def ugokasu(mituno, te_ra=(), ichi=0):
    """手を順に再生して動かし、結果を返す（必ず ROLLBACK）。"""
    con = cimdb.connect()
    out = {'tomatta': None, 'mijissou': None}
    try:
        try:
            cimdb.tr_hajime(con)
        except Exception:                                   # noqa: BLE001
            pass
        out['utsushi'] = mitsumori.yomikomi(con, mituno)
        so = _Sousa(list(te_ra), teigi=画面定義)
        p = A10060PO(con=con, sousa=so, db=cimdb, kyou=None)
        link = Linkage()
        link.詰める('見積ナンバー', mituno)
        link.詰める('行き画面', 'GRPB01')
        link.詰める('位置項番', ichi)
        try:
            p.実行(link)
        except 未実装 as e:
            out['mijissou'] = str(e)
        except GamenDeta:
            pass
        except BaseException as e:                          # noqa: BLE001
            out['tomatta'] = '%s: %s' % (type(e).__name__, e)
        out['p'], out['link'], out['con'] = p, link, con
        out['group'] = p.SAVE_GROUP
        out['msg'] = p.画面.atai('メッセージ').strip()
        return out
    except BaseException:                                   # noqa: BLE001
        con.rollback()
        con.close()
        raise


def tojiru(out):
    out['con'].rollback()
    out['con'].close()


def gyo15(p):
    r = []
    for i in range(1, 16):
        k = p.画面.atai('項番表示(%d)' % i).strip()
        if not k:
            break
        r.append((int(k), p.画面.atai('数量(%d)' % i).strip(),
                  p.画面.atai('金額(%d)' % i).strip()))
    return r


def miru(na, mita, machigai_naku):
    ok = (mita == machigai_naku)
    print('   [%s] %-40s %s' % ('OK' if ok else '誤り', na, mita))
    if not ok:
        AYAMARI.append('%s: %r（%r のはず）' % (na, mita, machigai_naku))


def honbun_sugata():
    """本ファイル（ＡＪＢＫＦＰ）のいまの姿。前後で突き合わせるために取る。"""
    con = cimdb.connect()
    try:
        return [tuple(r) for r in con.cursor().execute(
            'select MITKOB,DELFLG,SURYO__1,KMKIN1_1 from AJBKFP'
            ' where MITUNO=? order by MITKOB', (MITUNO,))]
    finally:
        con.close()


def main():
    print('■ Ａ１００６０ＰＯ 点検（見積 %s）' % MITUNO)
    # ★期待値は決め打ちにしない。**はじめの姿を控えて**最後に突き合わせる。
    hajime_no_sugata = honbun_sugata()

    # ── 1. 表示 ───────────────────────────────
    print('\n 1. 表示（初期処理→画面項目設定処理）')
    o = ugokasu(MITUNO)
    miru('止まらずに画面まで出る', (o['tomatta'], o['mijissou']), (None, None))
    miru('15行ぶん並ぶ', len(gyo15(o['p'])), 15)
    miru('先頭は項番100', gyo15(o['p'])[0][0], 100)
    miru('ＰＦキーの案内が出る',
         o['p'].画面.atai('ＰＦキー').strip(),
         'ＰＦ５：前項目　ＰＦ６：次項目　↑：前頁　↓：次頁')
    tojiru(o)

    # ── 2. スクロール ──────────────────────────
    print('\n 2. スクロール')
    o = ugokasu(MITUNO, [{'func': 'F092', 'atai': {}}])
    miru('次頁で1600から', gyo15(o['p'])[0][0], 1600)
    tojiru(o)
    o = ugokasu(MITUNO, [{'func': 'F091', 'atai': {}}])
    miru('先頭で前頁は ERR5', o['msg'], '先頭ページです')
    tojiru(o)

    # ── 3. 誤りの出かた ─────────────────────────
    print('\n 3. 誤りメッセージ')
    for na, te, machi in (
            ('無効なキー', [{'func': 'F012', 'atai': {}}],
             '無効なキーが押されました！'),
            ('処理区分が9', [{'func': 'E000', 'atai': {'明細処理区分': '9'}}],
             'コードが存在しません'),
            ('修正で無い項番',
             [{'func': 'E000', 'atai': {'明細処理区分': '2'}},
              {'func': 'E000', 'atai': {'指定項番': '12345'}}],
             '指定できない項番です'),
            ('挿入で既にある項番',
             [{'func': 'E000', 'atai': {'明細処理区分': '5'}},
              {'func': 'E000', 'atai': {'指定項番': '300'}}],
             '指定できない項番です'),
            ('函体修正は製区01〜03だけ',
             [{'func': 'E000', 'atai': {'明細処理区分': '7'}},
              {'func': 'E000', 'atai': {'指定項番': '300'}}],
             '函体修正ができない項番です'),
            ('科目修正は価格区分が科目のときだけ',
             [{'func': 'E000', 'atai': {'明細処理区分': '8'}}],
             '入力項目に誤りがあります'),
            ('移動先が足りない',
             [{'func': 'E000', 'atai': {'明細処理区分': '4'}},
              {'func': 'E000', 'atai': {'項番開始': '100', '項番終了': '1000',
                                        '指定項番': '1099'}}],
             '移動先の行数が足りません')):
        o = ugokasu(MITUNO, te)
        miru(na, o['msg'], machi)
        tojiru(o)

    # ── 4. 追加（自動発番）────────────────────────
    print('\n 4. 追加（1）＝ 最終項番＋刻み を自動で決める')
    o = ugokasu(MITUNO, [{'func': 'E000', 'atai': {'明細処理区分': '1'}}])
    miru('項番は 2800＋100＝2900', o['link'].項番, 2900)
    miru('位置項番は最終項番 2800', o['link'].位置項番, 2800)
    miru('次は項目明細（GRPC01）へ', o['link'].戻り画面.strip(), 'GRPC01')
    tojiru(o)

    # ── 5. 修正・挿入・函体修正（子画面へ渡す）──────────
    print('\n 5. 子画面へ渡す')
    o = ugokasu(MITUNO, [{'func': 'E000', 'atai': {'明細処理区分': '2'}},
                         {'func': 'E000', 'atai': {'指定項番': '300'}}])
    miru('修正は項番300でGRPC01へ',
         (o['link'].項番, o['link'].戻り画面.strip()), (300, 'GRPC01'))
    tojiru(o)
    o = ugokasu(MITUNO, [{'func': 'E000', 'atai': {'明細処理区分': '5'}},
                         {'func': 'E000', 'atai': {'指定項番': '350'}}])
    miru('挿入は空き項番350でGRPC01へ',
         (o['link'].項番, o['link'].戻り画面.strip()), (350, 'GRPC01'))
    tojiru(o)
    o = ugokasu('12162481', [{'func': 'E000', 'atai': {'明細処理区分': '7'}},
                             {'func': 'E000', 'atai': {'指定項番': '14700'}}],
                ichi=14700)
    miru('函体修正（製区03）はGRPD01へ', o['link'].戻り画面.strip(), 'GRPD01')
    tojiru(o)

    # ── 6. 削除（鑑の科目金額まで突き合わせ）──────────────
    print('\n 6. 削除（3）＝ 数量・金額をゼロにし、鑑から差し引く')
    con = cimdb.connect()
    cimdb.tr_hajime(con)
    mitsumori.yomikomi(con, MITUNO)
    cur = con.cursor()
    mae = tuple(list(cur.execute(
        'select KAMKIN_1,KAMKIN_2,KAMKIN_3,KAMKIN_4,KAMKIN_5'
        ' from AWKGFP where MITUNO=?', (MITUNO,)))[0])
    hiku = [0] * 5
    for r in cur.execute(
            'select KENSA__1,SEKEI__1,KOJOKE_1,UNTIN__1,HANKAN_1 from AWKKFP'
            ' where MITUNO=? and MITKOB in (300,400,500)', (MITUNO,)):
        for i, v in enumerate(tuple(r)):
            hiku[i] += int(v or 0)
    hazu = tuple(a - b for a, b in zip(mae, hiku))
    con.rollback()
    con.close()

    o = ugokasu(MITUNO, [{'func': 'E000', 'atai': {'明細処理区分': '3'}},
                         {'func': 'E000', 'atai': {'項番開始': '300',
                                                   '項番終了': '500'}},
                         {'func': 'E000', 'atai': {}}])
    cur = o['con'].cursor()
    miru('削除フラグを立てた件数', o['p'].MOVE_CNT, 3)
    mita = [tuple(r) for r in cur.execute(
        'select MITKOB,DELFLG,SURYO__1,KMKIN1_1 from AWKKFP'
        ' where MITUNO=? and MITKOB between 200 and 600 order by MITKOB',
        (MITUNO,))]
    miru('300/400/500 だけ数量・金額がゼロ',
         [(k, str(d or '').strip(), int(s or 0), int(g or 0)) for k, d, s, g in mita],
         [(200, '', 1, 277000), (300, '1', 0, 0), (400, '1', 0, 0),
          (500, '1', 0, 0), (600, '', 1, 311000)])
    ima = tuple(list(cur.execute(
        'select KAMKIN_1,KAMKIN_2,KAMKIN_3,KAMKIN_4,KAMKIN_5'
        ' from AWKGFP where MITUNO=?', (MITUNO,)))[0])
    miru('鑑の科目金額が差し引かれている',
         tuple(int(x or 0) for x in ima), tuple(int(x) for x in hazu))
    tojiru(o)

    # ── 7. 複写・移動 ──────────────────────────
    print('\n 7. 複写（6）・移動（4）')
    o = ugokasu(MITUNO, [{'func': 'E000', 'atai': {'明細処理区分': '6'}},
                         {'func': 'E000', 'atai': {'項番開始': '300',
                                                   '指定項番': '650',
                                                   '複写回数': '2'}},
                         {'func': 'E000', 'atai': {}}])
    cur = o['con'].cursor()
    miru('650・660 へ2件ふえる',
         [int(r[0]) for r in cur.execute(
             'select MITKOB from AWKKFP where MITUNO=? and MITKOB between'
             ' 640 and 690 order by MITKOB', (MITUNO,))], [650, 660])
    tojiru(o)

    o = ugokasu(MITUNO, [{'func': 'E000', 'atai': {'明細処理区分': '4'}},
                         {'func': 'E000', 'atai': {'項番開始': '300',
                                                   '項番終了': '500',
                                                   '指定項番': '1050'}},
                         {'func': 'E000', 'atai': {}}])
    cur = o['con'].cursor()
    miru('1050・1060・1070 へ移る',
         [int(r[0]) for r in cur.execute(
             'select MITKOB from AWKKFP where MITUNO=? and MITKOB between'
             ' 1040 and 1090 order by MITKOB', (MITUNO,))], [1050, 1060, 1070])
    miru('移動元 300〜500 は消えている',
         [int(r[0]) for r in cur.execute(
             'select MITKOB from AWKKFP where MITUNO=? and MITKOB between'
             ' 300 and 500 order by MITKOB', (MITUNO,))], [])
    tojiru(o)

    # ── 8. 実データが変わっていないこと ─────────────────
    print('\n 8. 実データ（本ファイル ＡＪＢＫＦＰ）は元のまま')
    ima = honbun_sugata()
    miru('件数', len(ima), len(hajime_no_sugata))
    miru('1件ずつ照合（項番・削除・数量・金額）',
         ima == hajime_no_sugata, True)
    if ima != hajime_no_sugata:
        for a, b in zip(hajime_no_sugata, ima):
            if a != b:
                print('       はじめ %r  →  いま %r' % (a, b))

    print('\n■ まとめ')
    if AYAMARI:
        print('   誤り %d件' % len(AYAMARI))
        for a in AYAMARI:
            print('     ・%s' % a)
        return 1
    print('   現行のとおりでした。 （誤り 0件）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
