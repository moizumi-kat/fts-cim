# -*- coding: utf-8 -*-
"""ＣＡＳＥＴ仕様書から起こした分（マスタメンテ以外）。

 ■ ここは何か
   ＣＯＢＯＬ の原文が無い**ＣＡＳＥＴ製 61本**（54工程）のうち、
     ・マスタメンテ・マスタ一覧の25工程 → `cim/master.py`（共通処理で作った）
     ・カレンダーの2工程（370・371）     → `cim/calendar.py`
     ・それ以外                          → **ここ**
   村上様のご回答（2026-11-28）
     「上記は全て以前に提供したCASET仕様書をもとに作成してください。」に従う。

 ■ 仕様書の読み方（どの冊子のどの紙か）
     C1SS11 プログラム概要定義 … 資源種（使うファイル・アクセス名・順乱・I/O）
     C1PS11 ＣＡＰＥユニット定義 … ユニット処理概要
     C1PS13 プログラム処理定義   … 手順・ＳＵＢの流れ図
     C1PS14 画面項目仕様／B1SA14 項目定義表 … 項目ごとの型と中身
     C1PS15 出力項目仕様         … 更新／出力条件
     C1PS18 画面メッセージ定義
     B2UI12 帳票レイアウト／B2UI16 画面遷移図

 ■ いま入っているもの
     M12000KB  運用条件ファイル更新（月次）  工程234 の一部
     M30611KP  品名値引テーブル一覧表出力     工程396
"""
import datetime

from . import db as cimdb


def _su(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _mo(v):
    return '' if v is None else str(v).replace('\u3000', '').strip()


def _nichiji(kyou=None):
    t = kyou or datetime.datetime.now()
    return (t.year * 10000 + t.month * 100 + t.day,
            t.hour * 10000 + t.minute * 100 + t.second)


# ================================================================
#  M12000KB  運用条件ファイル更新（月次）… 工程234
# ================================================================
#   仕様書 C1SS11「処理概要」：
#     1. 運用条件ファイルの処理月度を1カウントアップする
#        実行後、処理月度が12より大きくなった場合、処理年度を1カウントアップし、
#        処理月度を1にする。
#   使うファイル：運用条件ファイル AJKNML1（＝ＡＪＫＮＭＰ）
#   表示メッセージ：更新前／更新後の 処理年度・処理月度 を出す。
UNYO = 'AJKNMP'


def unyo_yomu(con):
    """運用条件ファイル（1件）を読む。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT * FROM %s' % Q(UNYO))
    return dict(r) if r else None


def M12000KB(con, wsid='', kyou=None):
    """運用条件ファイル更新（月次）。

       処理月度を＋1し、12を超えたら処理年度を＋1して処理月度を1に戻す。
       戻り値に**更新前と更新後**を入れる（仕様書の表示メッセージと同じ）。
    """
    Q = cimdb.Q
    moto = unyo_yomu(con)
    if not moto:
        return {'ok': False, 'nani': '運用条件ファイルにデータがありません'}
    nen, tsuki = _su(moto.get('YY')), _su(moto.get('MM'))
    a_tsuki = tsuki + 1
    a_nen = nen
    if a_tsuki > 12:                       # 「12より大きくなった場合」
        a_nen += 1
        a_tsuki = 1
    hi, ji = _nichiji(kyou)
    cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?, %s = ?'
             % (Q(UNYO), Q('YY'), Q('MM'), Q('UPDDAY'), Q('UPDTIM'), Q('WSID')),
             (a_nen, a_tsuki, hi, ji, wsid))
    return {'ok': True,
            'mae': {'nen': nen, 'tsuki': tsuki},
            'ato': {'nen': a_nen, 'tsuki': a_tsuki},
            'kubun': _mo(moto.get('JKNKBN')),
            'nani': '処理年度・処理月度を %d年%d月 → %d年%d月 にしました'
                    % (nen, tsuki, a_nen, a_tsuki)}


# ================================================================
#  M30611KP  品名値引テーブル一覧表出力 … 工程396
# ================================================================
#   仕様書 C1SS11「処理概要」：
#     品名値引テーブルマスタの品名値引き情報を元に、取引先マスタから
#     仕入先名・メーカ名を取り込み品名値引テーブル一覧表を出力する。
#   使うファイル：品名値引テーブルマスタ FHNEML1（＝ＦＨＮＥＦＰ・順 I）
#                 取引先マスタ ATORML1（＝ＡＴＯＲＭＰ・乱 I）
#   帳票レイアウト B2UI12（M30611P1）：
#     出力順 ①仕入先 ②メーカ ③品名 ／ 改頁条件 仕入先毎に改頁
#   項目定義表 B1SA14：
#     日付 9(06)＝システム日付／ページ 9(04)＝改ページ毎にカウント
#     仕入先名 N(05)＝仕入先コードの仕入先名（取引先マスタ）
#     メーカ   N(05)＝メーカコードのメーカ名（取引先マスタ）
#     品名     X(10)＝統一品名（品名値引テーブル）
#     値引率   9(3)V9(2)（品名値引テーブル）
HINNE = 'FHNEFP'
TORI = 'ATORMP'
M30611KP_MIDASHI = ('仕入先名', 'メーカ', '品名', '値引率(%)')


def _torihiki_na(con):
    """取引先コード→取引略名（帳票は N(05) ＝略名のほう）。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('TORICD'), Q('TORNAR'), Q(TORI))):
        x = dict(r)
        d[_mo(x['cd'])] = _mo(x['na'])
    return d


def M30611KP(con, kyou=None):
    """品名値引テーブル一覧表（工程396）。

       仕入先ごとに改頁するので、**頁の並び**にして返す。
    """
    Q = cimdb.Q
    na = _torihiki_na(con)
    gyo = [dict(r) for r in cimdb.q(
        con, 'SELECT * FROM %s ORDER BY %s, %s, %s'
        % (Q(HINNE), Q('SIRECD'), Q('MEKACD'), Q('HINMEI')))]
    hi, _ji = _nichiji(kyou)
    pages, ima, sire = [], None, None
    for x in gyo:
        s = _mo(x['SIRECD'])
        if s != sire:
            ima = {'sirecd': s, 'sirena': na.get(s, ''), 'gyo': []}
            pages.append(ima)
            sire = s
        ima['gyo'].append({
            'sirena': na.get(s, ''),
            'mekacd': _mo(x['MEKACD']),
            'mekana': na.get(_mo(x['MEKACD']), ''),
            'hinmei': _mo(x['HINMEI']),
            'nebikr': x['NEBIKR']})
    return {'na': 'M30611P1', 'midashi': '品名値引テーブル一覧表',
            'hiduke': hi, 'pages': pages, 'kazu': len(gyo),
            'tori': len(na),
            'retsu': M30611KP_MIDASHI}


# ================================================================
#  工程→ここで作ったもの の対応（画面の振り分けに使う）
# ================================================================
KOUTEI = {
    234: dict(pgm='M12000KB', nm='運用条件ファイル更新（月次）',
              shurui='shori',
              setsu='運用条件ファイルの処理月度を1カウントアップする。'
                    '実行後、処理月度が12より大きくなった場合、'
                    '処理年度を1カウントアップし、処理月度を1にする。',
              moto='C1SS11 プログラム概要定義「処理概要」'),
    5: dict(pgm='A20460KP', nm='部品一覧表出力',
            shurui='chouhyou',
            setsu='仮受注履歴ファイルの中で出力対象になるデータをパラメタファイルに'
                  '出力する。パラメタが入力された時は、パラメタをパラメタファイルに'
                  '出力する（A20440KB）。そのファイルを元に情報物件データ項目と明細から'
                  '部品を抜き出し（A20450KB）、見積№・製品区分・部品コードごとに'
                  '数量を集計して部品一覧表を出す（A20460KP）。',
            moto='C1SS11 プログラム概要定義／C1PS11 ＣＡＰＥユニット定義／'
                 'C1PS13 プログラム処理定義／C1PS15 出力項目仕様／'
                 'B1SA14 項目定義表／B2UI12 帳票レイアウト（A20460P1）'),
    44: dict(pgm='E20340KP', nm='設計作業実績プルーフリスト出力',
             shurui='chouhyou',
             setsu='設計実績ジャーナルを順次入力し、1レコード毎に30テーブル'
                   '格納されている実績項目を、1テーブルを1レコードとして'
                   'ＷＫ設計実績ジャーナルに出力し（E20345KB）、'
                   'それを順次入力して設計実績入力プルーフリストを出力する'
                   '（E20340KP）。',
             moto='C1SS11 プログラム概要定義／帳票レイアウト（E20340P1）／'
                  'ＣＬ CE2Z0340（入力元での選択・実績Ｎｏ順の整列）'),
    59: dict(pgm='E10040KB', nm='作図指示状況一覧表出力',
             shurui='chouhyou',
             setsu='作図指示ファイルを順次入力し、(1)中間ファイルA・Bを出力し、'
                   '削除区分が"1"の時 作図指示削除ファイルを出力する。'
                   '(2)指示No.・製品区分・削除区分毎に受注金額、工数を集計し、'
                   '中間ファイルCに出力する。',
             moto='C1SS11 プログラム概要定義／C1PS11 ＣＡＰＥユニット定義／'
                  'C1PS15 出力項目仕様（＋ 帳票は原文 SYUSI1CF・SYUSI2CP）'),
    72: dict(pgm='D20710KP', nm='完成品実績プルーフリスト出力',
             shurui='chouhyou',
             setsu='テーブル展開されたデータをもとにプルーフ出力処理を行う。'
                   '実績番号でコントロールブレイクを行い、開始項目・終了項目'
                   '以外は1件目にのみ印字する。職場名・作業名は各マスタから、'
                   '工数は先頭に1レコードのみ印刷する。',
             moto='C1SS11 プログラム概要定義／C1PS11 ＣＡＰＥユニット定義／'
                  'C1PS13 プログラム処理定義／B2UI12 帳票レイアウト'),
    73: dict(pgm='D20730KP', nm='ユニット実績プルーフリスト出力',
             shurui='chouhyou',
             setsu='ユニット実績ジャーナルのテーブル展開済データを読み込み'
                   '印刷する。作業名を作業マスタより取得し、工数は先頭に'
                   '1レコードのみを印刷する。実績番号でコントロールブレイクを行い、'
                   'ユニットコード以外は1件目にのみ印字する。',
             moto='C1SS11 プログラム概要定義／C1PS11／C1PS13／B2UI12 帳票レイアウト'
                  '（展開は工程73のＤ２０７４０ＰＢ＝ＣＯＢＯＬ原文）'),
    85: dict(pgm='D40210KP', nm='出荷実績プルーフリスト出力',
             shurui='chouhyou',
             setsu='出荷実績ファイルを順次入力し、1レコード毎に10テーブル'
                   '格納されている出荷実績ユニットを、1テーブルを1レコードとして'
                   'ＷＫ出荷実績ファイルに出力し（D40215KB）、'
                   'それを順次入力して出荷実績入力プルーフリストを出力する'
                   '（D40210KP）。',
             moto='C1SS11 プログラム概要定義／帳票レイアウト（D40210P1）'),
    105: dict(pgm='D20700KB', nm='生産仮日報出力（完成品実績ＰＬ）',
              shurui='chouhyou',
              setsu='生産実績ジャーナルのテーブル30を展開し、'
                    'プルーフ出力用データ（完成品実績ファイル）を作成する。'
                    '1レコードで項目の範囲指定30テーブル分を展開する。',
              moto='C1SS11 プログラム概要定義／C1PS11 ＣＡＰＥユニット定義／'
                   'C1PS13 プログラム処理定義（展開のしかたは工程72の'
                   'Ｄ２０７５０ＰＢ＝ＣＯＢＯＬ原文で裏取り）'),
    396: dict(pgm='M30611KP', nm='品名値引テーブル一覧表出力',
              shurui='chouhyou',
              setsu='品名値引テーブルマスタの品名値引き情報を元に、'
                    '取引先マスタから仕入先名・メーカ名を取り込み'
                    '品名値引テーブル一覧表を出力する。'
                    '出力順は①仕入先②メーカ③品名、仕入先毎に改頁。',
              moto='C1SS11 プログラム概要定義／B2UI12 帳票レイアウト／'
                   'B1SA14 項目定義表'),
}


def aru(no):
    return no in KOUTEI


# ================================================================
#  E10040KB  作図指示状況一覧抽出集計 … 工程59
# ================================================================
#   仕様書 C1SS11「処理概要」：
#     1.作図指示ファイルを順次入力し、以下の処理を行う。
#       (1)中間ファイルA、中間ファイルBを出力し、削除区分が"1"の時
#          作図指示削除ファイルを出力する。
#       (2)指示No.・製品区分・削除区分毎に受注金額、工数を集計し、
#          中間ファイルCに出力する。
#   使うファイル（C1SS11 資源種）：
#     入力 作図指示ファイル        CZSJFL1（＝ＣＺＳＪＦＰ・順 I）
#     出力 集計作図指示ファイル    E10040S3（ワーク）
#     副成 作図指示削除ファイル    ＣＺＤＬＦＰ
#     参照 作業実績ファイル        CJISFL1（＝ＣＪＩＳＦＰ）
#          受注（項目）ファイル    AJUKFL1（＝ＡＪＵＫＦＰ）
#          原価（項目）ファイル    AGEKFL1（＝ＡＧＥＫＦＰ）
#          運用条件ファイル        AJKNFL1
#     更新 編集作図指示ファイル2   E1004012（ワーク）
#
#   ■ ＣＡＰＥユニットは3段（C1PS11）
#       編集 → 整列（製品区分・指示No.・削除区分順）→ 集計
#       さらにもう1段の編集で、編集作図指示ファイル2 の
#       次工程着手日・完成品納期・作業指示職場 を集計結果へ移す。
#
#   ■ 工程59 の残り2本はＣＯＢＯＬの原文がある
#       SYUSI1CF … 集計結果を **新集計作図指示ファイル ＮＳＹＵＳＩＦＰ** へ写す
#                   （作業コード＋製番＋製品区分＋作図指示ＮＯ で重複は書かない）
#       SYUSI2CP … そのファイルから帳票 ＸＵ０４ＬＰ を出す
#   ∴ **ＮＳＹＵＳＩＦＰ（338行）＝前回流したときの答**。
#      これと突き合わせれば、ＣＡＳＥＴ側の読みが合っているか裏が取れる
#      （点検/chk_caset.py・方針1-1）。
E10040_SIJI = 'CZSJFP'       # 作図指示ファイル
E10040_SAKUJO = 'CZDLFP'     # 作図指示削除ファイル
E10040_KIROKU = 'NSYUSIFP'   # 新集計作図指示ファイル（前回の答）

#   標準工数をどの費目から取るか。
#   仕様書 C1PS15（編集作図指示ファイル1 項目11）は
#     「作業コードが承認図作成の時 社内承認図工数」
#     「作業コードが製図作成の時   社内製作図工数」
#     「上記以外は 初期値(ZERO)」
#   と読める。**実データ（ＮＳＹＵＳＩＦＰ 338行）で裏を取った**：
#     1112 非ゼロ2/ゼロ0 ・1122 非ゼロ19/ゼロ1 ・1222 非ゼロ66/ゼロ1
#     1402 非ゼロ18/ゼロ7
#     1123 ・1223 ・1403 ・1413 ・1622 は **全部ゼロ**
#   ＝ 末尾が「2」の作成だけ工数が付き、末尾「3」の検図は付かない。
#   （作図指示連携 SAKZU1CF は検図にも付ける。**同じ作業コードでも使い分けが違う**
#     ので、cim/sakuzu.py の KOSU_MOTO と混ぜないこと。）
E10040_KOSU = [(('1112', '1122'), 'IUSEKO_1', '社内打合図工数'),
               (('1212', '1222'), 'IYSEKO_1', '社内承認図工数'),
               (('1402',), 'ISSEKO_1', '社内製作図工数')]


def _e10040_kosu_hashira(workcd):
    for codes, hashira, _na in E10040_KOSU:
        if workcd in codes:
            return hashira
    return None


def E10040KB(con):
    """作図指示状況一覧の抽出・集計（ＣＡＳＥＴ 3ユニット分）。

       返すもの
         gyo     … 集計作図指示ファイル（指示No.・製品区分・削除区分ごと）
         sakujo  … 作図指示削除ファイル（削除区分が"1"の行）
         kazu    … 読んだ作図指示の行数
    """
    Q = cimdb.Q
    # --- 参照表をまとめて読む（1件ずつ引くと作図指示3,993行×4回になるため）
    juchu = {}
    for r in cimdb.q(con, 'SELECT %s AS sb, %s AS km, %s AS kin, %s AS nok,'
                     ' %s AS up, %s AS cr FROM %s'
                     % (Q('SEIBAN'), Q('JYUKOU'), Q('JYOTEI'), Q('KANNOK'),
                        Q('UPDDAY'), Q('CRTDAY'), Q('AJUKFP'))):
        juchu[(_mo(r['sb']), _su(r['km']))] = (r['kin'], _su(r['nok']),
                                               max(_su(r['up']), _su(r['cr'])))
    genka = {}
    for r in cimdb.q(con, 'SELECT %s AS sb, %s AS km, %s AS u, %s AS y, %s AS s,'
                     ' %s AS up, %s AS cr FROM %s'
                     % (Q('SEIBAN'), Q('KOMOKU'), Q('IUSEKO_1'), Q('IYSEKO_1'),
                        Q('ISSEKO_1'), Q('UPDDAY'), Q('CRTDAY'), Q('AGEKFP'))):
        genka[(_mo(r['sb']), _su(r['km']))] = {'IUSEKO_1': r['u'], 'IYSEKO_1': r['y'],
                                               'ISSEKO_1': r['s'],
                                               'hi': max(_su(r['up']), _su(r['cr']))}
    #   作業実績は81万行あるので、**指示職場に値がある行だけ**読む
    #   （空なら設定しても空のままなので結果は変わらない）。
    shokuba = {}
    for r in cimdb.q(con, "SELECT %s AS sb, %s AS km, %s AS wc, %s AS of FROM %s"
                     " WHERE %s IS NOT NULL AND %s <> ''"
                     % (Q('SEIBAN'), Q('KOMOKU'), Q('WORKCD'), Q('SJIOFC'), Q('CJISFP'),
                        Q('SJIOFC'), Q('SJIOFC'))):
        shokuba.setdefault((_mo(r['sb']), _su(r['km']), _mo(r['wc'])), _mo(r['of']))

    siji = [dict(r) for r in cimdb.q(con, 'SELECT * FROM %s' % Q(E10040_SIJI))]

    # --- 編集ユニット：編集作図指示ファイル1（1行1行）と2（指示No.・製品区分）
    hen1, hen2, sakujo = [], {}, []
    for x in siji:
        sb, km = _mo(x['SEIBAN']), _su(x['KOMOKU'])
        wc = _mo(x['WORKCD'])
        kin, nok, juhi = juchu.get((sb, km), (0, 0, 0))
        g = genka.get((sb, km))
        h = _e10040_kosu_hashira(wc)
        kosu = (g or {}).get(h) if h else None
        #   「前回流したあとで元が動いたか」を見るための日付
        #   （作図指示・受注・原価のうち、いちばん新しい作成日／更新日）
        ugoki = max(_su(x['UPDDAY']), _su(x['CRTDAY']), juhi, (g or {}).get('hi', 0))
        hen1.append({'workcd': wc, 'delkbn': _mo(x['DELKBN']), 'seikbn': _mo(x['SEIKBN']),
                     'sijdat': _su(x['SIJDAT']), 'saksno': _mo(x['SAKSNO']),
                     'seiban': sb, 'komoku': km, 'dzydat': _su(x['DZYDAT']),
                     'jyukin': kin or 0, 'jskosu': kosu or 0, 'ugoki': ugoki})
        if _mo(x['DELKBN']) == '1':          # 削除区分が"1"の時
            sakujo.append({'saksno': _mo(x['SAKSNO']), 'seiban': sb,
                           'komoku': km, 'workcd': wc})
        # 編集作図指示ファイル2（指示No.・製品区分）＝ 未設定のときだけ入れる
        k2 = (_mo(x['SAKSNO']), _mo(x['SEIKBN']))
        t = hen2.setdefault(k2, {'jkcybi': 0, 'kannok': 0, 'shokuba': ''})
        if nok:                              # 完成品納期は「ゼロ以外で小さいほう」
            if not t['kannok'] or nok < t['kannok']:
                t['kannok'] = nok
        if not t['shokuba']:
            t['shokuba'] = shokuba.get((sb, km, wc), '')

    # --- 整列＋集計ユニット：指示No.・製品区分・削除区分ごとに足す
    #     足さない項目（作業コード・製番・指示日・出図要求日）は
    #     **その組の最初の行**の値が残る（実データ131/133で確認）。
    matome = {}
    junjo = []
    for h in hen1:
        k = (h['saksno'], h['seikbn'], h['delkbn'])
        m = matome.get(k)
        if m is None:
            t = hen2[(h['saksno'], h['seikbn'])]
            m = matome[k] = {'saksno': h['saksno'], 'seikbn': h['seikbn'],
                             'delkbn': h['delkbn'], 'workcd': h['workcd'],
                             'seiban': h['seiban'], 'sijdat': h['sijdat'],
                             'dzydat': h['dzydat'], 'jyukin': 0, 'jskosu': 0,
                             'jkcybi': t['jkcybi'], 'kannok': t['kannok'],
                             'shokuba': t['shokuba'], 'gyosu': 0, 'ugoki': 0}
            junjo.append(k)
        m['jyukin'] += h['jyukin'] or 0
        m['jskosu'] += h['jskosu'] or 0
        m['gyosu'] += 1
        m['ugoki'] = max(m['ugoki'], h['ugoki'])
    gyo = [matome[k] for k in junjo]
    return {'gyo': gyo, 'sakujo': sakujo, 'kazu': len(siji)}


def E10040_shiji_file(shukei):
    """ＳＹＵＳＩ１ＣＦ：集計結果を新集計作図指示ファイルの形に写す。

       キーは **作業コード＋製番＋製品区分＋作図指示ＮＯ**で、
       すでに在る鍵は書かない（原文 SYUSI1CF.COB 主処理０１０〜０２０）。
       ＣＬ（SYUSICL1）が先に CLRFILE するので、実質「鍵で重複を落とす」。
    """
    mita, out = set(), []
    for g in shukei:
        k = (g['workcd'], g['seiban'], g['seikbn'], g['saksno'])
        if k in mita:
            continue
        mita.add(k)
        out.append(g)
    return out


def _e10040_meisho(con):
    """帳票で引く名前（作業マスタ・製品区分マスタ・組織マスタ・受注鑑）。"""
    Q = cimdb.Q
    sagyo = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('WORKCD'), Q('WNEI'), Q('CSAGMP'))):
        sagyo[_mo(r['cd'])] = _mo(r['na'])
    kubun = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('SEIKBN'), Q('SRYAKU'), Q('CSHKMP'))):
        kubun[_mo(r['cd'])] = _mo(r['na'])
    sosiki = {}
    for r in cimdb.q(con, 'SELECT %s AS b, %s AS t, %s AS na FROM %s'
                     % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('ASOSMP'))):
        sosiki[_mo(r['b']) + _mo(r['t'])] = _mo(r['na'])
    kenmei = {}
    for r in cimdb.q(con, 'SELECT %s AS sb, %s AS na FROM %s'
                     % (Q('SEIBAN'), Q('KENMEI'), Q('AJUGFP'))):
        kenmei[_mo(r['sb'])] = _mo(r['na'])
    return sagyo, kubun, sosiki, kenmei


def SYUSI2CP(con, gyo, kyou=None):
    """作図指示状況一覧表（帳票 ＸＵ０４ＬＰ）。

       原文 SYUSI2CP.COB のとおりに組み立てる。
         並び    … 作業コード・製番・製品区分・作図指示ＮＯ（ファイルの鍵順）
         改頁    … **作業コードが変わるたび**（見出しに作業名称）
         小計    … 製番が変わるたび（受注金額・工数）
         合計    … 作業コードが変わるとき
         受注金額 … **千円単位**（原文 COMPUTE ＝ 受注金額 / 1000）
         職場名  … 承認図職場の前2桁＝部所コード・後2桁＝係コードで組織マスタ
    """
    sagyo, kubun, sosiki, kenmei = _e10040_meisho(con)
    narabi = sorted(gyo, key=lambda g: (g['workcd'], g['seiban'], g['seikbn'],
                                        g['saksno']))
    hi, _ji = _nichiji(kyou)
    pages, ima = [], None
    wc = sb = None
    for g in narabi:
        if g['workcd'] != wc:
            ima = {'workcd': g['workcd'], 'sagyona': sagyo.get(g['workcd'], ''),
                   'hiduke': hi, 'gyo': [], 'goukei': {'kin': 0, 'kosu': 0}}
            pages.append(ima)
            wc, sb = g['workcd'], None
        if sb is not None and g['seiban'] != sb:
            ima['gyo'].append({'shu': 'shoukei', 'seiban': sb})
        sb = g['seiban']
        sen = (g['shokuba'] or '').ljust(4)
        kin = int(g['jyukin'] or 0) // 1000          # 千円（原文どおり切捨て）
        ima['gyo'].append({
            'shu': 'meisai', 'sakujo': '削除' if g['delkbn'] else '',
            'seiban': g['seiban'], 'seiban_h': _seiban_hyouji(g['seiban']),
            'kenmei': kenmei.get(g['seiban'], ''),
            'seikbn': g['seikbn'], 'seikbnna': kubun.get(g['seikbn'], ''),
            'sijdat': g['sijdat'], 'saksno': g['saksno'],
            'jyukin': g['jyukin'], 'sen': kin, 'dzydat': g['dzydat'],
            'kannok': g['kannok'], 'jskosu': g['jskosu'],
            'shokuba': g['shokuba'],
            'shokubana': sosiki.get(sen[:2] + sen[2:4], '')})
        ima['goukei']['kin'] += kin
        ima['goukei']['kosu'] += g['jskosu'] or 0
    for p in pages:                       # 最後の製番の小計
        for i in range(len(p['gyo']) - 1, -1, -1):
            if p['gyo'][i]['shu'] == 'meisai':
                p['gyo'].insert(i + 1, {'shu': 'shoukei',
                                        'seiban': p['gyo'][i]['seiban']})
                break
    for p in pages:                       # 小計の中身を足す
        kin = kosu = 0
        for x in p['gyo']:
            if x['shu'] == 'meisai':
                kin += x['sen']
                kosu += x['jskosu'] or 0
            else:
                x['kin'], x['kosu'] = kin, kosu
                kin = kosu = 0
    return {'na': 'ＸＵ０４ＬＰ', 'midashi': '作図指示状況一覧表',
            'hiduke': hi, 'pages': pages, 'kazu': len(narabi)}


def _seiban_hyouji(sb):
    """製番は帳票では 1桁目 - 残り5桁（原文 PR-SEIBAN）。"""
    sb = _mo(sb)
    return (sb[:1] + '-' + sb[1:]) if len(sb) >= 6 else sb


def E10040_awase(con, shiji):
    """前回の答（新集計作図指示ファイル）と突き合わせる。

       作図指示ファイルは終わったものが消されるので、**今あるぶん**しか
       照合できない。食い違いの向きも一緒に返して、人が見て判断できるようにする。
    """
    Q = cimdb.Q
    kiroku = {}
    for r in cimdb.q(con, 'SELECT * FROM %s' % Q(E10040_KIROKU)):
        x = dict(r)
        kiroku[(_mo(x['SAKSNO']), _mo(x['SEIKBN']), _mo(x['DELKBN']))] = x
    ima = {(g['saksno'], g['seikbn'], g['delkbn']): g for g in shiji}
    #   前回いつ流したかは記録に残っていないので、**記録のいちばん新しい指示日**を
    #   「少なくともこの日以降」の目安に使う。これより後に元が動いた組は、
    #   中身が変わっているのが当たり前なので別に数える。
    shimekiri = max([_su(x['SIJDAT']) for x in kiroku.values()] or [0])
    au = chigau = nashi = 0
    ugoita = suemaru = suechigau = 0
    chi = []
    for k, x in kiroku.items():
        g = ima.get(k)
        if g is None:
            nashi += 1
            continue
        dk = _su(x['JYUKIN']) == _su(g['jyukin'])
        ds = float(x['JSKOSU'] or 0) == float(g['jskosu'] or 0)
        dn = _su(x['KANNOK']) == _su(g['kannok'])
        atode = g['ugoki'] > shimekiri
        if dk and ds and dn:
            au += 1
        else:
            chigau += 1
            chi.append({'saksno': k[0], 'seikbn': k[1], 'delkbn': k[2],
                        'kiroku_kin': _su(x['JYUKIN']), 'ima_kin': _su(g['jyukin']),
                        'kiroku_kosu': x['JSKOSU'], 'ima_kosu': g['jskosu'],
                        'kiroku_nok': _su(x['KANNOK']), 'ima_nok': _su(g['kannok']),
                        'gyosu': g['gyosu'], 'ugoki': g['ugoki'], 'atode': atode})
        if atode:
            ugoita += 1
        elif dk and ds and dn:
            suemaru += 1
        else:
            suechigau += 1
    return {'kiroku': len(kiroku), 'au': au, 'chigau': chigau,
            'nashi': nashi, 'chi': chi[:40], 'shimekiri': shimekiri,
            'ugoita': ugoita, 'suemaru': suemaru, 'suechigau': suechigau}


# ================================================================
#  A20440KB / A20450KB / A20460KP  部品一覧表出力 … 工程5
# ================================================================
#   ＣＬ（CA2Z0440）は **見積№（８桁）を聞く画面**から始まり、
#     A20440KB パラメタファイル作成 → A20450KB 部品データ抽出
#     → SORTF（見積№・製品区分・部品コード順に分類して数量を集計）
#     → A20460KP 部品一覧表出力
#   と続く。ここでは3本ぜんぶを起こしてある。
#
#   ■ A20440KB（C1SS11 処理概要・C1PS11 ＣＡＰＥユニット定義）
#     「仮受注履歴ファイルの中で出力対象になるデータをパラメタファイルに出力する。
#       パラメタが入力された時は、パラメタをパラメタファイルに出力する。」
#     ・パラメタ（見積№）が入力されている場合
#         → その見積№をパラメタ連結表に出し、**仮受注履歴ファイルは読まない**
#     ・入力されていない場合 → 仮受注履歴ファイルの処理区分＝1 かつ
#         情報物件データ（鑑）の標準原価が３００万以上 かつ
#         不注区分＝空白 かつ 削除フラグ≠1 を出力する。
#       ☆鑑のたどり方：仮受注履歴の製番 → 仮受注ファイル鑑 → その見積№ →
#         情報物件データ鑑。どちらかが ＩＮＶＡＬＩＤ なら次の履歴へ。
#       ☆標準原価は「配電盤・制御盤・分電盤・その他の**未受注分と受注分を全部足した値**」。
#     ・整列（見積№）→ 集計（見積№ごとに件数）でパラメタファイルになる。
#
#     ※ **仮受注履歴ファイル ＡＲＫＪＪＰ は今 0 件**（＝夜間に流したあと空になる）。
#       ですので実際に動かすときは、ＣＬと同じく**見積№を入れて使う**。
#
#   ■ A20450KB（C1PS11・C1PS15）部品データ抽出
#     情報物件データ項目はパラメタの見積№で、明細は項目の見積№＋見積項番で順に読む。
#     出力条件）項目の削除フラグ≠1 かつ 明細の削除フラグ≠1 かつ
#               明細の部品コード(1)≠空白 かつ 明細区分≠0 かつ
#               部品コード(1)の上2桁 ≠ 90,96,97
#     明細データ1 … 見積№／製品区分（01・02・03 以外は '99'）／部品コード／
#                    数量＝項目の数量(1)×明細の数量(1)
#     ★修正履歴（93.11.19）：**単位が面一式・基一式のときは項目の数量を掛けない**
#       （掛けると実際の部品数より多く出るため）。単位コードは "2 "＝面一式・"4 "＝基一式
#       （名称マスタ 名称区分01 で確認。Ａ１００４０ＰＯ も同じ判定をしている）。
#
#   ■ A20460KP（C1SS11 前提条件・C1PS13 ブレイクユニット・B1SA14 項目定義表）
#     部品一覧ファイル（見積№・製品区分・部品コードごとに数量を集計したもの）を読み、
#     品名を部品マスタから、製品区分名を製品区分マスタから引いて帳票にする。
#     製品区分が '99' の時は 'その他'。**見積№が変わったら改ページ**。
#     ＣＡＳＥＴの連結表は1レコードに明細2件（(1)(2)）を持ち、30レコード＝60明細で改頁。
A20440_RIREKI = 'ARKJJP'      # 仮受注履歴ファイル
A20440_KARIKAGAMI = 'AKJGFP'  # 仮受注ファイル鑑
A20440_JOHO = 'AJBGFP'        # 情報物件データ鑑
A20450_KOMOKU = 'AJBKFP'      # 情報物件データ項目
A20450_MEISAI = 'AJBMFP'      # 情報物件データ明細
A20460_BUHIN = 'ABUHMP'       # 部品マスタ
A20460_KUBUN = 'CSHKMP'       # 製品区分マスタ
A20440_SHIKII = 3000000       # 標準原価３００万
#   面一式・基一式（名称マスタ 名称区分01 の名称コード 2 と 4）。
#   原文は X(02) の項目を "2 " "4 " と比べているが、取り込んだデータは
#   うしろの空白が落ちて '2' '4' になっているので、**前後の空白を取って**比べる
#   （'10' などと取り違えないよう、丸ごと一致で見る）。
A20450_ICHIJIKI = ('2', '4')
A20450_NOZOKU = ('90', '96', '97')   # 部品コードの上2桁で外すもの
A20460_GYO = 60               # 1頁の明細行（連結表30レコード×2件）


def _a20440_hyojun(kagami):
    """情報物件データ鑑の標準原価（配電盤・制御盤・分電盤・その他／未受注＋受注）。

       8本が価格区分ぶん（1〜5）に分かれているので、鑑の**価格区分**の組を足す。
    """
    k = _su(kagami.get('KAKKBN'))
    if k < 1 or k > 5:
        k = 1
    return sum(_su(kagami.get('%s_%d' % (c, k)))
               for c in ('MHAIHY', 'MSEIHY', 'MBUNHY', 'MHOKHY',
                         'JHAIHY', 'JSEIHY', 'JBUNHY', 'JHOKHY'))


def A20440KB(con, mituno=''):
    """パラメタファイル作成（工程5の1本目）。"""
    Q = cimdb.Q
    mituno = _mo(mituno)
    renketsu = []                                  # パラメタ連結表
    if mituno:
        renketsu.append({'mituno': mituno, 'kazu': 0, 'moto': 'パラメタ'})
        moto = 'パラメタ（見積№）が入力されたので、仮受注履歴ファイルは読まない'
    else:
        kagami = {}
        for r in cimdb.q(con, 'SELECT * FROM %s' % Q(A20440_KARIKAGAMI)):
            x = dict(r)
            kagami[_mo(x['SEIBAN'])] = x
        joho = {}
        for r in cimdb.q(con, 'SELECT * FROM %s' % Q(A20440_JOHO)):
            x = dict(r)
            joho.setdefault(_mo(x['MITUNO']), x)
        for r in cimdb.q(con, "SELECT * FROM %s WHERE %s = '1'"
                         % (Q(A20440_RIREKI), Q('SYOKBN'))):
            x = dict(r)
            k = kagami.get(_mo(x['SEIBAN']))
            if k is None:                          # ＩＮＶＡＬＩＤ→次の履歴へ
                continue
            j = joho.get(_mo(k['MITUNO']))
            if j is None:
                continue
            if _a20440_hyojun(j) < A20440_SHIKII:
                continue
            if _mo(j.get('HTYKBN')) != '':         # 不注区分＝空白
                continue
            if _mo(j.get('DELFLG')) == '1':        # 削除フラグ≠1
                continue
            renketsu.append({'mituno': _mo(k['MITUNO']), 'kazu': 0,
                             'moto': '仮受注履歴 ' + _mo(x['SEIBAN'])})
        moto = ('仮受注履歴ファイル（%s）から選ぶ'
                % A20440_RIREKI)
    # 整列（見積№）→ 集計（見積№ごとに数える）
    renketsu.sort(key=lambda a: a['mituno'])
    param, mita = [], {}
    for a in renketsu:
        p = mita.get(a['mituno'])
        if p is None:
            p = mita[a['mituno']] = {'mituno': a['mituno'], 'kazu': 0,
                                     'moto': a['moto']}
            param.append(p)
        p['kazu'] += 1
    return {'param': param, 'renketsu': renketsu, 'moto': moto}


def A20450KB(con, param):
    """部品データ抽出（工程5の2本目）＝明細データ1。"""
    Q = cimdb.Q
    out = []
    for p in param:
        mit = p['mituno']
        komoku = [dict(r) for r in cimdb.q(
            con, 'SELECT %s AS mitkob, %s AS delflg, %s AS seikbn, %s AS suryo,'
            ' %s AS tanicd FROM %s WHERE %s = ? ORDER BY %s'
            % (Q('MITKOB'), Q('DELFLG'), Q('SEIKBN_1'), Q('SURYO__1'),
               Q('TANICD_1'), Q(A20450_KOMOKU), Q('MITUNO'), Q('MITKOB')), (mit,))]
        for k in komoku:
            if _mo(k['delflg']) == '1':            # 項目の削除フラグ≠1
                continue
            tani = _mo(k['tanicd'])
            #   面一式・基一式は項目の数量を掛けない（93.11.19 の修正）
            kosu = 1 if tani in A20450_ICHIJIKI else _su(k['suryo'])
            kbn = _mo(k['seikbn'])
            if kbn not in ('01', '02', '03'):      # 01/02/03 以外は '99'
                kbn = '99'
            for r in cimdb.q(
                    con, 'SELECT %s AS gyoban, %s AS delflg, %s AS meskbn,'
                    ' %s AS partcd, %s AS suryo FROM %s WHERE %s = ? AND %s = ?'
                    ' ORDER BY %s'
                    % (Q('GYOBAN'), Q('DELFLG'), Q('MESKBN_1'), Q('PARTCD_1'),
                       Q('SURYO__1'), Q(A20450_MEISAI), Q('MITUNO'), Q('MITKOB'),
                       Q('GYOBAN')), (mit, k['mitkob'])):
                m = dict(r)
                if _mo(m['delflg']) == '1':        # 明細の削除フラグ≠1
                    continue
                pc = _mo(m['partcd'])
                if pc == '':                       # 部品コード(1)≠空白
                    continue
                if _su(m['meskbn']) == 0:          # 明細区分≠0
                    continue
                if pc[:2] in A20450_NOZOKU:        # 上2桁 ≠ 90,96,97
                    continue
                out.append({'mituno': mit, 'seikbn': kbn, 'partcd': pc,
                            'suryo': kosu * _su(m['suryo']),
                            'mitkob': _su(k['mitkob']), 'gyoban': _su(m['gyoban']),
                            'tanicd': tani})
    return out


def A20450_shukei(meisai):
    """ＳＯＲＴＦ：見積№・製品区分・部品コード順に分類し、数量を集計する。"""
    matome, junjo = {}, []
    for m in meisai:
        k = (m['mituno'], m['seikbn'], m['partcd'])
        a = matome.get(k)
        if a is None:
            a = matome[k] = {'mituno': k[0], 'seikbn': k[1], 'partcd': k[2],
                             'suryo': 0}
            junjo.append(k)
        a['suryo'] += m['suryo']
    junjo.sort()
    return [matome[k] for k in junjo]


def A20460KP(con, buhin, kyou=None):
    """部品一覧表出力（工程5の3本目・帳票 Ａ２０４６０Ｐ１）。"""
    Q = cimdb.Q
    na = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('PARTCD'), Q('PARTNA'), Q(A20460_BUHIN))):
        na[_mo(r['cd'])] = _mo(r['na'])
    kubun = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('SEIKBN'), Q('SEINAM'), Q(A20460_KUBUN))):
        kubun[_mo(r['cd'])] = _mo(r['na'])
    hi, _ji = _nichiji(kyou)
    pages, ima = [], None
    mae_mit = mae_kbn = None
    nakatta = []
    for b in buhin:
        if b['mituno'] != mae_mit or ima is None or len(ima['gyo']) >= A20460_GYO:
            if b['mituno'] != mae_mit:
                mae_kbn = None
            ima = {'mituno': b['mituno'], 'hiduke': hi, 'gyo': []}
            pages.append(ima)
            mae_mit = b['mituno']
        kbn = b['seikbn']
        #   製品区分名は、頁の先頭と、製品区分が変わったときだけ出す
        kna = ''
        if not ima['gyo'] or kbn != mae_kbn:
            kna = 'その他' if kbn == '99' else kubun.get(kbn, '')
        mae_kbn = kbn
        hin = na.get(b['partcd'])
        if hin is None:
            #   原文は部品マスタが ＩＮＶＡＬＩＤ なら異常終了させる。
            #   試作では落とさず、あとで人が見られるように控えておく。
            nakatta.append(b['partcd'])
            hin = ''
        ima['gyo'].append({'seikbn': kbn, 'seikbnna': kna, 'partcd': b['partcd'],
                           'hinmei': hin, 'suryo': b['suryo']})
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'Ａ２０４６０Ｐ１', 'midashi': '部品一覧表', 'hiduke': hi,
            'pages': pages, 'kazu': len(buhin),
            'nakatta': sorted(set(nakatta))}


def A20460_hitotoori(con, mituno='', kyou=None):
    """工程5 を1本に通す（パラメタ作成→抽出→集計→帳票）。"""
    a = A20440KB(con, mituno)
    meisai = A20450KB(con, a['param'])
    buhin = A20450_shukei(meisai)
    return {'param': a['param'], 'moto': a['moto'], 'meisai_kazu': len(meisai),
            'buhin': buhin, 'cho': A20460KP(con, buhin, kyou),
            'meisai': meisai[:200]}


def A20460_rei(con, kazu=12):
    """画面で選べるように、部品の付いている見積№をいくつか出す。"""
    Q = cimdb.Q
    out = []
    for r in cimdb.q(con, 'SELECT %s AS mituno, COUNT(*) AS n FROM %s'
                     ' GROUP BY %s ORDER BY n DESC'
                     % (Q('MITUNO'), Q(A20450_KOMOKU), Q('MITUNO'))):
        out.append({'mituno': _mo(r['mituno']), 'komoku': _su(r['n'])})
        if len(out) >= kazu:
            break
    return out


# ================================================================
#  D20700KB / D20710KP  完成品ジャーナル展開・完成品実績プルーフ … 工程105・72
# ================================================================
#   ■ D20700KB 完成品ジャーナル展開（工程105 の1本目）
#     C1SS11「処理概要」：生産実績ジャーナルのテーブル30を展開し
#       プルーフ出力用データを作成する。
#     C1PS11：完了実績ジャーナルを読み込み項目の範囲指定で30テーブル分
#       入力されているデータをテーブル分解する。1レコードで項目の範囲指定
#       30テーブ分を展開する。
#     C1PS13：3 展開処理 … 生産実績ジャーナルを読み込み、テーブル30を
#       1件毎のデータに展開する。
#     資源種：入力 生産実績ジャーナル CSEIJL1（＝**ＣＳＥＩＪＰ**）
#             出力 完成品実績ファイル D20700S1（順・ワーク）
#
#     ※仕様書の資源種の欄は手書きで「ＣＳＥＩＦＬ１」とも読めるが、
#       ＣＳＥＩＦＬ１は**生産実績ファイル ＣＳＥＩＦＰ**（58列・別の形）で
#       テーブル30を持たない。テーブル30（開始項目・終了項目が各30）を
#       持つのは **ＣＳＥＩＪＰ 生産実績ジャーナル（論理 CSEIJL1）** のほうで、
#       D20700S1 の10列とぴったり対応する。ＣＬ（CD2Z0705）も
#       `OVRF FILE-CSEIJL1` と書いている。∴ＣＳＥＩＪＬ１が正しい。
#
#     ★展開のしかたは **ＣＯＢＯＬの原文で裏が取れている**：
#       工程72 の Ｄ２０７５０ＰＢ（同じ D20700S1 を作る）が
#         共通項目（実績番号・実績区分・製番・作業コード・実績工数・
#                   実績開始日・実績完了日・実績職場）をそのまま移し、
#         IX=1〜30 について「開始項目＝0 かつ 終了項目＝0 ならとばす。
#         それ以外は開始項目・終了項目を入れて1行書く」
#       としている（KOUMOKU-TENKAI-RTN）。ここもそのとおりにした。
#
#   ■ D20710KP 完成品実績プルーフ（工程72 の帳票）
#     C1PS11：完了実績ジャーナルのテーブル展開済データを読み込み印刷する。
#       1.職場名、作業名を各マスタより取得する。
#       2.工数は先頭に1レコードのみを印刷する。
#     C1PS13：実績番号でコントロールブレイクを行い、
#       **開始項目・終了項目以外は1件目にのみ印字する**。
#     帳票レイアウト B2UI12（完成品実績プルーフリスト）：
#       実績番号／実績区分／製番（1桁目-残り5桁）／作業／項目 開始〜終了／
#       実績工数／開始実績日／終了実績日／実績職場
#
#   ■ いまのデータ（2026-12 実測）
#     ＣＳＥＩＪＰ（本体）は **0件**。日次更新 CKORNCL1.CL が
#       `SETPF FILE-CSEIJP.FCDLIB,TOFILE-CSEICP.FCDLIB` で
#     **ＣＳＥＩＣＰ へ前日ぶんを写して**いて、そちらに 17件 残っている。
#     画面ではどちらを読むか選べるようにした（既定は本体＝ＣＳＥＩＪＰ）。
D20700_JOURNAL = 'CSEIJP'     # 生産実績ジャーナル（本体・論理 CSEIJL1）
D20700_COPY = 'CSEICP'        # 同・前日コピー（日次更新 CKORNCL1 が作る）
D20700_TABLE = 30             # テーブル30
#   実績区分は、journal を書くプログラムで決まる
#     Ｄ２００８０ＰＯ 工数実績情報の登録 → '1'
#     Ｄ２００９０ＰＯ 完了実績情報の登録 → '2'（帳票の見本は「完成品」と出している）
D20700_KBN = {'1': '工数実績', '2': '完成品'}
D20710_GYO = 59               # 帳票1頁の行（B2UI12 は8行目から66行目まで）


def D20700KB(con, moto=None):
    """完成品ジャーナル展開（テーブル30を1件ずつにほどく）。"""
    Q = cimdb.Q
    hyo = moto or D20700_JOURNAL
    out = []
    for r in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s' % (Q(hyo), Q('JSKNO'))):
        x = dict(r)
        for i in range(1, D20700_TABLE + 1):
            kai = _su(x.get('KAISIK_%d' % i))
            syu = _su(x.get('SYRYOK_%d' % i))
            if kai == 0 and syu == 0:          # 両方ゼロならとばす
                continue
            out.append({'jskno': _su(x['JSKNO']), 'jskkbn': _mo(x['JSKKBN']),
                        'seiban': _mo(x['SEIBAN']), 'workny': _mo(x['WORKNY']),
                        'kaisik': kai, 'syryok': syu,
                        'jskosu': x['JSKOSU'], 'kaisid': _su(x['KAISID']),
                        'kanryd': _su(x['KANRYD']), 'jskofc': _mo(x['JSKOFC']),
                        'tbl': i})
    return {'hyo': hyo, 'gyo': out,
            'moto_kazu': _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                                      % Q(hyo))['n'])}


def D20700_narabi(gyo):
    """ＣＬ（KANPCL01）の SORTD と同じ並び（完成品実績ファイルの鍵順）。"""
    return sorted(gyo, key=lambda g: (g['jskno'], g['kaisik'], g['syryok']))


def D20710KP(con, gyo, kyou=None):
    """完成品実績プルーフリスト（帳票 ＸＵ０４ＬＰ）。"""
    Q = cimdb.Q
    sagyo = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('WORKCD'), Q('WNEI'), Q('CSAGMP'))):
        sagyo[_mo(r['cd'])] = _mo(r['na'])
    sosiki = {}
    for r in cimdb.q(con, 'SELECT %s AS b, %s AS t, %s AS na FROM %s'
                     % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('ASOSMP'))):
        sosiki[_mo(r['b']) + _mo(r['t'])] = _mo(r['na'])
    hi, ji = _nichiji(kyou)
    pages, ima = [], None
    mae = None
    for g in D20700_narabi(gyo):
        if ima is None or len(ima['gyo']) >= D20710_GYO:
            ima = {'hiduke': hi, 'jikan': ji, 'gyo': []}
            pages.append(ima)
            mae = None                      # 頁が変わったら先頭あつかい
        atama = (g['jskno'] != mae)         # 実績番号でコントロールブレイク
        of = (g['jskofc'] or '').ljust(4)
        ima['gyo'].append({
            'atama': atama,
            'jskno': g['jskno'] if atama else '',
            'jskkbn': (D20700_KBN.get(g['jskkbn'], g['jskkbn'])) if atama else '',
            'seiban': _seiban_hyouji(g['seiban']) if atama else '',
            'sagyona': sagyo.get(g['workny'], '') if atama else '',
            'workny': g['workny'] if atama else '',
            'kaisik': g['kaisik'], 'syryok': g['syryok'],
            'jskosu': g['jskosu'] if atama else '',   # 工数は先頭1件のみ
            'kaisid': g['kaisid'] if atama else '',
            'kanryd': g['kanryd'] if atama else '',
            'shokubana': sosiki.get(of[:2] + of[2:4], '') if atama else ''})
        mae = g['jskno']
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'ＸＵ０４ＬＰ', 'midashi': '完成品実績プルーフリスト',
            'hiduke': hi, 'jikan': ji, 'pages': pages, 'kazu': len(gyo)}


def D20700_hitotoori(con, moto=None, kyou=None):
    """工程105／72 を1本に通す（展開 → 整列 → プルーフ）。"""
    d = D20700KB(con, moto)
    return {'hyo': d['hyo'], 'moto_kazu': d['moto_kazu'], 'gyo': d['gyo'],
            'cho': D20710KP(con, d['gyo'], kyou)}


# ================================================================
#  E20345KB / E20340KP  設計実績入力プルーフリスト … 工程44
# ================================================================
#   ＣＬ（CE2Z0340）の流れ
#     CE1Z1100 でプロフィールから**入力元（営業所コード2桁）**を取る
#       → `?SELECT := '1!2!C!EQ!L-' && ?EIGCD`
#       ＝ レコードの**先頭2バイト（実績Ｎｏの上2桁）が入力元と等しい**ものだけ
#     SORTD で 実績Ｎｏ順（KEY-1!6!CA）に並べる
#       → E20345KB（展開）→ E20340KP（印刷）
#
#   ■ E20345KB 作業実績入力プルーフリスト前処理（C1SS11 処理概要）
#     「設計実績ジャーナルを順次入力し、1レコード毎に30テーブル格納されている
#       実績項目を、1テーブルを1レコードとしてWK設計実績ジャーナルに出力する」
#     入力 設計実績ジャーナル ＣＫＪＳＪＰ／創成 WK設計実績ジャーナル E20345S1
#     参照 組織マスタL1・作業マスタL1
#
#   ■ E20340KP 設計実績入力プルーフリスト出力（帳票 Ｅ２０３４０Ｐ１）
#     実績Ｎｏ／製番／作業コード＋作業名／開始項目／終了項目／作図指示Ｎｏ／
#     実績開始日／実績完了日／実績職場＋職場名／実績工数
#
#   ■ いまのデータ（2026-12 実測）
#     ＣＫＪＳＪＰ（本体）は **0件**、**ＣＫＪＳＣＰ（コピー）に 28件**。
#     生産実績ジャーナルと同じで、流したあと本体は空になる。
#     28件のうち**テーブルに値があるのは41組**で、
#     **値が1つも無いレコードも13件ある**（工数だけ入れたもの）。
#     ＊そういうレコードを展開して0行にするのか、開始＝終了＝0 で1行出すのかは
#       仕様書に書かれていない。ここは**とばす**ほうにした
#       （同じ作りの生産側 Ｄ２０７５０ＰＢ＝ＣＯＢＯＬ原文が
#         「開始＝0 かつ 終了＝0 ならとばす」としているため）。
#       画面にはとばした件数を出してある。**村上様にご確認いただきたい点**。
E20345_JOURNAL = 'CKJSJP'     # 設計実績ジャーナル（本体）
E20345_COPY = 'CKJSCP'        # 同・コピー
E20345_TABLE = 30
E20340_GYO = 59


def E20345KB(con, moto=None, eigcd=''):
    """設計実績ジャーナルのテーブル30を1件ずつにほどく。"""
    Q = cimdb.Q
    hyo = moto or E20345_JOURNAL
    eigcd = _mo(eigcd)
    out, tobashita, yonda = [], 0, 0
    for r in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s' % (Q(hyo), Q('JISKNO'))):
        x = dict(r)
        no6 = str(_su(x['JISKNO'])).zfill(6)
        if eigcd and no6[:2] != eigcd:        # ＣＬの SELECT と同じ
            continue
        yonda += 1
        kazu = 0
        for i in range(1, E20345_TABLE + 1):
            s = _su(x.get('SKOMOK_%d' % i))
            e = _su(x.get('EKOMOK_%d' % i))
            if s == 0 and e == 0:
                continue
            kazu += 1
            out.append({'jiskno': _su(x['JISKNO']), 'saksno': _mo(x['SAKSNO']),
                        'seiban': _mo(x['SEIBAN']), 'workcd': _mo(x['WORKCD']),
                        'skomok': s, 'ekomok': e, 'jkosu': x['JKOSU'],
                        'jsdat': _su(x['JSDAT']), 'jedat': _su(x['JEDAT']),
                        'jsyok': _mo(x['JSYOK']), 'tbl': i})
        if kazu == 0:
            tobashita += 1
    return {'hyo': hyo, 'gyo': out, 'yonda': yonda, 'tobashita': tobashita}


def E20345_eigyo(con, moto=None):
    """入力元（実績Ｎｏの上2桁）の候補を data から拾う。"""
    Q = cimdb.Q
    hyo = moto or E20345_JOURNAL
    c = {}
    for r in cimdb.q(con, 'SELECT %s AS n FROM %s' % (Q('JISKNO'), Q(hyo))):
        k = str(_su(r['n'])).zfill(6)[:2]
        c[k] = c.get(k, 0) + 1
    return sorted(c.items())


def E20340KP(con, gyo, kyou=None):
    """設計実績入力プルーフリスト（帳票 Ｅ２０３４０Ｐ１）。"""
    Q = cimdb.Q
    sagyo = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('WORKCD'), Q('WNEI'), Q('CSAGMP'))):
        sagyo[_mo(r['cd'])] = _mo(r['na'])
    sosiki = {}
    for r in cimdb.q(con, 'SELECT %s AS b, %s AS t, %s AS na FROM %s'
                     % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('ASOSMP'))):
        sosiki[_mo(r['b']) + _mo(r['t'])] = _mo(r['na'])
    hi, ji = _nichiji(kyou)
    pages, ima = [], None
    for g in sorted(gyo, key=lambda a: (a['jiskno'], a['tbl'])):
        if ima is None or len(ima['gyo']) >= E20340_GYO:
            ima = {'hiduke': hi, 'jikan': ji, 'gyo': []}
            pages.append(ima)
        of = (g['jsyok'] or '').ljust(4)
        ima['gyo'].append({
            'jiskno': g['jiskno'], 'seiban': _seiban_hyouji(g['seiban']),
            'workcd': g['workcd'], 'sagyona': sagyo.get(g['workcd'], ''),
            'skomok': g['skomok'], 'ekomok': g['ekomok'],
            'saksno': g['saksno'], 'jsdat': g['jsdat'], 'jedat': g['jedat'],
            'jsyok': g['jsyok'], 'shokubana': sosiki.get(of[:2] + of[2:4], ''),
            'jkosu': g['jkosu']})
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'Ｅ２０３４０Ｐ１', 'midashi': '設計実績入力プルーフリスト',
            'hiduke': hi, 'jikan': ji, 'pages': pages, 'kazu': len(gyo)}


def E20340_hitotoori(con, moto=None, eigcd='', kyou=None):
    """工程44 を1本に通す（選択 → 整列 → 展開 → プルーフ）。"""
    d = E20345KB(con, moto, eigcd)
    d['cho'] = E20340KP(con, d['gyo'], kyou)
    return d


# ================================================================
#  名称マスタ（ＡＮＡＭＭＰ）の引き方
# ================================================================
#   名称区分ごとに意味が決まっている（実データで確かめたもの）
#     01 単位（2＝面一式・4＝基一式）   41 ユニット名（10＝Ｂｏｘ・20＝チャンネルベース…）
#     43 運輸担当（00＝古川運輸・10＝混載便（ヤマト）…）
NAMEMAS = 'ANAMMP'
NAM_UNIT = '41'      # ユニット
NAM_UNPAN = '43'     # 運輸担当


def meisho_hiku(con, namkbn):
    """名称マスタを名称区分で引いて コード→漢字名称 の辞書にする。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s WHERE %s = ?'
                     % (Q('NAMCD'), Q('SESIKI'), Q(NAMEMAS), Q('NAMKBN')),
                     (namkbn,)):
        d[_mo(r['cd'])] = _mo(r['na'])
    return d


def _meisho_atari(d, cd):
    """コードは桁合わせの0が付くことがあるので、そのままと0を外した形で引く。"""
    cd = _mo(cd)
    if cd in d:
        return d[cd]
    return d.get(cd.lstrip('0'), '')


# ================================================================
#  D20730KP  ユニット実績プルーフ … 工程73
# ================================================================
#   ＣＬ（CD2Z0705）：D21010PB → **Ｄ２０７４０ＰＢ**（ＣＯＢＯＬ・展開）
#                     → Ｄ２０７３０ＫＰ（ＣＡＳＥＴ・印刷）
#   ■ Ｄ２０７４０ＰＢ の展開（ＣＯＢＯＬ原文 DATA-CRT-RTN）
#     ユニット実績ジャーナル ＣＵＮＩＪＰ を読み、同じ端末グループのものだけ、
#     IX=1〜10 について **ユニットコードが空白でなく、選択Ｆが "1"** のものを
#     1行ずつ D20720S1 に書く（共通項目はそのまま写す）。
#   ■ Ｄ２０７３０ＫＰ（C1PS11・C1PS13・B2UI12）
#     「ユニット実績ジャーナルのテーブル展開済データを読み込み印刷する。
#       1.作業名を作業マスタより取得する。 2.工数は先頭に1レコードのみを印刷する。」
#     「実績番号でコントロールブレイクを行い、**ユニットコード以外は1件目にのみ印字**」
#     帳票：実績番号／製番／項目／作業名／ユニット名／実績工数／終了実績日
#   ■ いまのデータ：ＣＵＮＩＪＰ は **0件**（コピーも無い）。動かしても空になる。
D20730_JOURNAL = 'CUNIJP'
D20730_UNIT = 10
D20730_GYO = 59


def D20740PB(con, moto=None):
    """ユニット実績ジャーナルのユニット10本をほどく（ＣＯＢＯＬ側と同じ作り）。"""
    Q = cimdb.Q
    hyo = moto or D20730_JOURNAL
    out = []
    for r in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s' % (Q(hyo), Q('JSKNO'))):
        x = dict(r)
        for i in range(1, D20730_UNIT + 1):
            cd = _mo(x.get('UNITCD_%d' % i))
            if cd == '':                     # ユニットコードが空白ならとばす
                continue
            if _mo(x.get('SENFG__%d' % i)) != '1':   # 選択Ｆが "1" のものだけ
                continue
            out.append({'jskno': _su(x['JSKNO']), 'seiban': _mo(x['SEIBAN']),
                        'komoku': _su(x['KOMOKU']), 'workny': _mo(x['WORKNY']),
                        'unitcd': cd, 'jskosu': x['JSKOSU'],
                        'kanryd': _su(x['KANRYD']), 'jskofc': _mo(x['JSKOFC']),
                        'tbl': i})
    return {'hyo': hyo, 'gyo': out,
            'moto_kazu': _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                                      % Q(hyo))['n'])}


def D20730KP(con, gyo, kyou=None):
    """ユニット実績プルーフリスト（帳票 ＸＵ０４ＬＰ）。"""
    Q = cimdb.Q
    sagyo = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('WORKCD'), Q('WNEI'), Q('CSAGMP'))):
        sagyo[_mo(r['cd'])] = _mo(r['na'])
    unit = meisho_hiku(con, NAM_UNIT)
    hi, ji = _nichiji(kyou)
    pages, ima, mae = [], None, None
    for g in sorted(gyo, key=lambda a: (a['jskno'], a['tbl'])):
        if ima is None or len(ima['gyo']) >= D20730_GYO:
            ima = {'hiduke': hi, 'jikan': ji, 'gyo': []}
            pages.append(ima)
            mae = None
        atama = (g['jskno'] != mae)
        ima['gyo'].append({
            'atama': atama,
            'jskno': g['jskno'] if atama else '',
            'seiban': _seiban_hyouji(g['seiban']) if atama else '',
            'komoku': g['komoku'] if atama else '',
            'sagyona': sagyo.get(g['workny'], '') if atama else '',
            'unitcd': g['unitcd'],
            'unitna': _meisho_atari(unit, g['unitcd']),
            'jskosu': g['jskosu'] if atama else '',   # 工数は先頭1件のみ
            'kanryd': g['kanryd'] if atama else ''})
        mae = g['jskno']
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'ＸＵ０４ＬＰ', 'midashi': 'ユニット実績プルーフリスト',
            'hiduke': hi, 'jikan': ji, 'pages': pages, 'kazu': len(gyo)}


def D20730_hitotoori(con, moto=None, kyou=None):
    d = D20740PB(con, moto)
    d['cho'] = D20730KP(con, d['gyo'], kyou)
    return d


# ================================================================
#  D40215KB / D40210KP  出荷実績入力プルーフ … 工程85
# ================================================================
#   ■ D40215KB 出荷実績入力プルーフリスト前処理（C1SS11 処理概要）
#     「出荷実績ファイルを順次入力し、1レコード毎に10テーブル格納されている
#       出荷実績ユニットを、1テーブルを1レコードとしてWK出荷実績ファイルに出力する」
#     入力 出荷実績ファイル ＣＳＪＳＦＰ／創成 WK出荷実績ファイル D40215S1
#   ■ D40210KP 出荷実績入力プルーフリスト出力（帳票 Ｄ４０２１０Ｐ１）
#     参照 名称マスタL1。
#     列：製番／項目／ユニット／出荷実績日／処理区分／入力画面／出荷計上／
#         数量／運輸担当／伝票Ｎｏ
#   ■ いまのデータ：ＣＳＪＳＦＰ は **0件**（日々の入力ぶんで、流すと空になる）。
#     出荷実績ヘッダー ＣＪＳＨＦＰ 16,368件・出荷実績累積 ＣＳＪＲＦＰ 1,973件は別のファイル。
#   ＊帳票の「処理区分」「入力画面」「出荷計上」が名称マスタのどの名称区分かは
#     仕様書に書かれておらず、データも空なので**コードのまま**出している。
#     ユニットは名称区分41、運輸担当は名称区分43 で引いている。
D40215_MOTO = 'CSJSFP'
D40215_UNIT = 10
D40210_GYO = 59


def D40215KB(con, moto=None):
    """出荷実績ファイルのユニット10本をほどく。"""
    Q = cimdb.Q
    hyo = moto or D40215_MOTO
    out = []
    for r in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s, %s, %s'
                     % (Q(hyo), Q('SEIBAN'), Q('KOMOKU'), Q('DENPNO'))):
        x = dict(r)
        for i in range(1, D40215_UNIT + 1):
            cd = _mo(x.get('UNITCD_%d' % i))
            if cd == '':
                continue
            out.append({'seiban': _mo(x['SEIBAN']), 'komoku': _su(x['KOMOKU']),
                        'unitcd': cd, 'skjdat': _su(x['SKJDAT']),
                        'srkbn': _mo(x['SRKBN']), 'skkbn': _mo(x['SKKBN']),
                        'skkeij': _mo(x['SKKEIJ']), 'suryo': x['SURYO'],
                        'untkbn': _mo(x['UNTKBN']), 'denpno': _su(x['DENPNO']),
                        'tbl': i})
    return {'hyo': hyo, 'gyo': out,
            'moto_kazu': _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                                      % Q(hyo))['n'])}


def D40210KP(con, gyo, kyou=None):
    """出荷実績入力プルーフリスト（帳票 Ｄ４０２１０Ｐ１）。"""
    unit = meisho_hiku(con, NAM_UNIT)
    unpan = meisho_hiku(con, NAM_UNPAN)
    hi, ji = _nichiji(kyou)
    pages, ima = [], None
    for g in gyo:
        if ima is None or len(ima['gyo']) >= D40210_GYO:
            ima = {'hiduke': hi, 'jikan': ji, 'gyo': []}
            pages.append(ima)
        ima['gyo'].append({
            'seiban': _seiban_hyouji(g['seiban']), 'komoku': g['komoku'],
            'unitcd': g['unitcd'], 'unitna': _meisho_atari(unit, g['unitcd']),
            'skjdat': g['skjdat'], 'srkbn': g['srkbn'], 'skkbn': g['skkbn'],
            'skkeij': g['skkeij'], 'suryo': g['suryo'],
            'untkbn': g['untkbn'], 'untna': _meisho_atari(unpan, g['untkbn']),
            'denpno': g['denpno']})
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'Ｄ４０２１０Ｐ１', 'midashi': '出荷実績入力プルーフリスト',
            'hiduke': hi, 'jikan': ji, 'pages': pages, 'kazu': len(gyo)}


def D40210_hitotoori(con, moto=None, kyou=None):
    d = D40215KB(con, moto)
    d['cho'] = D40210KP(con, d['gyo'], kyou)
    return d
