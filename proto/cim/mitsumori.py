# -*- coding: utf-8 -*-
"""見積登録（工程11-1）の鑑を、実データで画面に出す。

■ 何を動かしているか
  現行 A10040PO.COB（5,159行）を写した `cim/cobol/a10040po.py`（手書き）。
  変換版ではなく手書き版を使う。変換版は親（A10010PO）からの受渡しが
  無いと「鑑画面死亡」で止まるため（実測 2026-12-13）。

■ 画面のやりとりをどう作ったか（入力の再生）
  現行は「画面を書く→人が打つ→読む」を繰り返す。Web は要求ごとに
  切れるので、**打った内容を順に積んでおき、毎回はじめから再生する**。
  入力が尽きたところで `GamenDeta` を投げて止め、最後に書かれた画面を見せる。
  試験用の操作役 `vld.Kioku` が同じ考え（`yomaseru` の待ち行列）なので、
  それに合わせた。状態を持たないので、どの要求がどの順で来ても壊れない。

■ 書き込みは必ず取り消す
  確かめるだけで現データを汚さないため、終わりに必ず ROLLBACK する。
"""
import traceback

from . import db as cimdb
from . import jikkou
from .cobol import vld
from .cobol.hashiru import GamenDeta

GAMEN_MEI = 'A10040D1'


# ── 見積の一覧（鑑ファイル AJBGFP・実データ 12,955件）──────────
def ichiran(q='', kagiri=50):
    """見積ナンバー・件名で探す。件名は部分一致。"""
    con = cimdb.connect()
    try:
        retsu = ('MITUNO', 'KENME1', 'KENME2', 'CRTBSY', 'CRTKKR', 'UPDCNT')
        hon = 'SELECT %s FROM AJBGFP' % ', '.join(cimdb.Q(x) for x in retsu)
        hiki = ()
        q = (q or '').strip()
        if q:
            hon += (' WHERE %s LIKE ? OR %s LIKE ? OR %s LIKE ?'
                    % (cimdb.Q('MITUNO'), cimdb.Q('KENME1'), cimdb.Q('KNMEIK')))
            hiki = ('%' + q + '%',) * 3
        hon += ' ORDER BY %s DESC' % cimdb.Q('MITUNO')
        hon = cimdb.kagiri_sql(hon, kagiri)
        gyo = [dict(r) for r in cimdb.q(con, hon, hiki)]
        zen = cimdb.q1(con, 'SELECT COUNT(*) AS n FROM AJBGFP')['n']
        return gyo, zen
    finally:
        con.close()


# ── 見積の項目（ＡＪＢＫＦＰ）と明細（ＡＪＢＭＦＰ）──────────
#   ■ なぜ表を直に読んでいるか（2026-12-13 → 2026-12-22 に書き直し）
#     もとは「ＸＭＤＬＩＢ のコピー原文が未入手で画面の記録域を起こせて
#     いない」と書いてあったが、**これは誤り**だった。画面定義体は
#     とうに手元にあり（genbutsu/20261107_画面定義とA10CPYPO/A10060D1.SMD、
#     genbutsu/20261118_画面定義体と帳票定義体/）、註が古いだけだった。
#     いまは Ａ１００６０ＰＯ・Ａ１００７０ＰＯ とも**入力まで動く**。
#     この関数は、現行画面を通さずに**表の中身をそのまま見る**ための
#     ものとして残してある（1行1件・全科目の金額を足した形）。
#     現行どおりの画面・金額は「項目画面を動かす」の方を見ること。
#
#   ■ 繰返し
#     ＡＪＢＫＦＰ は1行に項目が5つぶん（_1〜_5）、ＡＪＢＭＦＰ は2つぶん
#     （_1〜_2）入っている。中身を見ると _1 が生きている値なので _1 を出す。
def koumoku(mituno):
    """見積の項目一覧（ＡＪＢＫＦＰ）。"""
    con = cimdb.connect()
    try:
        retsu = ('MITKOB', 'KOMKBN_1', 'SEIKBN_1', 'MITSEM_1', 'SEIMEI_1',
                 'SURYO__1', 'KMKIN1_1', 'KMKIN2_1', 'KMKIN3_1',
                 'KMKIN4_1', 'KMKIN5_1', 'KMKIN6_1')
        hon = ('SELECT %s FROM AJBKFP WHERE %s = ? ORDER BY %s'
               % (', '.join(cimdb.Q(x) for x in retsu),
                  cimdb.Q('MITUNO'), cimdb.Q('MITKOB')))
        gyo = []
        for r in cimdb.q(con, hon, (mituno,)):
            d = dict(r)
            d['kingaku'] = sum(int(d.get('KMKIN%d_1' % i) or 0) for i in range(1, 7))
            gyo.append(d)
        return gyo
    finally:
        con.close()


def meisai(mituno, kouban=None, kagiri=200):
    """見積の明細（ＡＪＢＭＦＰ）。項番を渡すとその項目のぶんだけ。"""
    con = cimdb.connect()
    try:
        retsu = ('MITKOB', 'GYOBAN', 'MESKBN_1', 'SETCD__1', 'PARTCD_1',
                 'NAME___1', 'SURYO__1',
                 'MENSEK', 'JYURYO', 'KUKOSU', 'SEKOSU')
        hon = ('SELECT %s FROM AJBMFP WHERE %s = ?'
               % (', '.join(cimdb.Q(x) for x in retsu), cimdb.Q('MITUNO')))
        hiki = [mituno]
        if kouban not in (None, ''):
            hon += ' AND %s = ?' % cimdb.Q('MITKOB')
            hiki.append(kouban)
        hon += ' ORDER BY %s, %s' % (cimdb.Q('MITKOB'), cimdb.Q('GYOBAN'))
        hon = cimdb.kagiri_sql(hon, kagiri)
        gyo = [dict(r) for r in cimdb.q(con, hon, tuple(hiki))]
        zen = cimdb.q1(con, 'SELECT COUNT(*) AS n FROM AJBMFP WHERE %s = ?'
                       % cimdb.Q('MITUNO'), (mituno,))['n']
        return gyo, zen
    finally:
        con.close()


def yomikomi(con, mituno):
    """本ファイル → 作業ファイルへ写す（背景ジョブ Ａ１００３０ＰＢ にあたる分）。

    ■ なぜ要るか（2026-12-13 に分かったこと）
      項目画面 Ａ１００６０ＰＯ・明細画面 Ａ１００７０ＰＯ は、本ファイル
      （ＡＪＢＧＦＰ／ＡＪＢＫＦＰ／ＡＪＢＭＦＰ）ではなく**作業ファイル**
      （ＡＷＫＧＦＰ／ＡＷＫＫＦＰ／ＡＷＫＭＦＰ）を読む。
      現行では、鑑がチェックＦへ要求を書き、背景のジョブ
      （ＣＡ１Ｚ００３０.ＣＬ → Ａ１００３０ＰＢ）が写して作る。
      実データでは作業ファイルは0件なので、**写さないと画面は空**になる。

    ■ 推測していないこと
      作業ファイルと本ファイルは**列が完全に同じ**（204／333／59 本、
      名前もすべて一致することを確かめた）。だから列名での写しでよく、
      並べ替えや当てはめの推測は要らない。

      ＊書き込みは呼び手が ROLLBACK する前提。現データは変えない。
    """
    from .schema_gen import TABLES
    out = {}
    for w, h in (('AWKGFP', 'AJBGFP'), ('AWKKFP', 'AJBKFP'), ('AWKMFP', 'AJBMFP')):
        na = [c[0] for c in TABLES[w]['cols']]
        hoka = [x for x in na if x not in {c[0] for c in TABLES[h]['cols']}]
        if hoka:
            raise RuntimeError('%s と %s で列が違います: %s' % (w, h, hoka[:5]))
        cimdb.ex(con, 'DELETE FROM %s WHERE %s = ?' % (cimdb.Q(w), cimdb.Q('MITUNO')),
                 (mituno,))
        cimdb.ex(con,
                 'INSERT INTO %s(%s) SELECT %s FROM %s WHERE %s = ?'
                 % (cimdb.Q(w), ','.join(cimdb.Q(x) for x in na),
                    ','.join(cimdb.Q(x) for x in na), cimdb.Q(h), cimdb.Q('MITUNO')),
                 (mituno,))
        out[w] = cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s WHERE %s = ?'
                          % (cimdb.Q(w), cimdb.Q('MITUNO')), (mituno,))['n']
    return out


def koumoku_gamen(mituno, ichi_koban=0, te_ra=()):
    """項目画面（Ａ１００６０ＰＯ）を実データで動かし、画面を返す。

       te_ra = [{'atai': {項目名: 値}, 'func': 'E000'}, …]（鑑と同じ形）
       読込み（作業ファイルへの写し）→ 表示 → 入力（処理区分1〜8）。
       書き込みは必ず ROLLBACK する。
    """
    from .cobol.a10060po import A10060PO, 未実装
    from .cobol.a10010po import Linkage
    from .cobol import gamen_a10060d1 as teigi

    kekka = {'na': 'A10060D1', 'gyo': [], 'rec': None, 'tomatta': None,
             'mijissou': None, 'utsushi': None, 'group': None,
             'msg': '', 'pf': '', 'owatta': False, 'watashita': None}
    con = cimdb.connect()
    try:
        try:
            cimdb.tr_hajime(con)
        except Exception:
            pass
        kekka['utsushi'] = yomikomi(con, mituno)
        so = _Sousa(list(te_ra or ()), teigi=teigi)
        p = A10060PO(con=con, sousa=so, db=cimdb, kyou=None)
        link = Linkage()
        link.詰める('見積ナンバー', mituno)
        link.詰める('行き画面', 'GRPB01')
        link.詰める('位置項番', ichi_koban)
        try:
            p.実行(link)
            kekka['owatta'] = True
        except 未実装 as e:
            kekka['mijissou'] = str(e)
        except GamenDeta:
            pass
        except BaseException as e:               # noqa: BLE001
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
        kekka['group'] = so.matsu_group or p.SAVE_GROUP
        kekka['msg'] = p.画面.atai('メッセージ').strip()
        kekka['pf'] = p.画面.atai('ＰＦキー').strip()
        if kekka['owatta']:
            # 親（A10010PO）へ渡して抜けた＝どの子画面へ行くかを見せる
            kekka['watashita'] = {
                'キーＩＤ': link.キーＩＤ.strip(),
                '戻り画面': link.戻り画面.strip(),
                '項番': link.項番,
                '位置項番': link.位置項番,
                '項目処理区分': link.項目処理区分.strip(),
            }
        kekka['rec'] = p.画面.rec()
        try:
            g = jikkou.teigitai()
            if 'A10060D1' in g:
                kekka['gyo'] = jikkou.gamen_hyo(g['A10060D1'], kekka['rec'])
        except Exception as e:
            kekka['tomatta'] = kekka['tomatta'] or (
                '画面定義体が読めません: %s: %s' % (type(e).__name__, e))
        return kekka
    finally:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()


def meisai_gamen(mituno, kouban, page=0, te_ra=()):
    """明細画面（Ａ１００７０ＰＯ）を実データで動かし、画面を返す。

       te_ra = [{'atai': {項目名: 値}, 'func': 'E000'}, …]（鑑と同じ形）
       読込み（作業ファイルへの写し）→ 表示 → 入力（行の操作・部品の受付）。
       書き込みは必ず ROLLBACK する。

       ここが**積算の実体**で、明細（部品）を1件ずつ読んで
       積算単価・工数・重量を積み上げる（Ａ１００７０ＰＯ の註を参照）。
    """
    from .cobol.a10070po import A10070PO, 未実装
    from .cobol.a10010po import Linkage
    from .cobol import gamen_a10070d1 as teigi

    kekka = {'na': 'A10070D1', 'gyo': [], 'rec': None, 'tomatta': None,
             'mijissou': None, 'utsushi': None, 'group': None,
             'msg': '', 'pf': '', 'owatta': False, 'watashita': None}
    con = cimdb.connect()
    try:
        try:
            cimdb.tr_hajime(con)
        except Exception:
            pass
        kekka['utsushi'] = yomikomi(con, mituno)
        so = _Sousa(list(te_ra or ()), teigi=teigi)
        p = A10070PO(con=con, sousa=so, db=cimdb, kyou=None)
        link = Linkage()
        link.詰める('見積ナンバー', mituno)
        link.詰める('行き画面', 'GRPC25')
        link.詰める('項番', int(kouban))
        link.詰める('頁番号', int(page))
        try:
            p.実行(link)
            kekka['owatta'] = True
        except 未実装 as e:
            kekka['mijissou'] = str(e)
        except GamenDeta:
            pass
        except BaseException as e:               # noqa: BLE001
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
        kekka['group'] = so.matsu_group or p.SAVE_GROUP
        kekka['msg'] = p.画面.atai('メッセージ').strip()
        kekka['pf'] = p.画面.atai('ＰＦキー').strip()
        if kekka['owatta']:
            kekka['watashita'] = {
                'キーＩＤ': link.キーＩＤ.strip(),
                '戻り画面': link.戻り画面.strip(),
                '項番': link.項番,
                '行番': link.行番,
                '項目明細処理区分': link.項目明細処理区分.strip(),
            }
        kekka['rec'] = p.画面.rec()
        try:
            g = jikkou.teigitai()
            if 'A10070D1' in g:
                kekka['gyo'] = jikkou.gamen_hyo(g['A10070D1'], kekka['rec'])
        except Exception as e:
            kekka['tomatta'] = kekka['tomatta'] or (
                '画面定義体が読めません: %s: %s' % (type(e).__name__, e))
        return kekka
    finally:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()


def hakotai_gamen(mituno, kouban, gyoban=0, ret='0000', shori='',
                  te_ra=()):
    """凾体画面（Ａ１００８０ＰＯ）を実データで動かし、画面を返す。

       中分類 → 寸法 → 確認 → 更新 の4つの番がある。
       リターンコード '1000' はダクト類（明細の行を直す）、
       '0000' は凾体（項目を直す）。書き込みは必ず ROLLBACK する。
    """
    from .cobol.a10080po import A10080PO, 未実装, 現物なし, 中分類, 寸法, 確認, 更新
    from .cobol.a10010po import Linkage
    from .cobol import gamen_a10080d1 as 凾体定義

    kekka = {'na': 'A10080D1', 'gyo': [], 'rec': None, 'tomatta': None,
             'mijissou': None, 'utsushi': None, 'wake': None}
    con = cimdb.connect()
    try:
        try:
            cimdb.tr_hajime(con)
        except Exception:
            pass
        kekka['utsushi'] = yomikomi(con, mituno)
        so = _Sousa(te_ra, teigi=凾体定義)
        p = A10080PO(con=con, sousa=so, db=cimdb)
        link = Linkage()
        link.詰める('見積ナンバー', mituno)
        link.詰める('項番', int(kouban))
        link.詰める('行番', int(gyoban or 0))
        link.詰める('リターンコード', ret or '0000')
        link.詰める('端末ＩＤ', 'GAMEN')
        if shori:
            link.詰める('項目処理区分', shori)
        try:
            p.実行(link)
        except 未実装 as e:
            kekka['mijissou'] = str(e)
        except 現物なし as e:
            kekka['wake'] = str(e)
        except GamenDeta:
            pass
        except BaseException as e:               # noqa: BLE001
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
        kekka['rec'] = p.画面.rec()
        ban = {中分類: '中分類', 寸法: '寸法', 確認: '確認', 更新: '更新'}
        kekka['ban'] = ban.get(p.SW_CTL, p.SW_CTL)
        kekka['msg'] = str(p.画面.atai('Ｄガイダンス') or '').strip()
        kekka['owatta'] = (p.SW_MAIN == 9)
        kekka['torihiki'] = getattr(p, '取引', '')
        kou = {}
        for na in ('Ｄ見出し', 'Ｄ中分類コード', 'Ｄ寸法Ｗ', 'Ｄ寸法Ｈ', 'Ｄ寸法Ｄ',
                   'Ｄ六面体面積', 'Ｄ重量', 'Ｄ凾体価格'):
            kou[na] = str(p.画面.atai(na) or '').strip()
        kekka['kou'] = kou
        kekka['kakaku'] = [int(x) for x in p.WK_AWKKF_HAKIN[1:7]]
        if kekka['owatta']:
            kekka['watashita'] = {
                na: getattr(link, Linkage._na(na), '')
                for na in ('キーＩＤ', '戻り画面', '項番')}
        try:
            g = jikkou.teigitai()
            if 'A10080D1' in g:
                kekka['gyo'] = jikkou.gamen_hyo(g['A10080D1'], kekka['rec'])
        except Exception as e:
            kekka['tomatta'] = kekka['tomatta'] or (
                '画面定義体が読めません: %s: %s' % (type(e).__name__, e))
        return kekka
    finally:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()


def kamoku_gamen(mituno, kouban, te_ra=()):
    """科目調整画面（Ａ１００９０ＰＯ）を実データで動かし、画面を返す。

       読込み（作業ファイルへの写し）→ 原価の科目ばらし → 表示 まで。
       入力（科目の確定・ファイル更新）はこれから。
       書き込みは必ず ROLLBACK する。
    """
    from .cobol.a10090po import A10090PO, 未実装, 現物なし
    from .cobol.a10010po import Linkage
    from .cobol import gamen_a10090d1 as 科目定義

    kekka = {'na': 'A10090D1', 'gyo': [], 'rec': None, 'tomatta': None,
             'mijissou': None, 'utsushi': None, 'wake': None}
    con = cimdb.connect()
    try:
        try:
            cimdb.tr_hajime(con)
        except Exception:
            pass
        kekka['utsushi'] = yomikomi(con, mituno)
        # ★画面定義を渡す（2026-12-23）。渡さないと鑑（1,123バイト）の
        #   土台で入力を組み直してしまい、科目調整（3,840バイト）が壊れる。
        so = _Sousa(te_ra, teigi=科目定義)
        p = A10090PO(con=con, sousa=so, db=cimdb)
        link = Linkage()
        link.詰める('見積ナンバー', mituno)
        link.詰める('項番', int(kouban))
        try:
            p.実行(link)
        except 未実装 as e:
            kekka['mijissou'] = str(e)
        except 現物なし as e:
            kekka['wake'] = str(e)
        except GamenDeta:
            pass
        except BaseException as e:               # noqa: BLE001
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
        kekka['rec'] = p.画面.rec()
        # 項目・明細の画面と同じ形で、いまの群・メッセージ・終わりを返す
        kekka['group'] = so.matsu_group or ('G1' if p.SW_CTL != 'G2' else 'G2')
        kekka['msg'] = str(p.画面.atai('メッセージ') or '').strip()
        # ＴＢＬエラー に載っている文言だけ「誤り」扱い。
        # MSG(1)「確認して下さい。」は案内なので赤くしない。
        from .cobol.a10090po import ERR as _ERR
        kekka['msg_ayamari'] = kekka['msg'] in [x.strip() for x in _ERR if x]
        kekka['pf'] = str(p.画面.atai('ファンクション') or '').strip()
        kekka['owatta'] = (p.SW_END == 'END')
        kekka['torihiki'] = getattr(p, '取引', '')
        # いま画面に出ている値（入力欄の薄い字に使う）
        kou = {}
        for i in range(1, 5):
            kou['科目名称１(%d)' % i] = str(p.画面.atai('科目名称１(%d)' % i) or '').strip()
            kou['科目金額１(%d)' % i] = str(p.画面.atai('科目金額１(%d)' % i) or '').strip()
        for i in range(1, 6):
            kou['科目名称２(%d)' % i] = str(p.画面.atai('科目名称２(%d)' % i) or '').strip()
            kou['科目金額２(%d)' % i] = str(p.画面.atai('科目金額２(%d)' % i) or '').strip()
            kou['科目出力Ｆ(%d)' % i] = str(p.画面.atai('科目出力Ｆ(%d)' % i) or '').strip()
            kou['科目金額３(%d)' % i] = str(p.画面.atai('科目金額３(%d)' % i) or '').strip()
        kekka['kou'] = kou
        if kekka['owatta']:
            from .cobol.a10010po import Linkage as _L
            kekka['watashita'] = {
                na: getattr(link, _L._na(na), '')
                for na in ('キーＩＤ', '戻り画面', '項番', '項目処理区分')}
        kekka['wk'] = {
            '主材費': p.WK_SYUZAI, '補材費': p.WK_HOZAI, '鈑金塗装費': p.WK_BANTO,
            '組立費': p.WK_KUMI, '検査費': p.WK_KENSA, '設計費': p.WK_SEKEI,
            '工場経費': p.WK_KOJO, '運賃': p.WK_UNTIN, '販管費': p.WK_HANKAN,
            '製造費': p.WK_SEIZO, '製造間接費': p.WK_KANSETSU,
            '組立工数': p.WK_KUMIKO, '設計工数': p.WK_SEKEKO,
            '製品掛率': p.WK_SEIHIN}
        try:
            g = jikkou.teigitai()
            if 'A10090D1' in g:
                kekka['gyo'] = jikkou.gamen_hyo(g['A10090D1'], kekka['rec'])
        except Exception as e:
            kekka['tomatta'] = kekka['tomatta'] or (
                '画面定義体が読めません: %s: %s' % (type(e).__name__, e))
        return kekka
    finally:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()


def kagami_atama(mituno):
    """見積の鑑の見出し（件名など）。項目・明細の画面に添える。"""
    con = cimdb.connect()
    try:
        retsu = ('MITUNO', 'KENME1', 'KENME2', 'CRTBSY', 'CRTKKR', 'UPDCNT')
        r = cimdb.q(con, 'SELECT %s FROM AJBGFP WHERE %s = ?'
                    % (', '.join(cimdb.Q(x) for x in retsu), cimdb.Q('MITUNO')),
                    (mituno,))
        return dict(r[0]) if r else None
    finally:
        con.close()


# ── 画面の操作役（入力を再生する）────────────────────────
class _Sousa:
    """積んだ入力を順に返し、尽きたら画面待ちで止める操作役。

       1件（手） = {'atai': {項目名: 値}, 'func': 'E000'}

       ■ なぜレコードそのものを積まないか
         画面レコードは1,123バイト。何手も憶えると Flask のセッション
         （クッキー・約4KB）に入らない。**人が打った項目だけ**を憶え、
         再生のたびに「いまの画面＋打った値」でレコードを組み直す。
         現行と同じで、打っていない項目は画面に出ている値がそのまま残る。
    """

    def __init__(self, te_ra=(), ushiro=None, teigi=None):
        self.te_ra = list(te_ra or ())
        # ★どの画面の操作役かを憶える（2026-12-22）
        #   以前は鑑（A10040D1・1,123バイト）に決め打ちだったため、
        #   項目（A10060D1・8,960バイト）や明細（A10070D1）で入力を
        #   再生すると、組み直したレコードが短すぎて落ちていた。
        self.teigi = teigi
        # ★うしろで動く処理（A10030PB）を回す合図（2026-12-18）
        #   現行は、人が画面を見ているあいだにバックグラウンドが動く。
        #   ここ（画面の読み＝人の番）で1回まわすのが、いちばん近い。
        self.ushiro = ushiro
        self.kaita = []            # [(群, レコード)]
        self.func = ''
        self.matsu_group = None    # 入力待ちになった群
        self.yonda = 0

    def kaku(self, rec, group):
        self.kaita.append((group, rec))
        return vld.SEIJOU

    def yomu(self, group, mode):
        if self.ushiro:
            self.ushiro()                 # 人が画面を見ているあいだに、うしろが動く
        if self.te_ra:
            te = self.te_ra.pop(0)
            ima = self.kaita[-1][1] if self.kaita else None
            self.func = (te.get('func') or '') if isinstance(te, dict) else ''
            atai = te.get('atai') if isinstance(te, dict) else None
            self.yonda += 1
            return rec_tsukuru(ima, atai, self.teigi), vld.NYURYOKU
        # 入力が尽きた＝ここが人の番。画面を見せるために止める。
        self.matsu_group = group
        raise GamenDeta()


def kara_gamen(teigi=None):
    """空の画面レコード（入力を組み立てる土台）。

       teigi を省くと鑑（A10040D1）。項目・明細はそれぞれの定義を渡す。
    """
    if teigi is None:
        from .cobol import gamen_a10040d1 as teigi
    return vld.Gamen(teigi)


def rec_tsukuru(moto_rec, atai, teigi=None):
    """いまの画面レコードに、人が打った値を入れて新しいレコードを作る。

       atai = {項目名: 文字列}
    """
    g = kara_gamen(teigi)
    if moto_rec:
        g.rec_ireru(moto_rec)
    for na, v in (atai or {}).items():
        try:
            g.ireru(na, v)
        except KeyError:
            pass          # 画面に無い項目名は捨てる（送られてきても落ちない）
    return g.rec()


# ── 鑑を動かす ────────────────────────────────────
def kagami(te_ra=()):
    """打った手を順に再生して鑑を動かし、画面と状態を返す。

       te_ra = [{'atai': {項目名: 値}, 'func': 'E000'}, …]
    """
    from .cobol.a10040po import A10040PO, 未実装, StopRun, Abend
    from .cobol.a10010po import Linkage

    kekka = {'na': GAMEN_MEI, 'gyo': [], 'rec': None, 'group': None,
             'tomatta': None, 'ato': None, 'owatta': False,
             'mijissou': None, 'kaita': 0, 'link': None, 'watashita': False}
    con = cimdb.connect()
    try:
        try:
            cimdb.tr_hajime(con)
        except Exception:
            pass
        hako = {}

        def ushiro():
            """ＶＬＤ２に積まれたぶんを、うしろの処理（A10030PB）で片づける。

               現行は別のジョブが動いているが、試作では**人が画面を見ている
               あいだに1回まわす**ことで同じ順序にしている。
               （鑑は「積む → 画面 → 旗を見る」の順なので、ここで回れば間に合う）
            """
            pg = hako.get('p')
            if pg is None or not pg.VLD2.tamatta:
                return
            from .cobol.a10030pb import A10030PB
            hako['ushiro_n'] = (hako.get('ushiro_n') or 0) + \
                A10030PB(con=con, db=cimdb).nagasu(pg.VLD2)

        so = _Sousa(te_ra, ushiro=ushiro)
        p = A10040PO(con=con, sousa=so, db=cimdb, kyou=None)
        hako['p'] = p
        link = Linkage()
        try:
            p.実行(link)
            kekka['owatta'] = True
        except GamenDeta:
            kekka['group'] = so.matsu_group
        except 未実装 as e:
            # **黙って素通りさせない。** どの段落が未実装かを画面に出す。
            kekka['mijissou'] = str(e)
        except (StopRun, Abend) as e:
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
        except BaseException as e:               # noqa: BLE001
            # メッセージは切らない（原因は後ろに書いてあることが多い）
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
            kekka['ato'] = traceback.format_exc()[-1500:]
        kekka['kaita'] = len(so.kaita)
        kekka['ushiro'] = hako.get('ushiro_n') or 0      # うしろが片づけた件数
        if so.kaita:
            kekka['rec'] = so.kaita[-1][1]
        # ★渡したあとの画面を出す（2026-12-18）
        #   鑑は `受渡第６項目` で**書かずに**次の画面へ渡して終わる。
        #   そのため「最後に書いた画面」には、そのあとの `再計算項目画面出力`
        #   で入れた**再計算後の見積総額が載っていない**。
        #   渡した中身（＝項目画面が受け取るもの）を出すほうが人には分かる。
        if kekka['owatta']:
            try:
                kekka['rec'] = p.画面.rec()
                kekka['watashita'] = True
            except Exception:                            # noqa: BLE001
                pass
            if kekka['group'] is None:
                kekka['group'] = so.kaita[-1][0]
        kekka['link'] = repr(link)
        # 定義体どおりの位置に並べる（既存の仕組みを使う）
        try:
            g = jikkou.teigitai()
            if GAMEN_MEI in g:
                kekka['gyo'] = jikkou.gamen_hyo(g[GAMEN_MEI], kekka['rec'])
        except Exception as e:
            kekka['tomatta'] = kekka['tomatta'] or (
                '画面定義体が読めません: %s: %s' % (type(e).__name__, e))
        return kekka
    finally:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()


# ── 入力できる項目（画面定義から）──────────────────────
def _iri_hyo(gamen):
    """定義体名 → {項目コード: 打てるか}（teigitai.json より）。

    ■ なぜ定義体から採るか（2026-12-18・茂泉様ご指摘から）
      以前は「ＣＯＢＯＬ の消去段落に出てくるか（kata）」で代用していた。
      消去段落は**プログラムが消す項目**であって、**人が打てる項目**ではない。
      そのため鑑 A10040D1 は55項目中51本が打てる扱いになり、
      「依頼先名」「施主名」「担当者名」のような**コードを打つと出てくる
      表示専用の欄**まで打てるように見えていた（正しくは入力37本）。
      定義体が別を持っている（`iri`＝「次の表」の先頭 0x10 入力／0x12 出力。
      `bin/smd_parse.hensyuu` 参照）ので、そちらを正とする。
    """
    from . import jikkou
    t = (jikkou.teigitai() or {}).get(gamen) or {}
    return {k['nm']: bool(k.get('iri')) for k in t.get('ko', [])}


def iri_koumoku(group=None, zenbu=False):
    """人が打てる項目の一覧。group を渡すとその群だけ。

       zenbu=True なら**表示専用も含めて**返し、打てるかを `iri` で示す
       （画面に「出るだけの欄」も並べて見せるため）。
    """
    from .cobol import gamen_a10040d1 as teigi
    hyo = _iri_hyo(getattr(teigi, 'GAMEN', 'A10040D1'))
    out = []
    for na, ko, gyo, keta, hyo_, nag, ichi, kata, gun in teigi.KOUMOKU:
        iri = hyo.get(na)
        if iri is None:              # 定義体に無い＝分からないので安全側
            iri = False
        if not zenbu and not iri:
            continue
        if group and gun and ('GRPA%02d' % gun) != group:
            continue
        out.append({'na': ko, 'nm': na, 'gyo': gyo, 'keta': keta, 'naga': nag,
                    'kata': kata, 'gun': gun, 'iri': iri})
    return out
