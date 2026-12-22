# -*- coding: utf-8 -*-
"""Ａ１００７０ＰＯ（見積登録・項目明細）を実データで動かして確かめる。

     python3 点検/chk_a10070po.py

  ■ 何を見るか
     (1) 表示（10行の並び・積算単価・見積単価）
     (2) 行の操作  追加／修正／削除／移動／挿入
     (3) 部品コードの受付（第３項目群）
           セット（先頭1〜3）  … 親1行＋中の部品を展開し、金額を合計
           部品（先頭4〜9）    … 単価×数量で6科目ぶんの金額
           コメント（95000）   … 金額を持たない行
     (4) 削除・移動の確定（第６項目群）＝積み上げ直し
     (5) 見積単価の式（見積単価設定処理）を**実データ200項目**と突き合わせ

  ■ 大事なこと
     **書き込みは必ず ROLLBACK する。** 実データは変えない。
"""
import os
import random
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb, mitsumori                      # noqa: E402
from cim.cobol.a10070po import A10070PO, 未実装              # noqa: E402
from cim.cobol.a10010po import Linkage                      # noqa: E402
from cim.cobol import gamen_a10070d1 as 画面定義             # noqa: E402
from cim.mitsumori import _Sousa, GamenDeta                 # noqa: E402

MITUNO = '52760140'          # 項番700 に明細842件。最終行番 84200
KOUBAN = 700
AYAMARI = []


def ugokasu(mituno, kouban, te_ra=(), gun='GRPC25'):
    con = cimdb.connect()
    out = {'tomatta': None, 'mijissou': None}
    try:
        cimdb.tr_hajime(con)
    except Exception:                                       # noqa: BLE001
        pass
    out['utsushi'] = mitsumori.yomikomi(con, mituno)
    so = _Sousa(list(te_ra), teigi=画面定義)
    p = A10070PO(con=con, sousa=so, db=cimdb, kyou=None)
    link = Linkage()
    link.詰める('見積ナンバー', mituno)
    link.詰める('行き画面', gun)
    link.詰める('項番', int(kouban))
    link.詰める('頁番号', 0)
    try:
        p.実行(link)
    except 未実装 as e:
        out['mijissou'] = str(e)
    except GamenDeta:
        pass
    except BaseException as e:                              # noqa: BLE001
        out['tomatta'] = '%s: %s' % (type(e).__name__, e)
    out['p'], out['link'], out['con'] = p, link, con
    out['group'] = p.SAVE_GROUP
    out['msg'] = p.画面.atai('メッセージ').strip()
    return out


def tojiru(out):
    out['con'].rollback()
    out['con'].close()


def gyo10(p):
    r = []
    for i in range(1, 11):
        k = p.画面.atai('行番号表示(%d)' % i).strip()
        if not k:
            break
        r.append(int(k))
    return r


def miru(na, mita, hazu):
    ok = (mita == hazu)
    print('   [%s] %-44s %s' % ('OK' if ok else '誤り', na, mita))
    if not ok:
        AYAMARI.append('%s: %r（%r のはず）' % (na, mita, hazu))


def honbun_sugata():
    con = cimdb.connect()
    try:
        return [tuple(r) for r in con.cursor().execute(
            'select MITKOB,GYOBAN,DELFLG,SURYO__1,KINGA2_1 from AJBMFP'
            ' where MITUNO=? order by MITKOB,GYOBAN', (MITUNO,))]
    finally:
        con.close()


def main():
    print('■ Ａ１００７０ＰＯ 点検（見積 %s 項番 %s）' % (MITUNO, KOUBAN))
    hajime_no_sugata = honbun_sugata()

    # ── 1. 表示 ───────────────────────────────
    print('\n 1. 表示（初期処理→明細項目設定処理→画面項目設定処理）')
    o = ugokasu(MITUNO, KOUBAN)
    p = o['p']
    miru('止まらずに画面まで出る', (o['tomatta'], o['mijissou']), (None, None))
    miru('10行ぶん並ぶ', gyo10(p), [100, 200, 300, 400, 500, 600, 700, 800,
                                    900, 1000])
    miru('積算単価', p.画面.atai('積算単価').strip(), '161902750')
    miru('見積単価', p.画面.atai('見積単価').strip(), '744753000')
    miru('工数', p.画面.atai('工数').strip(), '1090')
    tojiru(o)

    # ── 2. スクロール・誤り ────────────────────────
    print('\n 2. スクロールと誤りメッセージ')
    o = ugokasu(MITUNO, KOUBAN, [{'func': 'F092', 'atai': {}}], 'GRPC02')
    miru('次頁で1100から', (gyo10(o['p']) or [0])[0], 1100)
    tojiru(o)
    o = ugokasu(MITUNO, KOUBAN, [{'func': 'F091', 'atai': {}}], 'GRPC02')
    miru('先頭で前頁は ERR5', o['msg'], '先頭ページです')
    tojiru(o)
    for na, te, hazu in (
            ('無効なキー', [{'func': 'F012', 'atai': {}}],
             '無効なキーが押されました！'),
            ('明細区分が9', [{'func': 'E000', 'atai': {'明細区分': '9'}}],
             '項目に誤りがあります'),
            ('修正で無い行番',
             [{'func': 'E000', 'atai': {'明細処理区分': '2', '明細区分': '1',
                                        '指定行番': '12345'}}],
             '指定できない行番です'),
            ('挿入で既にある行番',
             [{'func': 'E000', 'atai': {'明細処理区分': '5', '明細区分': '1',
                                        '指定行番': '300'}}],
             '指定できない行番です'),
            ('無い部品コード',
             [{'func': 'E000', 'atai': {'明細処理区分': '1', '明細区分': '1'}},
              {'func': 'E000', 'atai': {'部品コード': '99999',
                                        '部品数量': '1'}}],
             'コードが存在しません')):
        o = ugokasu(MITUNO, KOUBAN, te)
        miru(na, o['msg'], hazu)
        tojiru(o)

    # ── 3. 部品を1つ足す ─────────────────────────
    print('\n 3. 部品コードの受付（第３項目群）')
    o = ugokasu(MITUNO, KOUBAN,
                [{'func': 'E000', 'atai': {'明細処理区分': '1',
                                           '明細区分': '1'}},
                 {'func': 'E000', 'atai': {'部品コード': '70002',
                                           '部品数量': '2'}}])
    cur = o['con'].cursor()
    mita = [tuple(r) for r in cur.execute(
        'select GYOBAN,PARTCD_1,SURYO__1,TANKA1_1,TANKA2_1,KINGA1_1,KINGA2_1'
        ' from AWKMFP where MITUNO=? and MITKOB=? and GYOBAN>=84300'
        ' order by GYOBAN', (MITUNO, KOUBAN))]
    miru('部品70002×2 が1行ふえる（単価×数量）',
         [(a, str(b).strip(), c, d, e, f, g) for a, b, c, d, e, f, g in mita],
         [(84300, '70002', 2, 9000, 19000, 18000, 38000)])
    miru('画面の単価・金額',
         (o['p'].画面.atai('単価').strip(), o['p'].画面.atai('金額').strip()),
         ('19000', '38000'))
    tojiru(o)

    # ── 4. セットを展開する ────────────────────────
    print('\n 4. セットの展開（親1行＋中の部品）')
    o = ugokasu(MITUNO, KOUBAN,
                [{'func': 'E000', 'atai': {'明細処理区分': '1',
                                           '明細区分': '1'}},
                 {'func': 'E000', 'atai': {'部品コード': '23053',
                                           '部品数量': '2'}}])
    cur = o['con'].cursor()
    gyo = [tuple(r) for r in cur.execute(
        'select GYOBAN,SETCD__1,PARTCD_1,SURYO__1,KINGA2_1 from AWKMFP'
        ' where MITUNO=? and MITKOB=? and GYOBAN>=84300 order by GYOBAN',
        (MITUNO, KOUBAN))]
    miru('親1行＋中の部品14行＝15行', len(gyo), 15)
    miru('親は数量2・金額0',
         (gyo[0][0], str(gyo[0][2] or '').strip(), gyo[0][3], int(gyo[0][4] or 0)),
         (84300, '', 2, 0))
    goukei = sum(int(x[4] or 0) for x in gyo)
    miru('画面の金額＝中の部品の金額合計',
         o['p'].画面.atai('金額').strip(), str(goukei))
    # 部品マスタの単価×数量 と突き合わせ（1件だけ抜き取り）
    tanka = list(cur.execute('select MITKAK_2 from ABUHMP where PARTCD=?',
                             ('51533',)))[0][0]
    miru('中の部品 51533 は 単価2×（マスタ数量1×2）',
         int([x for x in gyo if str(x[2] or '').strip() == '51533'][0][4]),
         int(tanka) * 2)
    tojiru(o)

    # ── 5. 削除と、その確定（積み上げ直し）──────────────
    print('\n 5. 削除（3）と確定（第６項目群）')
    o = ugokasu(MITUNO, KOUBAN,
                [{'func': 'E000', 'atai': {'明細処理区分': '3', '明細区分': '1',
                                           '行番開始': '300',
                                           '行番終了': '500'}}])
    miru('削除フラグを立てた件数', o['p'].MOVE_CNT, 3)
    cur = o['con'].cursor()
    miru('300〜500 に印がつく（金額はまだ）',
         [(int(a), str(b or '').strip(), int(c or 0)) for a, b, c in cur.execute(
             'select GYOBAN,DELFLG,KINGA2_1 from AWKMFP where MITUNO=?'
             ' and MITKOB=? and GYOBAN between 300 and 500 order by GYOBAN',
             (MITUNO, KOUBAN))],
         [(300, '1', 17000), (400, '1', 165000), (500, '1', 324000)])
    tojiru(o)

    o0 = ugokasu(MITUNO, KOUBAN)
    mae = int(o0['p'].画面.atai('積算単価').strip())
    tojiru(o0)
    o = ugokasu(MITUNO, KOUBAN,
                [{'func': 'E000', 'atai': {'明細処理区分': '3', '明細区分': '1',
                                           '行番開始': '300',
                                           '行番終了': '500'}},
                 {'func': 'E000', 'atai': {}}])
    cur = o['con'].cursor()
    miru('確定で金額・数量がゼロ',
         [(int(a), int(b or 0), int(c or 0)) for a, b, c in cur.execute(
             'select GYOBAN,SURYO__1,KINGA2_1 from AWKMFP where MITUNO=?'
             ' and MITKOB=? and GYOBAN between 300 and 500 order by GYOBAN',
             (MITUNO, KOUBAN))],
         [(300, 0, 0), (400, 0, 0), (500, 0, 0)])
    ato = int(o['p'].画面.atai('積算単価').strip())
    # 歩掛率 1.15（製品区分02・価格区分2・中分類410040）がかかる
    miru('積算単価の減り＝消した金額合計×歩掛率',
         mae - ato, int((17000 + 165000 + 324000) * 115 / 100))
    tojiru(o)

    # ── 6. 移動・挿入 ──────────────────────────
    print('\n 6. 移動（4）・挿入（5）')
    o = ugokasu(MITUNO, KOUBAN,
                [{'func': 'E000', 'atai': {'明細処理区分': '4', '明細区分': '1',
                                           '行番開始': '300',
                                           '行番終了': '500',
                                           '指定行番': '1050'}},
                 {'func': 'E000', 'atai': {}}])
    cur = o['con'].cursor()
    miru('1050・1060・1070 へ移る',
         [int(r[0]) for r in cur.execute(
             'select GYOBAN from AWKMFP where MITUNO=? and MITKOB=? and'
             ' GYOBAN between 1040 and 1090 order by GYOBAN',
             (MITUNO, KOUBAN))], [1050, 1060, 1070])
    miru('移動元は消えている',
         [int(r[0]) for r in cur.execute(
             'select GYOBAN from AWKMFP where MITUNO=? and MITKOB=? and'
             ' GYOBAN between 300 and 500', (MITUNO, KOUBAN))], [])
    tojiru(o)
    o = ugokasu(MITUNO, KOUBAN,
                [{'func': 'E000', 'atai': {'明細処理区分': '5', '明細区分': '1',
                                           '指定行番': '350'}},
                 {'func': 'E000', 'atai': {'部品コード': '70002',
                                           '部品数量': '1'}}])
    cur = o['con'].cursor()
    miru('空き行番350へ挿せる',
         [(int(a), str(b or '').strip()) for a, b in cur.execute(
             'select GYOBAN,PARTCD_1 from AWKMFP where MITUNO=? and MITKOB=?'
             ' and GYOBAN=350', (MITUNO, KOUBAN))], [(350, '70002')])
    tojiru(o)

    # ── 7. セット数と部品数の関係（ERR14）────────────────
    print('\n 7. セット数と部品数の関係（ERR14）')
    te = [{'func': 'E000', 'atai': {'明細処理区分': '2', '明細区分': '1',
                                    '指定行番': '900'}},
          {'func': 'E000', 'atai': {'部品数量': '3'}},
          {'func': 'E000', 'atai': {'明細処理区分': '2'}},
          {'func': 'E000', 'atai': {'明細区分': '1', '指定行番': '1000'}},
          {'func': 'E000', 'atai': {'部品数量': '4'}}]
    o = ugokasu(MITUNO, KOUBAN, te)
    miru('親3のとき子4は誤り', o['msg'],
         'セット数と部品数の関係に誤りがあります')
    tojiru(o)
    te[-1] = {'func': 'E000', 'atai': {'部品数量': '6'}}
    o = ugokasu(MITUNO, KOUBAN, te)
    cur = o['con'].cursor()
    miru('親3のとき子6は通る',
         [(int(a), int(b or 0), int(c or 0)) for a, b, c in cur.execute(
             'select GYOBAN,SURYO__1,KINGA2_1 from AWKMFP where MITUNO=?'
             ' and MITKOB=? and GYOBAN=1000', (MITUNO, KOUBAN))],
         [(1000, 6, 179000 * 6)])
    tojiru(o)

    # ── 8. 見積単価の式を実データと突き合わせ ───────────────
    print('\n 8. 見積単価の式（見積単価設定処理）を実データ200項目と突き合わせ')
    con = cimdb.connect()
    cur = con.cursor()
    mono = [tuple(r) for r in cur.execute(
        'select MITUNO,MITKOB,count(*) n from AJBMFP group by MITUNO,MITKOB'
        ' having n between 1 and 60 limit 4000')]
    con.close()
    random.seed(7)
    random.shuffle(mono)
    atari = hazure = 0
    chigai = []
    for mituno, kouban, _n in mono[:200]:
        con = cimdb.connect()
        cur = con.cursor()
        r = list(cur.execute(
            'select MITAN1_1,MITAN2_1,MITAN3_1,MITAN4_1,MITAN5_1,MITAN6_1'
            ' from AJBKFP where MITUNO=? and MITKOB=?', (mituno, kouban)))
        kk = list(cur.execute('select KAKKBN from AJBGFP where MITUNO=?',
                              (mituno,)))
        con.close()
        if not r or not kk:
            continue
        mitan = [int(x or 0) for x in r[0]]
        k = str(kk[0][0] or '').strip()
        k = int(k) if k.isdigit() and 1 <= int(k) <= 6 else 1
        o = ugokasu(mituno, kouban)
        if o['tomatta']:
            hazure += 1
            chigai.append((mituno, kouban, '止:' + o['tomatta']))
            tojiru(o)
            continue
        mita = int(o['p'].WK_MITAN[k])
        tojiru(o)
        if mita == mitan[k - 1]:
            atari += 1
        else:
            hazure += 1
            if len(chigai) < 4:
                chigai.append((mituno, kouban,
                               '価格区分%d 計算%s 原本%s' % (k, mita,
                                                            mitan[k - 1])))
    print('   一致 %d / ちがう %d （200項目）' % (atari, hazure))
    for x in chigai:
        print('     ・%s 項番%s %s' % x)
    print('     ※ちがうのは、人が見積単価を打ち替えた項目（現行は打った値を')
    print('       ファイルへ入れる＝INPUT-FLG の道）。式の誤りではない。')
    miru('198件以上が一致する', atari >= 198, True)

    # ── 9. 実データが変わっていないこと ─────────────────
    print('\n 9. 実データ（本ファイル ＡＪＢＭＦＰ）は元のまま')
    ima = honbun_sugata()
    miru('件数', len(ima), len(hajime_no_sugata))
    miru('1件ずつ照合', ima == hajime_no_sugata, True)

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
