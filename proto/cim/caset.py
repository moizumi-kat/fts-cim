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
import decimal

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
    335: dict(pgm='C10010KO', nm='工程進捗照会',
              shurui='nyuryoku',
              setsu='製番・項目を入れて**作業指示・実績日を一覧で照会**し、'
                    '項目の詳細（設計工程／生産工程）へ進む。照会する作業と'
                    '画面の見出しは**工程進捗照会コントロール ＣＣＴＬＭＰ** を'
                    '**自プロフィール名（端末ごと）**で引いて決める'
                    '（無ければプロフィール空白の汎用レコード）。'
                    '一覧は完了実績日が零なら完了予定日を見て、'
                    '実績＝白／指示＝青で色分けし、月／日の二桁で出す。',
              moto='C1SS11 プログラム概要定義／C1PS13 プログラム処理定義／'
                   'C1PS14 画面項目仕様（一覧・詳細2ページ）／'
                   'B2UI11 画面レイアウト・画面遷移図／'
                   '**ＣＬ原文 CC1Z0010.CL**'),
    333: dict(pgm='B11310KO', nm='物件検索抽出',
              shurui='nyuryoku',
              setsu='ＤＰＳ（対話型の抽出）で作った検索用ファイルから'
                    '**20明細ずつの一覧画面**を出し、カーソルで選んだ物件の'
                    '詳細情報を物件検索ファイルから出す。ＰＦ１（↑）で前ページ、'
                    'ＰＦ２（↓）で次ページ。先頭／最終ページでは'
                    'ＥＲＲ００１／ＥＲＲ００２、カーソルが3行〜22行の外か'
                    'その行の製番が空白ならＥＲＲ００３。',
              moto='C1SS11 プログラム概要定義／C1PS11 ＣＡＰＥユニット定義／'
                   'C1PS13 プログラム処理定義／C1PS14 画面項目仕様（一覧・詳細）／'
                   'C1PS18 画面メッセージ定義／B2UI11 画面遷移図／'
                   '**ＣＬ原文 CB1Z1300.CL**'),
    195: dict(pgm='E20190KP', nm='出図明細書出力',
              shurui='chouhyou',
              setsu='完了実績ジャーナルから**実績計上区分＝2**のものを選び、'
                    '実績完了日＞実績職場＞製番＞項目順に整列して出図明細表を'
                    '印刷する。**出図計上日ブレイクで改頁**、**職場ブレイクで職場計**、'
                    '修正履歴93.12.01 で**製番計**も出す。件名は受注（鑑）、'
                    '製品名・受注金額・完成品納期・ユニット納期は受注（項目）から。'
                    'ユニット納期はＢＯＸ・ＣＨ・ダクト納期の最早。金額は千円単位。',
              moto='C1SS11 プログラム概要定義／修正履歴台帳93.12.01／'
                   'C1PS11 ＣＡＰＥユニット定義／C1PS15 出力項目仕様／'
                   'B2UI12 帳票レイアウト／B1SA14 項目定義表／'
                   '**ＣＬ原文 CE2D0190.CL**'),
    84: dict(pgm='D40070KO', nm='送り状作成処理',
             shurui='chouhyou',
             setsu='ＣＬ ＣＤ４Ｚ００７０ が送り状ファイル ＣＯＫＲＦＰ を**全消し**'
                   'してから、Ｄ４００７０ＫＯ（画面）で製番・出荷予定日・荷受人・'
                   '出荷人・品名（配電盤/制御盤/分電盤・組合せ可）・重量・個数・'
                   '到着日時・車種・依頼先・運送業者を入れ、Ｄ４００８０ＫＰ が'
                   '**1件1枚**送り状を印刷する。到着日時は出荷指示ファイルの'
                   '搬入日・搬入時間を初期表示（搬入時間の初期値 9999）。',
             moto='C1SS11 プログラム概要定義（2冊）／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表／'
                  '**ＣＬ原文 CD4Z0070.CL**'),
    83: dict(pgm='D40050KO', nm='出荷案内書作成処理',
             shurui='chouhyou',
             setsu='ＣＬ ＣＤ４Ｚ００５０ が出荷案内書ファイル ＣＤＥＮＦＰ を'
                   '**全消し**してから、Ｄ４００５０ＫＯ（画面）で製番・出荷日・'
                   '届先・荷造個数・運搬方法・明細（項目10まで）を入れ、'
                   'Ｄ４００６０ＫＰ が**伝票Ｎｏごとに1枚**出荷案内書を印刷する。'
                   '受注（鑑）があれば件名・注文先・届先を転記し、無ければ手で入れる。'
                   '伝票Ｎｏは発番区分 63（工程75・76 の出荷実績と同じ発番）。',
             moto='C1SS11 プログラム概要定義（2冊）／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B2UI12 帳票レイアウト／'
                  'B1SA14 項目定義表／**ＣＬ原文 CD4Z0050.CL**'),
    49: dict(pgm='E10080KP', nm='作図指示エラーリスト出力',
             shurui='chouhyou',
             setsu='ＣＬ ＣＥ１Ｄ００８０ がパラメタ無しで2本の帳票を続けて出す。'
                   'Ｅ１００８０ＫＰ＝作図指示Ｆ更新エラーリスト（エラーファイル '
                   'ＣＺＥＲＦＰ のうち**リスト出力フラグがブランク**のものだけ・'
                   '営業所がブレイクしたら改ページ）、Ｅ２０２８０ＫＰ＝作業実績Ｆ'
                   '更新エラーリスト（エラーファイル ＣＫＥＲＦＰ を全件）。'
                   'どちらも 営業所＞作業コード＞製番＞項目 順に整列する。',
             moto='C1SS11 プログラム概要定義（2冊）／C1PS11 ＣＡＰＥユニット定義／'
                  'C1PS15 出力項目仕様／B2UI12 帳票レイアウト'
                  '（B10080P1・B20280P1）／**ＣＬ原文 CE1D0080.CL**'),
    7: dict(pgm='A20315KP', nm='見積日報出力',
            shurui='chouhyou',
            setsu='情報物件データ（鑑）から、指定した部所・出力日の物件を拾って'
                  '見積状況日報を出す。ＣＬ ＣＡ２Ｄ０３１０ が '
                  'ＮＩＰＨＮ１ＣＦ（集約部所対応・2012.05.09）で中間ファイルを'
                  '作り、部所コード昇順・見積金額降順にＳＯＲＴしてから'
                  'Ａ２０３１５ＫＰ が印字する。金額は千円未満を切り捨て、'
                  '見積金額が100万円以下のものの小計と、全体の合計を出す。',
            moto='C1SS11 プログラム概要定義／修正履歴台帳94.01.18／'
                 'C1PS11 ＣＡＰＥユニット定義／C1PS13 プログラム処理定義'
                 '（＋「部所名の出力について」93.04.07）／'
                 'B2UI12 帳票レイアウト（A20315P1）／B1SA14 項目定義表／'
                 '**ＣＯＢＯＬ原文 NIPHN1CF.COB・ＣＬ原文 CA2D0310.CL**'),
    8: dict(pgm='A20315KP', nm='ＣＩＭ帳票一括出力処理【手】',
            shurui='chouhyou',
            setsu='工程7 と同じ見積状況日報を、**印刷部数（1〜10）を指定して**'
                  '出す版（ＣＬ ＣＡ２Ｄ０３１２）。中身はまったく同じものを'
                  '部数ぶん印刷するだけで、集計も並びも工程7 と変わらない。',
            moto='工程7 と同じ冊子（A20315KP）／**ＣＬ原文 CA2D0312.CL**'),
    240: dict(pgm='B11000KO', nm='入金情報入力',
              shurui='nyuryoku',
              setsu='画面から製番を入力し、受注ファイル（鑑）の入金日・'
                    '入金フラグの更新を行う。処理区分は 1新規／2取消 の2通り。'
                    '新規は「まだ入金情報が無い」かつ「売上項目数≠0 かつ '
                    '売上項目数＝合計項目数（全項目が売上計上済）」のときだけ、'
                    '取消は「入金フラグが1」のときだけ通る。',
              moto='C1SS11 プログラム概要定義／C1PS14 画面項目仕様／'
                   'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                   'B2UI11 画面レイアウト・画面遷移図'),
    14: dict(pgm='A20010KO', nm='情報物件進捗登録（鑑）',
             shurui='nyuryoku',
             setsu='見積り処理を行った物件データに対して、物件情報の変更等を行う。'
                   '見積Ｎｏでチェックファイルに排他をかけ、進捗区分・難易度・'
                   '部品メーカ・未受注分の金額などを直す。実行すると'
                   '**未受注分の受注率**（小数点第二位を四捨五入）を出し、'
                   '情報物件データ（項目）の**受注予定金額**を'
                   '「標準総原価×受注率（配制分は千円未満四捨五入）＋端数処理」で'
                   '書き換え、鑑・見積履歴ファイルを更新して排他を外す。'
                   '概算データ（概算区分＝1）は金額の手入力ができず、'
                   '受注率・項目の更新も行わない。',
             moto='C1SS11 プログラム概要定義／C1PS11 ＣＡＰＥユニット定義／'
                  'C1PS13 プログラム処理定義（＋追加93.06.08）／'
                  '修正履歴台帳93.10.01／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表'),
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
    43: dict(pgm='E20020KO', nm='設計実績入力',
             shurui='nyuryoku',
             setsu='設計実績情報を画面より入力し、設計実績入力を出力する。'
                   '新規・修正・削除の3通りで、修正・削除は実績Ｎｏで呼び出す。'
                   '実績Ｎｏは発番ファイルの連番＋1（発番コード＝営業所）。',
             moto='C1SS11 プログラム概要定義／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表'),
    76: dict(pgm='D40040KO', nm='ユニット出荷実績入力',
             shurui='nyuryoku',
             setsu='ユニット単位で出荷実績を入れる。処理区分は6通り'
                   '（1ユニット／2完成品／3計画外／4再出荷／5修正／6取消）。'
                   'ユニットを画面で選び、出さないユニットには未出荷理由'
                   '（名称マスタ 区分42）を入れる。生産計上職場も入れるので、'
                   '工程75 でＥＲＲ０１４になるものはここで処理する。'
                   '出荷区分は3（ユニット）固定、伝票Ｎｏは発番区分63。',
             moto='C1SS11 プログラム概要定義／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表'),
    75: dict(pgm='D40030KO', nm='完成品出荷実績入力',
             shurui='nyuryoku',
             setsu='出荷指示（工程66）を出したものに、実際に出した日・数量・'
                   '運輸担当・届先を入れて実績にする。伝票Ｎｏが自動発番され'
                   '（発番区分63）、出荷伝票が出る。処理区分は 1新規／2修正／'
                   '3取消。出荷実績ファイル・出荷実績ヘッダー・ユニット管理・'
                   '出荷指示（実績入力フラグ）・発番・届先情報の6つを更新する。',
             moto='C1SS11 プログラム概要定義／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表'),
    67: dict(pgm='D40020KO', nm='ユニット出荷指示入力',
             shurui='nyuryoku',
             setsu='画面よりユニット単位の出荷指示・再出荷指示・出荷取消を'
                   '入力する。製番・項目を決めるとその項目のユニット構成が'
                   '出るので、出荷するユニットを選ぶ。出荷区分は3（ユニット出荷）'
                   '固定。更新するのは出荷指示ファイル・ユニット管理ファイル・'
                   '取消出荷指示ファイル・当日出荷指示ジャーナル・発番ファイルで、'
                   '作業実績ファイルは参照だけ（工程66との違い）。',
             moto='C1SS11 プログラム概要定義／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表'),
    66: dict(pgm='D40010KO', nm='完成品出荷指示入力',
             shurui='nyuryoku',
             setsu='画面より完成品の出荷指示・再出荷指示・出荷取消を入力する。'
                   '製番と出荷予定日を決め、項目を開始〜終了で30行まで指定すると、'
                   '出荷指示ファイル・作業実績ファイル（出荷作業エリア）・'
                   'ユニット管理ファイル（枠9＝出荷／枠10＝再出荷）・'
                   '当日出荷指示ジャーナルを一度に更新する。取消は出荷区分1・2の'
                   '出荷指示を消し、取消指示書を発行するときだけ取消出荷指示'
                   'ファイルへ回す（取消指示Ｎｏは発番ファイル 区分64）。',
             moto='C1SS11 プログラム概要定義／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表'),
    50: dict(pgm='E20350KO', nm='作図指示取消入力',
             shurui='nyuryoku',
             setsu='画面より作図指示取消情報を入力し、作図指示取消データを'
                   '作成する。作図指示Ｎｏと取消す項目（開始〜終了）を入れると、'
                   '1項目ずつに展開して作図指示取消ファイルへ追加し、'
                   '作図指示ファイルから消す。続けて Ｅ２０３６０ＫＰ が'
                   '作図指示取消プルーフリストを出す。',
             moto='C1SS11 プログラム概要定義／プログラム修正履歴管理台帳／'
                  'C1PS14 画面項目仕様／C1PS15 出力項目仕様／'
                  'B2UI11 画面レイアウト（Ｅ２０３５０ＫＯ）＋'
                  'C1SS11／B2UI12 帳票レイアウト（Ｅ２０３６０ＫＰ）'),
    60: dict(pgm='E20030KO', nm='製作情報入力',
             shurui='nyuryoku',
             setsu='製番・項目ごとに内容数・鈑金寸法・ダクト・木板寸法を'
                   '受注（項目）ファイルへ、ユニット登録をユニット管理'
                   'ファイルへ入れる。処理区分は 1.寸法入力／2.ユニット入力／'
                   '3.双方入力。ユニット登録は 追加・変更・削除・置換の4通りで、'
                   '置換は大中仕様分類からユニット構成マスタを読み直す。'
                   '塗装標準工数は鈑金寸法から計算して同時に入れる。',
             moto='C1SS11 プログラム概要定義／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表'),
    45: dict(pgm='E20040KO', nm='変更図実績入力',
             shurui='nyuryoku',
             setsu='画面より変更図実績情報を入力し、設計実績ジャーナルへ'
                   'データ出力を行う。作図指示Ｎｏ単位に変更図の作業実績を'
                   '入力する。処理区分は新規・取消の2つ。'
                   '作業コードは作図指示の4桁目を 2→0・3→1 に変換して入れる。',
             moto='C1SS11 プログラム概要定義／C1PS12 モジュール構成図／'
                  'C1PS13 プログラム処理定義／C1PS14 画面項目仕様／'
                  'C1PS15 出力項目仕様／C1PS18 画面メッセージ定義／'
                  'B2UI11 画面レイアウト'),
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
            #   【村上様ご回答・2026-12-25】「開始項目も終了項目もゼロ」の
            #   テーブルは空とみなして出力しない＝この書き方で確定。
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
#   ■【村上様ご回答・2026-12-25】帳票の4つの欄は**名称マスタではなく決まった対応表**
#     だった。「どの名称区分か分からない」と伺ったところ、次のとおりご指示を頂いた。
#       処理区分 … 出荷実績ファイルの処理区分 1→出荷／2→再出荷／3→取消／他→「????」
#       入力画面 … 出荷実績ファイルの**出荷区分** 1か2→完成品／3→ユニット／他→「????」
#       出荷計上 … 出荷実績ファイルの出荷計上 1→する／2→しない／他→「???」
#       運輸担当 … 出荷実績ファイルの**運輸担当区分** 1→する／2→しない／他→「???」
#     ※ 運輸担当はこちらが**名称マスタの区分43で引いていたのが誤り**で、
#        「する／しない」の2択だとご指示を頂いた（ご回答に「※ＡＩの解釈が違うため指示」）。
#     ※「????」（4つ）と「???」（3つ）はご回答のとおり使い分ける。
#     ユニット名称だけは従来どおり名称マスタの区分41で引く。
D40215_MOTO = 'CSJSFP'
#   村上様ご回答の対応表（2026-12-25）
D40210_SRKBN = {'1': '出荷', '2': '再出荷', '3': '取消'}
D40210_SRKBN_HOKA = '????'
D40210_GAMEN = {'1': '完成品', '2': '完成品', '3': 'ユニット'}
D40210_GAMEN_HOKA = '????'
D40210_KEIJO = {'1': 'する', '2': 'しない'}
D40210_KEIJO_HOKA = '???'
D40210_UNPAN = {'1': 'する', '2': 'しない'}
D40210_UNPAN_HOKA = '???'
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
            'untkbn': g['untkbn'], 'denpno': g['denpno'],
            #   村上様ご回答（2026-12-25）の対応表で文字にする
            'srkna': D40210_SRKBN.get(g['srkbn'], D40210_SRKBN_HOKA),
            'gamen': D40210_GAMEN.get(g['skkbn'], D40210_GAMEN_HOKA),
            'keijo': D40210_KEIJO.get(g['skkeij'], D40210_KEIJO_HOKA),
            'untna': D40210_UNPAN.get(g['untkbn'], D40210_UNPAN_HOKA)})
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'Ｄ４０２１０Ｐ１', 'midashi': '出荷実績入力プルーフリスト',
            'hiduke': hi, 'jikan': ji, 'pages': pages, 'kazu': len(gyo)}


def D40210_hitotoori(con, moto=None, kyou=None):
    d = D40215KB(con, moto)
    d['cho'] = D40210KP(con, d['gyo'], kyou)
    return d


# ================================================================
#  E20020KO  設計実績入力 … 工程43
# ================================================================
#   ■ 何をする画面か（C1SS11 処理概要）
#     「設計実績情報を画面より入力し、設計実績入力を出力する。」
#     新規・修正・削除の3通り。修正・削除は**実績Ｎｏで呼び出す**。
#     使うファイル（C1SS11 資源種）
#       画面 設計実績入力画面 E20020D
#       参照 受注（鑑）AJUGFL1／受注（項目）AJUKFL1／作業実績 CJISFL1／
#            運用条件 AJKNML1／設計実績ジャーナルL3 CKJSJL3／
#            仕様マスタ ASIYML1／組織マスタ ASOSML1／名称マスタ ANAMML1／
#            作業マスタ CSAGML1
#       更新 設計実績ジャーナルL1 CKJSJL1／発番ファイルL1 AHATML1
#     外部入力パラメタ … 端末ＩＤ X(8)・入力元 X(4)
#
#   ■ 実績Ｎｏの出かた（**実データで裏を取った**）
#     C1PS15 出力項目仕様：
#       「発番ファイルの連番1＋1（値が上限を越えたときは初番下限をセット）」
#       「発番ファイルの入力キー 発番区分：5,8 発番コード：パラメータの営業所」
#     手書きの「5,8」は **53** と読んだ。根拠：
#       発番ファイル ＡＨＡＴＭＰ の **発番区分 '53'** は 9件あり、
#       発番コードは 03・11・12・13・20・27・41・**61**・72 ＝ 営業所コード。
#       '61' の連番は **4390**、更新日 2026-09-08。
#       設計実績ジャーナル（コピー ＣＫＪＳＣＰ）の実績Ｎｏの最大は **614390**。
#       ＝ **実績Ｎｏ ＝ 発番コード(2桁) ＋ 連番(4桁)**。ぴたり一致した。
#     （項目定義表が 実績№ 9(04) としているのは、この**連番のほう**の桁数）
#
#   ■ 運用条件ファイルのコード（画面項目仕様 E-1・D-3 で使う）
#     仕様書は「製図完成コード」「新規作図指示」と書くが、運用条件ファイルの
#     列は JCD10 製図指示コード・JCD11 製図作成コード・JCD12 製図変更コード
#     で、「完成」という列は無い。実データは JCD10='1402'／JCD11='1400'
#     （製作図面作成作業）／JCD12='1401'。
#     ここでは **製図完成コード→JCD11（製図作成）／新規作図指示→JCD10
#     （製図指示）** と読んだ。画面にも何を使ったか出してある。
#     **村上様にご確認いただきたい点**。
E20020_SHORI = {'1': '新規', '2': '修正', '3': '削除'}
E20020_KOSITEI = {'1': '追加', '2': '修正', '3': '取消'}
E20020_SEQ = 30                  # 項目指定は1画面分（30回）
E20020_HATKBN = '53'             # 発番区分（上の裏取り）
E20020_JOURNAL = 'CKJSJP'
E20020_HATUBAN = 'AHATMP'

#   画面メッセージ定義 C1PS18
E20020_ERR = {
    'ERR001': '処理区分に誤りがあります。',
    'ERR002': '実績Ｎｏが設計実績ファイルに存在しません。',
    'ERR003': '製番が受注データに存在しません。',
    'ERR004': '入力製番は受注取消になっています。',
    'ERR005': '作業コードが作業マスタに存在しません。',
    'ERR006': '項目指定に誤りがあります。',
    'ERR007': 'ＳＥＱに誤りがあります。',
    'ERR008': '開始項目が終了項目より大きくなっています。',
    'ERR009': '開始項目と終了項目に同じ項目Ｎｏは入力できません。'
              '開始項目だけを入力して下さい。',
    'ERR010': '開始項目が入力されていません。',
    'ERR011': '項目は既に入力されています。',
    'ERR012': '項目が受注データに存在しません。',
    'ERR013': '入力された作業実績入力は既に行われています。',
    'ERR014': '日付に誤りがあります。',
    'ERR015': '開始日付が終了日付より大きくなっています。',
    'ERR016': '職場が組織マスタに存在しません。',
    'ERR017': '職場を入力して下さい。',
    'ERR018': 'ＳＥＱが３０件になりましたので、追加はできません',
    'ERR019': '項目が指示されていません',
    'ERR020': '期間、職場、実績工数のいずれかを入力してください',
    'ERR021': '設計作業以外は入力できません',
    'ERR022': '完了実績日に当日以降の日付は入力できません',
    'ERR023': '製図実績では、完了実績日に当日以外の日付は入力できません',
    'ERR024': '設計実績ジャーナルの項目と重複しています',
}
E20020_MSG = {
    'MSG001': '処理区分を入力してください',
    'MSG002': '実績Ｎｏを入力してください',
    'MSG003': '製番と作業コードを入力してください',
    'MSG004': '項目指定を入力してください',
    'MSG005': 'ＳＥＱを入力してください',
    'MSG006': '指示項目を入力してください',
    'MSG007': '期間等の入力をしてください',
    'MSG008': '指示項目を取消します－確認してください',
    'MSG009': '確認してください',
    'MSG010': '設計実績レコードを消去します－確認してください',
}


def _kosu(v):
    """実績工数 9(04)V9(1)。空なら0。"""
    s = _mo(v)
    if s == '':
        return decimal.Decimal(0)
    try:
        return decimal.Decimal(s)
    except decimal.InvalidOperation:
        return decimal.Decimal(0)


def _hi_tadashii(v):
    """ＹＹＭＭＤＤ（6桁）が本当にある日付か。0／空は「入力なし」。"""
    s = _mo(v)
    if s == '' or _su(s) == 0:
        return True, 0
    if not s.isdigit() or len(s) != 6:
        return False, 0
    nen = 1900 + _su(s[:2]) if _su(s[:2]) >= 80 else 2000 + _su(s[:2])
    try:
        datetime.date(nen, _su(s[2:4]), _su(s[4:6]))
    except ValueError:
        return False, 0
    return True, nen * 10000 + _su(s[2:4]) * 100 + _su(s[4:6])


def E20020_unyo(con):
    """運用条件ファイルから、画面チェックで使うコードを取る。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT * FROM %s' % Q('AJKNMP'))
    d = dict(r) if r else {}
    return {'seizu_kansei': _mo(d.get('JCD11')),   # 製図作成コード
            'sakuzu_shinki': _mo(d.get('JCD10')),  # 製図指示コード
            'seizu_henko': _mo(d.get('JCD12'))}


def E20020_hatsuban(con, eigcd):
    """発番ファイルの、その営業所のレコード。

       ＊発番コードは char(06) なので、2桁の営業所は**うしろが空白**で入って
         いる（'61    '）。読むときは `cim/db.py` が空白を落とすが、
         ＳＱＬの比較では落ちないので、**TRIM して比べる**。
         ここを素の `= ?` で書くと、黙って「見つからない」になる。
    """
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ? AND TRIM(%s) = ?'
                 % (Q(E20020_HATUBAN), Q('HATKBN'), Q('HATUCD')),
                 (E20020_HATKBN, _mo(eigcd)))
    return dict(r) if r else None


def E20020_tsugi_no(con, eigcd):
    """次の実績Ｎｏ（発番ファイルの連番＋1。上限を越えたら下限）。"""
    h = E20020_hatsuban(con, eigcd)
    if not h:
        return None, None, None
    ren = _su(h['RENBAN']) + 1
    if ren > _su(h['RJOGEN']):
        ren = _su(h['RKAGEN'])
    return int('%s%04d' % (_mo(eigcd), ren)), ren, h


def E20020_eigyo(con):
    """発番ファイルにある営業所（入力元）の候補。"""
    Q = cimdb.Q
    out = []
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS ren FROM %s WHERE %s = ?'
                     ' ORDER BY %s'
                     % (Q('HATUCD'), Q('RENBAN'), Q(E20020_HATUBAN),
                        Q('HATKBN'), Q('HATUCD')), (E20020_HATKBN,)):
        out.append({'eigcd': _mo(r['cd']), 'renban': _su(r['ren'])})
    return out


def E20020_yomu(con, jiskno, moto=None):
    """実績Ｎｏで設計実績ジャーナルを読む（修正・削除の呼び出し）。"""
    Q = cimdb.Q
    hyo = moto or E20020_JOURNAL
    r = cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ?' % (Q(hyo), Q('JISKNO')),
                 (_su(jiskno),))
    if not r:
        return None
    x = dict(r)
    kou = []
    for i in range(1, E20345_TABLE + 1):
        s = _su(x.get('SKOMOK_%d' % i))
        e = _su(x.get('EKOMOK_%d' % i))
        if s == 0 and e == 0:
            continue
        kou.append({'kaishi': s, 'shuryo': e})
    return {'jiskno': _su(x['JISKNO']), 'saksno': _mo(x['SAKSNO']),
            'seiban': _mo(x['SEIBAN']), 'workcd': _mo(x['WORKCD']),
            'kou': kou, 'jkosu': x['JKOSU'], 'jsdat': _su(x['JSDAT']),
            'jedat': _su(x['JEDAT']), 'jsyok': _mo(x['JSYOK'])}


def E20020_midashi(con, seiban, workcd):
    """画面の表示だけの欄（件名・担当営業・仕様・作業内容）。

       画面項目仕様 C-3〜C-6：
         作業内容 ← 作業マスタの作業名称
         件名     ← 受注（鑑）の件名の先頭15桁
         担当営業 ← 受注（鑑）の組織コードで組織マスタ → 部所名漢字の先頭7文字
         仕様     ← 受注（鑑）の仕様1・2で仕様マスタ → 先頭5文字
    """
    Q = cimdb.Q
    out = {'kenmei': '', 'tantou': '', 'siyou': '', 'sagyona': '',
           'kagami': None}
    w = cimdb.q1(con, 'SELECT %s AS na, %s AS ry FROM %s WHERE %s = ?'
                 % (Q('WNEI'), Q('RYAKU'), Q('CSAGMP'), Q('WORKCD')),
                 (_mo(workcd),))
    if w:
        out['sagyona'] = _mo(w['ry']) or _mo(w['na'])
    g = cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ?'
                 % (Q('AJUGFP'), Q('SEIBAN')), (_mo(seiban),))
    if not g:
        return out
    x = dict(g)
    out['kagami'] = x
    out['kenmei'] = _mo(x.get('KENMEI'))[:15]
    s = cimdb.q1(con, 'SELECT %s AS na FROM %s WHERE %s = ? AND %s = ?'
                 % (Q('BSYNAM'), Q('ASOSMP'), Q('BSYOCD'), Q('TANCD')),
                 (_mo(x.get('BSYOCD')), _mo(x.get('KKRICD'))))
    if s:
        out['tantou'] = _mo(s['na'])[:7]
    si = []
    for c in ('SIYOU1', 'SIYOU2'):
        v = _mo(x.get(c))
        if not v:
            continue
        t = cimdb.q1(con, 'SELECT %s AS na FROM %s WHERE %s = ?'
                     % (Q('SIYONA'), Q('ASIYMP'), Q('SIYOCD')), (v,))
        if t:
            si.append(_mo(t['na'])[:5])
    out['siyou'] = ' '.join(si)
    return out


def E20020_shiraberu(con, ire, moto=None, kyou=None):
    """画面項目仕様（C1PS14）のチェックを、書かれているとおりに行う。

       ire … {shori, jiskno, eigcd, seiban, workcd,
               kou:[{kaishi, shuryo}, …], kaishi_hi, shuryo_hi, jsyok, jkosu}
       返り値 … {ayamari:[(欄, 番号, 文)], err_komoku, atai}
       **ひとつ見つけても止めず、全部見る**（画面は1つずつ出すが、
       試作では人がまとめて直せるほうが早いので）。
    """
    Q = cimdb.Q
    hyo = moto or E20020_JOURNAL
    a = []
    def ng(ran, no):
        a.append((ran, no, E20020_ERR.get(no, no)))

    shori = _mo(ire.get('shori'))
    if shori not in E20020_SHORI:                      # A-3 ①
        ng('処理区分', 'ERR001')
    seiban = _mo(ire.get('seiban'))
    workcd = _mo(ire.get('workcd'))
    unyo = E20020_unyo(con)
    ima, _ji = _nichiji(kyou)

    # ── B-1 実績Ｎｏ（修正・削除のとき）
    moto_rec = None
    if shori in ('2', '3'):
        moto_rec = E20020_yomu(con, ire.get('jiskno'), hyo)
        if moto_rec is None:                           # B-1 ①
            ng('実績Ｎｏ', 'ERR002')
        else:
            seiban = seiban or moto_rec['seiban']
            workcd = workcd or moto_rec['workcd']

    # ── C-1 製番
    kagami = None
    if seiban:
        kagami = cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ?'
                          % (Q('AJUGFP'), Q('SEIBAN')), (seiban,))
        if kagami is None:                             # C-1 ①
            ng('製番', 'ERR003')
        elif _mo(dict(kagami).get('JYOKBN')) == '3':   # C-1 ②（状態区分≠3）
            ng('製番', 'ERR004')
    # ── C-2 作業コード
    if workcd:
        w = cimdb.q1(con, 'SELECT %s AS cd FROM %s WHERE %s = ?'
                     % (Q('WORKCD'), Q('CSAGMP'), Q('WORKCD')), (workcd,))
        if w is None:                                  # C-2 ①
            ng('作業コード', 'ERR005')
        if workcd[:1] not in ('1', '3'):               # C-2 ②
            ng('作業コード', 'ERR021')

    # ── D-1 項目指定（画面では追加／修正／取消の操作。試作は行を直に持つ）
    shitei = _mo(ire.get('koshitei'))
    if shitei and shitei not in E20020_KOSITEI:        # D-1 ①
        ng('項目指定', 'ERR006')

    # ── D-3 指示項目
    kou = [k for k in (ire.get('kou') or [])
           if _su(k.get('kaishi')) or _su(k.get('shuryo'))]
    if len(kou) > E20020_SEQ:                          # ＳＥＱは30件まで
        ng('ＳＥＱ', 'ERR018')
        kou = kou[:E20020_SEQ]
    if shori in ('1', '2') and not kou:
        ng('指示項目', 'ERR019')
    err_komoku = 0
    tsukatta = set()
    for n, k in enumerate(kou, 1):
        s, e = _su(k.get('kaishi')), _su(k.get('shuryo'))
        if s == 0:                                     # D-3 ②
            ng('指示項目 SEQ%d' % n, 'ERR010')
            err_komoku = err_komoku or s
            continue
        if e and s > e:                                # D-3 ①
            ng('指示項目 SEQ%d' % n, 'ERR008')
            err_komoku = err_komoku or s
            continue
        han = range(s, (e or s) + 1)
        if any(x in tsukatta for x in han):            # D-3 ③
            ng('指示項目 SEQ%d' % n, 'ERR011')
            err_komoku = err_komoku or s
        tsukatta.update(han)
        # D-3 ④ 受注（項目）ファイルに存在すること
        if seiban:
            for x in han:
                t = cimdb.q1(con, 'SELECT %s AS k FROM %s WHERE %s = ? AND %s = ?'
                             % (Q('JYUKOU'), Q('AJUKFP'), Q('SEIBAN'),
                                Q('JYUKOU')), (seiban, x))
                if t is None:
                    ng('指示項目 SEQ%d（項目%d）' % (n, x), 'ERR012')
                    err_komoku = err_komoku or x
                    break
        # D-3 ⑥⑦ 作業コードが新規作図指示のとき
        if workcd and workcd == unyo['sakuzu_shinki'] and seiban:
            for x in han:
                j = cimdb.q1(con, 'SELECT %s AS k FROM %s WHERE %s = ? AND %s = ?'
                             ' AND %s = ?'
                             % (Q('KJSKBI'), Q('CJISFP'), Q('SEIBAN'),
                                Q('KOMOKU'), Q('WORKCD')), (seiban, x, workcd))
                if j is not None and _su(j['k']) != 0:         # ⑥
                    ng('指示項目 SEQ%d（項目%d）' % (n, x), 'ERR013')
                    err_komoku = err_komoku or x
                    break
            if _e20020_kasanaru(con, hyo, seiban, workcd, han,
                                moto_rec['jiskno'] if moto_rec else None):
                ng('指示項目 SEQ%d' % n, 'ERR024')             # ⑦
                err_komoku = err_komoku or s

    # ── E-1 期間
    ok1, hi1 = _hi_tadashii(ire.get('kaishi_hi'))
    ok2, hi2 = _hi_tadashii(ire.get('shuryo_hi'))
    if not ok1 or not ok2:                             # E-1 ①
        ng('期間', 'ERR014')
    if hi1 and hi2 and hi1 > hi2:                      # E-1 ②
        ng('期間', 'ERR015')
    if hi2 and workcd:
        if workcd == unyo['seizu_kansei']:             # E-1 ③
            if hi2 != ima:
                ng('期間（終了）', 'ERR023')
        elif hi2 > ima:                                # E-1 ④
            ng('期間（終了）', 'ERR022')
    # ── E-2 職場
    jsyok = _mo(ire.get('jsyok'))
    if jsyok:
        of = jsyok.ljust(4)
        s = cimdb.q1(con, 'SELECT %s AS na FROM %s WHERE %s = ? AND %s = ?'
                     % (Q('BSYNAM'), Q('ASOSMP'), Q('BSYOCD'), Q('TANCD')),
                     (of[:2], of[2:4]))
        if s is None:                                  # E-2 ①
            ng('職場', 'ERR016')
    elif hi2:                                          # E-2 ②
        ng('職場', 'ERR017')
    if shori in ('1', '2') and not (hi1 or hi2 or jsyok
                                    or _su(ire.get('jkosu'))):
        ng('期間・職場・実績工数', 'ERR020')

    return {'ayamari': a, 'err_komoku': err_komoku,
            'atai': {'shori': shori, 'seiban': seiban, 'workcd': workcd,
                     'kou': kou, 'jsdat': hi1, 'jedat': hi2,
                     'jsyok': jsyok, 'jkosu': ire.get('jkosu'),
                     'moto': moto_rec},
            'unyo': unyo}


def _e20020_kasanaru(con, hyo, seiban, workcd, han, nozoku=None):
    """D-3 ⑦ 設計実績ジャーナルの、実績完了日≠0 のレコードと項目が重なるか。"""
    Q = cimdb.Q
    sql = ('SELECT * FROM %s WHERE %s = ? AND %s = ? AND %s <> 0'
           % (Q(hyo), Q('SEIBAN'), Q('WORKCD'), Q('JEDAT')))
    for r in cimdb.q(con, sql, (seiban, workcd)):
        x = dict(r)
        if nozoku is not None and _su(x['JISKNO']) == _su(nozoku):
            continue
        for i in range(1, E20345_TABLE + 1):
            s = _su(x.get('SKOMOK_%d' % i))
            e = _su(x.get('EKOMOK_%d' % i))
            if s == 0 and e == 0:
                continue
            for y in range(s, (e or s) + 1):
                if y in han:
                    return True
    return False


def E20020_dasu(con, ire, eigcd='', wsid='GAMEN', moto=None, kyou=None):
    """2.6.1 データ出力処理（登録・更新・削除）。

       **呼ぶ側が必ず ROLLBACK する**（お試し画面のため）。

       C1PS13 2.6.1 のとおり
         (1)新規 … ①設計実績ジャーナルを出力項目仕様に従って登録する
                    ②発番ファイルを検索し連番1＋1を設計実績ジャーナルにセット
                    ③発番ファイルを連番1＋1した値で更新する
                    （故に画面に表示した実績Ｎｏと更新した実績Ｎｏが違う時がある）
         (2)修正 … 設計実績ジャーナルを出力項目仕様に従って更新する
         (3)削除 … 該当する実績Ｎｏのデータを削除する
       出力項目仕様 C1PS15（設計実績ジャーナル）
         作図指示Ｎｏ＝ブランク／作成日＝システム日付／更新日＝0／
         更新時間＝システム時間／端末ＩＤ＝パラメータより
    """
    Q = cimdb.Q
    hyo = moto or E20020_JOURNAL
    hi, ji = _nichiji(kyou)
    at = ire['atai'] if 'atai' in ire else ire
    shori = _mo(at.get('shori'))
    kou = at.get('kou') or []

    if shori == '3':                                   # 削除
        no = _su((at.get('moto') or {}).get('jiskno'))
        c = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ?' % (Q(hyo), Q('JISKNO')),
                     (no,))
        return {'shori': '削除', 'jiskno': no, 'kensu': c.rowcount,
                'nani': '実績Ｎｏ %d を消しました（OUT=0 DLT=%d）' % (no, c.rowcount)}

    retsu = {'SAKSNO': '', 'SEIBAN': at.get('seiban'),
             'WORKCD': at.get('workcd'), 'JKOSU': _kosu(at.get('jkosu')),
             'JSDAT': _su(at.get('jsdat')), 'JEDAT': _su(at.get('jedat')),
             'JSYOK': at.get('jsyok'), 'UPDTIM': ji, 'WSID': wsid}
    for i in range(1, E20345_TABLE + 1):
        k = kou[i - 1] if i <= len(kou) else None
        retsu['SKOMOK_%d' % i] = _su(k.get('kaishi')) if k else 0
        retsu['EKOMOK_%d' % i] = _su(k.get('shuryo')) if k else 0

    if shori == '2':                                   # 修正
        no = _su((at.get('moto') or {}).get('jiskno'))
        retsu['UPDDAY'] = hi
        sets = ', '.join('%s = ?' % Q(k) for k in retsu)
        c = cimdb.ex(con, 'UPDATE %s SET %s WHERE %s = ?'
                     % (Q(hyo), sets, Q('JISKNO')),
                     tuple(retsu.values()) + (no,))
        return {'shori': '修正', 'jiskno': no, 'kensu': c.rowcount,
                'nani': '実績Ｎｏ %d を直しました' % no}

    # 新規 … 発番ファイルから採番して登録、発番ファイルを更新
    no, ren, h = E20020_tsugi_no(con, eigcd)
    if no is None:
        return {'shori': '新規', 'jiskno': None, 'kensu': 0,
                'nani': '発番ファイルに 発番区分%s・発番コード%s がありません'
                        % (E20020_HATKBN, eigcd)}
    retsu['JISKNO'] = no
    retsu['CRTDAY'] = hi
    retsu['UPDDAY'] = 0                                # 出力項目仕様 A-11
    na = ', '.join(Q(k) for k in retsu)
    ato = ', '.join('?' for _ in retsu)
    c = cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)' % (Q(hyo), na, ato),
                 tuple(retsu.values()))
    cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
             ' WHERE %s = ? AND TRIM(%s) = ?'
             % (Q(E20020_HATUBAN), Q('RENBAN'), Q('UPDDAY'), Q('UPDTIM'),
                Q('WSID'), Q('HATKBN'), Q('HATUCD')),
             (ren, hi, ji, wsid, E20020_HATKBN, _mo(eigcd)))
    return {'shori': '新規', 'jiskno': no, 'renban': ren, 'kensu': c.rowcount,
            'nani': '実績Ｎｏ %d で入れました（発番ファイルの連番を %d にしました）'
                    % (no, ren)}


def E20020_gamen(con, ire=None, moto=None, kyou=None):
    """設計実績入力の画面1枚ぶんを組み立てる。"""
    ire = dict(ire or {})
    hyo = moto or E20020_JOURNAL
    eig = _mo(ire.get('eigcd'))
    d = {'ire': ire, 'hyo': hyo, 'eigcd': eig,
         'shori_hyo': E20020_SHORI, 'koshitei_hyo': E20020_KOSITEI,
         'eigyo': E20020_eigyo(con), 'unyo': E20020_unyo(con),
         'seq': E20020_SEQ, 'msg': E20020_MSG}
    d['honntai_kazu'] = _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % cimdb.Q(E20020_JOURNAL))['n'])
    d['copy_kazu'] = _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % cimdb.Q(E20345_COPY))['n'])
    if eig:
        no, ren, h = E20020_tsugi_no(con, eig)
        d['tsugi_no'], d['tsugi_ren'], d['hatsuban'] = no, ren, h
    if _mo(ire.get('shori')) in ('2', '3') and _su(ire.get('jiskno')):
        d['moto'] = E20020_yomu(con, ire.get('jiskno'), hyo)
    d['midashi'] = E20020_midashi(con, ire.get('seiban') or
                                  (d.get('moto') or {}).get('seiban', ''),
                                  ire.get('workcd') or
                                  (d.get('moto') or {}).get('workcd', ''))
    return d


# ================================================================
#  E20040KO  変更図実績入力 … 工程45
# ================================================================
#   ■ 何をする画面か（C1SS11 処理概要・B2UI11 機能）
#     「画面より変更図実績情報を入力し、設計実績ジャーナルへデータ出力を行う。」
#     「**作図指示Ｎｏ単位に変更図の作業実績を入力する**」
#     処理区分は **1新規／2取消** の2つだけ（工程43 の設計実績入力と違って
#     修正は無い）。取消は作図指示Ｎｏ **または** 実績Ｎｏで呼び出す。
#     使うファイル（C1SS11 資源種）
#       画面 変更図実績入力画面 E20040D
#       参照 受注（鑑）AJUGFL1／受注（項目）AJUKFL1／**作図指示 CZSJFL1**／
#            設計実績ジャーナルL3 CKJSJL3／組織・名称・仕様・作業マスタ
#       更新 設計実績ジャーナル CKJSJL1・CKJSJL2／発番ファイル AHATML1
#
#   ■ **発番区分は 53**（この冊子にはっきり書いてある）
#     工程43 の紙では手書きが「5,8」とも読めたが、こちらの出力項目仕様は
#     「発番区分 ： **53** 発番コード ： パラメータの入力元」と読める。
#     実データ（発番区分53・コード61 の連番4390 ↔ 実績Ｎｏ最大614390）とも
#     合うので、**53 で確定**とした。
#
#   ■ 作業コードの変換（出力項目仕様 A-4）
#     「画面に表示した作業内容のコード（作図指示ファイルの作業コード）の
#       **4桁目を 2を0に、3を1に変換**した作業コード」
#     つまり 作図指示 1403 → 実績 1401、1223 → 1221、1122 → 1120。
#     ∴ **作図指示コードの4桁目 2＝作成／3＝変更**。
#     B-1 ②「作業コードが新規対象に対する作図指示でないこと」＝
#     **4桁目が3（変更）でなければエラー**（ERR003 該当作図指示Ｎｏは
#     変更作図指示ではありません）と読んだ。
#     実データでも 作図指示ファイルの作業コードは
#     1122・1222・1402・1413・1622（＝2）と 1123・1223・1403（＝3）だけ。
E20040_SHORI = {'1': '新規', '2': '取消'}
E20040_KOIRE = {'1': '全項目', '2': '項目選択'}
E20040_SIJI = 'CZSJFP'           # 作図指示ファイル
E20040_HENKAN = {'2': '0', '3': '1'}   # 作業コード4桁目の変換

E20040_ERR = {
    'ERR001': '処理区分に誤りがあります。',
    'ERR002': '該当作図指示Ｎｏが作図指示データに存在しません',
    'ERR003': '該当作図指示Ｎｏは変更作図指示ではありません',
    'ERR004': '該当作図指示Ｎｏが設計実績データに存在しません',
    'ERR005': '実績Ｎｏが設計実績データに存在しません',
    'ERR006': '項目入力に誤りがあります。',
    'ERR007': '項目指定に誤りがあります。',
    'ERR008': 'ＳＥＱに誤りがあります。',
    'ERR009': '開始項目が終了項目より大きくなっています。',
    'ERR010': '開始項目が入力されていません',
    'ERR011': '項目は既に入力されています。',
    'ERR012': '項目が受注データに存在しません。',
    'ERR013': '該当項目が作図指示データに存在しません',
    'ERR014': '日付に誤りがあります。',
    'ERR015': '完了日付は必須入力です。',
    'ERR016': '開始日付が終了日付より大きくなっています。',
    'ERR017': '職場が組織マスタに存在しません',
    'ERR018': '職場を入力して下さい',
    'ERR019': 'ＳＥＱが３０件になりましたので、追加はできません',
    'ERR020': '項目が指示されていません',
    'ERR021': '期間の完了予定日が入力されていません',
    'ERR022': 'エラーが在る為、全項目選択はできません',
    'ERR023': '入力された作業実績入力は既に行われています。',
    'ERR024': '入力された項目は設計実績データに存在します。',
    #   画面項目仕様 G-1 ④「期間(終了) ≦ システム日付であること」には
    #   **メッセージ番号が書かれていない**（①②③にしか付いていない）。
    #   勝手に別の番号を当てず、番号なしのまま出す（方針1-3）。
    'ERR---': '期間（終了）はシステム日付以前であること'
              '（仕様書にメッセージ番号の記載なし）',
}
E20040_MSG = {
    'MSG001': '処理区分を入力してください',
    'MSG002': '作図指示Ｎｏを入力してください',
    'MSG003': '作図指示Ｎｏ、実績Ｎｏのどちらかを入力してください',
    'MSG004': '項目入力を選択してください',
    'MSG005': '項目指定を入力してください',
    'MSG006': 'ＳＥＱを入力してください',
    'MSG007': '指示項目を入力してください',
    'MSG008': '期間等の入力をしてください',
    'MSG009': '実績項目を削除します－確認してください',
    'MSG010': '確認してください',
    'MSG011': '設計実績レコードを削除します－確認してください',
}


def E20040_henkan(workcd):
    """作図指示の作業コード → 実績の作業コード（4桁目 2→0・3→1）。"""
    w = _mo(workcd)
    if len(w) != 4:
        return w
    return w[:3] + E20040_HENKAN.get(w[3], w[3])


def E20040_siji(con, saksno):
    """作図指示Ｎｏの行をぜんぶ返す（製番・作業コードは先頭の行から取る）。"""
    Q = cimdb.Q
    gyo = [dict(r) for r in cimdb.q(
        con, 'SELECT * FROM %s WHERE %s = ? ORDER BY %s, %s'
        % (Q(E20040_SIJI), Q('SAKSNO'), Q('SEIBAN'), Q('KOMOKU')),
        (_mo(saksno),))]
    if not gyo:
        return None
    return {'gyo': gyo, 'seiban': _mo(gyo[0]['SEIBAN']),
            'workcd': _mo(gyo[0]['WORKCD']),
            'kumi': set((_mo(x['SEIBAN']), _su(x['KOMOKU']), _mo(x['WORKCD']))
                        for x in gyo)}


def E20040_jisseki_sagasu(con, saksno='', jiskno='', moto=None):
    """取消のとき、作図指示Ｎｏ または 実績Ｎｏ で設計実績ジャーナルを引く。"""
    Q = cimdb.Q
    hyo = moto or E20020_JOURNAL
    if _su(jiskno):
        r = cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ?'
                     % (Q(hyo), Q('JISKNO')), (_su(jiskno),))
        return [dict(r)] if r else []
    if _mo(saksno):
        return [dict(r) for r in cimdb.q(
            con, 'SELECT * FROM %s WHERE %s = ? ORDER BY %s'
            % (Q(hyo), Q('SAKSNO'), Q('JISKNO')), (_mo(saksno),))]
    return []


def E20040_siji_rei(con, kazu=12):
    """画面で選べるように、**変更作図指示**（4桁目が3）の指示Ｎｏを出す。"""
    Q = cimdb.Q
    out = []
    for r in cimdb.q(con, "SELECT %s AS no, %s AS wc, COUNT(*) AS n FROM %s"
                     " WHERE SUBSTR(%s,4,1) = '3' GROUP BY %s, %s"
                     " ORDER BY %s DESC"
                     % (Q('SAKSNO'), Q('WORKCD'), Q(E20040_SIJI),
                        Q('WORKCD'), Q('SAKSNO'), Q('WORKCD'), Q('SAKSNO')),
                     ()):
        out.append({'saksno': _mo(r['no']), 'workcd': _mo(r['wc']),
                    'kazu': _su(r['n'])})
        if len(out) >= kazu:
            break
    return out


def _e20040_kasanari(a, b, S, E):
    """C1PS13 2.4 ③ の重複チェック（入力 a〜b ／ 入力済 S〜E）。

       仕様書の図のとおり4通り見る。**終了が0のときは終了に開始を代入**する。
         エラー1 ： b≧S かつ b≦E （終了が入力済の範囲内に入っていないか）
         エラー2・3 ： a≧S かつ a≦E （開始が入力済の範囲内に入っていないか）
         エラー4 ： a≦S かつ b≧E （入力済の範囲を包括していないか）
    """
    if b == 0:
        b = a
    if E == 0:
        E = S
    if S <= b <= E:
        return True
    if S <= a <= E:
        return True
    if a <= S and b >= E:
        return True
    return False


def E20040_shiraberu(con, ire, moto=None, kyou=None):
    """変更図実績入力の入力項目チェック（画面項目仕様 C1PS14）。"""
    Q = cimdb.Q
    hyo = moto or E20020_JOURNAL
    a = []
    def ng(ran, no):
        a.append((ran, no, E20040_ERR.get(no, no)))

    shori = _mo(ire.get('shori'))
    if shori not in E20040_SHORI:                      # A-3 ①
        ng('処理区分', 'ERR001')
    saksno = _mo(ire.get('saksno'))
    jiskno = _mo(ire.get('jiskno'))
    ima, _ji = _nichiji(kyou)
    siji = None
    seiban = workcd = ''
    kesu = []

    if shori == '1':                                   # 新規
        if not saksno:
            ng('作図指示Ｎｏ', 'ERR002')
        else:
            siji = E20040_siji(con, saksno)
            if siji is None:                           # B-1 ①
                ng('作図指示Ｎｏ', 'ERR002')
            else:
                seiban, workcd = siji['seiban'], siji['workcd']
                if workcd[3:4] != '3':                 # B-1 ②（変更でない）
                    ng('作図指示Ｎｏ', 'ERR003')
    elif shori == '2':                                 # 取消
        if not saksno and not _su(jiskno):
            ng('作図指示Ｎｏ・実績Ｎｏ', 'ERR004')
        else:
            kesu = E20040_jisseki_sagasu(con, saksno, jiskno, hyo)
            if not kesu:
                ng('実績Ｎｏ' if _su(jiskno) else '作図指示Ｎｏ',
                   'ERR005' if _su(jiskno) else 'ERR004')
            else:
                seiban = _mo(kesu[0]['SEIBAN'])
                workcd = _mo(kesu[0]['WORKCD'])

    # ── D-1 項目入力（1全項目／2項目選択）
    koire = _mo(ire.get('koire'))
    if koire and koire not in E20040_KOIRE:            # D-1 ①
        ng('項目入力', 'ERR006')
    # ── E-1 項目指定
    shitei = _mo(ire.get('koshitei'))
    if shitei and shitei not in E20020_KOSITEI:        # E-1 ①
        ng('項目指定', 'ERR007')

    kou = [k for k in (ire.get('kou') or [])
           if _su(k.get('kaishi')) or _su(k.get('shuryo'))]
    if shori == '1' and koire == '1' and siji:
        #   全項目 … 作図指示ファイルのその指示Ｎｏの項目をぜんぶ使う
        km = sorted(set(_su(x['KOMOKU']) for x in siji['gyo']))
        kou = [{'kaishi': km[0], 'shuryo': km[-1]}] if km else []
    if len(kou) > E20020_SEQ:
        ng('ＳＥＱ', 'ERR019')
        kou = kou[:E20020_SEQ]
    if shori == '1' and not kou:
        ng('指示項目', 'ERR020')

    err_komoku = 0
    sumi = []                       # 入力済の範囲（S〜E）
    for n, k in enumerate(kou, 1):
        s, e = _su(k.get('kaishi')), _su(k.get('shuryo'))
        if s == 0:                                     # E-3 ②
            ng('指示項目 SEQ%d' % n, 'ERR010')
            err_komoku = err_komoku or s
            continue
        if e and s > e:                                # E-3 ①
            ng('指示項目 SEQ%d' % n, 'ERR009')
            err_komoku = err_komoku or s
            continue
        if any(_e20040_kasanari(s, e, S, E) for S, E in sumi):   # E-3 ③
            ng('指示項目 SEQ%d' % n, 'ERR011')
            err_komoku = err_komoku or s
        sumi.append((s, e))
        han = range(s, (e or s) + 1)
        if seiban:
            for x in han:                              # E-3 ④
                t = cimdb.q1(con, 'SELECT %s AS k FROM %s WHERE %s = ? AND %s = ?'
                             % (Q('JYUKOU'), Q('AJUKFP'), Q('SEIBAN'),
                                Q('JYUKOU')), (seiban, x))
                if t is None:
                    ng('指示項目 SEQ%d（項目%d）' % (n, x), 'ERR012')
                    err_komoku = err_komoku or x
                    break
        if shori == '1' and siji:
            for x in han:                              # E-3 ⑤
                if (seiban, x, workcd) not in siji['kumi']:
                    ng('指示項目 SEQ%d（項目%d）' % (n, x), 'ERR013')
                    err_komoku = err_komoku or x
                    break
            jis = E20040_henkan(workcd)
            for x in han:                              # E-3 ⑥
                j = cimdb.q1(con, 'SELECT %s AS k FROM %s WHERE %s = ? AND %s = ?'
                             ' AND %s = ?'
                             % (Q('KJSKBI'), Q('CJISFP'), Q('SEIBAN'),
                                Q('KOMOKU'), Q('WORKCD')), (seiban, x, jis))
                if j is not None and _su(j['k']) != 0:
                    ng('指示項目 SEQ%d（項目%d）' % (n, x), 'ERR023')
                    err_komoku = err_komoku or x
                    break
            if _e20020_kasanaru(con, hyo, seiban, jis, han):     # E-3 ⑦
                ng('指示項目 SEQ%d' % n, 'ERR024')
                err_komoku = err_komoku or s

    #   D-1 ②「エラーが在る為、全項目選択はできません」（ERR022）
    if koire == '1' and a:
        ng('項目入力（全項目）', 'ERR022')

    # ── G-1 期間（**終了日付は必須**・終了≦システム日付）
    ok1, hi1 = _hi_tadashii(ire.get('kaishi_hi'))
    ok2, hi2 = _hi_tadashii(ire.get('shuryo_hi'))
    if not ok1 or not ok2:                             # G-1 ①
        ng('期間', 'ERR014')
    if shori == '1' and not hi2:                       # G-1 ②
        ng('期間（終了）', 'ERR015')
    if hi1 and hi2 and hi1 > hi2:                      # G-1 ③
        ng('期間', 'ERR016')
    if hi2 and hi2 > ima:                              # G-1 ④
        ng('期間（終了）', 'ERR---')
    # ── G-2 職場
    jsyok = _mo(ire.get('jsyok'))
    if jsyok:
        of = jsyok.ljust(4)
        s = cimdb.q1(con, 'SELECT %s AS na FROM %s WHERE %s = ? AND %s = ?'
                     % (Q('BSYNAM'), Q('ASOSMP'), Q('BSYOCD'), Q('TANCD')),
                     (of[:2], of[2:4]))
        if s is None:                                  # G-2 ①
            ng('職場', 'ERR017')
    elif hi2:                                          # G-2 ②
        ng('職場', 'ERR018')

    return {'ayamari': a, 'err_komoku': err_komoku, 'siji': siji,
            'kesu': kesu,
            'atai': {'shori': shori, 'saksno': saksno, 'jiskno': jiskno,
                     'seiban': seiban, 'workcd': workcd,
                     'jisseki_workcd': E20040_henkan(workcd),
                     'kou': kou, 'jsdat': hi1, 'jedat': hi2,
                     'jsyok': jsyok, 'jkosu': ire.get('jkosu')}}


def E20040_dasu(con, shirabe, eigcd='', wsid='GAMEN', moto=None, kyou=None):
    """2.5.1 データ出力処理（新規は登録、取消は削除）。呼ぶ側が ROLLBACK する。"""
    Q = cimdb.Q
    hyo = moto or E20020_JOURNAL
    hi, ji = _nichiji(kyou)
    at = shirabe['atai']
    shori = _mo(at.get('shori'))

    if shori == '2':                                   # 取消
        kesu = shirabe.get('kesu') or []
        n = 0
        for x in kesu:
            c = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ?'
                         % (Q(hyo), Q('JISKNO')), (_su(x['JISKNO']),))
            n += c.rowcount
        return {'shori': '取消', 'kensu': n,
                'jiskno': [_su(x['JISKNO']) for x in kesu],
                'nani': '設計実績ジャーナルから %d件 消しました（OUT=0 DLT=%d）'
                        % (n, n)}

    no, ren, h = E20020_tsugi_no(con, eigcd)
    if no is None:
        return {'shori': '新規', 'jiskno': None, 'kensu': 0,
                'nani': '発番ファイルに 発番区分%s・発番コード%s がありません'
                        % (E20020_HATKBN, eigcd)}
    kou = at.get('kou') or []
    retsu = {'JISKNO': no, 'SAKSNO': at.get('saksno'),
             'SEIBAN': at.get('seiban'),
             'WORKCD': at.get('jisseki_workcd'),      # 4桁目を変換したもの
             'JKOSU': _kosu(at.get('jkosu')),
             'JSDAT': _su(at.get('jsdat')), 'JEDAT': _su(at.get('jedat')),
             'JSYOK': at.get('jsyok'), 'CRTDAY': hi, 'UPDDAY': 0,
             'UPDTIM': ji, 'WSID': wsid}
    for i in range(1, E20345_TABLE + 1):
        k = kou[i - 1] if i <= len(kou) else None
        retsu['SKOMOK_%d' % i] = _su(k.get('kaishi')) if k else 0
        retsu['EKOMOK_%d' % i] = _su(k.get('shuryo')) if k else 0
    na = ', '.join(Q(k) for k in retsu)
    ato = ', '.join('?' for _ in retsu)
    c = cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)' % (Q(hyo), na, ato),
                 tuple(retsu.values()))
    cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
             ' WHERE %s = ? AND TRIM(%s) = ?'
             % (Q(E20020_HATUBAN), Q('RENBAN'), Q('UPDDAY'), Q('UPDTIM'),
                Q('WSID'), Q('HATKBN'), Q('HATUCD')),
             (ren, hi, ji, wsid, E20020_HATKBN, _mo(eigcd)))
    return {'shori': '新規', 'jiskno': no, 'renban': ren, 'kensu': c.rowcount,
            'nani': '実績Ｎｏ %d で入れました（作業コード %s → %s・'
                    '発番ファイルの連番を %d にしました）'
                    % (no, at.get('workcd'), at.get('jisseki_workcd'), ren)}


def E20040_gamen(con, ire=None, moto=None, kyou=None):
    """変更図実績入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    hyo = moto or E20020_JOURNAL
    eig = _mo(ire.get('eigcd'))
    hi, _ji = _nichiji(kyou)
    d = {'ire': ire, 'hyo': hyo, 'eigcd': eig,
         'shori_hyo': E20040_SHORI, 'koire_hyo': E20040_KOIRE,
         'koshitei_hyo': E20020_KOSITEI, 'seq': E20020_SEQ,
         'msg': E20040_MSG, 'eigyo': E20020_eigyo(con),
         'siji_rei': E20040_siji_rei(con),
         'kyou6': '%06d' % (hi % 1000000)}
    d['honntai_kazu'] = _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % cimdb.Q(E20020_JOURNAL))['n'])
    d['copy_kazu'] = _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % cimdb.Q(E20345_COPY))['n'])
    if eig:
        no, ren, h = E20020_tsugi_no(con, eig)
        d['tsugi_no'], d['tsugi_ren'] = no, ren
    siji = E20040_siji(con, ire.get('saksno')) if _mo(ire.get('saksno')) else None
    d['siji'] = siji
    seiban = siji['seiban'] if siji else ''
    workcd = siji['workcd'] if siji else ''
    if _mo(ire.get('shori')) == '2':
        k = E20040_jisseki_sagasu(con, ire.get('saksno'), ire.get('jiskno'), hyo)
        d['kesu'] = k
        if k:
            seiban = _mo(k[0]['SEIBAN'])
            workcd = _mo(k[0]['WORKCD'])
    d['jisseki_workcd'] = E20040_henkan(workcd)
    d['midashi'] = E20020_midashi(con, seiban, workcd)
    d['seiban'], d['workcd'] = seiban, workcd
    return d


# ================================================================
#  E20030KO  製作情報入力 … 工程60
# ================================================================
#   仕様書 Ｅ２００３０ＫＯ（15ページ）
#     C1SS11 概要／C1PS12 モジュール構成図／C1PS13 処理定義×3／
#     C1PS14 画面項目仕様×2／C1PS15 出力項目仕様／C1PS18 メッセージ×2／
#     B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表
#
#   ■ 何をする画面か（C1SS11 処理概要）
#     「製番・項目毎に内容数、鈑金寸法、ダクト、木板寸法、ユニット登録の
#       入力を行う。」
#
#   ■ 使うファイル（C1SS11 資源種）
#     参照  受注（鑑）ファイル AJUGFL1 ＝ ＡＪＵＧＦＰ
#           ユニット構成マスタ CUNIML1 ＝ ＣＵＮＩＭＰ
#           名称マスタ         ANAMML1 ＝ ＡＮＡＭＭＰ（名称区分 '41'）
#           組織マスタ         ASOSML1 ＝ ＡＳＯＳＭＰ
#           仕様マスタ         ASIYML1 ＝ ＡＳＩＹＭＰ
#     更新  受注（項目）ファイル AJUKFL1 ＝ ＡＪＵＫＦＰ
#           ユニット管理ファイル CUNIFL1 ＝ ＣＵＮＩＦＰ
#           （赤字の追記「製情連携対象ジャーナル CFKSJL1」は中身が無い＝0件）
#
#   ■ 画面の流れ（C1PS12／B2UI11 画面遷移図）
#     画面1 製番・項目 → 画面2 件名〜仕様を出して処理区分
#       処理区分 1.寸法入力 or 3.双方入力 → 画面3（寸法）
#       処理区分 2.ユニット入力           → 画面4（ユニット登録の処理区分）
#       → 画面5 コード入力 → 画面6 確認 → データ出力
E20030_SHORI = {'1': '寸法入力', '2': 'ユニット入力', '3': '双方入力'}
E20030_USHORI = {'1': '追加', '2': '変更', '3': '削除', '4': '置換'}
E20030_MOKUSYU = {'1': 'ラワン', '2': '堅木'}
E20030_KAMI = 'AJUGFP'      # 受注（鑑）ファイル
E20030_KOMOKU = 'AJUKFP'    # 受注（項目）ファイル
E20030_UNIT = 'CUNIFP'      # ユニット管理ファイル
E20030_UNIMAS = 'CUNIMP'    # ユニット構成マスタ
E20030_BANMAS = 'ABANMP'    # 鈑金塗装価格マスタ
E20030_SIYMAS = 'ASIYMP'    # 仕様マスタ
E20030_SOSMAS = 'ASOSMP'    # 組織マスタ
E20030_MAX = 10             # ユニットは10件まで（ERR009）

#   C1PS18 画面メッセージ定義（そのまま）
E20030_ERR = {
    'ERR001': '製番に誤りがあります。',
    'ERR002': '項目に誤りがあります。',
    'ERR003': '処理区分に誤りがあります。',
    'ERR004': '大中仕様分類に誤りがあります。',
    'ERR005': '選択コードに誤りがあります。',
    'ERR006': 'ＢＯＸは同種類入力は出来ません。',
    'ERR007': '変更コードに誤りがあります。',
    'ERR008': '入力されたユニットは既に存在します。',
    'ERR009': 'ユニットは10件以上登録できません。',
    'ERR010': '木板種別に誤りがあります。',
    'ERR011': '選択コードと変更コードに同じコードが入力されています。',
    'ERR012': 'ユニットタイプが違っています。',
}
E20030_MSG = {
    'MSG001': '製番、項目を入力してください。',
    'MSG002': '処理区分を入力してください。',
    'MSG003': '内容数を入力してください。',
    'MSG004': '選択コードを入力してください。',
    'MSG005': '大中仕様分類を入力してください。',
    'MSG006': '確認してください。',
}
#   仕様書の画面項目仕様 C-5 ①（変更コードが名称マスタに無い）には
#   「ＥＲＲ００８」と印字されているが、ＥＲＲ００８の本文は
#   「入力されたユニットは既に存在します。」で条件に合わない。
#   本文が合う ＥＲＲ００７「変更コードに誤りがあります。」を当てた。
#   （村上様への確認事項。画面にもこの注記を出す。）
E20030_C5_CHUKI = ('仕様書 C1PS14 の C-5 ①には ＥＲＲ００８ と印字されていますが、'
                   'ＥＲＲ００８の本文「入力されたユニットは既に存在します。」は'
                   'この条件（名称マスタに無い）に合わないため、'
                   'ＥＲＲ００７「変更コードに誤りがあります。」を当てています。')


def E20030_kami(con, seiban):
    """受注（鑑）ファイルを製番で読む。"""
    Q = cimdb.Q
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                    % (Q(E20030_KAMI), Q('SEIBAN')), (_mo(seiban),))


def E20030_komoku(con, seiban, komoku):
    """受注（項目）ファイルを製番＋項目で読む。"""
    Q = cimdb.Q
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                    % (Q(E20030_KOMOKU), Q('SEIBAN'), Q('JYUKOU')),
                    (_mo(seiban), _su(komoku)))


def E20030_midashi(con, kami, komoku):
    """画面の A-4〜A-8（件名・担当営業・製品名・仕様）を作る。"""
    Q = cimdb.Q
    d = {'kenmei': '', 'tantou': '', 'seimei': '', 'siyou': ''}
    if not kami:
        return d
    #   A-4 件名＝受注（鑑）の件名の頭15文字
    d['kenmei'] = _mo(kami['KENMEI'])[:15]
    #   A-5 担当営業＝組織マスタの担当者名係名漢字（鑑の部所コード＋係コード）
    r = cimdb.q1(con, 'SELECT %s AS b, %s AS t FROM %s WHERE TRIM(%s) = ?'
                 ' AND TRIM(%s) = ?'
                 % (Q('BSYNAM'), Q('TANNAM'), Q(E20030_SOSMAS),
                    Q('BSYOCD'), Q('TANCD')),
                 (_mo(kami['BSYOCD']), _mo(kami['KKRICD'])))
    if r:
        d['tantou'] = _mo(r['t']) or _mo(r['b'])
    #   A-8 仕様1または仕様2＝仕様マスタの仕様名称
    na = []
    for c in ('SIYOU1', 'SIYOU2'):
        cd = _mo(kami[c])
        if not cd:
            continue
        s = cimdb.q1(con, 'SELECT %s AS n FROM %s WHERE TRIM(%s) = ?'
                     % (Q('SIYONA'), Q(E20030_SIYMAS), Q('SIYOCD')), (cd,))
        na.append('%s %s' % (cd, _mo(s['n']) if s else ''))
    d['siyou'] = '／'.join(na)
    #   A-7 製品名＝受注（項目）の製品名
    if komoku:
        d['seimei'] = _mo(komoku['SEIMEI'])
    return d


def E20030_nouki(komoku, cd):
    """C-9 納期。ユニット追加のときは受注（項目）ファイルの納期欄を見る。

      選択コード 10〜13 → ＢＯＸ納期 ／ 20 → ＣＨ納期 ／
                30〜31 → ダクト納期 ／ それ以外 → 完成品納期
      但し ＢＯＸ・ＣＨ・ダクト納期が 0 のときは完成品納期から。
    """
    if not komoku:
        return 0
    kan = _su(komoku['KANNOK'])
    cd = _mo(cd)
    if cd in ('10', '11', '12', '13'):
        v = _su(komoku['BOXNOK'])
    elif cd == '20':
        v = _su(komoku['CHNOKI'])
    elif cd in ('30', '31'):
        v = _su(komoku['DCTNOK'])
    else:
        return kan
    return v or kan


def E20030_tosou(con, tyubcd, siyou1, w, h, d):
    """出力項目仕様 A-11 塗装標準工数。

      面積（平方mm）＝ ((W*H)+(W*D)+(H*D)) * 2
      塗装標準工数  ＝ 面積 * 塗装標準工数（鈑金塗装価格マスタ・大分類＝
                       函体中分類コードの頭1桁） * 仕様掛率(3)（受注（鑑）の
                       仕様1で仕様マスタ） / 1000000
      小数第2位以下は切り捨て（実データ 50,745件のうち 92.6% が一致）。
    """
    Q = cimdb.Q
    w, h, d = _su(w), _su(h), _su(d)
    men = ((w * h) + (w * d) + (h * d)) * 2
    b = cimdb.q1(con, 'SELECT %s AS k FROM %s WHERE TRIM(%s) = ?'
                 % (Q('TOKOSU'), Q(E20030_BANMAS), Q('DAIBCD')),
                 (_mo(tyubcd)[:1],))
    y = cimdb.q1(con, 'SELECT %s AS r FROM %s WHERE TRIM(%s) = ?'
                 % (Q('SIRITU_3'), Q(E20030_SIYMAS), Q('SIYOCD')),
                 (_mo(siyou1),))
    tk = decimal.Decimal(b['k'] or 0) if b else decimal.Decimal(0)
    r3 = decimal.Decimal(y['r'] or 0) if y else decimal.Decimal(0)
    v = decimal.Decimal(men) * tk * r3 / decimal.Decimal(1000000)
    kiri = v.quantize(decimal.Decimal('0.1'), rounding=decimal.ROUND_DOWN)
    return {'menseki': men, 'tanka': tk, 'kakeritu': r3,
            'nama': v, 'tosou': kiri}


def E20030_kousei(con, dtrui):
    """ユニット構成マスタ（大中分類3桁）→ ユニットコードの並び。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                 % (Q(E20030_UNIMAS), Q('DTRUI')), (_mo(dtrui),))
    if not r:
        return None
    return [_mo(r['UNITCD_%d' % i]) for i in range(1, E20030_MAX + 1)
            if _mo(r['UNITCD_%d' % i])]


def E20030_unit(con, seiban, komoku):
    """ユニット管理ファイルから、この製番・項目のユニットを最高10件。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS cd, %s AS nk FROM %s WHERE TRIM(%s) = ? AND %s = ?'
           ' ORDER BY %s' % (Q('UNITCD'), Q('UNOUKI'), Q(E20030_UNIT),
                             Q('SEIBAN'), Q('KOMOKU'), Q('UNITCD')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, E20030_MAX),
                     (_mo(seiban), _su(komoku))):
        out.append({'cd': _mo(r['cd']), 'nouki': _su(r['nk'])})
    return out


def _e20030_namae(hyo, tbl):
    """表の各行に名称マスタ'41'の漢字名称の頭10文字を付ける。"""
    for t in tbl:
        t['na'] = _meisho_atari(hyo, t['cd'])[:10]
    return tbl


def E20030_hyouji(con, seiban, komoku, kom_row):
    """画面1 ④⑤：ユニット管理から持ってくる。無ければユニット構成マスタから。"""
    tbl = E20030_unit(con, seiban, komoku)
    moto = 'ユニット管理ファイル'
    if not tbl and kom_row is not None:
        cds = E20030_kousei(con, _mo(kom_row['TYUBCD'])[:3])
        if cds:
            tbl = [{'cd': c, 'nouki': E20030_nouki(kom_row, c)} for c in cds]
            moto = ('ユニット構成マスタ（該当レコードが無いので中分類コードの'
                    '頭3桁 %s から）' % _mo(kom_row['TYUBCD'])[:3])
        else:
            moto = 'ユニット管理ファイルにも構成マスタにもありません'
    return tbl, moto


def E20030_tbl_sousa(con, tbl, ushori, sentaku, henkou, daichu, kom_row):
    """2・0・5・1 コード入力処理。1回ぶんのユニット操作を表に当てる。

      返りは (新しい表, [(欄, メッセージ番号, 注記)...])。
    """
    hyo = meisho_hiku(con, NAM_UNIT)
    ayamari = []
    tbl = [dict(t) for t in tbl]

    def ng(ran, ban, chuki=''):
        ayamari.append((ran, ban, chuki))

    sentaku, henkou, daichu = _mo(sentaku), _mo(henkou), _mo(daichu)
    aru = [t['cd'] for t in tbl]

    if ushori == '4':
        #   置換：大中仕様分類でユニット構成マスタを読み直して丸ごと入れ替え
        if not daichu:
            return tbl, ayamari
        cds = E20030_kousei(con, daichu)
        if cds is None:
            ng('大中仕様分類', 'ERR004')
            return tbl, ayamari
        return ([{'cd': c, 'nouki': E20030_nouki(kom_row, c)} for c in cds],
                ayamari)

    if not sentaku:
        return tbl, ayamari
    #   C-3 ① 名称マスタ（'41'＋選択コード）に無ければエラー
    if not _meisho_atari(hyo, sentaku):
        ng('選択コード', 'ERR005')
        return tbl, ayamari

    if ushori == '1':
        #   C-3 ② 表示中のＢＯＸと同種類（頭1桁が1）は入れられない
        if sentaku[:1] == '1' and any(c[:1] == '1' for c in aru):
            ng('選択コード', 'ERR006')
        if sentaku in aru:
            ng('選択コード', 'ERR008')
        if len(tbl) >= E20030_MAX:
            ng('選択コード', 'ERR009')
        if not ayamari:
            tbl.append({'cd': sentaku,
                        'nouki': E20030_nouki(kom_row, sentaku)})
    elif ushori == '2':
        if sentaku not in aru:
            ng('選択コード', 'ERR005')
        if not henkou:
            return tbl, ayamari
        #   C-5 ①（仕様書は ERR008 と印字。本文が合う ERR007 を当てた）
        if not _meisho_atari(hyo, henkou):
            ng('変更コード', 'ERR007', E20030_C5_CHUKI)
        if sentaku == henkou:
            ng('変更コード', 'ERR011')
        if henkou in aru:
            ng('変更コード', 'ERR008')
        #   C-5 ③ 変更のとき頭1桁が等しくないとエラー
        if sentaku[:1] != henkou[:1]:
            ng('変更コード', 'ERR012')
        if not ayamari:
            for t in tbl:
                if t['cd'] == sentaku:
                    t['cd'] = henkou      # 納期はそのまま引き継ぐ
                    break
    elif ushori == '3':
        if sentaku not in aru:
            ng('選択コード', 'ERR005')
        else:
            tbl = [t for t in tbl if t['cd'] != sentaku]   # 詰めて表示
    return _e20030_namae(hyo, tbl), ayamari


def E20030_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる。返りは誤りの一覧と、出力する値。"""
    ire = dict(ire or {})
    a = []

    def ng(ran, ban, chuki=''):
        a.append((ran, ban, chuki))

    seiban = _mo(ire.get('seiban'))
    komoku = _mo(ire.get('komoku'))
    shori = _mo(ire.get('shori'))
    ushori = _mo(ire.get('ushori'))

    #   A-3 製番（受注（鑑）が読めなければ ERR001）
    kami = E20030_kami(con, seiban) if seiban else None
    if not kami:
        ng('製番', 'ERR001')
    #   A-6 項目（受注（項目）が読めなければ ERR002）
    kom = E20030_komoku(con, seiban, komoku) if (kami and komoku) else None
    if kami and not kom:
        ng('項目', 'ERR002')
    #   処理区分（項目定義表 No.9・1〜3）
    if shori not in E20030_SHORI:
        ng('処理区分', 'ERR003')

    midashi = E20030_midashi(con, kami, kom)
    tbl, moto = ([], '') if not kom else E20030_hyouji(con, seiban, komoku, kom)
    hyo = meisho_hiku(con, NAM_UNIT)
    tbl = _e20030_namae(hyo, tbl)

    sunpo = {}
    if shori in ('1', '3'):
        #   B-1〜B-8（寸法）。初期値は技術寸法、無ければ営業寸法から
        #   （E20030_hatsu）。ここは画面から返ってきた値を受ける。
        sunpo = {
            'naisu1': _mo(ire.get('naisu1')),
            'naisu2': _su(ire.get('naisu2')),
            'bankw': _su(ire.get('bankw')), 'bankh': _su(ire.get('bankh')),
            'bankd': _su(ire.get('bankd')),
            'dct1w': _su(ire.get('dct1w')), 'dct1h': _su(ire.get('dct1h')),
            'dct1d': _su(ire.get('dct1d')),
            'dct2w': _su(ire.get('dct2w')), 'dct2h': _su(ire.get('dct2h')),
            'dct2d': _su(ire.get('dct2d')),
            'moku1w': _su(ire.get('moku1w')), 'moku1h': _su(ire.get('moku1h')),
            'moku1d': _su(ire.get('moku1d')),
            'moku2w': _su(ire.get('moku2w')), 'moku2h': _su(ire.get('moku2h')),
            'moku2d': _su(ire.get('moku2d')),
            'moku3w': _su(ire.get('moku3w')), 'moku3h': _su(ire.get('moku3h')),
            'moku3d': _su(ire.get('moku3d')),
            'moksyu': _mo(ire.get('moksyu')),
        }
        #   B-8 木板種別は "1" or "2" 以外ならエラー
        #   （実データは全件 0＝未入力なので、空と 0 は入力なしとして扱う）
        if sunpo['moksyu'] not in ('', '0') \
                and sunpo['moksyu'] not in E20030_MOKUSYU:
            ng('木板種別', 'ERR010')
    if shori in ('2', '3'):
        #   C-1 ユニット登録の処理区分（1.追加〜4.置換 以外はエラー）
        if ushori and ushori not in E20030_USHORI:
            ng('ユニット登録の処理区分', 'ERR003')
        elif ushori and kom:
            tbl, b = E20030_tbl_sousa(con, tbl, ushori, ire.get('sentaku'),
                                      ire.get('henkou'), ire.get('daichu'),
                                      kom)
            a.extend(b)

    tosou = None
    if kom and shori in ('1', '3'):
        tosou = E20030_tosou(con, _mo(kom['TYUBCD']), _mo(kami['SIYOU1']),
                             sunpo['bankw'], sunpo['bankh'], sunpo['bankd'])
    return {'ayamari': a, 'kami': kami, 'komoku': kom, 'midashi': midashi,
            'tbl': tbl, 'tbl_moto': moto, 'sunpo': sunpo, 'tosou': tosou,
            'seiban': seiban, 'komokuno': _su(komoku), 'shori': shori,
            'ushori': ushori}


def E20030_hatsu(con, seiban, komoku):
    """画面3 の初期値（B-1〜B-8）。技術寸法が無ければ営業寸法から。"""
    k = E20030_komoku(con, seiban, komoku)
    if not k:
        return {}
    w, h, d = _su(k['BANKWG']), _su(k['BANKHG']), _su(k['BANKDG'])
    moto = '技術鈑金寸法'
    if not (w or h or d):
        w, h, d = _su(k['BANKWE']), _su(k['BANKHE']), _su(k['BANKDE'])
        moto = '営業鈑金寸法（技術鈑金寸法が無いため）'
    return {'naisu1': _mo(k['NAISU1']), 'naisu2': _su(k['NAISU2']),
            'bankw': w, 'bankh': h, 'bankd': d, 'bank_moto': moto,
            'dct1w': _su(k['DCT1W']), 'dct1h': _su(k['DCT1H']),
            'dct1d': _su(k['DCT1D']),
            'dct2w': _su(k['DCT2W']), 'dct2h': _su(k['DCT2H']),
            'dct2d': _su(k['DCT2D']),
            'moku1w': _su(k['MOKU1W']), 'moku1h': _su(k['MOKU1H']),
            'moku1d': _su(k['MOKU1D']),
            'moku2w': _su(k['MOKU2W']), 'moku2h': _su(k['MOKU2H']),
            'moku2d': _su(k['MOKU2D']),
            'moku3w': _su(k['MOKU3W']), 'moku3h': _su(k['MOKU3H']),
            'moku3d': _su(k['MOKU3D']),
            'moksyu': _mo(k['MOKSYU']), 'thkosu': k['THKOSU']}


def E20030_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """2・0・6・1 データ出力処理。

      受注（項目）ファイル   … 処理区分が 1.寸法入力 or 3.双方入力 のとき更新
      ユニット管理ファイル   … 処理区分が 2.ユニット入力 or 3.双方入力 のとき更新
                               （ワークの全レコードをユニット管理へ）
    """
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    hi, ji = _nichiji(kyou)
    seiban, komoku = shirabe['seiban'], shirabe['komokuno']
    nani = []
    kom_kensu = uni_kesu = uni_kensu = 0

    if shirabe['shori'] in ('1', '3'):
        s, t = shirabe['sunpo'], shirabe['tosou']
        ran = [('NAISU1', s['naisu1']), ('NAISU2', s['naisu2']),
               ('BANKWG', s['bankw']), ('BANKHG', s['bankh']),
               ('BANKDG', s['bankd']),
               ('DCT1W', s['dct1w']), ('DCT1H', s['dct1h']),
               ('DCT1D', s['dct1d']),
               ('DCT2W', s['dct2w']), ('DCT2H', s['dct2h']),
               ('DCT2D', s['dct2d']),
               ('MOKU1W', s['moku1w']), ('MOKU1H', s['moku1h']),
               ('MOKU1D', s['moku1d']),
               ('MOKU2W', s['moku2w']), ('MOKU2H', s['moku2h']),
               ('MOKU2D', s['moku2d']),
               ('MOKU3W', s['moku3w']), ('MOKU3H', s['moku3h']),
               ('MOKU3D', s['moku3d']),
               ('MOKSYU', _su(s['moksyu'])),
               ('THKOSU', t['tosou'] if t else 0),
               ('UPDDAY', hi), ('UPDTIM', ji), ('WSID', wsid)]
        c = cimdb.ex(con, 'UPDATE %s SET %s WHERE TRIM(%s) = ? AND %s = ?'
                     % (Q(E20030_KOMOKU),
                        ', '.join('%s = ?' % Q(k) for k, _v in ran),
                        Q('SEIBAN'), Q('JYUKOU')),
                     tuple(v for _k, v in ran) + (seiban, komoku))
        kom_kensu = c.rowcount
        nani.append('受注（項目）ファイルを %d件 更新（塗装標準工数 %s）'
                    % (kom_kensu, shirabe['tosou']['tosou']
                       if shirabe['tosou'] else 0))

    if shirabe['shori'] in ('2', '3'):
        #   ワークユニット管理ファイルの全レコードをユニット管理ファイルへ。
        #   （画面で消したユニットが残らないよう、製番＋項目ぶんを入れ替える）
        c = cimdb.ex(con, 'DELETE FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                     % (Q(E20030_UNIT), Q('SEIBAN'), Q('KOMOKU')),
                     (seiban, komoku))
        uni_kesu = c.rowcount
        for t in shirabe['tbl']:
            cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s)'
                     ' VALUES (?, ?, ?, ?, ?, ?, ?)'
                     % (Q(E20030_UNIT), Q('SEIBAN'), Q('KOMOKU'), Q('UNITCD'),
                        Q('UNOUKI'), Q('CRTDAY'), Q('UPDDAY'), Q('WSID')),
                     (seiban, komoku, t['cd'], t['nouki'], hi, hi, wsid))
            uni_kensu += 1
        nani.append('ユニット管理ファイルを入れ替え（消した %d件 → 入れた %d件）'
                    % (uni_kesu, uni_kensu))
    return {'kom_kensu': kom_kensu, 'uni_kesu': uni_kesu,
            'uni_kensu': uni_kensu, 'nani': '／'.join(nani)}


def E20030_rei(con, kazu=12):
    """画面の練習用に、ユニットが入っている製番・項目をいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT U.%s AS s, U.%s AS k, COUNT(*) AS n FROM %s U'
           ' JOIN %s K ON TRIM(K.%s) = TRIM(U.%s) AND K.%s = U.%s'
           ' WHERE K.%s <> 0 GROUP BY U.%s, U.%s ORDER BY U.%s DESC'
           % (Q('SEIBAN'), Q('KOMOKU'), Q(E20030_UNIT), Q(E20030_KOMOKU),
              Q('SEIBAN'), Q('SEIBAN'), Q('JYUKOU'), Q('KOMOKU'),
              Q('BANKWG'), Q('SEIBAN'), Q('KOMOKU'), Q('SEIBAN')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        out.append({'seiban': _mo(r['s']), 'komoku': _su(r['k']),
                    'kazu': _su(r['n'])})
    return out


def E20030_gamen(con, ire=None, kyou=None):
    """製作情報入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    d = {'ire': ire, 'shori_hyo': E20030_SHORI, 'ushori_hyo': E20030_USHORI,
         'moksyu_hyo': E20030_MOKUSYU, 'msg': E20030_MSG, 'err': E20030_ERR,
         'c5_chuki': E20030_C5_CHUKI, 'rei': E20030_rei(con),
         'kyou': hi, 'saidai': E20030_MAX}
    seiban, komoku = _mo(ire.get('seiban')), _mo(ire.get('komoku'))
    kami = E20030_kami(con, seiban) if seiban else None
    kom = E20030_komoku(con, seiban, komoku) if (kami and komoku) else None
    d['kami'], d['komoku_rec'] = kami, kom
    d['midashi'] = E20030_midashi(con, kami, kom)
    d['hatsu'] = E20030_hatsu(con, seiban, komoku) if kom else {}
    if kom:
        tbl, moto = E20030_hyouji(con, seiban, komoku, kom)
        d['tbl'] = _e20030_namae(meisho_hiku(con, NAM_UNIT), tbl)
        d['tbl_moto'] = moto
        d['nouki_moto'] = {'BOX納期': _su(kom['BOXNOK']),
                           'ＣＨ納期': _su(kom['CHNOKI']),
                           'ダクト納期': _su(kom['DCTNOK']),
                           '完成品納期': _su(kom['KANNOK'])}
    else:
        d['tbl'], d['tbl_moto'], d['nouki_moto'] = [], '', {}
    return d


# ================================================================
#  E20350KO 作図指示取消入力 ／ E20360KP 作図指示取消プルーフリスト … 工程50
# ================================================================
#   ＣＬ CE2Z0350.CL → E20350KO（画面）→ E20360KP（プルーフリスト）
#
#   ■ Ｅ２０３５０ＫＯ（5ページ）
#     C1SS11 概要／修正履歴台帳／C1PS14 画面項目仕様／C1PS15 出力項目仕様／
#     B2UI11 画面レイアウト
#     ※ この冊子には **C1PS13 プログラム処理定義も C1PS18 画面メッセージ定義も
#        入っていない**。メッセージ番号は画面項目仕様に書いてあるが、本文は
#        別冊にもこの冊子にも無いので、**同じ画面系の冊子（Ｅ２００２０ＫＯ
#        設計実績入力／Ｅ２００４０ＫＯ 変更図実績入力）で条件がそっくり同じ
#        ものの本文を当てた**。当てた行は E20350_MOTO に印を付けてある。
#     処理概要：「画面より、作図指示取消情報を入力し、作図指示取消データを
#                作成する。」
#     使うファイル
#       参照  受注（鑑）ＡＪＵＧＦＰ／受注（項目）ＡＪＵＫＦＰ／
#             組織マスタ ＡＳＯＳＭＰ／仕様マスタ ＡＳＩＹＭＰ／
#             作業マスタ ＣＳＡＧＭＰ／名称マスタ ＡＮＡＭＭＰ
#       更新  作図指示取消ファイル ＣＺＴＲＦＰ（ＯＵＴ＝追加）
#             作図指示ファイル     ＣＺＳＪＦＰ（ＤＬＴ＝削除）
#             作業実績ファイル     ＣＪＩＳＦＰ（ＵＰＤ）… 下の【未確定】参照
#
#   ■ 修正履歴台帳（93.11.19・赤松様）
#     「変更作業の作図指示でも取消出来る様に修正した（ＰＧミス）」
#     ＝ 画面項目仕様 Ｂ－１ ②「作業コードの4桁目が "2" であること」は
#        **あとから 2 と 3 の両方を通すように直された**。
#     実データがこれを裏付ける：作図指示取消ファイルに残っている唯一の1件は
#        作図指示Ｎｏ 40W003・製番 625015・項目 2・**作業コード 1403**（末尾3＝変更）。
#     なので**末尾 2 と 3 の両方を通す**（修正後のすがた）。
#
#   ■【未確定】作業実績ファイルの更新内容
#     表示メッセージに「ＣＪＩＳＦＬ１ ＵＰＤ＝件数」とあるのに、
#     **何をどう更新するかを書いた紙がこの冊子に無い**（出力項目仕様は
#     作図指示取消ファイルのぶんだけ）。推測で書かないので、ここでは
#     **作業実績ファイルは触らない**。村上様への確認事項。
#     手がかり（実データ）：上の唯一の取消 40W003 に対応する作業実績
#       （製番625015・項目2・作業1403）は **取消区分が空のまま**だったので、
#       少なくとも「取消区分に 1 を立てる」ではない。
E20350_SIJI = 'CZSJFP'       # 作図指示ファイル
E20350_TORI = 'CZTRFP'       # 作図指示取消ファイル
E20350_JISSEKI = 'CJISFP'    # 作業実績ファイル
E20350_SAGYO = 'CSAGMP'      # 作業マスタ
E20350_KOSITEI = {'1': '追加', '2': '修正', '3': '取消'}
E20350_SEQ = 30
E20350_TORIKESI = '3'        # 受注（鑑）の状態区分がこれなら受注取消

#   画面項目仕様 C1PS14 に書かれている番号。本文の出どころは E20350_MOTO。
E20350_ERR = {
    'ERR001': '製番が受注データに存在しません。',
    'ERR002': '入力製番は受注取消になっています。',
    'ERR007': '項目指定に誤りがあります。',
    'ERR008': 'ＳＥＱに誤りがあります。',
    'ERR009': '開始項目が終了項目より大きくなっています。',
    'ERR010': '開始項目と終了項目に同じ項目Ｎｏは入力できません。'
              '開始項目だけを入力して下さい。',
    'ERR011': '開始項目が入力されていません。',
    'ERR012': '項目は既に入力されています。',
    'ERR013': '項目が受注データに存在しません。',
    'ERR014': '入力された項目は取消になっています。',
    #   Ｂ－１ ①②には**メッセージ番号が書かれていない**ので番号なしで出す。
    'ERR--1': '作図指示ファイルに存在する作図指示Ｎｏであること'
              '（仕様書にメッセージ番号の記載なし）',
    'ERR--2': '作図指示ファイルの作業コードの4桁目が "2"（新規）または'
              ' "3"（変更）であること'
              '（仕様書にメッセージ番号の記載なし。'
              '"3" は 93.11.19 の修正で通るようになった）',
    'ERR--3': '該当項目が作図指示ファイルに存在し、かつ作業コードの4桁目が'
              ' "2" または "3" であること（仕様書にメッセージ番号の記載なし）',
}
#   本文をどこから持ってきたか（＝そのまま信用しないための印）
E20350_MOTO = {
    'ERR001': 'Ｅ２００２０ＫＯ ERR003（条件が同じ）',
    'ERR002': 'Ｅ２００２０ＫＯ ERR004（条件が同じ）',
    'ERR007': 'Ｅ２００４０ＫＯ ERR007（条件が同じ）',
    'ERR008': 'Ｅ２００４０ＫＯ ERR008（条件が同じ）',
    'ERR009': 'Ｅ２００４０ＫＯ ERR009（条件が同じ）',
    'ERR010': 'Ｅ２００２０ＫＯ ERR009（条件が同じ）',
    'ERR011': 'Ｅ２００４０ＫＯ ERR010（条件が同じ）',
    'ERR012': 'Ｅ２００４０ＫＯ ERR011（条件が同じ）',
    'ERR013': 'Ｅ２００４０ＫＯ ERR012（条件が同じ）',
    'ERR014': '条件から起こした（同じ本文が見あたらない）',
}


def E20350_sue(workcd):
    """作業コードの4桁目（2＝新規作図・3＝変更作図）。"""
    w = _mo(workcd)
    return w[3:4] if len(w) >= 4 else ''


def E20350_sagyo_na(con, workcd):
    """作業マスタ ＣＳＡＧＭＰ の作業名称。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS n FROM %s WHERE TRIM(%s) = ?'
                 % (Q('WNEI'), Q(E20350_SAGYO), Q('WORKCD')), (_mo(workcd),))
    return _mo(r['n']) if r else ''


def E20350_siji(con, saksno):
    """作図指示ファイルを作図指示Ｎｏで読む（1Ｎｏに複数項目ある）。"""
    Q = cimdb.Q
    gyo = list(cimdb.q(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? ORDER BY %s'
                       % (Q(E20350_SIJI), Q('SAKSNO'), Q('KOMOKU')),
                       (_mo(saksno),)))
    if not gyo:
        return None
    return {'saksno': _mo(saksno), 'seiban': _mo(gyo[0]['SEIBAN']),
            'workcd': _mo(gyo[0]['WORKCD']), 'gyo': gyo,
            'komoku': [_su(x['KOMOKU']) for x in gyo]}


def E20350_rei(con, kazu=12):
    """画面の練習用に、取消できそうな作図指示Ｎｏをいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS no, %s AS w, COUNT(*) AS n FROM %s'
           ' GROUP BY %s, %s ORDER BY %s DESC'
           % (Q('SAKSNO'), Q('WORKCD'), Q(E20350_SIJI), Q('SAKSNO'),
              Q('WORKCD'), Q('SAKSNO')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        out.append({'saksno': _mo(r['no']), 'workcd': _mo(r['w']),
                    'kazu': _su(r['n']), 'sue': E20350_sue(r['w'])})
    return out


def E20350_midashi(con, seiban, workcd):
    """画面の B-2・D-1〜D-3（作業内容・件名・担当営業・仕様）。"""
    Q = cimdb.Q
    d = {'sagyona': E20350_sagyo_na(con, workcd), 'kenmei': '',
         'tantou': '', 'siyou': '', 'jyokbn': ''}
    k = E20030_kami(con, seiban) if _mo(seiban) else None
    if not k:
        return d
    d['jyokbn'] = _mo(k['JYOKBN'])
    #   D-1 件名＝受注（鑑）の件名の先頭15桁
    d['kenmei'] = _mo(k['KENMEI'])[:15]
    #   D-2 担当営業＝組織マスタの部所名漢字の先頭7文字
    r = cimdb.q1(con, 'SELECT %s AS b, %s AS t FROM %s WHERE TRIM(%s) = ?'
                 ' AND TRIM(%s) = ?'
                 % (Q('BSYNAM'), Q('TANNAM'), Q(E20030_SOSMAS),
                    Q('BSYOCD'), Q('TANCD')),
                 (_mo(k['BSYOCD']), _mo(k['KKRICD'])))
    if r:
        d['tantou'] = (_mo(r['b']) or _mo(r['t']))[:7]
    #   D-3 仕様＝仕様マスタの仕様名称の先頭5文字（仕様1・2）
    na = []
    for c in ('SIYOU1', 'SIYOU2'):
        cd = _mo(k[c])
        if not cd:
            continue
        s = cimdb.q1(con, 'SELECT %s AS n FROM %s WHERE TRIM(%s) = ?'
                     % (Q('SIYONA'), Q(E20030_SIYMAS), Q('SIYOCD')), (cd,))
        if s:
            na.append(_mo(s['n'])[:5])
    d['siyou'] = '　'.join(na)
    return d


def E20350_shiraberu(con, ire):
    """画面の入力をひととおり調べる（C1PS14 のとおり）。"""
    Q = cimdb.Q
    ire = dict(ire or {})
    a = []

    def ng(ran, ban):
        a.append((ran, ban))

    saksno = _mo(ire.get('saksno'))
    #   B-1 ① 作図指示ファイルに存在する作図指示Ｎｏであること
    siji = E20350_siji(con, saksno) if saksno else None
    if not siji:
        ng('作図指示Ｎｏ', 'ERR--1')
        return {'ayamari': a, 'siji': None, 'atai': {}}
    #   B-1 ② 作業コードの4桁目が "2"（93.11.19 の修正で "3" も可）
    if E20350_sue(siji['workcd']) not in ('2', '3'):
        ng('作図指示Ｎｏ', 'ERR--2')

    seiban = siji['seiban']
    #   C-1 ① 受注（鑑）に該当製番が存在すること
    kami = E20030_kami(con, seiban)
    if not kami:
        ng('製番', 'ERR001')
    #   C-1 ② 受注（鑑）の状態区分 ≠ 3 であること
    elif _mo(kami['JYOKBN']) == E20350_TORIKESI:
        ng('製番', 'ERR002')

    #   F-1 項目指定（1・2・3のいずれか）
    koshitei = _mo(ire.get('koshitei'))
    if koshitei not in E20350_KOSITEI:
        ng('項目指定', 'ERR007')
    #   F-2 ＳＥＱ（項目指定が 2・3 のとき入力。入力済のＳＥＱであること）
    seq = _su(ire.get('seq'))
    kou = list(ire.get('kou') or [])
    sumi = [i + 1 for i, k in enumerate(kou) if _mo(k.get('kaishi'))]
    if koshitei in ('2', '3'):
        if seq not in sumi:
            ng('ＳＥＱ', 'ERR008')

    #   F-3 指示項目（開始〜終了）
    deta = []
    mita = set()
    err_komoku = None
    for i, k in enumerate(kou, 1):
        kai, syu = _mo(k.get('kaishi')), _mo(k.get('shuryo'))
        if not kai and not syu:
            continue
        #   ③ 開始項目 ≠ ブランクであること
        if not kai:
            ng('ＳＥＱ%d の開始項目' % i, 'ERR011')
            err_komoku = err_komoku or syu
            continue
        ka, sy = _su(kai), _su(syu)
        #   ① 開始項目 ＜ 終了項目であること
        if sy and ka > sy:
            ng('ＳＥＱ%d の項目' % i, 'ERR009')
            err_komoku = err_komoku or kai
            continue
        #   ② 開始項目 ≠ 終了項目であること
        if sy and ka == sy:
            ng('ＳＥＱ%d の項目' % i, 'ERR010')
            err_komoku = err_komoku or kai
            continue
        for n in range(ka, (sy or ka) + 1):
            #   ④ 入力済の項目と重複しないこと
            if n in mita:
                ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR012')
                err_komoku = err_komoku or n
                continue
            mita.add(n)
            #   ⑤ 受注（項目）ファイルに存在すること／取消になっていないこと
            kr = E20030_komoku(con, seiban, n)
            if not kr:
                ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR013')
                err_komoku = err_komoku or n
                continue
            if _su(kr['TRIDAY']) or _mo(kr['DELFLG']) == '1':
                ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR014')
                err_komoku = err_komoku or n
                continue
            #   ⑥ 作図指示ファイルに存在し、作業コードの4桁目が "2"／"3"
            sr = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                          % (Q(E20350_SIJI), Q('SAKSNO'), Q('KOMOKU')),
                          (saksno, n))
            if not sr or E20350_sue(sr['WORKCD']) not in ('2', '3'):
                ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR--3')
                err_komoku = err_komoku or n
                continue
            deta.append({'saksno': saksno, 'seiban': seiban, 'komoku': n,
                         'workcd': _mo(sr['WORKCD'])})
    if not deta and not a:
        ng('指示項目', 'ERR011')
    return {'ayamari': a, 'siji': siji, 'kami': kami,
            'err_komoku': err_komoku,
            'atai': {'seiban': seiban, 'deta': deta, 'sumi': sumi}}


def E20350_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """出力項目仕様 C1PS15 のとおり、作図指示取消ファイルへ1項目ずつ展開。

      ＊ 表示メッセージの3本のうち、ここで出来るのは2本：
         ＣＺＴＲＦＬ１ ＯＵＴ（取消ファイルへ追加）
         ＣＺＳＪＦＬ１ ＤＬＴ（作図指示ファイルから削除）
         ＣＪＩＳＦＬ１ ＵＰＤ は**何をするか仕様書に無い**ので触らない。
    """
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    deta = shirabe['atai']['deta']
    de = 0
    for x in deta:
        cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s) VALUES (?, ?, ?, ?)'
                 % (Q(E20350_TORI), Q('SAKSNO'), Q('SEIBAN'), Q('KOMOKU'),
                    Q('WORKCD')),
                 (x['saksno'], x['seiban'], x['komoku'], x['workcd']))
        de += 1
    ke = 0
    for x in deta:
        c = cimdb.ex(con, 'DELETE FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                     % (Q(E20350_SIJI), Q('SAKSNO'), Q('KOMOKU')),
                     (x['saksno'], x['komoku']))
        ke += c.rowcount
    return {'out': de, 'dlt': ke, 'upd': 0,
            'nani': '作図指示取消ファイルへ %d件 追加／'
                    '作図指示ファイルから %d件 削除'
                    '（作業実績ファイルの更新は仕様書に記載が無いので'
                    'していません）' % (de, ke)}


def E20350_gamen(con, ire=None):
    """作図指示取消入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    d = {'ire': ire, 'koshitei_hyo': E20350_KOSITEI, 'seq': E20350_SEQ,
         'err': E20350_ERR, 'moto': E20350_MOTO, 'rei': E20350_rei(con)}
    siji = E20350_siji(con, ire.get('saksno')) if _mo(ire.get('saksno')) else None
    d['siji'] = siji
    d['seiban'] = siji['seiban'] if siji else ''
    d['workcd'] = siji['workcd'] if siji else ''
    d['sue'] = E20350_sue(d['workcd'])
    d['midashi'] = E20350_midashi(con, d['seiban'], d['workcd'])
    d['tori_kazu'] = _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % cimdb.Q(E20350_TORI))['n'])
    return d


def E20360KP(con, kyou=None):
    """作図指示取消プルーフリスト（Ｅ２０３６０ＫＰ・B20360P1）。

      作図指示取消ファイルを順次入力し、作業マスタで作業名称を付けて出す。
    """
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    gyo = []
    for r in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s, %s'
                     % (Q(E20350_TORI), Q('SAKSNO'), Q('KOMOKU'))):
        gyo.append({'saksno': _mo(r['SAKSNO']), 'seiban': _mo(r['SEIBAN']),
                    'komoku': _su(r['KOMOKU']),
                    'workcd': _mo(r['WORKCD']),
                    'sagyona': E20350_sagyo_na(con, r['WORKCD'])})
    return {'midashi': '作図指示取消プルーフリスト', 'id': 'B20360P1',
            'hi': hi, 'ji': ji, 'gyo': gyo, 'kensu': len(gyo),
            'page': (len(gyo) + 59) // 60 or 1}


# ================================================================
#  D40010KO  完成品出荷指示入力 … 工程66
# ================================================================
#   仕様書 Ｄ４００１０ＫＯ（20ページ）
#     C1SS11 概要／C1PS12 モジュール構成図／C1PS13 処理定義×4／
#     C1PS14 画面項目仕様×2／C1PS15 出力項目仕様×6／C1PS18 メッセージ×3／
#     B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表
#
#   ■ 処理概要（C1SS11）
#     ・出荷指示   画面より完成品出荷指示情報を入力し、出荷指示データを作成する。
#     ・再出荷指示 画面より完成品再出荷指示情報を入力し、出荷指示データを作成する。
#     ・出荷取消   画面より取消項目番号を入力し、出荷指示データの削除と、
#                  取消出荷指示データの作成を行う。
#
#   ■ 使うファイル
#     参照  受注（鑑）ＡＪＵＧＦＰ／受注（項目）ＡＪＵＫＦＰ／
#           組織マスタ ＡＳＯＳＭＰ／仕様マスタ ＡＳＩＹＭＰ／
#           運用条件ファイル ＡＪＫＮＭＰ
#     更新  出荷指示ファイル ＣＳＳＪＦＰ／作業実績ファイル ＣＪＩＳＦＰ／
#           ユニット管理ファイル ＣＵＮＩＦＰ／取消出荷指示ファイル ＣＴＳＪＦＰ／
#           当日出荷指示ジャーナル ＣＳＳＴＪＰ／発番ファイル ＡＨＡＴＭＰ
#
#   ■ 実データで裏を取ったこと
#     (1) **出荷・再出荷の作業コードは運用条件ファイルから読む**（仕様書の
#         「出荷、再出荷コードは運用条件より」）。現物は ＪＣＤ２３＝2700（出荷）・
#         ＪＣＤ２４＝2701（再出荷）。画面を開くたび読み直すので古くならない。
#     (2) **ユニット管理ファイルの枠9＝出荷・枠10＝再出荷**。
#         定義体は12組とも同じ名前なので、`D2011XPO.COB` が
#         `CUNIFL1(9)`→ＳＹＪＳＫ１・`CUNIFL1(10)`→ＳＹＪＳＫ２ に移しているのと、
#         ＪＣＤ２３／ＪＣＤ２４を続けて読んでいることで裏を取った
#         （`cim/unit.py` の調べと同じ）。
#     (3) **取消指示Ｎｏの発番は 発番区分 64・発番コード ブランク**。
#         発番ファイルの該当行の連番は **2727**、取消出荷指示ファイルの
#         取消指示Ｎｏの最大も **2727** でぴたり一致した。
#     (4) 出荷区分には実データに **3** がある（211件）。仕様書の取消は
#         「出荷区分＝1（完成品）2（先出し後完成品）のデータを削除する」なので、
#         3（＝ユニット出荷・工程67のぶん）は消さない。
D40010_SHORI = {'1': '新規', '2': '再出荷', '3': '取消'}
D40010_TORISI = {'1': 'する', '2': 'しない'}        # 取消指示書発行
D40010_KOSITEI = {'1': '追加', '2': '修正', '3': '取消'}
D40010_SKKBN = {'1': '完成品出荷', '2': '先出し後完成品出荷',
                '3': 'ユニット出荷（工程67のぶん・ここでは消さない）'}
D40010_SEQ = 30
D40010_WAKU = {'1': 9, '2': 10}     # 処理区分→ユニット管理の枠（9＝出荷・10＝再出荷）
D40010_HATKBN = '64'                # 取消指示Ｎｏの発番区分（発番コードはブランク）
D40010_SIJI = 'CSSJFP'              # 出荷指示ファイル
D40010_TORI = 'CTSJFP'              # 取消出荷指示ファイル
D40010_TOJITSU = 'CSSTJP'           # 当日出荷指示ジャーナル
D40010_JISSEKI = 'CJISFP'           # 作業実績ファイル
D40010_UNIT = 'CUNIFP'              # ユニット管理ファイル
D40010_HATUBAN = 'AHATMP'           # 発番ファイル
D40010_KESU_SKKBN = ('1', '2')      # 取消で消す出荷区分
D40010_DTKBN = {'1': '1', '2': '2', '3': '3'}   # 処理区分→当日ジャーナルのデータ区分

D40010_ERR = {
    'ERR001': '処理区分が誤っています。',
    'ERR002': '取消指示書発行区分が誤っています。',
    'ERR003': '該当製番が受注データに存在しません。',
    'ERR004': '該当製番は受注取消になっています。',
    'ERR005': '日付に誤りがあります。',
    'ERR006': '当日以前の日付は入力できません。',
    'ERR007': '時間に誤りがあります。',
    'ERR008': '項目指定に誤りがあります。',
    'ERR009': 'ＳＥＱ指定に誤りがあります。',
    'ERR010': '開始項目が終了項目より大きくなっています。',
    'ERR011': '開始項目と終了項目に同じ項目Ｎｏは入力できません。'
              '開始項目だけを入力してください。',
    'ERR012': '開始項目が入力されていません。',
    'ERR013': 'その項目は既に入力されています。',
    'ERR014': '入力された項目は取消になっています。',
    'ERR015': '入力された日付に既に出荷指示データが存在します。',
    'ERR016': '出荷中止済の項目です。新規出荷として指示できません。',
    'ERR017': 'その項目には完成品指示が存在します。',
    'ERR018': '出荷中止項目です。再出荷として指示できません。',
    'ERR019': '完成品出荷指示データが存在しません。',
    'ERR020': '数量を入力してください',
    'ERR021': 'ＳＥＱが３０件になりましたので追加はできません',
    'ERR022': '該当項目は受注データに存在しません',
    'ERR023': '項目が指示されていません',
    'WRN001': '受注数量をオーバーしています。',
}
D40010_MSG = {
    'MSG001': '処理区分を入力してください',
    'MSG002': '取消指示書発行を入力してください',
    'MSG003': '製番と出荷予定日を入力してください',
    'MSG004': '指示内容を入力してください',
    'MSG005': '項目指定を入力してください',
    'MSG006': 'ＳＥＱを入力してください',
    'MSG007': '指示項目と数量を入力してください',
    'MSG008': '指示項目を入力してください',
    'MSG009': '指示項目を取消します。確認してください',
    'MSG010': '確認してください',
}
#   画面項目仕様 E-3 ⑥「追加件数は30件以内であること」には ＥＲＲ０２０ と
#   印字されているが、ＥＲＲ０２０の本文は「数量を入力してください」で
#   （E-5 ① にも同じ番号が振ってある）、条件に合わない。
#   本文が合う ＥＲＲ０２１「ＳＥＱが３０件になりましたので追加はできません」を当てた。
D40010_E3_6_CHUKI = ('仕様書 C1PS14 の E-3 ⑥には ＥＲＲ０２０ と印字されていますが、'
                     'ＥＲＲ０２０の本文「数量を入力してください」は E-5 ① の'
                     'もので条件に合わないため、ＥＲＲ０２１'
                     '「ＳＥＱが３０件になりましたので追加はできません」を当てています。')


def D40010_unyo_code(con):
    """運用条件ファイルの ＪＣＤ２３（出荷）・ＪＣＤ２４（再出荷）作業コード。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS a, %s AS b FROM %s'
                 % (Q('JCD23'), Q('JCD24'), Q(UNYO)))
    return {'1': _mo(r['a']) if r else '', '2': _mo(r['b']) if r else '',
            '3': ''}


def _d40010_hi(v):
    """日付チェック関数（ＹＹＭＭＤＤ／ＹＹＹＹＭＭＤＤ）。だめなら None。"""
    s = _mo(v)
    if not s or _su(s) == 0:
        return 0
    if len(s) == 6:
        y = _su(s[:2])
        s = '%04d%s' % (1900 + y if y >= 90 else 2000 + y, s[2:])
    if len(s) != 8:
        return None
    y, m, d = _su(s[:4]), _su(s[4:6]), _su(s[6:8])
    try:
        datetime.date(y, m, d)
    except ValueError:
        return None
    return y * 10000 + m * 100 + d


def _d40010_jikan(v):
    """時間チェック（00:00〜23:59）。未入力は 9999。だめなら None。"""
    s = _mo(v)
    if not s:
        return 9999
    n = _su(s)
    if n == 9999:
        return 9999
    if 0 <= n // 100 <= 23 and 0 <= n % 100 <= 59:
        return n
    return None


def D40010_unit_jyokyo(con, seiban, komoku, waku):
    """ユニット管理ファイルの、この製番・項目のユニットと出荷枠の日付。"""
    Q = cimdb.Q
    out = []
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS yo, %s AS ji FROM %s'
                     ' WHERE TRIM(%s) = ? AND %s = ? ORDER BY %s'
                     % (Q('UNITCD'), Q('WYOTEI_%d' % waku),
                        Q('WKANBI_%d' % waku), Q(D40010_UNIT),
                        Q('SEIBAN'), Q('KOMOKU'), Q('UNITCD')),
                     (_mo(seiban), _su(komoku))):
        out.append({'cd': _mo(r['cd']), 'yotei': _su(r['yo']),
                    'jisseki': _su(r['ji'])})
    return out


def D40010_shukka_kbn(units):
    """出力項目仕様 A-5 出荷区分。

      構成しているユニットの作業完了予定日（出荷予定日）・作業完了実績日
      （出荷実績日）を見て、**双方とも全てのユニットが0のときは 1 完成品出荷**、
      それ以外は 2 先出し後完成品出荷。ユニット構成がないときは 1。
    """
    if not units:
        return '1'
    if all(u['yotei'] == 0 and u['jisseki'] == 0 for u in units):
        return '1'
    return '2'


def D40010_unitcd(units):
    """出力項目仕様 A-8 ユニットコード。

      構成しているユニットで作業完了予定日＝0 かつ作業完了実績日＝0 のものを
      全てセットする（最高10件）。
    """
    return [u['cd'] for u in units
            if u['yotei'] == 0 and u['jisseki'] == 0][:10]


def D40010_siji_aru(con, seiban, komoku, hi=None):
    """出荷指示ファイルに、この製番・項目（・出荷予定日）の行があるか。"""
    Q = cimdb.Q
    w = 'TRIM(%s) = ? AND %s = ?' % (Q('SEIBAN'), Q('KOMOKU'))
    h = [_mo(seiban), _su(komoku)]
    if hi is not None:
        w += ' AND %s = ?' % Q('SKYDAT')
        h.append(_su(hi))
    return list(cimdb.q(con, 'SELECT * FROM %s WHERE %s'
                        % (Q(D40010_SIJI), w), tuple(h)))


def D40010_jisseki(con, seiban, komoku, workcd):
    """作業実績ファイルの1行（製番＋項目＋作業コード）。"""
    Q = cimdb.Q
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                    ' AND TRIM(%s) = ?'
                    % (Q(D40010_JISSEKI), Q('SEIBAN'), Q('KOMOKU'),
                       Q('WORKCD')),
                    (_mo(seiban), _su(komoku), _mo(workcd)))


def D40010_rei(con, kazu=12):
    """画面の練習用に、出荷指示が入っている製番・出荷予定日をいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS s, %s AS h, COUNT(*) AS n FROM %s'
           ' GROUP BY %s, %s ORDER BY %s DESC'
           % (Q('SEIBAN'), Q('SKYDAT'), Q(D40010_SIJI), Q('SEIBAN'),
              Q('SKYDAT'), Q('SKYDAT')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        out.append({'seiban': _mo(r['s']), 'hi': _su(r['h']),
                    'kazu': _su(r['n'])})
    return out


def D40010_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる（C1PS14 のとおり）。"""
    Q = cimdb.Q
    ire = dict(ire or {})
    a = []
    chuki = {}

    def ng(ran, ban, me=''):
        a.append((ran, ban))
        if me:
            chuki[ban] = me

    hi_kyou, _ji = _nichiji(kyou)
    shori = _mo(ire.get('shori'))
    torisi = _mo(ire.get('torisi'))
    seiban = _mo(ire.get('seiban'))

    #   A-3 処理区分（1・2・3）
    if shori not in D40010_SHORI:
        ng('処理区分', 'ERR001')
    #   B-1 取消指示書発行（処理区分が3のとき入力・1か2）
    if shori == '3' and torisi not in D40010_TORISI:
        ng('取消指示書発行', 'ERR002')
    #   C-1 製番
    kami = E20030_kami(con, seiban) if seiban else None
    if not kami:
        ng('製番', 'ERR003')
    elif _mo(kami['JYOKBN']) == E20350_TORIKESI:
        ng('製番', 'ERR004')
    #   C-2 出荷予定日
    hi = _d40010_hi(ire.get('skydat'))
    if hi is None:
        ng('出荷予定日', 'ERR005')
        hi = 0
    elif shori in ('1', '2') and hi < hi_kyou:
        ng('出荷予定日', 'ERR006')
    #   D-1〜D-4 搬入日・搬入時間・立会検査日・立会時間（処理区分1・2のとき）
    handat = hantim = tacdat = tactim = 0
    if shori in ('1', '2'):
        handat = _d40010_hi(ire.get('handat'))
        if handat is None:
            ng('搬入日', 'ERR005')
            handat = 0
        hantim = _d40010_jikan(ire.get('hantim'))
        if hantim is None:
            ng('搬入時間', 'ERR007')
            hantim = 9999
        tacdat = _d40010_hi(ire.get('tacdat'))
        if tacdat is None:
            ng('立会検査日', 'ERR005')
            tacdat = 0
        tactim = _d40010_jikan(ire.get('tactim'))
        if tactim is None:
            ng('立会時間', 'ERR007')
            tactim = 9999
    #   E-1 項目指定
    koshitei = _mo(ire.get('koshitei'))
    if koshitei not in D40010_KOSITEI:
        ng('項目指定', 'ERR008')
    #   E-2 ＳＥＱ（項目指定が2・3のとき）
    kou = list(ire.get('kou') or [])
    sumi = [i + 1 for i, k in enumerate(kou) if _mo(k.get('kaishi'))]
    if koshitei in ('2', '3') and _su(ire.get('seq')) not in sumi:
        ng('ＳＥＱ', 'ERR009')
    #   E-5 数量（取消のときは非入力。1以上であること）
    suryo = _su(ire.get('suryo'))
    if shori != '3' and suryo < 1:
        ng('数量', 'ERR020')

    waku = D40010_WAKU.get(shori, 9)
    code = D40010_unyo_code(con)
    deta, mita, err_komoku, keikoku = [], set(), None, []
    #   E-3 指示項目（項目指定が1・2のとき入力）
    for i, k in enumerate(kou, 1):
        kai, syu = _mo(k.get('kaishi')), _mo(k.get('shuryo'))
        if not kai and not syu:
            continue
        #   ② 開始項目 ≠ ブランク
        if not kai:
            ng('ＳＥＱ%d の開始項目' % i, 'ERR012')
            err_komoku = err_komoku or syu
            continue
        ka, sy = _su(kai), _su(syu)
        #   ① 開始項目 ＜ 終了項目
        if sy and ka > sy:
            ng('ＳＥＱ%d の項目' % i, 'ERR010')
            err_komoku = err_komoku or kai
            continue
        if sy and ka == sy:
            ng('ＳＥＱ%d の項目' % i, 'ERR011')
            err_komoku = err_komoku or kai
            continue
        for n in range(ka, (sy or ka) + 1):
            #   ③ 入力済の項目と重複しない
            if n in mita:
                ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR013')
                err_komoku = err_komoku or n
                continue
            mita.add(n)
            #   ④ 受注（項目）ファイルに存在する／1・2のとき取消でない
            kr = E20030_komoku(con, seiban, n) if kami else None
            if not kr:
                ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR022')
                err_komoku = err_komoku or n
                continue
            if shori in ('1', '2') and (_su(kr['TRIDAY'])
                                        or _mo(kr['DELFLG']) == '1'):
                ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR014')
                err_komoku = err_komoku or n
                continue
            jr = D40010_jisseki(con, seiban, n, code.get(shori, ''))
            if shori in ('1', '2'):
                #   ⑤ 製番・項目・出荷予定日で出荷指示データがないこと
                if D40010_siji_aru(con, seiban, n, hi):
                    ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR015')
                    err_komoku = err_komoku or n
                    continue
            if shori == '1':
                #   ⑦ 作業実績データが存在するとき、完了実績日＝0
                if jr and _su(jr['KJSKBI']):
                    ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR016')
                    err_komoku = err_komoku or n
                    continue
                #   ⑧ 作業実績データが存在するとき、完了予定日＝0
                if jr and _su(jr['KYOTEI']):
                    ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR017')
                    err_komoku = err_komoku or n
                    continue
            elif shori == '2':
                #   ⑨ 作業実績データが存在して、完了実績日≠0 または 完了予定日≠0
                if not jr or not (_su(jr['KJSKBI']) or _su(jr['KYOTEI'])):
                    ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR018')
                    err_komoku = err_komoku or n
                    continue
            else:
                #   ⑩ 製番・項目・出荷予定日で完成品出荷指示が存在すること
                kesu = [x for x in D40010_siji_aru(con, seiban, n, hi)
                        if _mo(x['SKKBN']) in D40010_KESU_SKKBN]
                if not kesu:
                    ng('ＳＥＱ%d の項目 %d' % (i, n), 'ERR019')
                    err_komoku = err_komoku or n
                    continue
            #   E-5 ② 受注（項目）の数量 − 作業実績の出荷済数 より小さいこと
            if shori in ('1', '2'):
                nokori = _su(kr['SURYO']) - _su(jr['SUMISU'] if jr else 0)
                if suryo > nokori:
                    keikoku.append(('ＳＥＱ%d の項目 %d（残り %d）' % (i, n, nokori),
                                    'WRN001'))
            u = D40010_unit_jyokyo(con, seiban, n, waku)
            deta.append({'seiban': seiban, 'komoku': n, 'skydat': hi,
                         'units': u, 'skkbn': D40010_shukka_kbn(u),
                         'unitcd': D40010_unitcd(u), 'workcd': code.get(shori, ''),
                         'kr': kr})
    #   ⑥ 追加件数は30件以内であること（仕様書は ERR020 と印字・下の註参照）
    if shori == '1' and len(deta) > D40010_SEQ:
        ng('指示項目', 'ERR021', D40010_E3_6_CHUKI)
    if not deta and not a:
        ng('指示項目', 'ERR023')
    return {'ayamari': a, 'chuki': chuki, 'keikoku': keikoku,
            'kami': kami, 'err_komoku': err_komoku,
            'atai': {'shori': shori, 'torisi': torisi, 'seiban': seiban,
                     'skydat': hi, 'handat': handat, 'hantim': hantim,
                     'tacdat': tacdat, 'tactim': tactim, 'suryo': suryo,
                     'waku': waku, 'workcd': code.get(shori, ''),
                     'deta': deta}}


def D40010_tsugi_tdenno(con):
    """発番ファイル（区分64・コードはブランク）の次の取消指示Ｎｏ。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS r FROM %s WHERE TRIM(%s) = ?'
                 ' AND TRIM(%s) = %s'
                 % (Q('RENBAN'), Q(D40010_HATUBAN), Q('HATKBN'),
                    Q('HATUCD'), "''"), (D40010_HATKBN,))
    return (_su(r['r']) + 1) if r else None


def D40010_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """2・6・1 データ出力処理。処理区分で3通り（新規／再出荷／取消）。"""
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    at = shirabe['atai']
    hi, ji = _nichiji(kyou)
    shori, waku, workcd = at['shori'], at['waku'], at['workcd']
    out = dlt = jup = uup = tout = tjout = tjdlt = 0
    tdenno = None

    for x in at['deta']:
        sb, km, sky = x['seiban'], x['komoku'], x['skydat']
        if shori in ('1', '2'):
            #   出荷指示ファイル（データ追加あり）
            cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
                     % (Q(D40010_SIJI),
                        ', '.join(Q(c) for c in (
                            'SKYDAT', 'SEIBAN', 'KOMOKU', 'SRKBN', 'SKKBN',
                            'KMSYOK', 'SURYO', 'HANDAT', 'HANTIM', 'TACDAT',
                            'TACTIM', 'SHAKOF', 'JNYUF', 'CRTDAY', 'UPDDAY',
                            'UPDTIM', 'WSID')
                            + tuple('UNITCD_%d' % i for i in range(1, 11))),
                        ', '.join('?' for _ in range(27))),
                     (sky, sb, km, shori, x['skkbn'], '', at['suryo'],
                      at['handat'], at['hantim'], at['tacdat'], at['tactim'],
                      '', '', hi, 0, ji, wsid)
                     + tuple((x['unitcd'] + [''] * 10)[:10]))
            out += 1
            #   作業実績ファイル（出荷／再出荷作業エリアの完了予定日）
            jup += _d40010_jisseki_upd(con, sb, km, workcd, sky, hi, ji, wsid)
            #   ユニット管理ファイル（作業完了予定日＝0 かつ実績日＝0 のものだけ）
            uup += _d40010_unit_upd(con, sb, km, waku, x['unitcd'], sky,
                                    hi, ji, wsid)
            #   当日出荷指示ジャーナル
            cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s,'
                     ' %s, %s, %s, %s) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
                     % (Q(D40010_TOJITSU), Q('SKYDAT'), Q('SEIBAN'),
                        Q('KOMOKU'), Q('DTKBN'), Q('SKKBN'), Q('TACDAT'),
                        Q('TACTIM'), Q('CRTDAY'), Q('UPDDAY'), Q('UPDTIM'),
                        Q('WSID')),
                     (sky, sb, km, D40010_DTKBN[shori], '1', at['tacdat'],
                      at['tactim'], hi, 0, ji, wsid))
            tjout += 1
        else:
            #   ③ 取消：出荷区分＝1・2 のデータを削除し、取消出荷指示へ回す
            kesu = [r for r in D40010_siji_aru(con, sb, km, sky)
                    if _mo(r['SKKBN']) in D40010_KESU_SKKBN]
            for r in kesu:
                if at['torisi'] == '1':
                    if tdenno is None:
                        tdenno = D40010_tsugi_tdenno(con)
                    if tdenno is None:
                        raise ValueError('発番ファイルに 発番区分 %s の行が'
                                         'ありません' % D40010_HATKBN)
                    cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
                             % (Q(D40010_TORI),
                                ', '.join(Q(c) for c in (
                                    'TDENNO', 'SKYDAT', 'SEIBAN', 'KOMOKU',
                                    'SRKBN', 'SKKBN', 'KMSYOK', 'SURYO',
                                    'HANDAT', 'HANTIM', 'TACDAT', 'TACTIM',
                                    'SHAKOF', 'JNYUF', 'CRTDAY', 'UPDDAY',
                                    'UPDTIM', 'WSID')
                                    + tuple('UNITCD_%d' % i
                                            for i in range(1, 11))),
                                ', '.join('?' for _ in range(28))),
                             (tdenno, _su(r['SKYDAT']), _mo(r['SEIBAN']),
                              _su(r['KOMOKU']), _mo(r['SRKBN']),
                              _mo(r['SKKBN']), _mo(r['KMSYOK']),
                              _su(r['SURYO']), _su(r['HANDAT']),
                              _su(r['HANTIM']), _su(r['TACDAT']),
                              _su(r['TACTIM']), '', '', hi, 0, ji, wsid)
                             + tuple(_mo(r['UNITCD_%d' % i])
                                     for i in range(1, 11)))
                    tout += 1
                    tdenno += 1
                #   消した行の処理区分で、出荷／再出荷どちらの枠を戻すか決まる
                w = D40010_WAKU.get(_mo(r['SRKBN']), 9)
                wc = D40010_unyo_code(con).get(_mo(r['SRKBN']), '')
                jup += _d40010_jisseki_upd(con, sb, km, wc, 0, hi, ji, wsid)
                uup += _d40010_unit_upd(
                    con, sb, km, w,
                    [_mo(r['UNITCD_%d' % i]) for i in range(1, 11)
                     if _mo(r['UNITCD_%d' % i])], 0, hi, ji, wsid, torikesi=True)
                c = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ? AND TRIM(%s) = ?'
                             ' AND %s = ? AND TRIM(%s) = ?'
                             % (Q(D40010_SIJI), Q('SKYDAT'), Q('SEIBAN'),
                                Q('KOMOKU'), Q('SKKBN')),
                             (sky, sb, km, _mo(r['SKKBN'])))
                dlt += c.rowcount
            #   当日出荷指示ジャーナル：あれば消す、無ければ取消で出す
            c = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ? AND TRIM(%s) = ?'
                         ' AND %s = ?'
                         % (Q(D40010_TOJITSU), Q('SKYDAT'), Q('SEIBAN'),
                            Q('KOMOKU')), (sky, sb, km))
            if c.rowcount:
                tjdlt += c.rowcount
            else:
                cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s,'
                         ' %s, %s, %s, %s)'
                         ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
                         % (Q(D40010_TOJITSU), Q('SKYDAT'), Q('SEIBAN'),
                            Q('KOMOKU'), Q('DTKBN'), Q('SKKBN'), Q('TACDAT'),
                            Q('TACTIM'), Q('CRTDAY'), Q('UPDDAY'), Q('UPDTIM'),
                            Q('WSID')),
                         (sky, sb, km, '3', '1', 0, 9999, hi, 0, ji, wsid))
                tjout += 1
    if tdenno is not None:
        cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                 ' WHERE TRIM(%s) = ? AND TRIM(%s) = %s'
                 % (Q(D40010_HATUBAN), Q('RENBAN'), Q('UPDDAY'), Q('UPDTIM'),
                    Q('WSID'), Q('HATKBN'), Q('HATUCD'), "''"),
                 (tdenno - 1, hi, ji, wsid, D40010_HATKBN))
    nani = []
    if out:
        nani.append('出荷指示ファイルへ %d件 追加' % out)
    if dlt:
        nani.append('出荷指示ファイルから %d件 削除' % dlt)
    if tout:
        nani.append('取消出荷指示ファイルへ %d件（取消指示Ｎｏ %d〜）'
                    % (tout, tdenno - tout))
    nani.append('作業実績ファイル %d件 更新／ユニット管理ファイル %d件 更新'
                % (jup, uup))
    if tjout or tjdlt:
        nani.append('当日出荷指示ジャーナル 追加%d件・削除%d件' % (tjout, tjdlt))
    return {'out': out, 'dlt': dlt, 'tori': tout, 'jisseki': jup,
            'unit': uup, 'tojitsu_out': tjout, 'tojitsu_dlt': tjdlt,
            'tdenno': tdenno, 'nani': '／'.join(nani)}


def _d40010_jisseki_upd(con, seiban, komoku, workcd, kanryo, hi, ji, wsid):
    """作業実績ファイルの出荷（再出荷）作業エリアの完了予定日を入れる。

      出力項目仕様（作業実績ファイル）：
        C-1 着手予定日 … 新規／再出荷／取消 とも更新しない
        C-2 完了予定日 … 新規・再出荷＝画面の出荷予定日／取消＝0
    """
    Q = cimdb.Q
    if not _mo(workcd):
        return 0
    c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                 ' WHERE TRIM(%s) = ? AND %s = ? AND TRIM(%s) = ?'
                 % (Q(D40010_JISSEKI), Q('KYOTEI'), Q('UPDDAY'), Q('UPDTIM'),
                    Q('WSID'), Q('SEIBAN'), Q('KOMOKU'), Q('WORKCD')),
                 (_su(kanryo), hi, ji, wsid, _mo(seiban), _su(komoku),
                  _mo(workcd)))
    if c.rowcount:
        return c.rowcount
    #   データ追加あり（無ければ作る）
    cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s)'
             ' VALUES (?, ?, ?, ?, ?, ?, ?)'
             % (Q(D40010_JISSEKI), Q('SEIBAN'), Q('KOMOKU'), Q('WORKCD'),
                Q('KYOTEI'), Q('CRTDAY'), Q('UPDTIM'), Q('WSID')),
             (_mo(seiban), _su(komoku), _mo(workcd), _su(kanryo), hi, ji,
              wsid))
    return 1


def _d40010_unit_upd(con, seiban, komoku, waku, unitcd, kanryo, hi, ji, wsid,
                     torikesi=False):
    """ユニット管理ファイルの出荷（再出荷）枠の作業完了予定日を入れる。

      新規・再出荷：作業完了予定日＝0 かつ作業完了実績日＝0 のユニットだけ。
      取消：出荷指示ファイルにセットされていたユニットだけ（日付は0に戻す）。
    """
    Q = cimdb.Q
    n = 0
    for cd in unitcd:
        if not _mo(cd):
            continue
        w = ('TRIM(%s) = ? AND %s = ? AND TRIM(%s) = ?'
             % (Q('SEIBAN'), Q('KOMOKU'), Q('UNITCD')))
        h = [_mo(seiban), _su(komoku), _mo(cd)]
        if not torikesi:
            w += ' AND %s = 0 AND %s = 0' % (Q('WYOTEI_%d' % waku),
                                             Q('WKANBI_%d' % waku))
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                     ' WHERE %s' % (Q(D40010_UNIT), Q('WYOTEI_%d' % waku),
                                    Q('UPDDAY'), Q('UPDTIM'), Q('WSID'), w),
                     tuple([_su(kanryo), hi, ji, wsid] + h))
        n += c.rowcount
    return n


def D40010_gamen(con, ire=None, kyou=None):
    """完成品出荷指示入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    code = D40010_unyo_code(con)
    d = {'ire': ire, 'shori_hyo': D40010_SHORI, 'torisi_hyo': D40010_TORISI,
         'koshitei_hyo': D40010_KOSITEI, 'skkbn_hyo': D40010_SKKBN,
         'seq': D40010_SEQ, 'err': D40010_ERR, 'msg': D40010_MSG,
         'rei': D40010_rei(con), 'kyou': hi, 'code': code,
         'waku': D40010_WAKU, 'hatkbn': D40010_HATKBN,
         'tsugi_tdenno': D40010_tsugi_tdenno(con)}
    seiban = _mo(ire.get('seiban'))
    kami = E20030_kami(con, seiban) if seiban else None
    d['kami'] = kami
    d['midashi'] = E20350_midashi(con, seiban, '') if kami else {}
    d['ima'] = D40010_siji_aru(con, seiban, _su(ire.get('miru_komoku'))) \
        if (kami and _mo(ire.get('miru_komoku'))) else []
    d['siji_kazu'] = _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % cimdb.Q(D40010_SIJI))['n'])
    return d


# ================================================================
#  D40020KO  ユニット出荷指示入力 … 工程67
# ================================================================
#   仕様書 Ｄ４００２０ＫＯ（18ページ）
#     C1SS11 概要／C1PS12 モジュール構成図／C1PS13 処理定義×3／
#     C1PS14 画面項目仕様×3／C1PS15 出力項目仕様×4／C1PS18 メッセージ×3／
#     B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表
#
#   ■ 工程66（完成品）との違い（ここが肝）
#     ・**項目は1つだけ**（工程66は開始〜終了で30行）。そのかわり
#       **ユニットを画面で選ぶ**（ユニット管理ファイルの全ユニットを出して選択）。
#     ・**出荷区分は 3（ユニット出荷）固定**。
#     ・**作業実績ファイルは参照だけ**（更新表に入っていない）＝ここでは触らない。
#     ・取消は**出荷区分3（ユニット）の行だけ**消す。
#     ・組立職場を画面で入れる（組織マスタに在ること）。
#     ・ユニット管理ファイルの枠は工程66と同じ（**枠9＝出荷・枠10＝再出荷**）。
#
#   ■ 仕様書と実データの食い違い（村上様への確認事項）
#     取消出荷指示ファイルの出力項目仕様 Ｂ－６「出荷区分」は
#     **「1（ユニット）固定」**と書いてあるが、
#       ・出荷指示ファイルの Ａ－５ は「**3**（ユニット出荷）固定」
#       ・工程66（完成品）は取消のとき「削除される行の出荷区分」をそのまま写す
#         ＝ 1 か 2 しか出ない
#       ・実データの取消出荷指示ファイルには **出荷区分 3 が 2,537件** ある
#     ので、**3 を書くのが正しい**と判断した（1 固定は書き間違いと見る）。
D40020_SHORI = D40010_SHORI             # 1新規／2再出荷／3取消
D40020_TORISI = D40010_TORISI
D40020_SKKBN = '3'                      # 出荷区分は 3（ユニット出荷）固定
D40020_ERR = {
    'ERR001': '処理区分が誤っています。',
    'ERR002': '取消指示書発行区分が誤っています。',
    'ERR003': '該当製番が受注データに存在しません。',
    'ERR004': '該当製番は受注取消になっています。',
    'ERR005': '日付に誤りがあります。',
    'ERR006': '当日以前の日付は入力できません。',
    'ERR007': '時間に誤りがあります。',
    'ERR008': '入力された項目は取消になっています。',
    'ERR009': '入力された日付で既に出荷指示データが存在します。',
    'ERR010': '該当項目は受注データに存在しません。',
    #   ERR011 は仕様書の本文がまっ白（番号だけあって文がない）
    'ERR011': '（仕様書のメッセージ本文がまっ白です）',
    'ERR012': 'その項目には完成品指示が存在します。',
    'ERR013': '完成品出荷指示データが存在しません。',
    'ERR014': '数量を入力してください',
    'ERR015': '組立職場に誤りがあります。',
    'ERR016': 'ユニット選択に誤りがあります。',
    'ERR017': 'ユニットが選択されていません。選択してください',
    'ERR018': '完成品出荷指示項目です。',
    'WRN001': '受注数量をオーバーしています。',
}
D40020_MSG = {
    'MSG001': '処理区分を入力してください',
    'MSG002': '取消指示書発行を入力してください',
    'MSG003': '製番と出荷予定日を入力してください',
    'MSG004': '指示内容を入力してください',
    'MSG005': '選択を入力してください',
    'MSG006': '確認してください',
}
#   Ｅ－１「選択」のチェック条件は「'1' かブランクであること」だが、
#   画面レイアウトと項目定義表は「出荷指示為るユニットに **Ｓ** を入力する」。
#   どちらでも通るようにして、画面にこの註を出す。
D40020_SENTAKU = ('1', 'S', 's')
D40020_E1_CHUKI = ("仕様書 C1PS14 の E-1 は「'1' かブランクであること」ですが、"
                   '画面レイアウトと項目定義表は「出荷指示為るユニットにＳを'
                   '入力する」です。どちらでも通るようにしています。')
D40020_B6_CHUKI = ('仕様書 C1PS15（取消出荷指示ファイル）の B-6 出荷区分は'
                   '「1（ユニット）固定」と書いてありますが、出荷指示ファイルの'
                   'A-5 は「3（ユニット出荷）固定」で、実データの取消出荷指示'
                   'ファイルにも出荷区分3が2,537件あります。3 を書いています。')


def D40020_unit_ichiran(con, seiban, komoku):
    """Ｅ－２ ユニット。製番・項目に一致するユニットを全て出す。

      名称は名称マスタ（区分41）の漢字名称の先頭10文字。
      出荷予定日（Ｅ－３）＝枠9の作業完了予定日、再出荷なら枠10。
      出荷実績日（Ｅ－４）＝同じ考え方で作業完了実績日。
    """
    Q = cimdb.Q
    hyo = meisho_hiku(con, NAM_UNIT)
    out = []
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS y9, %s AS j9, %s AS y10,'
                     ' %s AS j10 FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                     ' ORDER BY %s'
                     % (Q('UNITCD'), Q('WYOTEI_9'), Q('WKANBI_9'),
                        Q('WYOTEI_10'), Q('WKANBI_10'), Q(D40010_UNIT),
                        Q('SEIBAN'), Q('KOMOKU'), Q('UNITCD')),
                     (_mo(seiban), _su(komoku))):
        cd = _mo(r['cd'])
        out.append({'cd': cd, 'na': _meisho_atari(hyo, cd)[:10],
                    'yotei9': _su(r['y9']), 'jisseki9': _su(r['j9']),
                    'yotei10': _su(r['y10']), 'jisseki10': _su(r['j10'])})
    return out


def D40020_shokuba_aru(con, cd):
    """Ｄ－９ 組立職場が組織マスタに在るか（組織コード＝部所＋係）。"""
    Q = cimdb.Q
    cd = _mo(cd)
    if not cd:
        return True          # 必須ではない
    r = cimdb.q1(con, 'SELECT 1 AS a FROM %s WHERE TRIM(%s) = ? AND TRIM(%s) = ?'
                 % (Q(E20030_SOSMAS), Q('BSYOCD'), Q('TANCD')),
                 (cd[:2], cd[2:4]))
    if r:
        return True
    r = cimdb.q1(con, 'SELECT 1 AS a FROM %s WHERE TRIM(%s) = ?'
                 % (Q(E20030_SOSMAS), Q('BSYOCD')), (cd[:2],))
    return bool(r)


def D40020_rei(con, kazu=12):
    """画面の練習用に、ユニット出荷指示（出荷区分3）の行をいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS s, %s AS k, %s AS h FROM %s'
           " WHERE TRIM(%s) = '3' ORDER BY %s DESC"
           % (Q('SEIBAN'), Q('KOMOKU'), Q('SKYDAT'), Q(D40010_SIJI),
              Q('SKKBN'), Q('SKYDAT')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        out.append({'seiban': _mo(r['s']), 'komoku': _su(r['k']),
                    'hi': _su(r['h'])})
    return out


def D40020_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる（C1PS14 のとおり）。"""
    Q = cimdb.Q
    ire = dict(ire or {})
    a = []
    chuki = {}

    def ng(ran, ban, me=''):
        a.append((ran, ban))
        if me:
            chuki[ban] = me

    hi_kyou, _ji = _nichiji(kyou)
    shori = _mo(ire.get('shori'))
    torisi = _mo(ire.get('torisi'))
    seiban = _mo(ire.get('seiban'))
    komoku = _su(ire.get('komoku'))

    #   A-3 処理区分
    if shori not in D40020_SHORI:
        ng('処理区分', 'ERR001')
    #   B-1 取消指示書発行（処理区分3のとき）
    if shori == '3' and torisi not in D40020_TORISI:
        ng('取消指示書発行', 'ERR002')
    #   C-1 製番
    kami = E20030_kami(con, seiban) if seiban else None
    if not kami:
        ng('製番', 'ERR003')
    elif _mo(kami['JYOKBN']) == E20350_TORIKESI:
        ng('製番', 'ERR004')
    #   C-2 出荷予定日
    hi = _d40010_hi(ire.get('skydat'))
    if hi is None:
        ng('出荷予定日', 'ERR005')
        hi = 0
    elif shori in ('1', '2') and hi < hi_kyou:
        ng('出荷予定日', 'ERR006')
    #   D-1〜D-4（処理区分1・2のとき）
    handat = hantim = tacdat = tactim = 0
    if shori in ('1', '2'):
        handat = _d40010_hi(ire.get('handat'))
        if handat is None:
            ng('搬入日', 'ERR005')
            handat = 0
        hantim = _d40010_jikan(ire.get('hantim'))
        if hantim is None:
            ng('搬入時間', 'ERR007')
            hantim = 9999
        tacdat = _d40010_hi(ire.get('tacdat'))
        if tacdat is None:
            ng('立会検査日', 'ERR005')
            tacdat = 0
        tactim = _d40010_jikan(ire.get('tactim'))
        if tactim is None:
            ng('立会時間', 'ERR007')
            tactim = 9999
    #   D-5 項目
    kr = E20030_komoku(con, seiban, komoku) if kami else None
    kesu = []
    if not kr:
        ng('項目', 'ERR010')
    else:
        #   ② 取消項目になっていないこと
        if _su(kr['TRIDAY']) or _mo(kr['DELFLG']) == '1':
            ng('項目', 'ERR008')
        aru = D40010_siji_aru(con, seiban, komoku, hi)
        if shori in ('1', '2'):
            #   ③ 出荷予定日・製番・項目で出荷指示がないこと
            if aru:
                ng('項目', 'ERR009')
        else:
            #   ④ 取消のとき：ユニット出荷指示が在ること／出荷区分が3であること
            if not aru:
                ng('項目', 'ERR013')
            else:
                kesu = [x for x in aru if _mo(x['SKKBN']) == D40020_SKKBN]
                if not kesu:
                    ng('項目', 'ERR018')
    #   D-7 数量（取消のときは非入力）
    suryo = _su(ire.get('suryo'))
    keikoku = []
    if shori != '3':
        if suryo < 1:
            ng('数量', 'ERR014')
        elif kr:
            jr = D40010_jisseki(con, seiban, komoku, '0000')
            nokori = _su(kr['SURYO']) - _su(jr['SUMISU'] if jr else 0)
            if suryo > nokori:
                keikoku.append(('数量（受注 %d・出荷済 %d）'
                                % (_su(kr['SURYO']),
                                   _su(jr['SUMISU'] if jr else 0)), 'WRN001'))
    #   D-9 組立職場
    kmsyok = _mo(ire.get('kmsyok'))
    if kmsyok and not D40020_shokuba_aru(con, kmsyok):
        ng('組立職場', 'ERR015')

    #   E-1／E-2 ユニット選択（処理区分1・2のとき）
    ichiran = D40020_unit_ichiran(con, seiban, komoku) if kr else []
    erabi = []
    if shori in ('1', '2'):
        for u in ichiran:
            v = _mo((ire.get('sentaku') or {}).get(u['cd']))
            if not v:
                continue
            if v not in D40020_SENTAKU:
                ng('ユニット %s の選択' % u['cd'], 'ERR016', D40020_E1_CHUKI)
                continue
            erabi.append(u['cd'])
        if not erabi and not a:
            ng('ユニット', 'ERR017')
    return {'ayamari': a, 'chuki': chuki, 'keikoku': keikoku, 'kami': kami,
            'komoku_rec': kr, 'ichiran': ichiran,
            'atai': {'shori': shori, 'torisi': torisi, 'seiban': seiban,
                     'komoku': komoku, 'skydat': hi, 'handat': handat,
                     'hantim': hantim, 'tacdat': tacdat, 'tactim': tactim,
                     'suryo': suryo, 'kmsyok': kmsyok, 'unitcd': erabi[:10],
                     'waku': D40010_WAKU.get(shori, 9), 'kesu': kesu}}


def D40020_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """2・6・1 データ出力処理（新規／再出荷／取消）。

      作業実績ファイルは**参照だけ**なので触らない（工程66との違い）。
    """
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    at = shirabe['atai']
    hi, ji = _nichiji(kyou)
    shori, waku = at['shori'], at['waku']
    sb, km, sky = at['seiban'], at['komoku'], at['skydat']
    out = dlt = uup = tout = tjout = tjdlt = 0
    tdenno = None

    if shori in ('1', '2'):
        cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
                 % (Q(D40010_SIJI),
                    ', '.join(Q(c) for c in (
                        'SKYDAT', 'SEIBAN', 'KOMOKU', 'SRKBN', 'SKKBN',
                        'KMSYOK', 'SURYO', 'HANDAT', 'HANTIM', 'TACDAT',
                        'TACTIM', 'SHAKOF', 'JNYUF', 'CRTDAY', 'UPDDAY',
                        'UPDTIM', 'WSID')
                        + tuple('UNITCD_%d' % i for i in range(1, 11))),
                    ', '.join('?' for _ in range(27))),
                 (sky, sb, km, shori, D40020_SKKBN, at['kmsyok'], at['suryo'],
                  at['handat'], at['hantim'], at['tacdat'], at['tactim'],
                  '', '', hi, 0, ji, wsid)
                 + tuple((at['unitcd'] + [''] * 10)[:10]))
        out = 1
        #   ユニット管理ファイル：**選択されたユニットだけ**（日付0の条件はない）
        uup = _d40010_unit_upd(con, sb, km, waku, at['unitcd'], sky, hi, ji,
                               wsid, torikesi=True)
        cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s, %s, %s,'
                 ' %s, %s) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
                 % (Q(D40010_TOJITSU), Q('SKYDAT'), Q('SEIBAN'), Q('KOMOKU'),
                    Q('DTKBN'), Q('SKKBN'), Q('TACDAT'), Q('TACTIM'),
                    Q('CRTDAY'), Q('UPDDAY'), Q('UPDTIM'), Q('WSID')),
                 (sky, sb, km, D40010_DTKBN[shori], D40020_SKKBN,
                  at['tacdat'], at['tactim'], hi, 0, ji, wsid))
        tjout = 1
    else:
        for r in at['kesu']:
            if at['torisi'] == '1':
                if tdenno is None:
                    tdenno = D40010_tsugi_tdenno(con)
                if tdenno is None:
                    raise ValueError('発番ファイルに 発番区分 %s の行が'
                                     'ありません' % D40010_HATKBN)
                cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
                         % (Q(D40010_TORI),
                            ', '.join(Q(c) for c in (
                                'TDENNO', 'SKYDAT', 'SEIBAN', 'KOMOKU',
                                'SRKBN', 'SKKBN', 'KMSYOK', 'SURYO',
                                'HANDAT', 'HANTIM', 'TACDAT', 'TACTIM',
                                'SHAKOF', 'JNYUF', 'CRTDAY', 'UPDDAY',
                                'UPDTIM', 'WSID')
                                + tuple('UNITCD_%d' % i
                                        for i in range(1, 11))),
                            ', '.join('?' for _ in range(28))),
                         (tdenno, _su(r['SKYDAT']), _mo(r['SEIBAN']),
                          _su(r['KOMOKU']), _mo(r['SRKBN']),
                          #   仕様書は「1（ユニット）固定」だが 3 を書く（上の註）
                          D40020_SKKBN, _mo(r['KMSYOK']), _su(r['SURYO']),
                          _su(r['HANDAT']), _su(r['HANTIM']),
                          _su(r['TACDAT']), _su(r['TACTIM']), '', '',
                          hi, 0, ji, wsid)
                         + tuple(_mo(r['UNITCD_%d' % i])
                                 for i in range(1, 11)))
                tout += 1
                tdenno += 1
            #   消した行の処理区分で、出荷（枠9）か再出荷（枠10）かが決まる
            w = D40010_WAKU.get(_mo(r['SRKBN']), 9)
            uup += _d40010_unit_upd(
                con, sb, km, w,
                [_mo(r['UNITCD_%d' % i]) for i in range(1, 11)
                 if _mo(r['UNITCD_%d' % i])], 0, hi, ji, wsid, torikesi=True)
            c = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ? AND TRIM(%s) = ?'
                         " AND %s = ? AND TRIM(%s) = '3'"
                         % (Q(D40010_SIJI), Q('SKYDAT'), Q('SEIBAN'),
                            Q('KOMOKU'), Q('SKKBN')), (sky, sb, km))
            dlt += c.rowcount
        c = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ? AND TRIM(%s) = ?'
                     ' AND %s = ?'
                     % (Q(D40010_TOJITSU), Q('SKYDAT'), Q('SEIBAN'),
                        Q('KOMOKU')), (sky, sb, km))
        if c.rowcount:
            tjdlt = c.rowcount
        else:
            cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s, %s,'
                     ' %s, %s, %s) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
                     % (Q(D40010_TOJITSU), Q('SKYDAT'), Q('SEIBAN'),
                        Q('KOMOKU'), Q('DTKBN'), Q('SKKBN'), Q('TACDAT'),
                        Q('TACTIM'), Q('CRTDAY'), Q('UPDDAY'), Q('UPDTIM'),
                        Q('WSID')),
                     (sky, sb, km, '3', D40020_SKKBN, 0, 9999, hi, 0, ji,
                      wsid))
            tjout = 1
    if tdenno is not None:
        cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                 ' WHERE TRIM(%s) = ? AND TRIM(%s) = %s'
                 % (Q(D40010_HATUBAN), Q('RENBAN'), Q('UPDDAY'), Q('UPDTIM'),
                    Q('WSID'), Q('HATKBN'), Q('HATUCD'), "''"),
                 (tdenno - 1, hi, ji, wsid, D40010_HATKBN))
    nani = []
    if out:
        nani.append('出荷指示ファイルへ %d件 追加（出荷区分 %s・ユニット %s）'
                    % (out, D40020_SKKBN, '/'.join(at['unitcd']) or 'なし'))
    if dlt:
        nani.append('出荷指示ファイルから %d件 削除' % dlt)
    if tout:
        nani.append('取消出荷指示ファイルへ %d件（取消指示Ｎｏ %d〜）'
                    % (tout, tdenno - tout))
    nani.append('ユニット管理ファイル %d件 更新（作業実績ファイルは'
                '参照だけなので触りません）' % uup)
    if tjout or tjdlt:
        nani.append('当日出荷指示ジャーナル 追加%d件・削除%d件' % (tjout, tjdlt))
    return {'out': out, 'dlt': dlt, 'tori': tout, 'unit': uup,
            'tojitsu_out': tjout, 'tojitsu_dlt': tjdlt, 'tdenno': tdenno,
            'nani': '／'.join(nani)}


def D40020_gamen(con, ire=None, kyou=None):
    """ユニット出荷指示入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    d = {'ire': ire, 'shori_hyo': D40020_SHORI, 'torisi_hyo': D40020_TORISI,
         'err': D40020_ERR, 'msg': D40020_MSG, 'rei': D40020_rei(con),
         'kyou': hi, 'skkbn': D40020_SKKBN,
         'e1_chuki': D40020_E1_CHUKI, 'b6_chuki': D40020_B6_CHUKI,
         'hatkbn': D40010_HATKBN, 'tsugi_tdenno': D40010_tsugi_tdenno(con)}
    seiban = _mo(ire.get('seiban'))
    komoku = _mo(ire.get('komoku'))
    kami = E20030_kami(con, seiban) if seiban else None
    kr = E20030_komoku(con, seiban, komoku) if (kami and komoku) else None
    d['kami'], d['komoku_rec'] = kami, kr
    d['midashi'] = E20350_midashi(con, seiban, '') if kami else {}
    d['seimei'] = _mo(kr['SEIMEI'])[:10] if kr else ''
    d['jyusuryo'] = _su(kr['SURYO']) if kr else 0
    d['naisu'] = ('%s%s' % (_mo(kr['NAISU1']), _su(kr['NAISU2']))) if kr else ''
    d['ichiran'] = D40020_unit_ichiran(con, seiban, komoku) if kr else []
    d['ima'] = D40010_siji_aru(con, seiban, komoku) if kr else []
    return d


# ================================================================
#  D40030KO  完成品出荷実績入力 … 工程75
# ================================================================
#   仕様書 Ｄ４００３０ＫＯ（20ページ）
#     C1SS11 概要／C1PS12 モジュール構成図／C1PS13 処理定義×3／
#     C1PS14 画面項目仕様×3／C1PS15 出力項目仕様×6／C1PS18 メッセージ×3／
#     B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表
#
#   ■ 何をする画面か
#     出荷**指示**（工程66）を出したものに、実際に出した日・数量・運輸担当を
#     入れて**実績**にする。伝票Ｎｏが自動発番され、出荷伝票が発行される。
#     処理区分は 1新規／2修正／3取消。
#
#   ■ 使うファイル
#     参照  受注（鑑）／受注（項目）／組織マスタ／名称マスタ／製品区分マスタ／
#           取引先マスタ／作業実績／作業マスタ／運用条件／出荷実績(L2,L3)
#     更新  出荷実績 ＣＳＪＳＦＰ／出荷実績ヘッダー ＣＪＳＨＦＰ／
#           ユニット管理 ＣＵＮＩＦＰ／発番 ＡＨＡＴＭＰ／
#           届先情報 ＣＯＩＦＦＰ／出荷指示 ＣＳＳＪＦＰ／
#           ユニット復元 ＣＵＨＫＦＰ
#
#   ■ 実データで裏を取ったこと
#     (1) **伝票Ｎｏの発番は 発番区分 63・発番コード ブランク**。
#         発番ファイルのその行の連番は **139,899**、出荷実績ヘッダーファイルの
#         伝票Ｎｏの最大も **139,899** でぴたり一致した。
#         仕様書どおり「連番1に1を加算し、0や連番上限以上になったときは
#         連番下限を使用する」。
#     (2) **Ｄ－４ ⑤（ＥＲＲ０１４）が効く製品区分が実データで分かる**。
#         条件は「受注Ｆの生産計上日＝0 で 製品区分マスタの生産計上作業＝
#         運用条件Ｆの出荷計上作業、または 受注Ｆの出図計上日＝0 で
#         製品区分マスタの出図計上作業＝運用条件Ｆの出荷計上作業」。
#         運用条件の出荷作業コードは **2700**、製品区分マスタで生産計上作業が
#         2700 なのは **06 現場作業／07 電気工事／08 搬入経費／09 運賃／
#         12 その他** の5つ。出図計上作業が 2700 の製品区分は**無い**。
#     (3) ユニット管理ファイルの枠は工程66・67と同じ（**枠9＝出荷・枠10＝再出荷**）。
#         どちらを使うかは**出荷指示ファイルの処理区分**で決まる。
D40030_SHORI = {'1': '新規', '2': '修正', '3': '取消'}
D40030_HATKBN = '63'            # 伝票Ｎｏの発番区分（発番コードはブランク）
D40030_JISSEKI = 'CSJSFP'       # 出荷実績ファイル
D40030_HEADER = 'CJSHFP'        # 出荷実績ヘッダーファイル
D40030_TODOKE = 'COIFFP'        # 届先情報ファイル
D40030_SEIKMAS = 'CSHKMP'       # 製品区分マスタ
D40030_TORIMAS = 'ATORMP'       # 取引先マスタ
D40030_FUKUGEN = 'CUHKFP'       # ユニット復元ファイル
D40030_SENTAKU = '9'            # 選択欄（出荷しない／取消す項目に 9）
D40030_UNPAN_OK = ('1', '2')    # 運輸（1＝古川運輸が担当・2＝担当しない）
D40030_GYO = 20                 # 画面の明細（項目表示 1〜20）
D40030_KESU_SKKBN = ('1', '2')  # 取消で消す出荷区分（完成品・先出し後完成品）

D40030_ERR = {
    'ERR001': '処理区分が誤っています。',
    'ERR002': '該当製番が受注データに存在しません。',
    'ERR003': '該当製番は受注取消になっています。',
    'ERR004': '日付に誤りがあります。',
    'ERR005': '当日以前の日付は入力できません。',
    'ERR006': '運搬方法に誤りがあります。',
    'ERR007': '項目選択に誤りがあります。',
    'ERR008': '数量を入力してください',
    'ERR009': '運輸担当区分に誤りがあります。',
    'ERR010': '未出荷項目に対し運輸区分が入力されました',
    'ERR011': '出荷実績入力済です。再出荷で実績を上げてください',
    'ERR012': '出荷実績データが存在します。再出荷で実績を上げてください',
    'ERR013': '入力された日付で既に出荷実績データが存在します。',
    'ERR014': '実績職場入力が必要なため処理できません。'
              'ユニット出荷実績入力で処理してください',
    'ERR015': '入力項目は受注取消になっています。',
    'ERR016': '出荷実績に存在しない伝票Ｎｏです。',
    'ERR017': '選択された項目は受注データに存在しません',
    'ERR018': '出荷の実績が無いため、再出荷としては処理できません',
    'WRN001': '受注数量をオーバーしています。',
    'WRN002': '入力された出荷予定日に該当する出荷指示データが存在しません',
}
D40030_MSG = {
    'MSG001': '処理区分を入力してください',
    'MSG002': '伝票Ｎｏの入力をしてください',
    'MSG003': '製番、出荷予定日、出荷実績日の入力をしてください',
    'MSG004': '届け先情報を入力してください',
    'MSG005': '項目選択をしてください',
    'MSG006': '確認してください',
}
#   仕様書には**処理区分2（修正）のデータ出力表が無い**（①新規と③取消だけ）。
#   画面遷移図の「条2 修正 … ＥＮＴ データ ＵＰＤＡＴＥ」と、画面項目仕様 Ｄ－１の
#   「処理区分が修正のとき、出荷取消項目に対し "9" が入力される」から、
#   **9 を付けた項目は取消し、付けない項目は数量・運輸担当区分を直す**とした。
D40030_SYUSEI_CHUKI = ('仕様書には処理区分2（修正）のデータ出力表がありません'
                       '（①新規と③取消だけ）。画面遷移図の「データＵＰＤＡＴＥ」と'
                       '画面項目仕様 D-1「修正のとき、出荷取消項目に対し 9 が'
                       '入力される」から、9 を付けた項目は取消・付けない項目は'
                       '数量と運輸担当区分を直す、としています。村上様への確認事項。')


def D40030_tsugi_denpno(con):
    """Ｂ－１ 伝票Ｎｏ。発番ファイル（区分63・コードはブランク）から次の番号。

      「連番1に1を加算し、その結果 0 や連番上限以上になったときは
        連番下限を使用する」（仕様書のとおり）。
    """
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS r, %s AS a, %s AS b FROM %s'
                 " WHERE TRIM(%s) = ? AND TRIM(%s) = ''"
                 % (Q('RENBAN'), Q('RKAGEN'), Q('RJOGEN'), Q(D40010_HATUBAN),
                    Q('HATKBN'), Q('HATUCD')), (D40030_HATKBN,))
    if not r:
        return None
    no = _su(r['r']) + 1
    if no == 0 or no >= _su(r['b']):
        no = _su(r['a'])
    return no


def D40030_torihiki(con, cd):
    """Ｂ－７ 注文先。受注（鑑）の受注先コードで取引先マスタ。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS n FROM %s WHERE TRIM(%s) = ?'
                 % (Q('TORNAS'), Q(D40030_TORIMAS), Q('TORICD')), (_mo(cd),))
    return _mo(r['n']) if r else ''


def D40030_unpan_na(con, cd):
    """Ｃ－６ 運搬名称。名称マスタ（名称区分43）の漢字名称の先頭7文字。"""
    return _meisho_atari(meisho_hiku(con, NAM_UNPAN), cd)[:7]


def D40030_todoke(con, seiban):
    """Ｃ－１〜Ｃ－３ 届先。届先情報ファイルの3組を出す。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                 % (Q(D40030_TODOKE), Q('SEIBAN')), (_mo(seiban),))
    if not r:
        return []
    out = []
    for i in (1, 2, 3):
        a1 = _mo(r['ADRS1__%d' % i])
        a2 = _mo(r['ADRS2__%d' % i])
        na = _mo(r['NAME___%d' % i])
        te = _mo(r['TEL____%d' % i])
        if a1 or a2 or na or te:
            out.append({'adrs1': a1, 'adrs2': a2, 'name': na, 'tel': te})
    return out


def D40030_kami_todoke(con, kami):
    """Ｃ－１の初期表示＝受注（鑑）の送先。"""
    if not kami:
        return {'adrs1': '', 'adrs2': '', 'name': '', 'tel': ''}
    return {'adrs1': _mo(kami['OKRAD1']), 'adrs2': _mo(kami['OKRAD2']),
            'name': _mo(kami['OKURIM']), 'tel': _mo(kami['OKRTEL'])}


def D40030_seikbn(con, cd):
    """製品区分マスタの1行。"""
    Q = cimdb.Q
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                    % (Q(D40030_SEIKMAS), Q('SEIKBN')), (_mo(cd),))


def D40030_jisseki_shokuba_iru(con, kr, code_shukka):
    """Ｄ－４ ⑤（ＥＲＲ０１４）＝実績職場の入力が要るか。

      受注Ｆの生産計上日＝0 で 製品区分マスタの生産計上作業＝出荷計上作業、
      または 受注Ｆの出図計上日＝0 で 製品区分マスタの出図計上作業＝出荷計上作業
      のときエラー（ユニット出荷実績入力＝工程76 で処理する）。
    """
    if not kr:
        return False
    m = D40030_seikbn(con, _mo(kr['SEIKBN']))
    if not m:
        return False
    c = _mo(code_shukka)
    if not c:
        return False
    if _su(kr['SEIDAY']) == 0 and _mo(m['SEIKCD']) == c:
        return True
    if _su(kr['SZUDAY']) == 0 and _mo(m['SYUKCD']) == c:
        return True
    return False


def D40030_shiji_ichiran(con, seiban, skydat):
    """2・2・2 指示項目セット処理（処理区分が新規のとき）。

      出荷指示ファイルに対し、出荷予定日・製番で位置付け、順次入力する。
      **出荷区分＝1 または 2 でかつ、実績入力フラグ＝ブランク**のデータを対象。
    """
    Q = cimdb.Q
    out = []
    for r in cimdb.q(con, 'SELECT * FROM %s WHERE %s = ? AND TRIM(%s) = ?'
                     ' ORDER BY %s' % (Q(D40010_SIJI), Q('SKYDAT'),
                                       Q('SEIBAN'), Q('KOMOKU')),
                     (_su(skydat), _mo(seiban))):
        if _mo(r['SKKBN']) not in D40030_KESU_SKKBN:
            continue
        if _mo(r['JNYUF']):
            continue
        out.append(dict(r))
    return out[:D40030_GYO]


def D40030_denpyo_ichiran(con, denpno):
    """処理区分が修正・取消のとき、伝票Ｎｏに一致する項目を出荷実績Ｆより。"""
    Q = cimdb.Q
    return [dict(r) for r in cimdb.q(
        con, 'SELECT * FROM %s WHERE %s = ? ORDER BY %s'
        % (Q(D40030_JISSEKI), Q('DENPNO'), Q('KOMOKU')), (_su(denpno),))]


def D40030_rei(con, kazu=12):
    """画面の練習用に、まだ実績が入っていない出荷指示をいくつか。"""
    Q = cimdb.Q
    sql = ("SELECT %s AS s, %s AS h, COUNT(*) AS n FROM %s"
           " WHERE TRIM(%s) IN ('1','2') AND TRIM(%s) = ''"
           " GROUP BY %s, %s ORDER BY %s DESC"
           % (Q('SEIBAN'), Q('SKYDAT'), Q(D40010_SIJI), Q('SKKBN'),
              Q('JNYUF'), Q('SEIBAN'), Q('SKYDAT'), Q('SKYDAT')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        out.append({'seiban': _mo(r['s']), 'hi': _su(r['h']),
                    'kazu': _su(r['n'])})
    return out


def D40030_shukka_kbn(units):
    """出力項目仕様 Ａ－５ 出荷区分。

      構成しているユニットの作業完了実績日（出荷実績日）を見て、
      **全てのユニットが0のときは 1 完成品出荷**、それ以外は 2 先出し後完成品出荷。
    """
    if not units:
        return '1'
    return '1' if all(u['jisseki'] == 0 for u in units) else '2'


def D40030_unitcd(units):
    """Ａ－１３ ユニットコード＝作業完了実績日＝0 のユニットを全て（10件まで）。"""
    return [u['cd'] for u in units if u['jisseki'] == 0][:10]


def D40030_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる（C1PS14 のとおり）。"""
    Q = cimdb.Q
    ire = dict(ire or {})
    a, chuki, keikoku = [], {}, []

    def ng(ran, ban, me=''):
        a.append((ran, ban))
        if me:
            chuki[ban] = me

    hi_kyou, _ji = _nichiji(kyou)
    shori = _mo(ire.get('shori'))
    seiban = _mo(ire.get('seiban'))
    code = D40010_unyo_code(con)

    #   A-3 処理区分
    if shori not in D40030_SHORI:
        ng('処理区分', 'ERR001')
    #   B-1 伝票Ｎｏ（修正・取消のとき出荷実績Ｆに存在すること）
    denpno = _su(ire.get('denpno'))
    moto = []
    if shori in ('2', '3'):
        moto = D40030_denpyo_ichiran(con, denpno)
        if not moto:
            ng('伝票Ｎｏ', 'ERR016')
        else:
            seiban = _mo(moto[0]['SEIBAN'])
    #   B-2 製番
    kami = E20030_kami(con, seiban) if seiban else None
    if not kami:
        ng('製番', 'ERR002')
    elif _mo(kami['JYOKBN']) == E20350_TORIKESI:
        ng('製番', 'ERR003')
    #   B-3 出荷予定日（取消のときは非入力）
    skydat = _d40010_hi(ire.get('skydat'))
    if skydat is None:
        ng('出荷予定日', 'ERR004')
        skydat = 0
    #   B-4 出荷実績日（当日以降）
    skjdat = _d40010_hi(ire.get('skjdat'))
    if skjdat is None:
        ng('出荷実績日', 'ERR004')
        skjdat = 0
    elif shori == '1' and skjdat < hi_kyou:
        ng('出荷実績日', 'ERR005')
    #   C-5 運搬方法（名称マスタ 区分43 に在ること）
    hanhh = _mo(ire.get('hanhh'))
    if hanhh and not _meisho_atari(meisho_hiku(con, NAM_UNPAN), hanhh):
        ng('運搬方法', 'ERR006')

    #   明細（新規は出荷指示ファイルから、修正・取消は出荷実績ファイルから）
    if shori == '1':
        moto = D40030_shiji_ichiran(con, seiban, skydat)
        if not moto and not a:
            keikoku.append(('出荷予定日 %d' % skydat, 'WRN002'))
    gyo, deta = [], []
    for r in moto:
        km = _su(r['KOMOKU'])
        sen = _mo((ire.get('sentaku') or {}).get(str(km)))
        sur = _su((ire.get('suryo') or {}).get(str(km)))
        unt = _mo((ire.get('unyu') or {}).get(str(km))) or '1'
        #   D-1 選択は '9' かブランク
        if sen and sen != D40030_SENTAKU:
            ng('項目 %d の選択' % km, 'ERR007')
            continue
        kr = E20030_komoku(con, seiban, km)
        shiji_srkbn = _mo(r.get('SRKBN'))
        waku = D40010_WAKU.get(shiji_srkbn, 9)
        units = D40010_unit_jyokyo(con, seiban, km, waku)
        x = {'komoku': km, 'sen': sen, 'suryo': sur, 'unyu': unt,
             'srkbn': shiji_srkbn, 'waku': waku, 'units': units,
             'skkbn': D40030_shukka_kbn(units),
             'unitcd': D40030_unitcd(units),
             'workcd': code.get(shiji_srkbn, ''),
             'seimei': _mo(kr['SEIMEI'])[:8] if kr else '',
             'skydat': _su(r.get('SKYDAT')), 'moto': r}
        gyo.append(x)
        if sen == D40030_SENTAKU:
            #   選択（9）が付いた項目は出荷しない／取消す
            if shori == '3' or shori == '2':
                deta.append(x)      # 取消す対象
            continue
        #   D-2 数量（選択がブランクのときだけ見る）
        if shori != '3':
            if sur < 1:
                ng('項目 %d の数量' % km, 'ERR008')
                continue
            if kr:
                jr = D40010_jisseki(con, seiban, km, '0000')
                nokori = _su(kr['SURYO']) - _su(jr['SUMISU'] if jr else 0)
                if sur > nokori:
                    keikoku.append(('項目 %d（受注 %d・出荷済 %d）'
                                    % (km, _su(kr['SURYO']),
                                       _su(jr['SUMISU'] if jr else 0)),
                                    'WRN001'))
            #   D-3 運輸
            if unt not in D40030_UNPAN_OK:
                ng('項目 %d の運輸' % km, 'ERR009')
                continue
        if shori == '1':
            #   D-4 ③ 受注（項目）に在り、取消になっていないこと
            if not kr:
                ng('項目 %d' % km, 'ERR017')
                continue
            if _su(kr['TRIDAY']) or _mo(kr['DELFLG']) == '1':
                ng('項目 %d' % km, 'ERR015')
                continue
            jw = D40010_jisseki(con, seiban, km, code.get(shiji_srkbn, ''))
            if shiji_srkbn == '1':
                #   ① 作業実績が在るとき、完了実績日＝0であること
                if jw and _su(jw['KJSKBI']):
                    ng('項目 %d' % km, 'ERR011')
                    continue
                #   ② 出荷実績に 処理区分1・出荷計上1 のデータが無いこと
                if _d40030_jisseki_aru(con, seiban, km, '1', '1'):
                    ng('項目 %d' % km, 'ERR012')
                    continue
            elif shiji_srkbn == '2':
                #   ⑥ 再出荷は、出荷の実績があること
                if not (jw and _su(jw['KJSKBI'])) and \
                        not _d40030_jisseki_aru(con, seiban, km, '1', '1'):
                    ng('項目 %d' % km, 'ERR018')
                    continue
            #   ④ 出荷実績に同一製番・項目・出荷実績日のデータが無いこと
            if _d40030_onaji_hi(con, seiban, km, skjdat):
                ng('項目 %d' % km, 'ERR013')
                continue
            #   ⑤ 実績職場の入力が要るものは工程76で
            if D40030_jisseki_shokuba_iru(con, kr, code.get('1', '')):
                ng('項目 %d' % km, 'ERR014')
                continue
        deta.append(x)
    if shori == '1' and not deta and not a and moto:
        ng('項目', 'ERR007')
    return {'ayamari': a, 'chuki': chuki, 'keikoku': keikoku, 'kami': kami,
            'gyo': gyo,
            'atai': {'shori': shori, 'seiban': seiban, 'denpno': denpno,
                     'skydat': skydat, 'skjdat': skjdat,
                     'adrs1': _mo(ire.get('adrs1')),
                     'adrs2': _mo(ire.get('adrs2')),
                     'name': _mo(ire.get('name')),
                     'tel': _mo(ire.get('tel')),
                     'nkosu': _su(ire.get('nkosu')), 'hanhh': hanhh,
                     'deta': deta}}


def _d40030_jisseki_aru(con, seiban, komoku, srkbn, skkeij):
    """出荷実績ファイルに、処理区分・出荷計上が合う行が在るか。"""
    Q = cimdb.Q
    return bool(cimdb.q1(
        con, 'SELECT 1 AS a FROM %s WHERE TRIM(%s) = ? AND %s = ?'
        ' AND TRIM(%s) = ? AND TRIM(%s) = ?'
        % (Q(D40030_JISSEKI), Q('SEIBAN'), Q('KOMOKU'), Q('SRKBN'),
           Q('SKKEIJ')), (_mo(seiban), _su(komoku), _mo(srkbn), _mo(skkeij))))


def _d40030_onaji_hi(con, seiban, komoku, hi):
    """出荷実績ファイルに、同一製番・項目・出荷実績日の行が在るか。"""
    Q = cimdb.Q
    return bool(cimdb.q1(
        con, 'SELECT 1 AS a FROM %s WHERE TRIM(%s) = ? AND %s = ? AND %s = ?'
        % (Q(D40030_JISSEKI), Q('SEIBAN'), Q('KOMOKU'), Q('SKJDAT')),
        (_mo(seiban), _su(komoku), _su(hi))))


def D40030_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """2・5・1 データ出力処理（新規／修正／取消）。"""
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    at = shirabe['atai']
    hi, ji = _nichiji(kyou)
    shori, sb = at['shori'], at['seiban']
    out = dlt = upd = hout = uup = sup = tout = 0
    denpno = at['denpno']

    if shori == '1':
        #   伝票Ｎｏを発番する（Ｂ－１の規則）
        denpno = D40030_tsugi_denpno(con)
        if denpno is None:
            raise ValueError('発番ファイルに 発番区分 %s の行がありません'
                             % D40030_HATKBN)
        kr0 = None
        for x in at['deta']:
            km = x['komoku']
            kr = E20030_komoku(con, sb, km)
            kr0 = kr0 or kr
            #   出荷実績ファイル
            cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
                     % (Q(D40030_JISSEKI),
                        ', '.join(Q(c) for c in (
                            'SKJDAT', 'SEIBAN', 'KOMOKU', 'SRKBN', 'SKKBN',
                            'DENPNO', 'SKKEIJ', 'SKKDAT', 'SKSYOK', 'DKSYOK',
                            'SURYO', 'TANI', 'WORKCD', 'UNTKBN', 'SEIKBN',
                            'DHAKOF', 'SKYDAT', 'CRTDAY', 'UPDDAY', 'UPDTIM',
                            'WSID')
                            + tuple('UNITCD_%d' % i for i in range(1, 11))),
                        ', '.join('?' for _ in range(31))),
                     (at['skjdat'], sb, km, x['srkbn'], x['skkbn'], denpno,
                      '1', hi, '', '', x['suryo'],
                      _mo(kr['TANICD']) if kr else '', x['workcd'],
                      x['unyu'], _mo(kr['SEIKBN']) if kr else '', '',
                      x['skydat'], hi, hi, ji, wsid)
                     + tuple((x['unitcd'] + [''] * 10)[:10]))
            out += 1
            #   ユニット管理ファイル（作業完了実績日＝0 のユニットだけ）
            uup += _d40030_unit_upd(con, sb, km, x['waku'], x['unitcd'],
                                    at['skjdat'], '1', hi, ji, wsid)
            #   出荷指示ファイルの実績入力フラグを 1 に
            c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                         ' WHERE %s = ? AND TRIM(%s) = ? AND %s = ?'
                         % (Q(D40010_SIJI), Q('JNYUF'), Q('UPDDAY'),
                            Q('UPDTIM'), Q('WSID'), Q('SKYDAT'), Q('SEIBAN'),
                            Q('KOMOKU')),
                         ('1', hi, ji, wsid, x['skydat'], sb, km))
            sup += c.rowcount
        #   出荷実績ヘッダーファイル
        cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s, %s, %s,'
                 ' %s, %s, %s, %s, %s) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,'
                 ' ?, ?, ?, ?, ?)'
                 % (Q(D40030_HEADER), Q('DENPNO'), Q('SEIBAN'), Q('SKJDAT'),
                    Q('ADRS1'), Q('ADRS2'), Q('NAME'), Q('TEL'), Q('NKOSU'),
                    Q('HANHH'), Q('KENSU'), Q('CRTDAY'), Q('UPDDAY'),
                    Q('UPDTIM'), Q('WSID')),
                 (denpno, sb, at['skjdat'], at['adrs1'], at['adrs2'],
                  at['name'], at['tel'], at['nkosu'], at['hanhh'], 0,
                  hi, hi, ji, wsid))
        hout = 1
        #   発番ファイル（新しい伝票Ｎｏを発番する都度更新）
        cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                 " WHERE TRIM(%s) = ? AND TRIM(%s) = ''"
                 % (Q(D40010_HATUBAN), Q('RENBAN'), Q('UPDDAY'), Q('UPDTIM'),
                    Q('WSID'), Q('HATKBN'), Q('HATUCD')),
                 (denpno, hi, ji, wsid, D40030_HATKBN))
        #   届先情報ファイル（既にセットされている届先と違うときだけ出す）
        tout = _d40030_todoke_dasu(con, sb, at, hi, ji, wsid)
    else:
        for x in at['deta']:
            km = x['komoku']
            if shori == '3' or x['sen'] == D40030_SENTAKU:
                #   出荷実績ファイルから消す（出荷区分1・2に一致するもの）
                c = cimdb.ex(con, 'DELETE FROM %s WHERE TRIM(%s) = ?'
                             ' AND %s = ? AND %s = ? AND TRIM(%s) IN (?, ?)'
                             % (Q(D40030_JISSEKI), Q('SEIBAN'), Q('KOMOKU'),
                                Q('SKJDAT'), Q('SKKBN')),
                             (sb, km, at['skjdat']) + D40030_KESU_SKKBN)
                dlt += c.rowcount
                #   ユニット管理ファイルを戻す（ユニット復元ファイルがあればそこから）
                uup += _d40030_unit_modosu(con, sb, km, x['waku'],
                                           x['unitcd'] or
                                           [u['cd'] for u in x['units']],
                                           hi, ji, wsid)
                #   出荷指示ファイルの実績入力フラグをブランクに戻す
                c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?,'
                             ' %s = ? WHERE TRIM(%s) = ? AND %s = ?'
                             % (Q(D40010_SIJI), Q('JNYUF'), Q('UPDDAY'),
                                Q('UPDTIM'), Q('WSID'), Q('SEIBAN'),
                                Q('KOMOKU')), ('', hi, ji, wsid, sb, km))
                #   （出荷予定日まで絞れるときは、そこまで見る）
                sup += c.rowcount
            else:
                #   修正：数量と運輸担当区分を直す（仕様書に出力表が無い・上の註）
                c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?,'
                             ' %s = ?, %s = ? WHERE %s = ? AND TRIM(%s) = ?'
                             ' AND %s = ?'
                             % (Q(D40030_JISSEKI), Q('SURYO'), Q('UNTKBN'),
                                Q('UPDDAY'), Q('UPDTIM'), Q('WSID'),
                                Q('DENPNO'), Q('SEIBAN'), Q('KOMOKU')),
                             (x['suryo'], x['unyu'], hi, ji, wsid,
                              denpno, sb, km))
                upd += c.rowcount
    nani = []
    if out:
        nani.append('出荷実績ファイルへ %d件 追加（伝票Ｎｏ %d）' % (out, denpno))
    if hout:
        nani.append('出荷実績ヘッダーへ 1件')
    if upd:
        nani.append('出荷実績ファイルを %d件 直した' % upd)
    if dlt:
        nani.append('出荷実績ファイルから %d件 削除' % dlt)
    nani.append('ユニット管理 %d件／出荷指示の実績入力フラグ %d件' % (uup, sup))
    if tout:
        nani.append('届先情報ファイルへ 1件（いままでと違う届先）')
    return {'out': out, 'upd': upd, 'dlt': dlt, 'header': hout, 'unit': uup,
            'shiji': sup, 'todoke': tout, 'denpno': denpno,
            'nani': '／'.join(nani)}


def _d40030_unit_upd(con, seiban, komoku, waku, unitcd, skjdat, jiskbn,
                     hi, ji, wsid):
    """ユニット管理ファイルの出荷（再出荷）枠に実績日・実績区分を入れる。

      出力項目仕様 Ｄ－１〜Ｄ－３：
        作業完了実績日 … 新規＝画面の出荷実績日
        実績区分       … 新規＝1
        未出荷理由コード … 新規＝ブランク
      対象は「作業完了実績日＝0」のユニットだけ。
    """
    Q = cimdb.Q
    n = 0
    for cd in unitcd:
        if not _mo(cd):
            continue
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?,'
                     ' %s = ?, %s = ? WHERE TRIM(%s) = ? AND %s = ?'
                     ' AND TRIM(%s) = ? AND %s = 0'
                     % (Q(D40010_UNIT), Q('WKANBI_%d' % waku),
                        Q('JISKBN_%d' % waku), Q('MIRIYU'), Q('UPDDAY'),
                        Q('UPDTIM'), Q('WSID'), Q('SEIBAN'), Q('KOMOKU'),
                        Q('UNITCD'), Q('WKANBI_%d' % waku)),
                     (_su(skjdat), _mo(jiskbn), '', hi, ji, wsid,
                      _mo(seiban), _su(komoku), _mo(cd)))
        n += c.rowcount
    return n


def _d40030_fukugen_yomu(con, seiban, komoku, unitcd, waku):
    """ユニット復元ファイルから「ひとつ前の実績日・未出荷理由」を読む。

      ＣＵＨＫＦＰ は 製番＋項目＋ユニット で、
        実績回数1 ＪＣＮＴ１／初期実績日 ＳＴＲＪＤＴ／実績日 ＪＩＳＤＡＴ×10
        実績回数2 ＪＣＮＴ２／初期再実績日 ＳＳＪＤＴ／再実績日 ＳＪＩＳＤＴ×10
        実績回数3 ＪＣＮＴ３／初期未出荷理由 ＳＳＲＩＹＵ／未出荷理由 ＭＩＲＩＹＵ×10
      という**履歴**を持っている。取消は「ひとつ前」に戻す、と読んだ
      （回数が1以下なら初期値）。
      ※**実データは0件**なので、この読み方は現物で確かめられていない。
        村上様への確認事項。0件のときは 0・ブランクに戻す。
    """
    Q = cimdb.Q
    if not _d40030_fukugen_aru(con):
        return 0, ''
    f = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                 ' AND TRIM(%s) = ?'
                 % (Q(D40030_FUKUGEN), Q('SEIBAN'), Q('KOMOKU'),
                    Q('UNITCD')), (_mo(seiban), _su(komoku), _mo(unitcd)))
    if not f:
        return 0, ''
    if waku == 10:
        kai, hajime, na = _su(f['JCNT2']), _su(f['SSJDT']), 'SJISDT_%d'
    else:
        kai, hajime, na = _su(f['JCNT1']), _su(f['STRJDT']), 'JISDAT_%d'
    bi = _su(f[na % (kai - 1)]) if kai >= 2 else hajime
    k3 = _su(f['JCNT3'])
    ri = _mo(f['MIRIYU_%d' % (k3 - 1)]) if k3 >= 2 else _mo(f['SSRIYU'])
    return bi, ri


def _d40030_unit_modosu(con, seiban, komoku, waku, unitcd, hi, ji, wsid):
    """取消のとき、ユニット管理ファイルをユニット復元ファイルから戻す。"""
    Q = cimdb.Q
    n = 0
    for cd in unitcd:
        if not _mo(cd):
            continue
        bi, ri = _d40030_fukugen_yomu(con, seiban, komoku, cd, waku)
        kb = '1' if bi else ''
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?,'
                     ' %s = ?, %s = ? WHERE TRIM(%s) = ? AND %s = ?'
                     ' AND TRIM(%s) = ?'
                     % (Q(D40010_UNIT), Q('WKANBI_%d' % waku),
                        Q('JISKBN_%d' % waku), Q('MIRIYU'), Q('UPDDAY'),
                        Q('UPDTIM'), Q('WSID'), Q('SEIBAN'), Q('KOMOKU'),
                        Q('UNITCD')),
                     (bi, kb, ri, hi, ji, wsid, _mo(seiban), _su(komoku),
                      _mo(cd)))
        n += c.rowcount
    return n


def _d40030_fukugen_aru(con):
    """ユニット復元ファイルに中身があるか（実データは0件）。"""
    try:
        return _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                            % cimdb.Q(D40030_FUKUGEN))['n']) > 0
    except Exception:
        return False


def _d40030_todoke_dasu(con, seiban, at, hi, ji, wsid):
    """届先情報ファイル（既にセットされている届先と違うときだけ出す）。"""
    Q = cimdb.Q
    ima = D40030_todoke(con, seiban)
    ko = (at['adrs1'], at['adrs2'], at['name'], at['tel'])
    for t in ima:
        if (t['adrs1'], t['adrs2'], t['name'], t['tel']) == ko:
            return 0            # 同じものが在るので出さない
    r = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                 % (Q(D40030_TODOKE), Q('SEIBAN')), (_mo(seiban),))
    if r:
        #   1→2→3 へ押し出して、新しいものを1に入れる
        cimdb.ex(con, 'UPDATE %s SET %s WHERE TRIM(%s) = ?'
                 % (Q(D40030_TODOKE),
                    ', '.join('%s = ?' % Q(c) for c in (
                        'ADRS1__3', 'ADRS2__3', 'NAME___3', 'TEL____3',
                        'ADRS1__2', 'ADRS2__2', 'NAME___2', 'TEL____2',
                        'ADRS1__1', 'ADRS2__1', 'NAME___1', 'TEL____1',
                        'UPDDAY', 'UPDTIM', 'WSID')), Q('SEIBAN')),
                 (_mo(r['ADRS1__2']), _mo(r['ADRS2__2']), _mo(r['NAME___2']),
                  _mo(r['TEL____2']), _mo(r['ADRS1__1']), _mo(r['ADRS2__1']),
                  _mo(r['NAME___1']), _mo(r['TEL____1'])) + ko
                 + (hi, ji, wsid, _mo(seiban)))
    else:
        cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s, %s, %s)'
                 ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)'
                 % (Q(D40030_TODOKE), Q('SEIBAN'), Q('ADRS1__1'),
                    Q('ADRS2__1'), Q('NAME___1'), Q('TEL____1'), Q('CRTDAY'),
                    Q('UPDDAY'), Q('UPDTIM'), Q('WSID')),
                 (_mo(seiban),) + ko + (hi, hi, ji, wsid))
    return 1


def D40030_gamen(con, ire=None, kyou=None):
    """完成品出荷実績入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    code = D40010_unyo_code(con)
    d = {'ire': ire, 'shori_hyo': D40030_SHORI, 'err': D40030_ERR,
         'msg': D40030_MSG, 'rei': D40030_rei(con), 'kyou': hi,
         'code': code, 'hatkbn': D40030_HATKBN, 'gyo_kazu': D40030_GYO,
         'syusei_chuki': D40030_SYUSEI_CHUKI,
         'tsugi_denpno': D40030_tsugi_denpno(con)}
    shori = _mo(ire.get('shori'))
    seiban = _mo(ire.get('seiban'))
    if shori in ('2', '3') and _mo(ire.get('denpno')):
        m = D40030_denpyo_ichiran(con, ire.get('denpno'))
        if m:
            seiban = _mo(m[0]['SEIBAN'])
        d['moto'] = m
    kami = E20030_kami(con, seiban) if seiban else None
    d['kami'], d['seiban'] = kami, seiban
    d['midashi'] = E20350_midashi(con, seiban, '') if kami else {}
    d['chumon'] = D40030_torihiki(con, kami['JCYUCD']) if kami else ''
    d['kami_todoke'] = D40030_kami_todoke(con, kami)
    d['todoke'] = D40030_todoke(con, seiban) if kami else []
    d['unpan_na'] = D40030_unpan_na(con, ire.get('hanhh'))
    d['unpan_hyo'] = meisho_hiku(con, NAM_UNPAN)
    if shori == '1':
        skydat = _d40010_hi(ire.get('skydat')) or 0
        d['ichiran'] = D40030_shiji_ichiran(con, seiban, skydat) if kami else []
    else:
        d['ichiran'] = d.get('moto') or []
    #   Ｄ－４ ⑤（ＥＲＲ０１４）が効く製品区分を画面にも出す
    d['err014'] = []
    for m in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s'
                     % (cimdb.Q(D40030_SEIKMAS), cimdb.Q('SEIKBN'))):
        if _mo(m['SEIKCD']) == code.get('1') or _mo(m['SYUKCD']) == code.get('1'):
            d['err014'].append({'cd': _mo(m['SEIKBN']),
                                'na': _mo(m['SEINAM']),
                                'sei': _mo(m['SEIKCD']),
                                'syu': _mo(m['SYUKCD'])})
    return d


# ================================================================
#  D40040KO  ユニット出荷実績入力 … 工程76
# ================================================================
#   仕様書 Ｄ４００４０ＫＯ（20ページ）
#     C1SS11 概要／C1PS12 モジュール構成図／C1PS13 処理定義×4／
#     C1PS14 画面項目仕様×4／C1PS15 出力項目仕様×4／C1PS18 メッセージ×3／
#     B2UI11 画面レイアウト・画面遷移図／B1SA14 項目定義表
#
#   ■ 出荷の4画面の最後。工程75（完成品出荷実績）との違い
#     ・**処理区分が6通り**：1ユニット／2完成品／3計画外／4再出荷／5修正／6取消
#       （工程75 は 1新規／2修正／3取消 の3通り）。
#     ・**ユニットを画面で選び、出さないユニットには未出荷理由を入れる**
#       （名称マスタ 名称区分 **42**。実データに 01 鈑金不良〜23 立会修正 が在る）。
#     ・**生産計上職場を画面で入れる**。工程75 で ＥＲＲ０１４ になった
#       「実績職場の入力が要る」ものは、こちらで処理する。
#     ・出荷区分は **3（ユニット）固定**。
#     ・伝票Ｎｏの発番は工程75 と同じ **発番区分 63・コード ブランク**。
#
#   ■ 出図計上職場（出力項目仕様 Ａ－１０）
#     「出荷計上する かつ 受注（項目）Ｆの出図計上日＝0 かつ
#       製品区分Ｍの出図計上作業＝出荷計上作業のとき **6600** をセット。
#       上記以外のときブランク」。6600 は仕様書に直書きされた値。
#     ※いまの製品区分マスタには出図計上作業が 2700（＝出荷作業コード）のものが
#       無いので、この条件は現データでは成立しない。
D40040_SHORI = {'1': 'ユニット', '2': '完成品', '3': '計画外',
                '4': '再出荷', '5': '修正', '6': '取消'}
D40040_SKKBN = '3'              # 出荷区分は 3（ユニット）固定
D40040_NAM_RIYU = '42'          # 未出荷理由の名称区分
D40040_SENTAKU = ('1',)         # 選択欄（出荷するユニットに 1）
D40040_DKSYOK = '6600'          # 出図計上職場にセットする値（仕様書の直書き）
D40040_KEIJO = ('1', '2')       # 出荷計上 1する／2しない
D40040_SIJI_TAISHO = {'1': '1', '2': '2'}   # 画面の処理区分→出荷指示の処理区分

D40040_ERR = {
    'ERR001': '処理区分が誤っています。',
    'ERR002': '該当製番が受注データに存在しません。',
    'ERR003': '該当製番は受注取消になっています。',
    'ERR004': '該当項目が受注データに存在しません。',
    'ERR005': '該当項目は受注取消になっています。',
    'ERR006': '出荷実績入力済です。再出荷で処理してください',
    'ERR007': '出荷中止の項目です。再出荷としては入力できません',
    'ERR008': 'ユニット出荷実績データが存在しません。',
    'ERR009': 'ユニット出荷指示データではありません。',
    'ERR010': '入力された日付で既に出荷実績データが存在します。',
    'ERR011': '日付に誤りがあります。',
    'ERR012': '当日以前の日付は入力できません。',
    'ERR013': '運搬方法に誤りがあります。',
    'ERR014': '出荷計上に誤りがあります。',
    'ERR015': '数量を入力してください',
    'ERR016': '生産計上職場に誤りがあります。',
    'ERR017': '出荷時に生産計上項目です。生産計上職場を入力してください',
    'ERR018': '生産計上職場は入力できません',
    'ERR019': '運輸担当区分に誤りがあります。',
    'ERR020': 'ユニット選択に誤りがあります。',
    'ERR021': 'ユニットが選択されていません。選択してください',
    'ERR022': '未出荷理由コードに誤りがあります。',
    'ERR023': '出荷ユニットには入力できません',
    'ERR024': '入力された画面の伝票Ｎｏと、出荷実績データの伝票Ｎｏが一致しません',
    'ERR025': '入力された伝票Ｎｏは出荷実績ファイルに存在しません',
    'WRN001': '受注数量をオーバーしています。',
    'WRN002': '入力された出荷予定日に該当する出荷指示データが存在しません',
    'WRN003': '既に出荷実績データが存在します。ＰＦ１２で次項目にしてください',
}
D40040_MSG = {
    'MSG001': '処理区分を入力してください',
    'MSG002': '伝票Ｎｏの入力をしてください',
    'MSG003': '製番、項目、出荷予定日、出荷実績日の入力をしてください',
    'MSG004': '届け先情報を入力してください',
    'MSG005': 'ユニットを選択してください',
    'MSG006': '確認してください',
}


def D40040_riyu_hyo(con):
    """未出荷理由（名称マスタ 名称区分42）。"""
    return meisho_hiku(con, D40040_NAM_RIYU)


def D40040_waku(shori, shiji_srkbn):
    """Ｄ－７ 出荷日。どちらの枠（9＝出荷／10＝再出荷）を使うか。

      ・処理区分1ユニット・2完成品 … 出荷指示Ｆの処理区分で決まる
      ・処理区分3計画外 … 出荷（枠9）
      ・処理区分4再出荷 … 再出荷（枠10）
      ・処理区分5修正・6取消 … 出荷実績Ｆの処理区分で決まる
    """
    if shori in ('1', '2', '5', '6'):
        return D40010_WAKU.get(_mo(shiji_srkbn), 9)
    return 10 if shori == '4' else 9


def D40040_srkbn(shori, shiji_srkbn):
    """Ａ－４ 処理区分。1・2のときは出荷指示Ｆの処理区分、3→1、4→2。"""
    if shori in ('1', '2'):
        return _mo(shiji_srkbn) or '1'
    return '2' if shori == '4' else '1'


def D40040_workcd(con, shori, shiji_srkbn):
    """Ａ－１４ 作業コード（運用条件のＪＣＤ２３／ＪＣＤ２４）。"""
    code = D40010_unyo_code(con)
    return code.get(D40040_srkbn(shori, shiji_srkbn), '')


def D40040_shiji_ichiran(con, seiban, komoku, skydat, shori):
    """2・2・2 指示項目セット処理。

      処理区分1（ユニット）のときは出荷指示Ｆの処理区分1（ユニット）を、
      2（完成品）のときは処理区分2（完成品）を対象にする。
      ※ここでいう「指示ファイルの処理区分」は出荷指示ファイルの処理区分
        （1＝出荷／2＝再出荷）。画面の処理区分1・2と対応させて読む。
    """
    Q = cimdb.Q
    taisho = D40040_SIJI_TAISHO.get(_mo(shori))
    out = []
    for r in cimdb.q(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                     % (Q(D40010_SIJI), Q('SEIBAN'), Q('KOMOKU')),
                     (_mo(seiban), _su(komoku))):
        if _su(skydat) and _su(r['SKYDAT']) != _su(skydat):
            continue
        if taisho and _mo(r['SRKBN']) != taisho:
            continue
        out.append(dict(r))
    return out


def D40040_unit_ichiran(con, seiban, komoku, waku):
    """Ｄ－６ ユニット。製番・項目に一致するユニットを全て出す。"""
    Q = cimdb.Q
    hyo = meisho_hiku(con, NAM_UNIT)
    out = []
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS yo, %s AS ji, %s AS ri'
                     ' FROM %s WHERE TRIM(%s) = ? AND %s = ? ORDER BY %s'
                     % (Q('UNITCD'), Q('WYOTEI_%d' % waku),
                        Q('WKANBI_%d' % waku), Q('MIRIYU'), Q(D40010_UNIT),
                        Q('SEIBAN'), Q('KOMOKU'), Q('UNITCD')),
                     (_mo(seiban), _su(komoku))):
        cd = _mo(r['cd'])
        out.append({'cd': cd, 'na': _meisho_atari(hyo, cd)[:10],
                    'yotei': _su(r['yo']), 'jisseki': _su(r['ji']),
                    'riyu': _mo(r['ri'])})
    return out


def D40040_seisan_iru(con, kr, keijo, code_shukka):
    """Ｄ－３ ②：生産計上職場が必須入力になる条件。

      出荷計上する（1）かつ 受注（項目）Ｆの生産計上日＝0 かつ
      製品区分マスタの生産計上作業＝運用条件Ｆの出荷計上作業 のとき。
    """
    if _mo(keijo) != '1' or not kr:
        return False
    m = D40030_seikbn(con, _mo(kr['SEIKBN']))
    if not m:
        return False
    return _su(kr['SEIDAY']) == 0 and _mo(m['SEIKCD']) == _mo(code_shukka)


def D40040_dkshokuba(con, kr, keijo, code_shukka):
    """Ａ－１０ 出図計上職場。条件に当たれば 6600、そうでなければブランク。"""
    if _mo(keijo) != '1' or not kr:
        return ''
    m = D40030_seikbn(con, _mo(kr['SEIKBN']))
    if not m:
        return ''
    if _su(kr['SZUDAY']) == 0 and _mo(m['SYUKCD']) == _mo(code_shukka):
        return D40040_DKSYOK
    return ''


def D40040_rei(con, kazu=12):
    """画面の練習用に、ユニット出荷指示（出荷区分3）の行をいくつか。"""
    return D40020_rei(con, kazu)


def D40040_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる（C1PS14 のとおり）。"""
    Q = cimdb.Q
    ire = dict(ire or {})
    a, chuki, keikoku = [], {}, []

    def ng(ran, ban):
        a.append((ran, ban))

    hi_kyou, _ji = _nichiji(kyou)
    shori = _mo(ire.get('shori'))
    seiban = _mo(ire.get('seiban'))
    komoku = _su(ire.get('komoku'))
    code = D40010_unyo_code(con)

    #   A-3 処理区分（1〜6）
    if shori not in D40040_SHORI:
        ng('処理区分', 'ERR001')
    #   B-1 伝票Ｎｏ（5修正・6取消のとき出荷実績Ｆに在ること）
    denpno = _su(ire.get('denpno'))
    moto = []
    if shori in ('5', '6'):
        moto = D40030_denpyo_ichiran(con, denpno)
        if not moto:
            ng('伝票Ｎｏ', 'ERR025')
        else:
            seiban = _mo(moto[0]['SEIBAN'])
            komoku = _su(moto[0]['KOMOKU'])
    #   B-2 製番
    kami = E20030_kami(con, seiban) if seiban else None
    if not kami:
        ng('製番', 'ERR002')
    elif _mo(kami['JYOKBN']) == E20350_TORIKESI:
        ng('製番', 'ERR003')
    #   B-3 項目
    kr = E20030_komoku(con, seiban, komoku) if kami else None
    if not kr:
        ng('項目', 'ERR004')
    elif _su(kr['TRIDAY']) or _mo(kr['DELFLG']) == '1':
        ng('項目', 'ERR005')
    #   B-4 出荷予定日（3計画外・4再出荷・6取消のとき非入力）
    skydat = _d40010_hi(ire.get('skydat'))
    if skydat is None:
        ng('出荷予定日', 'ERR011')
        skydat = 0
    #   B-5 出荷実績日
    skjdat = _d40010_hi(ire.get('skjdat'))
    if skjdat is None:
        ng('出荷実績日', 'ERR011')
        skjdat = 0
    elif shori != '6' and skjdat < hi_kyou:
        ng('出荷実績日', 'ERR012')
    #   C-5 運搬方法
    hanhh = _mo(ire.get('hanhh'))
    if hanhh and not _meisho_atari(meisho_hiku(con, NAM_UNPAN), hanhh):
        ng('運搬方法', 'ERR013')
    #   D-1 出荷計上（取消のときは非入力）
    keijo = _mo(ire.get('keijo'))
    if shori != '6' and keijo not in D40040_KEIJO:
        ng('出荷計上', 'ERR014')
    #   D-2 数量（取消のときは非入力）
    suryo = _su(ire.get('suryo'))
    if shori != '6':
        if suryo < 1:
            ng('数量', 'ERR015')
        elif kr:
            jr = D40010_jisseki(con, seiban, komoku, '0000')
            nokori = _su(kr['SURYO']) - _su(jr['SUMISU'] if jr else 0)
            if suryo > nokori:
                keikoku.append(('数量（受注 %d・出荷済 %d）'
                                % (_su(kr['SURYO']),
                                   _su(jr['SUMISU'] if jr else 0)), 'WRN001'))
    #   D-3 生産計上職場
    sksyok = _mo(ire.get('sksyok'))
    iru = D40040_seisan_iru(con, kr, keijo, code.get('1', ''))
    if sksyok and not D40020_shokuba_aru(con, sksyok):
        ng('生産計上職場', 'ERR016')
    elif iru and not sksyok:
        ng('生産計上職場', 'ERR017')
    elif sksyok and not iru:
        ng('生産計上職場', 'ERR018')
    #   D-4 運輸担当
    unyu = _mo(ire.get('unyu')) or '1'
    if shori != '6' and unyu not in D40030_UNPAN_OK:
        ng('運輸担当', 'ERR019')

    #   出荷指示ファイルを見て、どちらの枠を使うか決める
    shiji = D40040_shiji_ichiran(con, seiban, komoku, skydat, shori) \
        if (kr and shori in ('1', '2')) else []
    if shori in ('1', '2') and not shiji and not a:
        keikoku.append(('出荷予定日 %d' % skydat, 'WRN002'))
    shiji_srkbn = _mo(shiji[0]['SRKBN']) if shiji else (
        _mo(moto[0]['SRKBN']) if moto else '1')
    waku = D40040_waku(shori, shiji_srkbn)

    #   B-3 ③〜⑦（出荷計上するときだけ）
    if kr and shori != '6' and keijo == '1':
        jw = D40010_jisseki(con, seiban, komoku,
                            D40040_workcd(con, shori, shiji_srkbn))
        if shori in ('1', '2', '3'):
            if jw and _su(jw['KJSKBI']):
                ng('項目', 'ERR006')
            elif _d40030_jisseki_aru(con, seiban, komoku, '1', '1'):
                ng('項目', 'ERR008')
            elif _d40030_onaji_hi(con, seiban, komoku, skjdat):
                ng('項目', 'ERR010')
        elif shori == '4':
            if not (jw and _su(jw['KJSKBI'])) and \
                    not _d40030_jisseki_aru(con, seiban, komoku, '1', '1'):
                ng('項目', 'ERR007')
            elif _d40030_onaji_hi(con, seiban, komoku, skjdat):
                ng('項目', 'ERR010')
    if kr and shori == '6':
        #   ⑦ 取消：ユニット出荷実績が在ること／出荷区分が3であること
        aru6 = [x for x in moto if _su(x['SKJDAT']) == skjdat]
        if not aru6:
            ng('項目', 'ERR008')
        elif any(_mo(x['SKKBN']) != D40040_SKKBN for x in aru6):
            ng('項目', 'ERR009')

    #   D-5／D-6 ユニット選択、D-8 未出荷理由
    ichiran = D40040_unit_ichiran(con, seiban, komoku, waku) if kr else []
    riyu_hyo = D40040_riyu_hyo(con)
    erabi, riyu = [], {}
    if shori != '6':
        for u in ichiran:
            v = _mo((ire.get('sentaku') or {}).get(u['cd']))
            r = _mo((ire.get('riyu') or {}).get(u['cd']))
            if v and v not in D40040_SENTAKU:
                ng('ユニット %s の選択' % u['cd'], 'ERR020')
                continue
            if v:
                erabi.append(u['cd'])
                #   ② 非選択ユニットに入力されていること＝出荷ユニットには入れない
                if r:
                    ng('ユニット %s の理由' % u['cd'], 'ERR023')
                continue
            if r and not _meisho_atari(riyu_hyo, r):
                ng('ユニット %s の理由' % u['cd'], 'ERR022')
                continue
            if r:
                riyu[u['cd']] = r
        if not erabi and not a:
            ng('ユニット', 'ERR021')
    return {'ayamari': a, 'chuki': chuki, 'keikoku': keikoku, 'kami': kami,
            'komoku_rec': kr, 'ichiran': ichiran, 'shiji': shiji,
            'riyu_hyo': riyu_hyo,
            'atai': {'shori': shori, 'seiban': seiban, 'komoku': komoku,
                     'denpno': denpno, 'skydat': skydat, 'skjdat': skjdat,
                     'adrs1': _mo(ire.get('adrs1')),
                     'adrs2': _mo(ire.get('adrs2')),
                     'name': _mo(ire.get('name')),
                     'tel': _mo(ire.get('tel')),
                     'nkosu': _su(ire.get('nkosu')), 'hanhh': hanhh,
                     'keijo': keijo, 'suryo': suryo, 'sksyok': sksyok,
                     'unyu': unyu, 'waku': waku,
                     'srkbn': D40040_srkbn(shori, shiji_srkbn),
                     'workcd': D40040_workcd(con, shori, shiji_srkbn),
                     'dksyok': D40040_dkshokuba(con, kr, keijo,
                                                code.get('1', '')),
                     'unitcd': erabi[:10], 'riyu': riyu, 'moto': moto}}


def D40040_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """2・5・1 データ出力処理（ユニット・完成品／計画外・再出荷／修正／取消）。"""
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    at = shirabe['atai']
    hi, ji = _nichiji(kyou)
    shori, sb, km = at['shori'], at['seiban'], at['komoku']
    kr = shirabe['komoku_rec']
    out = dlt = upd = hout = uup = sup = tout = 0
    denpno = at['denpno']

    if shori in ('1', '2', '3', '4'):
        denpno = D40030_tsugi_denpno(con)
        if denpno is None:
            raise ValueError('発番ファイルに 発番区分 %s の行がありません'
                             % D40030_HATKBN)
        cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
                 % (Q(D40030_JISSEKI),
                    ', '.join(Q(c) for c in (
                        'SKJDAT', 'SEIBAN', 'KOMOKU', 'SRKBN', 'SKKBN',
                        'DENPNO', 'SKKEIJ', 'SKKDAT', 'SKSYOK', 'DKSYOK',
                        'SURYO', 'TANI', 'WORKCD', 'UNTKBN', 'SEIKBN',
                        'DHAKOF', 'SKYDAT', 'CRTDAY', 'UPDDAY', 'UPDTIM',
                        'WSID')
                        + tuple('UNITCD_%d' % i for i in range(1, 11))),
                    ', '.join('?' for _ in range(31))),
                 (at['skjdat'], sb, km, at['srkbn'], D40040_SKKBN, denpno,
                  at['keijo'], hi, at['sksyok'], at['dksyok'], at['suryo'],
                  _mo(kr['TANICD']) if kr else '', at['workcd'], at['unyu'],
                  _mo(kr['SEIKBN']) if kr else '', '', at['skydat'],
                  hi, hi, ji, wsid)
                 + tuple((at['unitcd'] + [''] * 10)[:10]))
        out = 1
        #   ユニット管理ファイル：選んだユニットに実績日、選ばなかったものに理由
        uup = _d40040_unit_upd(con, sb, km, at['waku'], at['unitcd'],
                               at['riyu'], at['skjdat'], hi, ji, wsid)
        #   出荷実績ヘッダーファイル
        cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s, %s, %s,'
                 ' %s, %s, %s, %s, %s) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,'
                 ' ?, ?, ?, ?, ?)'
                 % (Q(D40030_HEADER), Q('DENPNO'), Q('SEIBAN'), Q('SKJDAT'),
                    Q('ADRS1'), Q('ADRS2'), Q('NAME'), Q('TEL'), Q('NKOSU'),
                    Q('HANHH'), Q('KENSU'), Q('CRTDAY'), Q('UPDDAY'),
                    Q('UPDTIM'), Q('WSID')),
                 (denpno, sb, at['skjdat'], at['adrs1'], at['adrs2'],
                  at['name'], at['tel'], at['nkosu'], at['hanhh'], 0,
                  hi, hi, ji, wsid))
        hout = 1
        #   出荷指示ファイル：処理区分がユニット・完成品のときだけフラグを立てる
        if shori in ('1', '2'):
            c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                         ' WHERE TRIM(%s) = ? AND %s = ?'
                         % (Q(D40010_SIJI), Q('JNYUF'), Q('UPDDAY'),
                            Q('UPDTIM'), Q('WSID'), Q('SEIBAN'), Q('KOMOKU')),
                         ('1', hi, ji, wsid, sb, km))
            sup = c.rowcount
        #   発番ファイル
        cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                 " WHERE TRIM(%s) = ? AND TRIM(%s) = ''"
                 % (Q(D40010_HATUBAN), Q('RENBAN'), Q('UPDDAY'), Q('UPDTIM'),
                    Q('WSID'), Q('HATKBN'), Q('HATUCD')),
                 (denpno, hi, ji, wsid, D40030_HATKBN))
        tout = _d40030_todoke_dasu(con, sb, at, hi, ji, wsid)
    elif shori == '5':
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?,'
                     ' %s = ?, %s = ?, %s = ? WHERE %s = ? AND TRIM(%s) = ?'
                     ' AND %s = ?'
                     % (Q(D40030_JISSEKI), Q('SURYO'), Q('UNTKBN'),
                        Q('SKKEIJ'), Q('SKSYOK'), Q('UPDDAY'), Q('UPDTIM'),
                        Q('WSID'), Q('DENPNO'), Q('SEIBAN'), Q('KOMOKU')),
                     (at['suryo'], at['unyu'], at['keijo'], at['sksyok'],
                      hi, ji, wsid, denpno, sb, km))
        upd = c.rowcount
        uup = _d40040_unit_upd(con, sb, km, at['waku'], at['unitcd'],
                               at['riyu'], at['skjdat'], hi, ji, wsid)
    else:
        #   ⑥ 取消：出荷区分＝3（ユニット）に一致するデータを削除
        c = cimdb.ex(con, 'DELETE FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                     ' AND %s = ? AND TRIM(%s) = ?'
                     % (Q(D40030_JISSEKI), Q('SEIBAN'), Q('KOMOKU'),
                        Q('SKJDAT'), Q('SKKBN')),
                     (sb, km, at['skjdat'], D40040_SKKBN))
        dlt = c.rowcount
        cds = []
        for x in at['moto']:
            cds += [_mo(x['UNITCD_%d' % i]) for i in range(1, 11)
                    if _mo(x['UNITCD_%d' % i])]
        uup = _d40040_unit_modosu(con, sb, km, at['waku'], cds, hi, ji, wsid)
        #   出荷指示ファイルの実績入力フラグをブランクへ
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                     ' WHERE TRIM(%s) = ? AND %s = ?'
                     % (Q(D40010_SIJI), Q('JNYUF'), Q('UPDDAY'), Q('UPDTIM'),
                        Q('WSID'), Q('SEIBAN'), Q('KOMOKU')),
                     ('', hi, ji, wsid, sb, km))
        sup = c.rowcount
    nani = []
    if out:
        nani.append('出荷実績ファイルへ 1件 追加（伝票Ｎｏ %d・出荷区分 %s・'
                    'ユニット %s）' % (denpno, D40040_SKKBN,
                                      '/'.join(at['unitcd']) or 'なし'))
    if hout:
        nani.append('出荷実績ヘッダーへ 1件')
    if upd:
        nani.append('出荷実績ファイルを %d件 直した' % upd)
    if dlt:
        nani.append('出荷実績ファイルから %d件 削除' % dlt)
    nani.append('ユニット管理 %d件／出荷指示の実績入力フラグ %d件' % (uup, sup))
    if at['dksyok']:
        nani.append('出図計上職場に %s をセット' % at['dksyok'])
    if tout:
        nani.append('届先情報ファイルへ 1件')
    return {'out': out, 'upd': upd, 'dlt': dlt, 'header': hout, 'unit': uup,
            'shiji': sup, 'todoke': tout, 'denpno': denpno,
            'nani': '／'.join(nani)}


def _d40040_unit_upd(con, seiban, komoku, waku, unitcd, riyu, skjdat,
                     hi, ji, wsid):
    """選んだユニットに実績日、選ばなかったユニットに未出荷理由を入れる。"""
    Q = cimdb.Q
    n = 0
    for cd in unitcd:
        if not _mo(cd):
            continue
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?,'
                     ' %s = ?, %s = ? WHERE TRIM(%s) = ? AND %s = ?'
                     ' AND TRIM(%s) = ?'
                     % (Q(D40010_UNIT), Q('WKANBI_%d' % waku),
                        Q('JISKBN_%d' % waku), Q('MIRIYU'), Q('UPDDAY'),
                        Q('UPDTIM'), Q('WSID'), Q('SEIBAN'), Q('KOMOKU'),
                        Q('UNITCD')),
                     (_su(skjdat), '1', '', hi, ji, wsid, _mo(seiban),
                      _su(komoku), _mo(cd)))
        n += c.rowcount
    for cd, r in (riyu or {}).items():
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                     ' WHERE TRIM(%s) = ? AND %s = ? AND TRIM(%s) = ?'
                     % (Q(D40010_UNIT), Q('MIRIYU'), Q('UPDDAY'),
                        Q('UPDTIM'), Q('WSID'), Q('SEIBAN'), Q('KOMOKU'),
                        Q('UNITCD')),
                     (_mo(r), hi, ji, wsid, _mo(seiban), _su(komoku),
                      _mo(cd)))
        n += c.rowcount
    return n


def _d40040_unit_modosu(con, seiban, komoku, waku, unitcd, hi, ji, wsid):
    """取消のとき、ユニット管理ファイルをユニット復元ファイルから戻す。"""
    return _d40030_unit_modosu(con, seiban, komoku, waku, unitcd, hi, ji,
                               wsid)


def D40040_gamen(con, ire=None, kyou=None):
    """ユニット出荷実績入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    code = D40010_unyo_code(con)
    d = {'ire': ire, 'shori_hyo': D40040_SHORI, 'err': D40040_ERR,
         'msg': D40040_MSG, 'rei': D40040_rei(con), 'kyou': hi, 'code': code,
         'skkbn': D40040_SKKBN, 'hatkbn': D40030_HATKBN,
         'dksyok': D40040_DKSYOK, 'riyu_hyo': D40040_riyu_hyo(con),
         'tsugi_denpno': D40030_tsugi_denpno(con)}
    shori = _mo(ire.get('shori'))
    seiban = _mo(ire.get('seiban'))
    komoku = _mo(ire.get('komoku'))
    if shori in ('5', '6') and _mo(ire.get('denpno')):
        m = D40030_denpyo_ichiran(con, ire.get('denpno'))
        if m:
            seiban = _mo(m[0]['SEIBAN'])
            komoku = str(_su(m[0]['KOMOKU']))
        d['moto'] = m
    kami = E20030_kami(con, seiban) if seiban else None
    kr = E20030_komoku(con, seiban, komoku) if (kami and komoku) else None
    d['kami'], d['seiban'], d['komoku'] = kami, seiban, komoku
    d['midashi'] = E20350_midashi(con, seiban, '') if kami else {}
    d['chumon'] = D40030_torihiki(con, kami['JCYUCD']) if kami else ''
    d['kami_todoke'] = D40030_kami_todoke(con, kami)
    d['todoke'] = D40030_todoke(con, seiban) if kami else []
    d['unpan_na'] = D40030_unpan_na(con, ire.get('hanhh'))
    d['unpan_hyo'] = meisho_hiku(con, NAM_UNPAN)
    shiji = D40040_shiji_ichiran(con, seiban, komoku,
                                 _d40010_hi(ire.get('skydat')) or 0, shori) \
        if (kr and shori in ('1', '2')) else []
    d['shiji'] = shiji
    srk = _mo(shiji[0]['SRKBN']) if shiji else '1'
    d['waku'] = D40040_waku(shori, srk)
    d['ichiran'] = D40040_unit_ichiran(con, seiban, komoku, d['waku']) \
        if kr else []
    d['seisan_iru'] = D40040_seisan_iru(con, kr, ire.get('keijo') or '1',
                                        code.get('1', ''))
    return d


# ================================================================
#  A20010KO  情報物件進捗登録（鑑）… 工程14
# ================================================================
#   冊子23ページ（C1SS11 概要／C1PS11 ＣＡＰＥユニット定義／C1PS13 処理定義
#   ＋追加93.06.08／修正履歴93.10.01／C1PS14 画面項目仕様／C1PS15 出力項目仕様／
#   C1PS18 画面メッセージ定義／B2UI11 画面レイアウト・画面遷移図／
#   B1SA14 項目定義表）。
#
#   ■ 何をする画面か（C1SS11 処理概要）
#     「見積り処理を行った物件データに対して、物件情報の変更等を行う。」
#     履歴を見積履歴ファイルへ出力（無ければ）または更新する。
#
#   ■ 使うファイル
#     参照 … 組織マスタ ＡＳＯＳＭＬ１／取引先マスタ ＡＴＯＲＭＬ１／
#            名称マスタ ＡＮＡＭＭＬ１
#     更新 … 情報物件データ鑑   ＡＪＢＧＦＬ１（＝ＡＪＢＧＦＰ）
#            情報物件データ項目 ＡＪＢＫＦＬ１（＝ＡＪＢＫＦＰ）
#            見積履歴ファイル   ＡＲＭＩＪＬ１（＝ＡＲＭＩＪＰ）
#            チェックファイル   ＡＣＨＫＦＬ１（＝ＡＣＨＫＦＰ）＝排他
#
#   ■ 画面の流れ（B2UI11 画面遷移図・C1PS13 処理定義）
#     見積Ｎｏ入力 →〔項目チェック〕→ 進捗区分〜不注区分 →〔項目チェック〕
#       → 不注区分が入っていれば 不注理由 → 確認メッセージ → ダミー入力 → 実行
#     ＰＦ１０＝終了／ＰＦ０５＝ひとつ前へ戻る（ヘッドへ戻る時はチェックファイル削除）
#
#   ■ テイル処理（いちばん大事なところ・C1PS13）
#     (1) 受注率を出す（小数点第二位を四捨五入）
#           配制分 ＝ 画面の未受注分配制分計
#                     ÷ 鑑の未受注分標準原価（配電盤＋制御盤＋分電盤）×100
#           その他 ＝ 画面の未受注分その他計
#                     ÷ 鑑の未受注分標準原価（その他）×100
#           （添字はどちらも画面の部品メーカ。標準原価が0なら受注率も0）
#     (2) 情報物件データ（項目）の更新
#           受注予定金額 ＝ 標準総原価（添字＝画面の部品メーカ）
#                           × 製品区分(1)が01/02/03 なら配制分の受注率
#                             それ以外なら その他の受注率
#           ・小数点以下は切捨て
#           ・千円未満を四捨五入（**配制分についてのみ**）
#           ・端数処理（画面の計と①の合計の差を、金額が最も大きい項目で増減。
#             同額なら先頭の項目）
#     ☆ 概算データ（鑑の概算区分＝1）のときは (1)(2) を行わない。
#
#   ■ 更新対象の項目（C1PS13 テイル(2)）
#     同一見積Ｎｏ・削除フラグ≠1・**進捗状況が0（見積時）** のもの。
#     ただし修正履歴台帳 93.10.01（ＦＴＨ：国安）
#       「受注済項目の判定を状態区分ではなく**製番が振られているかどうか**で行う」
#     に従い、ここは **製番が空のもの** を更新対象とする（進捗状況は見ない）。
#
#   ■ 追加（93.06.08・C1PS13）
#     鑑の発行日が0で、かつ概算区分が立っていないものは処理対象外。
#     ＭＳＧ「見積書が出力されていません」。
A20010_KAMI = 'AJBGFP'          # 情報物件データ鑑
A20010_KOMOKU = 'AJBKFP'        # 情報物件データ項目
A20010_RIREKI = 'ARMIJP'        # 見積履歴ファイル
A20010_CHECK = 'ACHKFP'         # チェックファイル（排他）
A20010_SOSMAS = 'ASOSMP'        # 組織マスタ
A20010_TORMAS = 'ATORMP'        # 取引先マスタ

A20010_NAM_SEDI = '00'          # 施主大分類（名称区分 ＰＧ固定 00）
A20010_NAM_SINKBN = '11'        # 進捗区分　　（　〃　　　　　11）
A20010_NAM_NANIDO = '12'        # 難易度　　　（　〃　　　　　12）
A20010_NAM_HTYKBN = '13'        # 不注区分　　（　〃　　　　　13）
A20010_NAM_BUHINM = '20'        # 部品メーカ指定（〃　　　　　20）

A20010_HAISEI = ('01', '02', '03')   # 配制分の製品区分（01配電盤/02制御盤/03分電盤）
A20010_SYOKBN = '2'             # 見積履歴ファイルへ書く処理区分（出力項目仕様）
A20010_TENSF = '0'              # 　〃　　　　　　　　転送フラグ
A20010_MAKER = 5                # 部品メーカの添字は 1〜5

A20010_MSG = {
    'MSG001': '見積Ｎｏを入力してください',
    'MSG002': '進捗区分〜不注区分を入力してください',
    'MSG003': '不注理由を入力してください',
    'MSG004': '確認してください',
}
A20010_ERR = {
    'ERR001': '見積Ｎｏが未入力です',
    'ERR002': '情報物件データ（鑑）に存在しない見積Ｎｏです',
    'ERR003': 'この見積Ｎｏは他の処理で使用中です',
    'ERR004': '入力項目に誤りがあります',
    'ERR005': '日付に誤りがあります',
    'ERR006': '修正は同一部所内のみ可能です',
    'ERR007': 'この見積Ｎｏは取り消されたものです',
    'ERR008': '未受注分の項目がありません',
}
#   番号の付いていないメッセージ（追加93.06.08）
A20010_MSG_HAKKO = '見積書が出力されていません'

A20010_CHUKI = (
    'チェックファイルは排他（他の人が同じ見積Ｎｏを開いていないか）に使う。'
    '画面項目仕様 H-2 (4)は「チェックファイルに同一の見積Ｎｏが存在しないこと」'
    '＝あったら ERR003。同じ欄の☆註に「存在しない事を確認したら見積Ｎｏを'
    'チェックファイルに出力する。存在したら、更新する」とあるので、'
    'ＡＢＥＮＤで自分が残したものを拾い直す場合を想定していると読み、'
    '**端末ＩＤが同じ時だけ「自分が残したもの」として通し、更新**する。'
)


def _a20010_hi(v):
    """画面の日付 → 鑑の西暦8桁。0・空は「入力なし」で0のまま。

       出力項目仕様：「年が90以上の時は1900を、以外は2000を年に加算する
       （西暦8桁にする）」。画面はＹＹ．ＭＭ．ＤＤの6桁だが、
       ファイルに入っている西暦8桁をそのまま入れても通るようにしてある。
    """
    s = _mo(v)
    if s == '' or _su(s) == 0:
        return True, 0
    if not s.isdigit():
        return False, 0
    if len(s) == 8:
        nen, tsuki, hi = _su(s[:4]), _su(s[4:6]), _su(s[6:8])
    elif len(s) <= 6:
        s = s.zfill(6)
        yy = _su(s[:2])
        nen = (1900 if yy >= 90 else 2000) + yy
        tsuki, hi = _su(s[2:4]), _su(s[4:6])
    else:
        return False, 0
    try:
        datetime.date(nen, tsuki, hi)
    except ValueError:
        return False, 0
    return True, nen * 10000 + tsuki * 100 + hi


def A20010_kami(con, mituno):
    """情報物件データ（鑑）を見積Ｎｏで1本読む。"""
    Q = cimdb.Q
    if not _mo(mituno):
        return None
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                    % (Q(A20010_KAMI), Q('MITUNO')), (_mo(mituno),))


def A20010_check_aru(con, mituno):
    """チェックファイル（排他）に同じ見積Ｎｏがあるか。あればそのレコード。"""
    Q = cimdb.Q
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                    % (Q(A20010_CHECK), Q('MITUNO')), (_mo(mituno),))


def A20010_komoku(con, mituno, buhinm):
    """更新対象の項目を順に読む。

       同一見積Ｎｏ・削除フラグ≠1・**製番が振られていない**もの
       （修正履歴93.10.01。もとの処理定義は「進捗状況が0（見積時）」）。
       並びは見積項番の順＝「先頭の項目」が決まるようにする。
    """
    Q = cimdb.Q
    m = buhinm if 1 <= buhinm <= A20010_MAKER else 1
    sql = ('SELECT %s AS kob, %s AS seikbn, %s AS sogen, %s AS yotei,'
           ' %s AS seiban, %s AS status FROM %s'
           ' WHERE TRIM(%s) = ? AND TRIM(%s) <> ? AND TRIM(%s) = ?'
           ' ORDER BY %s'
           % (Q('MITKOB'), Q('SEIKBN_1'), Q('HSOGEN_%d' % m), Q('JYOTEI'),
              Q('SEIBAN'), Q('STATUS'), Q(A20010_KOMOKU),
              Q('MITUNO'), Q('DELFLG'), Q('SEIBAN'), Q('MITKOB')))
    out = []
    for r in cimdb.q(con, sql, (_mo(mituno), '1', '')):
        sk = _mo(r['seikbn'])
        out.append({'kob': _su(r['kob']), 'seikbn': sk,
                    'haisei': sk in A20010_HAISEI,
                    'sogen': _su(r['sogen']), 'moto_yotei': _su(r['yotei']),
                    'yotei': 0, 'hasu': 0, 'status': _mo(r['status'])})
    return out


def A20010_ritsu(sh, bun):
    """受注率。小数点第二位を四捨五入（＝小数1桁）。標準原価が0なら0。"""
    if not bun:
        return decimal.Decimal(0)
    return (decimal.Decimal(sh) * 100 / decimal.Decimal(bun)).quantize(
        decimal.Decimal('0.1'), rounding=decimal.ROUND_HALF_UP)


def _a20010_yotei1(sogen, ritsu, haisei):
    """項目1本の受注予定金額。小数点以下切捨て、配制分だけ千円未満四捨五入。"""
    v = (decimal.Decimal(sogen) * ritsu / 100).to_integral_value(
        rounding=decimal.ROUND_DOWN)
    if haisei:
        v = (v / 1000).to_integral_value(rounding=decimal.ROUND_HALF_UP) * 1000
    return int(v)


def _a20010_hasu(rows, kei, haisei):
    """端数処理。画面の計と①の合計の差を、金額が最も大きい項目で増減する
       （同一の金額の項目があった場合は先頭の項目）。"""
    taisho = [r for r in rows if r['haisei'] == haisei]
    if not taisho:
        return 0
    sa = kei - sum(r['yotei'] for r in taisho)
    if sa == 0:
        return 0
    saidai = taisho[0]
    for r in taisho[1:]:
        if r['yotei'] > saidai['yotei']:
            saidai = r
    saidai['yotei'] += sa
    saidai['hasu'] += sa
    return sa


def A20010_keisan(con, kami, buhinm, kei_h, kei_s):
    """テイル処理 (1)(2)。受注率と、各項目の受注予定金額（端数処理こみ）。"""
    m = buhinm if 1 <= buhinm <= A20010_MAKER else 1
    bun_h = (_su(kami['MHAIHY_%d' % m]) + _su(kami['MSEIHY_%d' % m])
             + _su(kami['MBUNHY_%d' % m]))
    bun_s = _su(kami['MHOKHY_%d' % m])
    ritsu_h = A20010_ritsu(kei_h, bun_h)
    ritsu_s = A20010_ritsu(kei_s, bun_s)
    rows = A20010_komoku(con, kami['MITUNO'], m)
    for r in rows:
        r['yotei'] = _a20010_yotei1(r['sogen'],
                                    ritsu_h if r['haisei'] else ritsu_s,
                                    r['haisei'])
    sa_h = _a20010_hasu(rows, kei_h, True)
    sa_s = _a20010_hasu(rows, kei_s, False)
    #   鑑の未受注予定（製品区分(1)ごとの受注予定金額の合計）
    kei = {'01': 0, '02': 0, '03': 0, 'ta': 0}
    for r in rows:
        kei[r['seikbn'] if r['seikbn'] in A20010_HAISEI else 'ta'] += r['yotei']
    return {'buhinm': m, 'bun_h': bun_h, 'bun_s': bun_s,
            'ritsu_h': ritsu_h, 'ritsu_s': ritsu_s, 'rows': rows,
            'sa_h': sa_h, 'sa_s': sa_s, 'kei': kei,
            'aru_h': any(r['haisei'] for r in rows),
            'aru_s': any(not r['haisei'] for r in rows)}


def _a20010_torihiki(con, cd):
    """取引先マスタの取引略名（画面項目仕様 B-19/21-1/22-1/23-1/24-1）。"""
    Q = cimdb.Q
    if not _mo(cd):
        return ''
    r = cimdb.q1(con, 'SELECT %s AS na FROM %s WHERE TRIM(%s) = ?'
                 % (Q('TORNAR'), Q(A20010_TORMAS), Q('TORICD')), (_mo(cd),))
    return _mo(r['na']) if r else ''


def _a20010_soshiki(con, tanto):
    """組織マスタ。担当者4桁の上2桁＝部所コード、下2桁＝担当者・係コード。"""
    Q = cimdb.Q
    s = _mo(tanto)
    if len(s) < 4:
        return None
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND TRIM(%s) = ?'
                    % (Q(A20010_SOSMAS), Q('BSYOCD'), Q('TANCD')),
                    (s[:2], s[2:4]))


def A20010_hyo(con):
    """画面で使う名称マスタ（コード→漢字）をまとめて引く。"""
    return {'sinkbn': meisho_hiku(con, A20010_NAM_SINKBN),
            'nanido': meisho_hiku(con, A20010_NAM_NANIDO),
            'buhinm': meisho_hiku(con, A20010_NAM_BUHINM),
            'htykbn': meisho_hiku(con, A20010_NAM_HTYKBN),
            'sedicd': meisho_hiku(con, A20010_NAM_SEDI)}


def A20010_taisho_gai(kami):
    """追加93.06.08。発行日が0で、かつ概算区分が立っていないものは処理対象外。"""
    if not kami:
        return False
    return _su(kami['HAKOHI']) == 0 and _mo(kami['GAIKBN']) != '1'


def A20010_hatsu(con, kami):
    """鑑から画面への項目転記（ヘッド処理(3)）＝画面の初期値。"""
    if not kami:
        return {}
    m = _su(kami['BUHINM']) or 1
    d = {
        'sinkbn': str(_su(kami['SINKBN'])), 'nanido': str(_su(kami['NANIDO'])),
        'buhinm': str(m),
        #   B-4／B-5 未受注分（鑑の受注予定金額の未受注分）
        'mikei_h': _su(kami['MHAIJU']) + _su(kami['MSEIJU'])
        + _su(kami['MBUNJU']),
        'mikei_s': _su(kami['MHOKJU']),
        #   B-8／B-9 受注分（鑑の受注予定金額の受注分）
        'jukei_h': _su(kami['JHAIJU']) + _su(kami['JSEIJU'])
        + _su(kami['JBUNJU']),
        'jukei_s': _su(kami['JHOKJU']),
        'juyote': _su(kami['JUYOTE']), 'jumoku': _su(kami['JUMOKU']),
        'tanto': _mo(kami['CRTBSY']) + _mo(kami['CRTKKR']),
        'iraicd': _mo(kami['IRAICD']), 'sedicd': _mo(kami['SEDICD']),
        'sesycd': _mo(kami['SESYCD']), 'sekecd': _mo(kami['SEKECD']),
        'kengcd': _mo(kami['KENGCD']), 'ketden': _mo(kami['KETDEN']),
        'fastnk': _su(kami['FASTNK']), 'lastnk': _su(kami['LASTNK']),
        'nyusat': _su(kami['NYUSAT']), 'genset': _su(kami['GENSET']),
        'juden': _su(kami['JUDEN']), 'syunko': _su(kami['SYUNKO']),
        'gennam': _mo(kami['GENNAM']),
        'genju1': _mo(kami['GENJU1']), 'genju2': _mo(kami['GENJU2']),
        'bikou1': _mo(kami['BIKOU1']), 'bikou2': _mo(kami['BIKOU2']),
        'htykbn': _mo(kami['HTYKBN']), 'htyriy': _mo(kami['HTYRIY']),
    }
    #   B-16 受注予定日が未入力（0）の場合は受注目標日を転記する
    if not d['juyote']:
        d['juyote'] = d['jumoku']
    for i in range(1, 9):
        d['meknam%d' % i] = _mo(kami['MEKNAM_%d' % i])
    #   標準原価（未受注分・受注分）は受注率の分母に使う
    d['hyo_mi_h'] = (_su(kami['MHAIHY_%d' % m]) + _su(kami['MSEIHY_%d' % m])
                     + _su(kami['MBUNHY_%d' % m]))
    d['hyo_mi_s'] = _su(kami['MHOKHY_%d' % m])
    d['hyo_ju_h'] = (_su(kami['JHAIHY_%d' % m]) + _su(kami['JSEIHY_%d' % m])
                     + _su(kami['JBUNHY_%d' % m]))
    d['hyo_ju_s'] = _su(kami['JHOKHY_%d' % m])
    return d


def A20010_midashi(con, kami):
    """画面の見出し（Ｈ部）と、コードに対する名称の表示。"""
    if not kami:
        return {}
    hyo = A20010_hyo(con)
    tanto = _mo(kami['CRTBSY']) + _mo(kami['CRTKKR'])
    sos = _a20010_soshiki(con, tanto)
    return {
        'mituno': _mo(kami['MITUNO']), 'updcnt': _su(kami['UPDCNT']),
        'kenmei': _mo(kami['KENME1']),
        'bsynam': _mo(sos['BSYNAM']) if sos else '',
        'tannam': _mo(sos['TANNAM']) if sos else '',
        'irai_na': _a20010_torihiki(con, kami['IRAICD']),
        'sedi_na': _meisho_atari(hyo['sedicd'], kami['SEDICD']),
        'sesy_na': _a20010_torihiki(con, kami['SESYCD']),
        'seke_na': _a20010_torihiki(con, kami['SEKECD']),
        'keng_na': _a20010_torihiki(con, kami['KENGCD']),
        'ketd_na': _a20010_torihiki(con, kami['KETDEN']),
        'gaikbn': _mo(kami['GAIKBN']), 'hakohi': _su(kami['HAKOHI']),
        'gaisan': _mo(kami['GAIKBN']) == '1',
    }


def A20010_shiraberu(con, ire, wsid='GAMEN', kyou=None):
    """画面の入力をひととおり調べる。返りは誤りの一覧と、出力する値。"""
    ire = dict(ire or {})
    a = []

    def ng(ran, ban, chuki=''):
        a.append((ran, ban, chuki))

    mituno = _mo(ire.get('mituno'))
    #   ── Ｈ部（ヘッド処理(1) 入力項目チェック）
    if not mituno:
        ng('見積ナンバー', 'ERR001')
        return {'ayamari': a, 'kami': None}
    kami = A20010_kami(con, mituno)
    if not kami:
        ng('見積ナンバー', 'ERR002')
        return {'ayamari': a, 'kami': None}
    if _mo(kami['DELFLG']) == '1':
        ng('見積ナンバー', 'ERR007')
    ck = A20010_check_aru(con, mituno)
    if ck and _mo(ck['WSID']) != _mo(wsid):
        ng('見積ナンバー', 'ERR003', A20010_CHUKI)
    if A20010_taisho_gai(kami):
        ng('見積ナンバー', '', A20010_MSG_HAKKO
           + '（追加93.06.08。発行日が0で概算区分も立っていないので処理対象外）')

    hyo = A20010_hyo(con)
    hatsu = A20010_hatsu(con, kami)
    gaisan = _mo(kami['GAIKBN']) == '1'

    #   ── Ｂ部（ボディ処理(1) 入力項目チェック）
    sinkbn = _mo(ire.get('sinkbn'))
    nanido = _mo(ire.get('nanido'))
    buhinm = _mo(ire.get('buhinm'))
    if not _meisho_atari(hyo['sinkbn'], sinkbn):
        ng('進捗区分', 'ERR004', '名称マスタ（名称区分 %s）に無い'
           % A20010_NAM_SINKBN)
    if not _meisho_atari(hyo['nanido'], nanido):
        ng('難易度', 'ERR004', '名称マスタ（名称区分 %s）に無い'
           % A20010_NAM_NANIDO)
    if not _meisho_atari(hyo['buhinm'], buhinm):
        ng('部品メーカ指定', 'ERR004', '名称マスタ（名称区分 %s）に無い'
           % A20010_NAM_BUHINM)

    #   B-4／B-5 未受注分。☆概算データは金額の手入力はできない（プロテクト）
    if gaisan:
        mikei_h, mikei_s = hatsu['mikei_h'], hatsu['mikei_s']
    else:
        mikei_h, mikei_s = _su(ire.get('mikei_h')), _su(ire.get('mikei_s'))
    jukei_h = _su(ire.get('jukei_h', hatsu['jukei_h']))
    jukei_s = _su(ire.get('jukei_s', hatsu['jukei_s']))

    #   B-16／B-27〜B-30 日付
    hi = {}
    for ran, na in (('juyote', '受注予定日'), ('nyusat', '入札日'),
                    ('genset', '現説日'), ('juden', '受電日'),
                    ('syunko', '竣工日')):
        ok, v = _a20010_hi(ire.get(ran, hatsu.get(ran)))
        if not ok:
            ng(na, 'ERR005')
        hi[ran] = v
    #   B-16 未入力の場合は受注目標日を転記する
    if not hi['juyote']:
        hi['juyote'] = _su(kami['JUMOKU'])

    #   B-18 担当者（上2桁＝部所／下2桁＝担当者・係）
    tanto = _mo(ire.get('tanto', hatsu['tanto']))
    moto_tanto = hatsu['tanto']
    if tanto[:2] != moto_tanto[:2]:
        ng('担当者', 'ERR006')
    elif not _a20010_soshiki(con, tanto):
        ng('担当者', 'ERR004', '組織マスタに無い')

    #   B-21〜B-24 取引先マスタに存在すること
    tori = {}
    for ran, na, moto in (('sesycd', '施主', 'SESYCD'),
                          ('sekecd', '設計事務所', 'SEKECD'),
                          ('kengcd', '建設業者', 'KENGCD'),
                          ('ketden', '決定電気業者', 'KETDEN')):
        cd = _mo(ire.get(ran, _mo(kami[moto])))
        tori[ran] = cd
        if cd and not _a20010_torihiki(con, cd):
            ng(na, 'ERR004', '取引先マスタに無い')

    #   B-37 不注区分。☆名称マスタを参照するのは
    #      もとの不注区分≠入力された不注区分 の時のみ
    htykbn = _mo(ire.get('htykbn', hatsu['htykbn']))
    if htykbn != hatsu['htykbn'] and htykbn \
            and not _meisho_atari(hyo['htykbn'], htykbn):
        ng('不注区分', 'ERR004', '名称マスタ（名称区分 %s）に無い'
           % A20010_NAM_HTYKBN)

    #   ── テイル処理（概算データは (1)(2) を行わない）
    keisan = None
    if not gaisan:
        keisan = A20010_keisan(con, kami, _su(buhinm) or 1, mikei_h, mikei_s)
        #   ☆更新対象となる項目が存在しない時に、入力されていた方へ ERR008
        if not keisan['rows']:
            if mikei_h:
                ng('未受注分配制分計', 'ERR008')
            if mikei_s:
                ng('未受注分その他計', 'ERR008')
        else:
            if not keisan['aru_h'] and mikei_h:
                ng('未受注分配制分計', 'ERR008',
                   '配制分（製品区分 01/02/03）の更新対象項目が無い')
            if not keisan['aru_s'] and mikei_s:
                ng('未受注分その他計', 'ERR008',
                   'その他（製品区分 01/02/03 以外）の更新対象項目が無い')

    return {'ayamari': a, 'kami': kami, 'midashi': A20010_midashi(con, kami),
            'hatsu': hatsu, 'gaisan': gaisan, 'mituno': mituno,
            'sinkbn': sinkbn, 'nanido': nanido, 'buhinm': _su(buhinm) or 1,
            'mikei_h': mikei_h, 'mikei_s': mikei_s,
            'jukei_h': jukei_h, 'jukei_s': jukei_s,
            'hi': hi, 'tanto': tanto, 'tori': tori,
            'htykbn': htykbn, 'htyriy': _mo(ire.get('htyriy',
                                                    hatsu['htyriy'])),
            'meknam': [_mo(ire.get('meknam%d' % i,
                                   hatsu['meknam%d' % i]))
                       for i in range(1, 9)],
            'gennam': _mo(ire.get('gennam', hatsu['gennam'])),
            'genju1': _mo(ire.get('genju1', hatsu['genju1'])),
            'genju2': _mo(ire.get('genju2', hatsu['genju2'])),
            'bikou1': _mo(ire.get('bikou1', hatsu['bikou1'])),
            'bikou2': _mo(ire.get('bikou2', hatsu['bikou2'])),
            'keisan': keisan, 'hyo': hyo}


def A20010_check_dasu(con, mituno, wsid, kyou=None):
    """ヘッド処理(2) チェックファイルの出力（排他をかける）。
       無ければ入れる、あれば更新する（画面項目仕様 H-2 の☆註）。"""
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    if A20010_check_aru(con, mituno):
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?'
                     ' WHERE TRIM(%s) = ?'
                     % (Q(A20010_CHECK), Q('UPDDAY'), Q('UPDTIM'), Q('WSID'),
                        Q('MITUNO')), (hi, ji, wsid, _mo(mituno)))
        return 'update', c.rowcount
    c = cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s) VALUES (?,?,?,?,?)'
                 % (Q(A20010_CHECK), Q('MITUNO'), Q('CRTDAY'), Q('UPDDAY'),
                    Q('UPDTIM'), Q('WSID')),
                 (_mo(mituno), hi, hi, ji, wsid))
    return 'insert', c.rowcount


def A20010_check_kesu(con, mituno):
    """テイル処理(5)／ボディのＰＦ０５。チェックファイルの削除（排他解除）。
       ☆ＡＢＥＮＤした時は、チェックファイルの削除を必ず行うこと！！"""
    Q = cimdb.Q
    c = cimdb.ex(con, 'DELETE FROM %s WHERE TRIM(%s) = ?'
                 % (Q(A20010_CHECK), Q('MITUNO')), (_mo(mituno),))
    return c.rowcount


def _a20010_rireki(con, mituno, wsid, kyou=None):
    """テイル処理(4) 見積履歴ファイルの出力又は更新。"""
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    aru = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                   % (Q(A20010_RIREKI), Q('MITUNO')), (_mo(mituno),))
    if aru:
        c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?,'
                     ' %s = ? WHERE TRIM(%s) = ?'
                     % (Q(A20010_RIREKI), Q('SYOKBN'), Q('TENSF'),
                        Q('UPDDAY'), Q('UPDTIM'), Q('WSID'), Q('MITUNO')),
                     (A20010_SYOKBN, A20010_TENSF, hi, ji, wsid,
                      _mo(mituno)))
        return 'update', c.rowcount
    #   作成日は「ファイルを新規に出力する時のみ出力する」
    c = cimdb.ex(con, 'INSERT INTO %s (%s, %s, %s, %s, %s, %s, %s)'
                 ' VALUES (?, ?, ?, ?, ?, ?, ?)'
                 % (Q(A20010_RIREKI), Q('MITUNO'), Q('SYOKBN'), Q('TENSF'),
                    Q('CRTDAY'), Q('UPDDAY'), Q('UPDTIM'), Q('WSID')),
                 (_mo(mituno), A20010_SYOKBN, A20010_TENSF, hi, hi, ji, wsid))
    return 'insert', c.rowcount


def A20010_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """テイル処理のデータ出力。

       (2) 情報物件データ（項目）… 受注予定金額（概算データの時は更新しない）
       (3) 情報物件データ（鑑）
       (4) 見積履歴ファイル（無ければ出力・あれば更新）
       (5) チェックファイルの削除（排他解除）
    """
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    hi, ji = _nichiji(kyou)
    kami, mituno = shirabe['kami'], shirabe['mituno']
    nani = []

    #   ヘッド処理(2)：排他。画面では1回のPOSTで通すので、ここでかけて最後に外す。
    A20010_check_dasu(con, mituno, wsid, kyou)

    #   (2) 情報物件データ（項目）
    kom_kensu = 0
    k = shirabe['keisan']
    if shirabe['gaisan']:
        nani.append('概算データなので情報物件データ（項目）は更新しない')
    else:
        for r in k['rows']:
            c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                         ' WHERE TRIM(%s) = ? AND %s = ?'
                         % (Q(A20010_KOMOKU), Q('JYOTEI'), Q('UPDDAY'),
                            Q('UPDTIM'), Q('WSID'), Q('MITUNO'), Q('MITKOB')),
                         (r['yotei'], hi, ji, wsid, mituno, r['kob']))
            kom_kensu += c.rowcount
        nani.append('情報物件データ（項目）を %d件 更新'
                    '（受注率 配制分 %s／その他 %s）'
                    % (kom_kensu, k['ritsu_h'], k['ritsu_s']))

    #   (3) 情報物件データ（鑑）
    tanto = shirabe['tanto']
    ran = [('CRTBSY', tanto[:2]), ('CRTKKR', tanto[2:4]),
           ('SESYCD', shirabe['tori']['sesycd']),
           ('SEKECD', shirabe['tori']['sekecd']),
           ('KENGCD', shirabe['tori']['kengcd']),
           ('KETDEN', shirabe['tori']['ketden']),
           ('SINKBN', _su(shirabe['sinkbn'])),
           ('NANIDO', _su(shirabe['nanido'])),
           ('BUHINM', shirabe['buhinm']),
           ('JUYOTE', shirabe['hi']['juyote']),
           ('JUMOKU', _su(kami['JUMOKU'])),
           ('NYUSAT', shirabe['hi']['nyusat']),
           ('GENSET', shirabe['hi']['genset']),
           ('JUDEN', shirabe['hi']['juden']),
           ('SYUNKO', shirabe['hi']['syunko']),
           ('GENNAM', shirabe['gennam']),
           ('GENJU1', shirabe['genju1']), ('GENJU2', shirabe['genju2']),
           ('BIKOU1', shirabe['bikou1']), ('BIKOU2', shirabe['bikou2']),
           ('HTYKBN', shirabe['htykbn']), ('HTYRIY', shirabe['htyriy'])]
    for i in range(1, 9):
        ran.append(('MEKNAM_%d' % i, shirabe['meknam'][i - 1]))
    if not shirabe['gaisan']:
        #   ☆概算データの時は転記しない
        mi = shirabe['mikei_h'] + shirabe['mikei_s']
        bun = shirabe['hatsu']['hyo_mi_h'] + shirabe['hatsu']['hyo_mi_s']
        ran += [('JRITHM', k['ritsu_h']), ('JRITSM', k['ritsu_s']),
                ('JRITMI', A20010_ritsu(mi, bun)),
                ('MHAIJU', k['kei']['01']), ('MSEIJU', k['kei']['02']),
                ('MBUNJU', k['kei']['03']), ('MHOKJU', k['kei']['ta'])]
    ran += [('UPDDAY', hi), ('UPDTIM', ji), ('WSID', wsid)]
    c = cimdb.ex(con, 'UPDATE %s SET %s WHERE TRIM(%s) = ?'
                 % (Q(A20010_KAMI),
                    ', '.join('%s = ?' % Q(x) for x, _v in ran), Q('MITUNO')),
                 tuple(v for _x, v in ran) + (mituno,))
    kami_kensu = c.rowcount
    nani.append('情報物件データ（鑑）を %d件 更新' % kami_kensu)

    #   (4) 見積履歴ファイル
    riri, riri_kensu = _a20010_rireki(con, mituno, wsid, kyou)
    nani.append('見積履歴ファイルを %s（%d件）'
                % ('出力' if riri == 'insert' else '更新', riri_kensu))

    #   (5) チェックファイルの削除（排他解除）
    ck_kesu = A20010_check_kesu(con, mituno)
    nani.append('チェックファイルを削除（排他解除）%d件' % ck_kesu)

    return {'kom_kensu': kom_kensu, 'kami_kensu': kami_kensu,
            'riri': riri, 'riri_kensu': riri_kensu, 'ck_kesu': ck_kesu,
            'nani': '／'.join(nani)}


def A20010_rei(con, kazu=12):
    """画面の練習用に、処理対象になる見積Ｎｏをいくつか。

       ・削除フラグ≠1（ERR007 にならない）
       ・発行日≠0（追加93.06.08 の処理対象外にならない）
       ・受注率が入っている＝未受注分の項目があった実績のあるもの
    """
    Q = cimdb.Q
    sql = ('SELECT %s AS no, %s AS ke, %s AS rh, %s AS rs FROM %s'
           " WHERE TRIM(%s) <> '1' AND %s <> 0 AND %s <> 0"
           ' ORDER BY %s DESC'
           % (Q('MITUNO'), Q('KENME1'), Q('JRITHM'), Q('JRITSM'),
              Q(A20010_KAMI), Q('DELFLG'), Q('HAKOHI'), Q('JRITHM'),
              Q('MITUNO')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        out.append({'mituno': _mo(r['no']), 'kenmei': _mo(r['ke']),
                    'ritsu_h': r['rh'], 'ritsu_s': r['rs']})
    return out


def A20010_gamen(con, ire=None, kyou=None):
    """情報物件進捗登録（鑑）の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    hyo = A20010_hyo(con)
    d = {'ire': ire, 'kyou': hi, 'msg': A20010_MSG, 'err': A20010_ERR,
         'hyo': hyo, 'chuki': A20010_CHUKI, 'rei': A20010_rei(con),
         'msg_hakko': A20010_MSG_HAKKO, 'haisei': A20010_HAISEI}
    mituno = _mo(ire.get('mituno'))
    kami = A20010_kami(con, mituno) if mituno else None
    d['kami'] = kami
    d['midashi'] = A20010_midashi(con, kami) if kami else {}
    d['hatsu'] = A20010_hatsu(con, kami) if kami else {}
    d['taisho_gai'] = A20010_taisho_gai(kami) if kami else False
    d['gaisan'] = (_mo(kami['GAIKBN']) == '1') if kami else False
    d['check'] = A20010_check_aru(con, mituno) if mituno else None
    if kami:
        #   画面を開いた時点の受注予定金額（更新対象の項目）も見せる
        d['komoku'] = A20010_komoku(con, mituno, _su(kami['BUHINM']) or 1)
    else:
        d['komoku'] = []
    return d


# ================================================================
#  B11000KO  入金情報入力 … 工程240
# ================================================================
#   冊子6ページ（C1SS11 概要／C1PS14 画面項目仕様／C1PS15 出力項目仕様／
#   B2UI11 画面レイアウト・画面遷移図／C1PS18 画面メッセージ定義）。
#   サブシステムは B1 受注売上管理。
#
#   ■ 処理概要（C1SS11）
#     「画面から製番を入力し、受注ファイル（鑑）の入金日、入金フラグの
#       更新を行う。」使うファイルは受注ファイル（鑑）ＡＪＵＧＦＬ１ 1本だけ。
#
#   ■ 画面の流れ（B2UI11 画面遷移図）
#     処理区分入力 →〔チェック〕→ 製番入力 →〔チェック〕
#       ├ 処理区分=1（新規）→ 入金日入力 →〔チェック〕→ 確認 → 受注ファイル更新
#       └ 処理区分=2（取消）→ 　　　　　　　　　　　　　確認 → 受注ファイル更新
#     ＰＦ１０＝終了／ＰＦ５＝ひとつ前へ戻る
#
#   ■ 更新の中身（C1PS15 出力項目仕様・受注鑑レコード）
#     入金日     … 処理区分1なら画面の入金日（年≧90なら+19000000、
#                   それ以外は+20000000）。処理区分2ならＺＥＲＯ。
#     入金フラグ … 処理区分1なら 1。処理区分2ならＳＰＡＣＥ。
#     更新日・更新時間 … ジョブ日付・時間。
#
#   ■ 実データで確かめたこと（受注ファイル鑑 5,414件）
#     ・入金フラグ='1' が553件。入金日≠0 も553件で、
#       「フラグ1なのに日付0」「フラグ空なのに日付≠0」は**どちらも0件**。
#       ＝入金フラグと入金日は必ず一緒に動いている（この画面のとおり）。
#     ・入金済 553件は**全て 売上項目数≠0 かつ 売上項目数＝合計項目数**。
#       ＝ＥＲＲ００５の条件どおり。
#     ・削除フラグ='1' は2件（ＥＲＲ００２で弾かれる側）。
#
#   ■ 読み替え（村上様へのご確認）
#     画面項目仕様 Ｈ－３(2) は「受注ファイル（鑑）の**取消フラグ**がＳＰＡＣＥ
#     であること」だが、受注ファイル（鑑）の定義体に「取消フラグ」は無く、
#     1桁のフラグは 業者変更／再／**削除**／入金／予備 の5本だけ。
#     意味からして**削除フラグ（ＤＥＬＦＬＧ）**のことと読んだ。
B11000_JUCHU = 'AJUGFP'         # 受注ファイル（鑑）ＡＪＵＧＦＬ１
B11000_SHORI = {'1': '新規', '2': '取消'}
B11000_NYUFLG = '1'             # 入金フラグ（設定する値）

B11000_MSG = {
    'MSG001': '処理区分を入力して下さい',
    'MSG002': '製番を入力してください',
    'MSG003': '確認してください',
    'MSG004': '入金日を入力して下さい',
}
B11000_ERR = {
    'ERR001': '処理区分に誤りがあります。再入力して下さい',
    'ERR002': '受注ファイルに存在しません',
    'ERR003': '既に入金情報が設定されています',
    'ERR004': '入金情報が設定されていないため取消できません',
    'ERR005': '売上計上されていない項目が存在します',
    'ERR006': '入金日に誤りがあります。再入力して下さい',
}
B11000_TORIKESI_CHUKI = (
    '画面項目仕様 Ｈ－３(2)の「取消フラグ」は、受注ファイル（鑑）の定義体に'
    'その名前の項目が無いため、**削除フラグ（ＤＥＬＦＬＧ）**と読み替えています。'
)


def B11000_kami(con, seiban):
    """受注ファイル（鑑）を製番で1本読む。"""
    Q = cimdb.Q
    if not _mo(seiban):
        return None
    return cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                    % (Q(B11000_JUCHU), Q('SEIBAN')), (_mo(seiban),))


def B11000_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる。返りは誤りの一覧と、出力する値。"""
    ire = dict(ire or {})
    a = []

    def ng(ran, ban, chuki=''):
        a.append((ran, ban, chuki))

    shori = _mo(ire.get('shori'))
    seiban = _mo(ire.get('seiban'))
    #   Ｈ－２ 処理区分（1:新規／2:取消 以外はエラー）
    if shori not in B11000_SHORI:
        ng('処理区分', 'ERR001')
    #   Ｈ－３ 製番
    kami = B11000_kami(con, seiban) if seiban else None
    if not kami:
        ng('製番', 'ERR002')
    else:
        if _mo(kami['DELFLG']) != '':
            ng('製番', 'ERR002', B11000_TORIKESI_CHUKI)
        if shori == '1':
            if _mo(kami['NYUFLG']) != '':
                ng('製番', 'ERR003')
            if not (_su(kami['SURISU']) != 0
                    and _su(kami['SURISU']) == _su(kami['GOKE'])):
                ng('製番', 'ERR005',
                   '売上項目数 %s／合計項目数 %s'
                   % (_su(kami['SURISU']), _su(kami['GOKE'])))
        elif shori == '2':
            if _mo(kami['NYUFLG']) != B11000_NYUFLG:
                ng('製番', 'ERR004')
    #   Ｂ－１ 入金日（処理区分1のときだけ入れる）
    nyuday = 0
    if shori == '1':
        ok, nyuday = _a20010_hi(ire.get('nyuday'))
        if not ok or not nyuday:
            ng('入金日', 'ERR006')
    return {'ayamari': a, 'kami': kami, 'shori': shori, 'seiban': seiban,
            'nyuday': nyuday,
            'kenmei': _mo(kami['KENMEI']) if kami else '',
            'urikin': _su(kami['URIKIN']) if kami else 0}


def B11000_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """受注ファイル（鑑）の入金日・入金フラグを更新する。"""
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    hi, ji = _nichiji(kyou)
    if shirabe['shori'] == '1':
        nyuday, nyuflg = shirabe['nyuday'], B11000_NYUFLG
    else:
        nyuday, nyuflg = 0, ''
    c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?, %s = ?'
                 ' WHERE TRIM(%s) = ?'
                 % (Q(B11000_JUCHU), Q('NYUDAY'), Q('NYUFLG'), Q('UPDDAY'),
                    Q('UPDTIM'), Q('WSID'), Q('SEIBAN')),
                 (nyuday, nyuflg, hi, ji, wsid, shirabe['seiban']))
    return {'kensu': c.rowcount, 'nyuday': nyuday, 'nyuflg': nyuflg,
            'nani': '受注ファイル（鑑）を %d件 更新（入金日 %s／入金フラグ %s）'
                    % (c.rowcount, nyuday, nyuflg or 'ＳＰＡＣＥ')}


def B11000_rei(con, kazu=8):
    """画面の練習用に、新規できる製番と、取消できる製番をいくつか。"""
    Q = cimdb.Q
    out = {'shinki': [], 'torikesi': []}
    sql = ('SELECT %s AS sb, %s AS ke, %s AS ki, %s AS su, %s AS go FROM %s'
           " WHERE TRIM(%s) = '' AND TRIM(%s) = '' AND %s <> 0 AND %s = %s"
           ' ORDER BY %s DESC'
           % (Q('SEIBAN'), Q('KENMEI'), Q('URIKIN'), Q('SURISU'), Q('GOKE'),
              Q(B11000_JUCHU), Q('DELFLG'), Q('NYUFLG'), Q('SURISU'),
              Q('SURISU'), Q('GOKE'), Q('SEIBAN')))
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        out['shinki'].append({'seiban': _mo(r['sb']), 'kenmei': _mo(r['ke']),
                              'urikin': _su(r['ki'])})
    sql = ('SELECT %s AS sb, %s AS ke, %s AS ki, %s AS hi FROM %s'
           " WHERE TRIM(%s) = '' AND TRIM(%s) = ? ORDER BY %s DESC"
           % (Q('SEIBAN'), Q('KENMEI'), Q('URIKIN'), Q('NYUDAY'),
              Q(B11000_JUCHU), Q('DELFLG'), Q('NYUFLG'), Q('SEIBAN')))
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu), (B11000_NYUFLG,)):
        out['torikesi'].append({'seiban': _mo(r['sb']), 'kenmei': _mo(r['ke']),
                                'urikin': _su(r['ki']), 'nyuday': _su(r['hi'])})
    return out


def B11000_gamen(con, ire=None, kyou=None):
    """入金情報入力の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    d = {'ire': ire, 'kyou': hi, 'msg': B11000_MSG, 'err': B11000_ERR,
         'shori_hyo': B11000_SHORI, 'rei': B11000_rei(con),
         'chuki': B11000_TORIKESI_CHUKI}
    seiban = _mo(ire.get('seiban'))
    d['kami'] = B11000_kami(con, seiban) if seiban else None
    return d


# ================================================================
#  A20315KP  見積状況日報出力 … 工程7（／工程8＝部数指定版）
# ================================================================
#   冊子7ページ（C1SS11 概要／修正履歴台帳94.01.18／C1PS11 ＣＡＰＥユニット定義／
#   C1PS13 処理定義＋「部所名の出力について」93.04.07／B2UI12 帳票レイアウト
#   A20315P1／B1SA14 項目定義表）。
#   **この工程はＣＯＢＯＬ原文もＣＬ原文もある**ので、そちらに合わせて写した。
#     工程7 … ＣＬ ＣＡ２Ｄ０３１０（パラメタ 出力対象部所2桁・出力日6桁）
#     工程8 … ＣＬ ＣＡ２Ｄ０３１２（同じ＋印刷部数1〜10。中身は同じものを部数ぶん）
#
#   ■ ＣＬの手順（ＣＡ２Ｄ０３１０）
#     STEP1 中間ファイル Ａ２０３１０Ｓ１（レコード長120）を作る
#     STEP3 ＮＩＰＨＮ１ＣＦ（2012.05.09 集約部所対応。もとは Ａ２０３１０ＫＢ）
#           が情報物件データ鑑から中間ファイルを作る
#     STEP4 ＳＯＲＴ　KEY=75桁目2桁 昇順（部所コード）／
#                     KEY1=49桁目12桁 降順（見積金額）
#           ＝仕様書の前提条件「明細データが見積金額の大きい順にＳＯＲＴが
#             かけられている事」はここで満たされる
#     STEP5 Ａ２０３１５ＫＰ が帳票を出す
#
#   ■ ＮＩＰＨＮ１ＣＦ（原文どおり）
#     ・出力日（6桁）に **2000を足して西暦8桁** にする（＋19000000 の分岐は無い）
#     ・部所の範囲：BUSYOCD が '10' なら 11〜19、'20' なら 21〜29、
#       それ以外は その部所だけ
#     ・情報物件データ鑑を順に読み、**削除フラグ・不注区分・概算区分が
#       すべてＳＰＡＣＥ**で、**発行日＝出力日**のものだけを拾う
#     ・集約部所変換マスタ ＡＳＢＨＭＬ１ を（部所コード＋担当者係コード）で引き、
#       あれば集約部所コード、無ければそのままの部所コードを使う。
#       その部所コードが範囲の外なら飛ばす
#     ・中間レコード：見積ナンバー／件名１／**見積総額(1)**／
#       受注予定金額＝未受注予定（配電盤＋制御盤＋分電盤＋その他）
#                     ＋受注予定（配電盤＋制御盤＋分電盤＋その他）／
#       見積率／集約部所コード／担当者係コード／
#       施主名・設計事務所・建設業者名・依頼先名＝取引先マスタの**取引略名**
#
#   ■ Ａ２０３１５ＫＰ（帳票）
#     ・支店・営業所名＝組織マスタを **部所コード＋'00'** をキーに引いた部所名
#       （93.04.07「部所名の出力について」）
#     ・見積金額・受注予定金額とその合計は**千円未満を切り捨て**て出す
#       （帳票の見出しも「（金額単位は千円）」）
#     ・制御脚書2＝見積金額が**100万円以下**の件数・見積金計・受注金計
#     ・制御脚書1＝【合計】件数・見積金額合計・受注予定金額合計
#     ・修正履歴94.01.18（ＦＴＨ：国安）
#       「複数依頼先名の出力を"他ＸＸ社"とし、空いたスペースに施主、
#         設計事務所、建設業者名を出力する。部所指定で出力した場合、
#         総合計（部所計）を出力する。」
#       → 中間ファイルに施主名・設計事務所・建設業者名・他依頼先数が
#         あるのはこのため。依頼先欄は
#         〔依頼先名〕〔他ＸＸ社〕〔施主〕〔設計事務所〕〔建設業者〕の5枠。
A20315_CHUKAN = 'A20310S1'      # 中間ファイル（作業用。試作では書かない）
A20315_KAMI = 'AJBGFP'          # 情報物件データ鑑 ＡＪＢＧＦＬ１
A20315_SBHMAS = 'ASBHMP'        # 集約部所変換マスタ ＡＳＢＨＭＬ１
A20315_SOSMAS = 'ASOSMP'        # 組織マスタ ＡＳＯＳＭＬ１
A20315_TORMAS = 'ATORMP'        # 取引先マスタ ＡＴＯＲＭＬ１
A20315_HYAKUMAN = 1000000       # 「１００万円以下」の境目
A20315_SENYEN = 1000            # 千円未満は切り捨て
A20315_HANI = {'10': ('11', '19'), '20': ('21', '29')}   # 原文の分岐
A20315_BUSU = (1, 10)           # 工程8 の印刷部数（1〜10）


def A20315_hani(bsyocd):
    """部所の範囲。'10'→11〜19、'20'→21〜29、それ以外はその部所だけ。"""
    cd = _mo(bsyocd)
    return A20315_HANI.get(cd, (cd, cd))


def A20315_taisho_hi(syubi):
    """出力日（6桁）に 2000 を足して西暦8桁にする（ＮＩＰＨＮ１ＣＦ 原文）。"""
    n = _su(syubi)
    if n == 0:
        return 0
    if n >= 10000000:          # すでに西暦8桁で渡された時はそのまま
        return n
    return n + 20000000


def A20315_bsynam(con, bsyocd):
    """組織マスタを **部所コード＋'00'** で引いた部所名（93.04.07 の註）。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS na FROM %s'
                 ' WHERE TRIM(%s) = ? AND TRIM(%s) = ?'
                 % (Q('BSYNAM'), Q(A20315_SOSMAS), Q('BSYOCD'), Q('TANCD')),
                 (_mo(bsyocd), '00'))
    return _mo(r['na']) if r else ''


def _a20315_ryakuna(hyo, cd):
    """取引先マスタの取引略名。無ければＳＰＡＣＥ（原文の INVALID 分岐）。"""
    return hyo.get(_mo(cd), '')


def A20315_torihiki_hyo(con):
    """取引先マスタを一度に読んで コード→取引略名 の辞書にする。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('TORICD'), Q('TORNAR'), Q(A20315_TORMAS))):
        d[_mo(r['cd'])] = _mo(r['na'])
    return d


def A20315_sbh_hyo(con):
    """集約部所変換マスタを（部所コード, 担当者係コード）→集約部所コード に。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS b, %s AS t, %s AS s FROM %s'
                     % (Q('BSYOCD'), Q('TANCD'), Q('SBSYCD'),
                        Q(A20315_SBHMAS))):
        d[(_mo(r['b']), _mo(r['t']))] = _mo(r['s'])
    return d


def NIPHN1CF(con, bsyocd, syubi):
    """中間ファイル Ａ２０３１０Ｓ１ を作る（ＣＯＢＯＬ原文どおり）。

       返りは中間レコードの一覧。**ファイルには書かない**（試作なので）。
    """
    Q = cimdb.Q
    kaishi, syurou = A20315_hani(bsyocd)
    hi = A20315_taisho_hi(syubi)
    sbh = A20315_sbh_hyo(con)
    tori = A20315_torihiki_hyo(con)
    out = []
    #   抽出条件：削除フラグ・不注区分・概算区分がすべてＳＰＡＣＥ、
    #             かつ 発行日＝出力日
    sql = ("SELECT * FROM %s WHERE TRIM(%s) = '' AND TRIM(%s) = ''"
           " AND TRIM(%s) = '' AND %s = ? ORDER BY %s"
           % (Q(A20315_KAMI), Q('DELFLG'), Q('HTYKBN'), Q('GAIKBN'),
              Q('HAKOHI'), Q('MITUNO')))
    for r in cimdb.q(con, sql, (hi,)):
        bsy = _mo(r['CRTBSY'])
        tan = _mo(r['CRTKKR'])
        cd = sbh.get((bsy, tan), bsy)       # 変換マスタに無ければそのまま
        if cd < kaishi or cd > syurou:
            continue
        jukin = (_su(r['MHAIJU']) + _su(r['MSEIJU']) + _su(r['MBUNJU'])
                 + _su(r['MHOKJU']) + _su(r['JHAIJU']) + _su(r['JSEIJU'])
                 + _su(r['JBUNJU']) + _su(r['JHOKJU']))
        out.append({
            'mituno': _mo(r['MITUNO']), 'kenmei': _mo(r['KENME1']),
            'mitkin': _su(r['MITGAK_1']), 'jyotei': jukin,
            'mitrit': _su(r['MITRIT']), 'crtbsy': cd, 'crtkkr': tan,
            'moto_bsy': bsy,
            'sesyum': _a20315_ryakuna(tori, r['SESYCD']),
            'sekeim': _a20315_ryakuna(tori, r['SEKECD']),
            'kenset': _a20315_ryakuna(tori, r['KENGCD']),
            'iraim': _a20315_ryakuna(tori, r['IRAICD']),
            'iraisu': 0})
    return out


def A20315_sort(gyo):
    """ＣＬ STEP4 のＳＯＲＴ。部所コード 昇順、見積金額 降順。"""
    return sorted(gyo, key=lambda g: (g['crtbsy'], -g['mitkin']))


def _a20315_sen(v):
    """千円未満を切り捨てる（帳票は金額単位が千円）。"""
    return (_su(v) // A20315_SENYEN) * A20315_SENYEN


def A20315KP(con, bsyocd, syubi, gyo=None, kyou=None):
    """見積状況日報（帳票 Ａ２０３１５Ｐ１）。"""
    hi, ji = _nichiji(kyou)
    if gyo is None:
        gyo = A20315_sort(NIPHN1CF(con, bsyocd, syubi))
    meisai = []
    for g in gyo:
        meisai.append({
            'mituno': g['mituno'], 'kenmei': g['kenmei'][:20],
            'mitkin': _a20315_sen(g['mitkin']),
            'jyotei': _a20315_sen(g['jyotei']),
            'mitrit': g['mitrit'], 'crtbsy': g['crtbsy'],
            #   修正履歴94.01.18 の依頼先欄（5枠）
            'irai': [g['iraim'],
                     ('他%d社' % g['iraisu']) if _su(g['iraisu']) else '',
                     g['sesyum'], g['sekeim'], g['kenset']]})
    #   制御脚書2（見積金額が100万円以下）
    shita = [g for g in gyo if _su(g['mitkin']) <= A20315_HYAKUMAN]
    #   制御脚書1（合計＝$総計）
    return {
        'na': 'Ａ２０３１５Ｐ１', 'midashi': '見積状況日報',
        'hiduke': hi, 'jikan': ji, 'page': 1,
        'bsyocd': _mo(bsyocd), 'bsynam': A20315_bsynam(con, bsyocd),
        'hani': A20315_hani(bsyocd),
        'taisho_hi': A20315_taisho_hi(syubi), 'syubi': _su(syubi),
        'meisai': meisai,
        'shita_kensu': len(shita),
        'shita_mitkin': _a20315_sen(sum(_su(g['mitkin']) for g in shita)),
        'shita_jyotei': _a20315_sen(sum(_su(g['jyotei']) for g in shita)),
        'kensu': len(gyo),
        'mitkin_kei': _a20315_sen(sum(_su(g['mitkin']) for g in gyo)),
        'jyotei_kei': _a20315_sen(sum(_su(g['jyotei']) for g in gyo)),
    }


def A20315_rei(con, kazu=10):
    """画面の練習用に、出力できる（発行日に鑑がある）部所と日付をいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS bsy, %s AS hi, COUNT(*) AS n FROM %s'
           " WHERE TRIM(%s) = '' AND TRIM(%s) = '' AND TRIM(%s) = ''"
           ' AND %s <> 0 GROUP BY %s, %s ORDER BY COUNT(*) DESC, %s DESC'
           % (Q('CRTBSY'), Q('HAKOHI'), Q(A20315_KAMI), Q('DELFLG'),
              Q('HTYKBN'), Q('GAIKBN'), Q('HAKOHI'), Q('CRTBSY'),
              Q('HAKOHI'), Q('HAKOHI')))
    out = []
    for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu)):
        hi = _su(r['hi'])
        out.append({'bsyocd': _mo(r['bsy']), 'hakohi': hi,
                    'syubi': hi - 20000000 if hi > 20000000 else hi,
                    'kazu': _su(r['n'])})
    return out


def A20315_hitotoori(con, bsyocd='12', syubi=0, busu=1, kyou=None):
    """工程7／工程8 を通しで。busu は工程8 の印刷部数（1〜10）。"""
    busu = max(A20315_BUSU[0], min(A20315_BUSU[1], _su(busu) or 1))
    gyo = A20315_sort(NIPHN1CF(con, bsyocd, syubi))
    return {'bsyocd': _mo(bsyocd), 'syubi': _su(syubi), 'busu': busu,
            'chukan': gyo, 'rei': A20315_rei(con),
            'cho': A20315KP(con, bsyocd, syubi, gyo, kyou)}


# ================================================================
#  E10080KP 作図指示Ｆ更新エラーリスト ／ E20280KP 作業実績Ｆ更新エラーリスト
#    … 工程49「作図指示エラーリスト出力」（ＣＬ ＣＥ１Ｄ００８０）
# ================================================================
#   冊子は2冊（E10080KP 4ページ／E20280KP 4ページ）。
#   ＣＬ原文 ＣＥ１Ｄ００８０．ＣＬ もあるので、そちらも見て写した。
#
#   ■ ＣＬの手順（パラメタは無い）
#     STEP3 ＣＡＬＬ Ｅ１００８０ＫＰ（作図指示Ｆ更新エラーリスト）
#     STEP9 ＣＡＬＬ Ｅ２０２８０ＫＰ（作業実績Ｆ更新エラーリスト）
#     ＝ **2本の帳票を続けて出すだけ**。前後でワークファイルを作って消す。
#
#   ■ Ｅ１００８０ＫＰ（作図指示Ｆ更新エラーリスト Ｂ１００８０Ｐ１）
#     入力  エラーファイル ＣＺＥＲＦＰ（＝ＣＺＥＲＦＬ１）
#     参照  作業マスタ ＣＳＡＧＭＬ１（＋入力元の部所名で組織マスタ）
#     整列ユニット     … 営業所 ＞ 作業コード ＞ 製番 ＞ 項目順
#     集計表印刷ユニット … **エラーリスト出力フラグがブランクのデータだけ**出す。
#                          **営業所がブレイクしたら改ページ**。
#     出力項目  1 入力元＝部所コードにエラーファイルの入力元、担当者係コード"00"
#                        をセットして組織マスタを引いた**部所名漢字**
#               2 作業内容＝作業マスタの作業名称（作業コードで検索）
#               3 製番（**Ｘ－ＸＸＸＸＸに編集**）／4 項目／5 作図指示Ｎｏ
#               6 指示日／7 出図要求日／9 エラー内容
#     ※ 帳票レイアウトには「担当営業」欄があるが、**出力項目仕様に8番の行が無く**、
#        参照表にも組織マスタ・受注ファイル項目が載っていない。
#        ここでは**空欄**にしてある（村上様へのご確認事項）。
#
#   ■ Ｅ２０２８０ＫＰ（実績更新エラーリスト Ｂ２０２８０Ｐ１）
#     入力  エラーファイル ＣＫＥＲＦＰ（営業所作業実績エラーファイル）
#     参照  作業マスタ ＣＳＡＧＭＬ１／組織マスタ ＡＳＯＳＭＬ１／
#           受注ファイル項目 ＡＪＵＫＦＬ１
#     整列ユニット     … 営業所 ＞ 作業コード ＞ 製番 ＞ 項目順（Ｅ１００８０と同じ）
#     集計表印刷ユニット … 整列エラーファイルを順次入力して出す。
#                          **こちらにはリスト出力フラグの条件も改ページの註も無い**
#                          ので、**全件を出す**（冊子どおり）。
#     出力項目  1 入力元（Ｅ１００８０と同じ引き方）／2 作業内容／3 製番／4 項目
#               5 実績工数／6 実績開始日／7 実績完了日
#               8 実績職場＝組織マスタの部所名漢字（エラーファイルの実績職場で検索）
#               9 担当営業＝組織マスタの担当者名係名漢字
#                          （製番・項目→受注ファイル項目の部所コード・係コードの順）
#               10 エラー内容
E10080_ERR = 'CZERFP'           # 作図指示エラーファイル ＣＺＥＲＦＬ１
E20280_ERR = 'CKERFP'           # 営業所作業実績エラーファイル
E49_SAGMAS = 'CSAGMP'           # 作業マスタ ＣＳＡＧＭＬ１
E49_SOSMAS = 'ASOSMP'           # 組織マスタ ＡＳＯＳＭＬ１
E49_KOMOKU = 'AJUKFP'           # 受注ファイル項目 ＡＪＵＫＦＬ１
E49_TANCD0 = '00'               # 入力元を引くときの担当者係コード


def _e49_sagyo_na(con):
    """作業マスタを 作業コード→作業名称 の辞書に。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('WORKCD'), Q('WNEI'), Q(E49_SAGMAS))):
        d[_mo(r['cd'])] = _mo(r['na'])
    return d


def _e49_soshiki(con):
    """組織マスタを (部所コード, 担当者係コード)→(部所名漢字, 担当者名係名漢字)。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS b, %s AS t, %s AS bn, %s AS tn FROM %s'
                     % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('TANNAM'),
                        Q(E49_SOSMAS))):
        d[(_mo(r['b']), _mo(r['t']))] = (_mo(r['bn']), _mo(r['tn']))
    return d


def _e49_iriguchi(sos, eigyos):
    """入力元＝部所コードに営業所、担当者係コード"00" で引いた部所名漢字。"""
    return sos.get((_mo(eigyos), E49_TANCD0), ('', ''))[0]


def _e49_shokuba(sos, cd):
    """実績職場（4桁）を 部所コード2桁＋担当者係コード2桁 として引いた部所名漢字。"""
    s = _mo(cd)
    if len(s) < 4:
        return ''
    return sos.get((s[:2], s[2:4]), ('', ''))[0]


def _e49_tanto_eigyo(con, sos, seiban, komoku):
    """担当営業＝受注ファイル項目の部所コード・係コードで組織マスタを引いた
       担当者名係名漢字（Ｅ２０２８０ＫＰ 出力項目仕様 9番）。"""
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS b, %s AS k FROM %s'
                 ' WHERE TRIM(%s) = ? AND %s = ?'
                 % (Q('BSYOCD'), Q('KKRICD'), Q(E49_KOMOKU),
                    Q('SEIBAN'), Q('JYUKOU')), (_mo(seiban), _su(komoku)))
    if not r:
        return ''
    return sos.get((_mo(r['b']), _mo(r['k'])), ('', ''))[1]


def _e49_seiretsu(gyo):
    """整列ユニット。営業所 ＞ 作業コード ＞ 製番 ＞ 項目順。"""
    return sorted(gyo, key=lambda g: (g['eigyos'], g['workcd'], g['seiban'],
                                      g['komoku']))


def E10080KP(con, kyou=None):
    """作図指示Ｆ更新エラーリスト（帳票 Ｂ１００８０Ｐ１）。"""
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    sagyo = _e49_sagyo_na(con)
    sos = _e49_soshiki(con)
    moto = []
    for r in cimdb.q(con, 'SELECT * FROM %s' % Q(E10080_ERR)):
        moto.append({
            'eigyos': _mo(r['EIGYOS']), 'workcd': _mo(r['WORKCD']),
            'seiban': _mo(r['SEIBAN']), 'komoku': _su(r['KOMOKU']),
            'saksno': _mo(r['SAKSNO']), 'sijdat': _su(r['SIJDAT']),
            'dzydat': _su(r['DZYDAT']), 'errlst': _mo(r['ERRLST']),
            'errnai': _mo(r['ERRNAI'])})
    zenbu = _e49_seiretsu(moto)
    #   エラーリスト出力フラグがブランクのデータだけ出す
    gyo = [g for g in zenbu if g['errlst'] == '']
    #   営業所がブレイクしたら改ページ
    pages, ima = [], None
    for g in gyo:
        if ima is None or ima['eigyos'] != g['eigyos']:
            ima = {'eigyos': g['eigyos'],
                   'iriguchi': _e49_iriguchi(sos, g['eigyos']), 'gyo': []}
            pages.append(ima)
        ima['gyo'].append({
            'sagyo': sagyo.get(g['workcd'], ''), 'workcd': g['workcd'],
            'seiban': _seiban_hyouji(g['seiban']), 'komoku': g['komoku'],
            'saksno': g['saksno'], 'sijdat': g['sijdat'],
            'dzydat': g['dzydat'],
            #   帳票レイアウトに「担当営業」欄はあるが出力項目仕様に行が無い
            'tanto': '',
            'errnai': g['errnai']})
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'Ｂ１００８０Ｐ１', 'midashi': '作図指示エラーリスト',
            'hiduke': hi, 'jikan': ji, 'pages': pages,
            'kazu': len(gyo), 'yomi': len(moto),
            'nozoita': len(moto) - len(gyo)}


def E20280KP(con, kyou=None):
    """作業実績Ｆ更新エラーリスト（帳票 Ｂ２０２８０Ｐ１）。"""
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    sagyo = _e49_sagyo_na(con)
    sos = _e49_soshiki(con)
    moto = []
    for r in cimdb.q(con, 'SELECT * FROM %s' % Q(E20280_ERR)):
        moto.append({
            'eigyos': _mo(r['EIGYOS']), 'workcd': _mo(r['WORKNY']),
            'seiban': _mo(r['SEIBAN']), 'komoku': _su(r['KOMOKU']),
            'jskosu': _kosu(r['JSKOSU']), 'kaisid': _su(r['KAISID']),
            'kanryd': _su(r['KANRYD']), 'jskofc': _mo(r['JSKOFC']),
            'errlst': _mo(r['ERRLST']), 'errnai': _mo(r['ERRNAI'])})
    gyo = _e49_seiretsu(moto)
    pages, ima = [], None
    for g in gyo:
        if ima is None or ima['eigyos'] != g['eigyos']:
            ima = {'eigyos': g['eigyos'],
                   'iriguchi': _e49_iriguchi(sos, g['eigyos']), 'gyo': []}
            pages.append(ima)
        ima['gyo'].append({
            'sagyo': sagyo.get(g['workcd'], ''), 'workcd': g['workcd'],
            'seiban': _seiban_hyouji(g['seiban']), 'komoku': g['komoku'],
            'jskosu': g['jskosu'], 'kaisid': g['kaisid'],
            'kanryd': g['kanryd'],
            'shokuba': _e49_shokuba(sos, g['jskofc']), 'jskofc': g['jskofc'],
            'tanto': _e49_tanto_eigyo(con, sos, g['seiban'], g['komoku']),
            'errnai': g['errnai']})
    for i, p in enumerate(pages):
        p['page'] = i + 1
    return {'na': 'Ｂ２０２８０Ｐ１', 'midashi': '実績更新エラーリスト',
            'hiduke': hi, 'jikan': ji, 'pages': pages,
            'kazu': len(gyo), 'yomi': len(moto), 'nozoita': 0}


def E49_hitotoori(con, kyou=None):
    """工程49 を通しで（ＣＬ ＣＥ１Ｄ００８０ の STEP3・STEP9）。"""
    return {'cho1': E10080KP(con, kyou), 'cho2': E20280KP(con, kyou)}


# ================================================================
#  D40050KO 出荷案内書作成 ／ D40060KP 出荷案内書出力2 … 工程83
# ================================================================
#   冊子2冊（D40050KO 11ページ／D40060KP 5ページ）＋ＣＬ原文 ＣＤ４Ｚ００５０．ＣＬ。
#
#   ■ ＣＬの手順（ＣＤ４Ｚ００５０・パラメタはリスタート用のみ）
#     STEP1 出荷案内書ファイル ＣＤＥＮＦＰ を **ＣＬＲＦＩＬＥ（全消し）**
#     STEP2 ＣＡＬＬ Ｄ４００５０ＫＯ（画面。端末名を渡す）
#     STEP3 ＯＶＲＰＲＴＦ ＦＯＲＭＩＤ-ＡＮＮＡＩＳＹＯ → ＣＡＬＬ Ｄ４００６０ＫＰ
#     ＝ **画面で入れたぶんだけを、その場で出荷案内書に印刷する**という作り。
#        （ワークファイルは毎回まっさらにしてから使う）
#
#   ■ Ｄ４００５０ＫＯ（出荷案内書作成・画面 Ｄ４００５０Ｄ１）
#     参照 名称マスタ ＡＮＡＭＭＬ１／取引先マスタ ＡＴＯＲＭＬ１／受注（鑑）ＡＪＵＧＦＬ１
#     更新 発番ファイル ＡＨＡＴＭＬ１（Ｉ－Ｏ）／出荷案内書ファイル ＣＤＥＮＦＬ１（ＯＵＴ）
#     画面1（製番・出荷日）→ 画面2（届先住所〜単位）→ 画面3（確認）→ データ出力
#       ・Ａ－４ 出荷日は必須。日付チェックルーチンでエラーが無いこと（ＥＲＲ００１）。
#         初期値はシステム日付。
#       ・2.0.2.1 件名・注文先処理：**受注（鑑）がＩＮＶＡＬＩＤなら件名・注文先を入力、
#         ＶＡＬＩＤなら出力**（＝製番が無ければ手で入れる）。
#       ・Ｂ－７ 運搬方法は**名称マスタ 名称区分43** に存在すること（ＥＲＲ００２）。
#         初期値はブランク。Ｂ－８ 運搬名称はその漢字名称の**先頭7文字**。
#       ・Ｂ－９ 項目：品名形式・数量・単位のいずれかを入れたのに項目がブランク
#         （＝0）ならエラー（ＥＲＲ００３「ゼロ入力はできません。」）。
#       ・明細は **項目10 まで**（出力項目仕様 Ａ－１１〜Ａ－１４ の繰り返し）。
#     データ出力
#       ・出荷案内書ファイル（キー＝製番・出荷日）へ**データ追加**。
#       ・発番ファイル（キー＝発番区分 '63'・発番コード＝ブランク）の**連番1を
#         1カウントアップして更新**。但し 連番下限>連番1、又は 連番上限<連番1 の時は
#         連番下限からカウントアップ。伝票Ｎｏはその番号。
#         ※ この発番区分63 は**工程75・76 の出荷実績の伝票Ｎｏと同じ発番**です。
#
#   ■ Ｄ４００６０ＫＰ（出荷案内書出力2・帳票 ＡＮＮＡＩＳＹＯ）
#     入力 出荷案内書ファイル ＣＤＥＮＦＰ（順次）／参照 名称マスタ ＡＮＡＭＭＬ１
#     ブレイクユニット＝**伝票Ｎｏごとに1枚**出す。
#     編集  製番は Ｘ－ＸＸＸＸＸ／御注文先・御届先・最終需要家（件名）は文字ピッチ1.5／
#           運搬方法＝名称マスタ（**名称区分'43'** と搬入方法コードをキー）の漢字名称／
#           単位＝名称マスタ（**名称区分'01'** と単位をキー）の漢字名称
D40050_DENPYO = 'CDENFP'        # 出荷案内書ファイル ＣＤＥＮＦＬ１
D40050_KAMI = 'AJUGFP'          # 受注（鑑）ファイル ＡＪＵＧＦＬ１
D40050_TORMAS = 'ATORMP'        # 取引先マスタ ＡＴＯＲＭＬ１
D40050_HATUBAN = 'AHATMP'       # 発番ファイル ＡＨＡＴＭＬ１
D40050_HATKBN = '63'            # 伝票Ｎｏの発番区分（発番コードはブランク）
D40050_GYO = 10                 # 明細は項目10 まで
D40050_NAM_UNPAN = '43'         # 運搬方法の名称区分
D40050_NAM_TANI = '01'          # 単位の名称区分
D40050_UNPAN_KETA = 7           # 運搬名称は漢字名称の先頭7文字
D40050_KENMEI_KETA = 15         # 画面の件名は受注（鑑）の件名の15文字

D40050_ERR = {
    'ERR001': '日付に誤りがあります。',
    'ERR002': '運搬方法に誤りがあります。',
    'ERR003': 'ゼロ入力はできません。',
    'ERR004': '同一項目は入力できません。',
}
D40050_ERR004_CHUKI = (
    'ＥＲＲ００４「同一項目は入力できません。」は画面メッセージ定義にあるのに、'
    '画面項目仕様のどの欄にも番号が振られていません。本文のとおり'
    '**明細で同じ項目番号を2回入れたとき**に当てています（村上様へのご確認事項）。'
)
D40050_CHUMON_CHUKI = (
    '画面項目仕様 Ｂ－２ は「取引先マスタを入力し、取引略名漢字を出力する」'
    'ですが、取引先マスタに「取引略名漢字」という項目はありません'
    '（取引名漢字 ＴＯＲＮＡＳ が N(20)、取引略名 ＴＯＲＮＡＲ が N(5)）。'
    '画面の注文先は N(20) なので**取引名漢字（ＴＯＲＮＡＳ）**を当てています。'
)


def D40050_torihiki(con, cd):
    """取引先マスタの取引名漢字（画面の注文先 N(20)）。"""
    Q = cimdb.Q
    if not _mo(cd):
        return ''
    r = cimdb.q1(con, 'SELECT %s AS na FROM %s WHERE TRIM(%s) = ?'
                 % (Q('TORNAS'), Q(D40050_TORMAS), Q('TORICD')), (_mo(cd),))
    return _mo(r['na']) if r else ''


def D40050_unpan_na(con, cd):
    """Ｂ－８ 運搬名称＝名称マスタ（区分43）の漢字名称の先頭7文字。"""
    return _meisho_atari(meisho_hiku(con, D40050_NAM_UNPAN),
                         cd)[:D40050_UNPAN_KETA]


def D40050_tsugi_denpno(con):
    """発番ファイル（区分63・コードはブランク）の連番1を1カウントアップした番号。

      但し 連番下限>連番1、又は 連番上限<連番1 の時は 連番下限からカウントアップ。
    """
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT %s AS r, %s AS a, %s AS b FROM %s'
                 " WHERE TRIM(%s) = ? AND TRIM(%s) = ''"
                 % (Q('RENBAN'), Q('RKAGEN'), Q('RJOGEN'), Q(D40050_HATUBAN),
                    Q('HATKBN'), Q('HATUCD')), (D40050_HATKBN,))
    if not r:
        return 0
    renban, shita, ue = _su(r['r']), _su(r['a']), _su(r['b'])
    if shita > renban or ue < renban:
        return shita + 1
    return renban + 1


def D40050_hatsu(con, seiban, kyou=None):
    """画面2 の初期値。受注（鑑）があれば件名・注文先・届先を転記する。"""
    hi, _ji = _nichiji(kyou)
    kami = E20030_kami(con, seiban) if _mo(seiban) else None
    todoke = D40030_kami_todoke(con, kami)
    return {
        'kami': kami, 'aru': bool(kami),
        'skjdat': hi,
        'kenmei': _mo(kami['KENMEI'])[:D40050_KENMEI_KETA] if kami else '',
        'chumon': D40050_torihiki(con, kami['JCYUCD']) if kami else '',
        'adrs1': todoke['adrs1'], 'adrs2': todoke['adrs2'],
        'name': todoke['name'], 'tel': todoke['tel'],
        'nkosu': 0, 'hanhh': '',
    }


def D40050_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる。返りは誤りの一覧と、出力する値。"""
    ire = dict(ire or {})
    a = []

    def ng(ran, ban, chuki=''):
        a.append((ran, ban, chuki))

    seiban = _mo(ire.get('seiban'))
    hatsu = D40050_hatsu(con, seiban, kyou)
    kami = hatsu['kami']

    #   Ａ－４ 出荷日（必須・日付チェックルーチン）
    ok, skjdat = _a20010_hi(ire.get('skjdat', hatsu['skjdat']))
    if not ok or not skjdat:
        ng('出荷日', 'ERR001')

    #   2.0.2.1 受注（鑑）がＩＮＶＡＬＩＤなら件名・注文先は入力、ＶＡＬＩＤなら出力
    if kami:
        kenmei, chumon = hatsu['kenmei'], hatsu['chumon']
    else:
        kenmei = _mo(ire.get('kenmei'))
        chumon = _mo(ire.get('chumon'))

    #   Ｂ－７ 運搬方法（名称マスタ 区分43 に存在すること）
    hanhh = _mo(ire.get('hanhh', hatsu['hanhh']))
    if hanhh and not _meisho_atari(meisho_hiku(con, D40050_NAM_UNPAN), hanhh):
        ng('運搬方法', 'ERR002')

    #   明細（項目10 まで）
    sentaku = ire.get('meisai') or {}
    meisai, mita = [], set()
    for i in range(1, D40050_GYO + 1):
        g = sentaku.get(str(i)) or {}
        komoku = _su(g.get('komoku'))
        hkata = _mo(g.get('hkata'))
        suryo = _su(g.get('suryo'))
        tani = _mo(g.get('tani'))
        if not (komoku or hkata or suryo or tani):
            continue
        #   Ｂ－９ 品名形式・数量・単位のいずれかを入れたのに項目が0ならエラー
        if (hkata or suryo or tani) and not komoku:
            ng('項目（%d行目）' % i, 'ERR003')
        #   ＥＲＲ００４（本文どおり、同じ項目番号を2回入れたとき）
        if komoku and komoku in mita:
            ng('項目（%d行目）' % i, 'ERR004', D40050_ERR004_CHUKI)
        if komoku:
            mita.add(komoku)
        meisai.append({'gyo': i, 'komoku': komoku, 'hkata': hkata,
                       'suryo': suryo, 'tani': tani})

    return {'ayamari': a, 'kami': kami, 'seiban': seiban, 'skjdat': skjdat,
            'kenmei': kenmei, 'chumon': chumon,
            'adrs1': _mo(ire.get('adrs1', hatsu['adrs1'])),
            'adrs2': _mo(ire.get('adrs2', hatsu['adrs2'])),
            'name': _mo(ire.get('name', hatsu['name'])),
            'tel': _mo(ire.get('tel', hatsu['tel'])),
            'nkosu': _su(ire.get('nkosu', hatsu['nkosu'])),
            'hanhh': hanhh, 'unpan_na': D40050_unpan_na(con, hanhh),
            'meisai': meisai, 'denpno': D40050_tsugi_denpno(con),
            'hatsu': hatsu}


def D40050_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """2.0.3.1 データ出力処理（出荷案内書ファイルへ追加／発番ファイルを更新）。"""
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    hi, ji = _nichiji(kyou)
    denpno = shirabe['denpno']
    ran = [('SEIBAN', shirabe['seiban']), ('SKJDAT', shirabe['skjdat']),
           ('TORINM', shirabe['chumon']),
           ('ADRS1', shirabe['adrs1']), ('ADRS2', shirabe['adrs2']),
           ('NAME', shirabe['name']), ('TEL', shirabe['tel']),
           ('KENMEI', shirabe['kenmei']), ('NKOSU', shirabe['nkosu']),
           ('HANHH', shirabe['hanhh'])]
    for i in range(1, D40050_GYO + 1):
        g = next((x for x in shirabe['meisai'] if x['gyo'] == i), None)
        ran += [('KOMOKU_%d' % i, g['komoku'] if g else 0),
                ('HKATA__%d' % i, g['hkata'] if g else ''),
                ('SURYO__%d' % i, g['suryo'] if g else 0),
                ('TANI___%d' % i, g['tani'] if g else '')]
    ran += [('DENPNO', denpno), ('YOBI1', ''), ('YOBI2', ''),
            ('CRTDAY', hi), ('UPDDAY', hi), ('UPDTIM', ji), ('WSID', wsid)]
    cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
             % (Q(D40050_DENPYO), ', '.join(Q(k) for k, _v in ran),
                ', '.join('?' for _k in ran)),
             tuple(v for _k, v in ran))
    #   発番ファイルの連番1を更新
    c = cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
                 " WHERE TRIM(%s) = ? AND TRIM(%s) = ''"
                 % (Q(D40050_HATUBAN), Q('RENBAN'), Q('UPDDAY'), Q('UPDTIM'),
                    Q('WSID'), Q('HATKBN'), Q('HATUCD')),
                 (denpno, hi, ji, wsid, D40050_HATKBN))
    return {'denpno': denpno, 'hatuban_kensu': c.rowcount,
            'meisai_kensu': len(shirabe['meisai']),
            'nani': '出荷案内書ファイルへ 1件 追加（伝票Ｎｏ %d・明細 %d行）'
                    '／発番ファイル（区分%s）の連番1を %d に更新'
                    % (denpno, len(shirabe['meisai']), D40050_HATKBN,
                       denpno)}


def D40050_rei(con, kazu=8):
    """画面の練習用に、受注（鑑）にある製番をいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS sb, %s AS ke FROM %s'
           " WHERE TRIM(%s) = '' ORDER BY %s DESC"
           % (Q('SEIBAN'), Q('KENMEI'), Q(D40050_KAMI), Q('DELFLG'),
              Q('SEIBAN')))
    return [{'seiban': _mo(r['sb']), 'kenmei': _mo(r['ke'])}
            for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu))]


def D40060KP(con, kyou=None):
    """出荷案内書（帳票 ＡＮＮＡＩＳＹＯ）。伝票Ｎｏごとに1枚。"""
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    unpan = meisho_hiku(con, D40050_NAM_UNPAN)
    tani = meisho_hiku(con, D40050_NAM_TANI)
    mai = []
    for r in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s, %s, %s'
                     % (Q(D40050_DENPYO), Q('DENPNO'), Q('SEIBAN'),
                        Q('SKJDAT'))):
        gyo = []
        for i in range(1, D40050_GYO + 1):
            if not (_su(r['KOMOKU_%d' % i]) or _mo(r['HKATA__%d' % i])
                    or _su(r['SURYO__%d' % i]) or _mo(r['TANI___%d' % i])):
                continue
            gyo.append({'komoku': _su(r['KOMOKU_%d' % i]),
                        'hkata': _mo(r['HKATA__%d' % i]),
                        'suryo': _su(r['SURYO__%d' % i]),
                        'tani': _mo(r['TANI___%d' % i]),
                        'tani_na': _meisho_atari(tani, r['TANI___%d' % i])})
        mai.append({
            'denpno': _su(r['DENPNO']), 'skjdat': _su(r['SKJDAT']),
            'seiban': _seiban_hyouji(r['SEIBAN']),
            'chumon': _mo(r['TORINM']),
            'adrs1': _mo(r['ADRS1']), 'adrs2': _mo(r['ADRS2']),
            'name': _mo(r['NAME']), 'kenmei': _mo(r['KENMEI']),
            'tel': _mo(r['TEL']), 'nkosu': _su(r['NKOSU']),
            'hanhh': _mo(r['HANHH']),
            'unpan_na': _meisho_atari(unpan, r['HANHH']),
            'gyo': gyo})
    return {'na': 'ＡＮＮＡＩＳＹＯ', 'midashi': '出荷案内書',
            'hiduke': hi, 'jikan': ji, 'mai': mai, 'kazu': len(mai)}


def D40050_gamen(con, ire=None, kyou=None):
    """出荷案内書作成の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    d = {'ire': ire, 'kyou': hi, 'err': D40050_ERR, 'rei': D40050_rei(con),
         'gyo': D40050_GYO, 'hatkbn': D40050_HATKBN,
         'unpan_hyo': meisho_hiku(con, D40050_NAM_UNPAN),
         'tani_hyo': meisho_hiku(con, D40050_NAM_TANI),
         'chumon_chuki': D40050_CHUMON_CHUKI,
         'err004_chuki': D40050_ERR004_CHUKI,
         'denpno': D40050_tsugi_denpno(con)}
    d['hatsu'] = D40050_hatsu(con, _mo(ire.get('seiban')), kyou)
    d['kami'] = d['hatsu']['kami']
    d['cho'] = D40060KP(con, kyou)
    return d


# ================================================================
#  D40070KO 送り状作成 ／ D40080KP 送り状出力 … 工程84
# ================================================================
#   冊子2冊（D40070KO 9ページ／D40080KP 5ページ）＋ＣＬ原文 ＣＤ４Ｚ００７０．ＣＬ。
#   作りは工程83（出荷案内書）とそっくりで、
#     STEP1 送り状ファイル ＣＯＫＲＦＰ を **ＣＬＲＦＩＬＥ（全消し）**
#     STEP2 ＣＡＬＬ Ｄ４００７０ＫＯ（画面）
#     STEP3 ＯＶＲＰＲＴＦ ＦＯＲＭＩＤ-ＯＫＵＲＩＪＹＯ → ＣＡＬＬ Ｄ４００８０ＫＰ
#
#   ■ Ｄ４００７０ＫＯ（送り状作成・画面 Ｄ４００７０Ｄ１）
#     参照 受注（鑑）ＡＪＵＧＦＬ１／名称マスタ ＡＮＡＭＭＬ１／
#          **出荷指示ファイル ＣＳＳＪＦＬ１**
#     更新 送り状ファイル ＣＯＫＲＦＬ１（Ｉ－Ｏ）
#     画面1（製番・出荷予定日）→ 画面2（荷受人〜運送業者）→ 画面3（確認）→ データ出力
#       ・Ａ－３ 製番：**無かったらエラー（ＥＲＲ００１）。但しブランクならチェックしない。**
#       ・Ａ－４ 出荷予定日：日付チェック（ＥＲＲ００２）。**但しゼロならチェックしない。**
#       ・Ａ－５ 件名＝受注（鑑）の件名の15文字。
#       ・Ｂ－２〜Ｂ－４ 荷受人（住所・氏名・電話）＝受注（鑑）の送先を出力。
#         **但し製番ブランクの場合は入力。**
#       ・Ｂ－５・Ｂ－６ 出荷人＝'古川電気工業㈱住所'・'古川電気工業㈱' を初期表示。
#       ・Ｂ－７ 品名（配電盤・制御盤・分電盤）は**'1' 以外を入れたらエラー**。
#         3つの組合せ選択もできる（項目定義表）。
#       ・Ｂ－１０ 到着日時＝**出荷指示ファイルの搬入日・搬入時間**
#         （キーは画面の出荷予定日と製番の1番目の項目）。
#         但し出荷予定日がゼロの場合は入力。搬入時間の初期表示は 9999。
#       ・Ｂ－１１ 車種（ユニック付／平ボディー）は**組合せ選択できない**。
#       ・Ｂ－１２ 依頼先／Ｂ－１３ 運送業者＝**名称マスタ 名称区分'44'** の漢字名称。
#         コードがブランクなら画面に打った名前をそのまま使う（出力項目仕様 Ａ－１９・Ａ－２０）。
#
#   ■ メッセージ番号のずれ（村上様へのご確認）
#     画面項目仕様の番号と、画面メッセージ定義の本文が **Ｂ－１１ から1つずれて**いる。
#       Ｂ－１１ ①組合せ選択を行った時 → 印字は ＥＲＲ００５（本文「依頼先が未登録です。」）
#                                        本文が合うのは ＥＲＲ００４「組合せ選択はできません」
#       Ｂ－１２ 依頼先              → 印字は ＥＲＲ００６（本文「運送業者が未登録です。」）
#                                        本文が合うのは ＥＲＲ００５「依頼先が未登録です。」
#       Ｂ－１３ 運送業者            → 印字は ＥＲＲ００７（本文「時刻に誤りがあります。」）
#                                        本文が合うのは ＥＲＲ００６「運送業者が未登録です。」
#     ここは**本文の合う番号**を当てた（印字されている番号は D40070_MOTO に残してある）。
#     ＥＲＲ００７（時刻）とＥＲＲ００９（午前・午後）はどの欄にも振られていないので、
#     本文のとおり **搬入時間の時刻チェック**と**午前／午後の指定なし**に当てている。
#
#   ■ Ｄ４００８０ＫＰ（送り状出力・帳票 ＯＫＵＲＩＪＹＯ）
#     送り状ファイルを順次入力し、コントロールユニットで**1件1枚**出す。
#     発行日＝システム日付（西暦）、ほかはファイルの値をそのまま。
D40070_OKURI = 'COKRFP'         # 送り状ファイル ＣＯＫＲＦＬ１
D40070_KAMI = 'AJUGFP'          # 受注（鑑）ファイル
D40070_SIJI = 'CSSJFP'          # 出荷指示ファイル ＣＳＳＪＦＬ１
D40070_NAM_IRAI = '44'          # 依頼先・運送業者の名称区分
D40070_KENMEI_KETA = 15         # 件名は受注（鑑）の件名の15文字
D40070_HANTIM_HATSU = 9999      # 搬入時間の初期表示
D40070_SENTAKU = '1'            # 選択欄に入れる値（'1' 以外はエラー）
D40070_SYUKKAJIN = ('古川電気工業㈱住所', '古川電気工業㈱')
D40070_HINMEI = ('配電盤', '制御盤', '分電盤')
D40070_SYASYU = ('ユニック付', '平ボディー')
D40070_AMPM = ('午前', '午後')

D40070_ERR = {
    'ERR001': '製番に誤りがあります。',
    'ERR002': '日付に誤りがあります。',
    'ERR003': "選択には'１'を入力してください",
    'ERR004': '組合せ選択はできません',
    'ERR005': '依頼先が未登録です。',
    'ERR006': '運送業者が未登録です。',
    'ERR007': '時刻に誤りがあります。',
    'ERR008': '選択できません。',
    'ERR009': '午前、午後を指定してください。',
}
#   画面項目仕様に印字されている番号（本文と合わないものはこちらに残す）
D40070_MOTO = {
    '車種（組合せ）': 'ＥＲＲ００５と印字（本文が合うのはＥＲＲ００４）',
    '依頼先': 'ＥＲＲ００６と印字（本文が合うのはＥＲＲ００５）',
    '運送業者': 'ＥＲＲ００７と印字（本文が合うのはＥＲＲ００６）',
    '搬入時間': 'どの欄にも番号が無い（本文からＥＲＲ００７を当てた）',
    '午前午後': 'どの欄にも番号が無い（本文からＥＲＲ００９を当てた）',
}


def D40070_siji_hanyu(con, seiban, skydat):
    """Ｂ－１０ 到着日時の初期値＝出荷指示ファイルの搬入日・搬入時間。

      キーは画面の出荷予定日と製番。**1番目の項目**のものを使う。
    """
    Q = cimdb.Q
    if not (_mo(seiban) and _su(skydat)):
        return {'handat': 0, 'hantim': D40070_HANTIM_HATSU, 'aru': False}
    r = cimdb.q1(con, 'SELECT %s AS hi, %s AS ji FROM %s'
                 ' WHERE TRIM(%s) = ? AND %s = ? ORDER BY %s'
                 % (Q('HANDAT'), Q('HANTIM'), Q(D40070_SIJI), Q('SEIBAN'),
                    Q('SKYDAT'), Q('KOMOKU')), (_mo(seiban), _su(skydat)))
    if not r:
        return {'handat': 0, 'hantim': D40070_HANTIM_HATSU, 'aru': False}
    return {'handat': _su(r['hi']),
            'hantim': _su(r['ji']) or D40070_HANTIM_HATSU, 'aru': True}


def _d40070_jikoku(v):
    """搬入時間（ＨＨＭＭ 4桁）。初期表示の 9999 と 0 は「指定なし」で通す。"""
    n = _su(v)
    if n in (0, D40070_HANTIM_HATSU):
        return True, n
    if n < 0 or n > 2359:
        return False, n
    return (n % 100) <= 59, n


def D40070_meisho_na(con, cd):
    """名称マスタ（区分44）の漢字名称。無ければ空。"""
    return _meisho_atari(meisho_hiku(con, D40070_NAM_IRAI), cd)


def D40070_hatsu(con, seiban, skydat=0, kyou=None):
    """画面の初期値。受注（鑑）の送先と、出荷指示ファイルの搬入日時。"""
    hi, _ji = _nichiji(kyou)
    kami = E20030_kami(con, seiban) if _mo(seiban) else None
    todoke = D40030_kami_todoke(con, kami)
    han = D40070_siji_hanyu(con, seiban, skydat)
    return {
        'kami': kami, 'aru': bool(kami),
        'kenmei': _mo(kami['KENMEI'])[:D40070_KENMEI_KETA] if kami else '',
        'hakkbi': hi,
        'adrs1': todoke['adrs1'], 'adrs2': todoke['adrs2'],
        'name': todoke['name'], 'tel': todoke['tel'],
        'sadrs1': D40070_SYUKKAJIN[0], 'sadrs2': '',
        'sname': D40070_SYUKKAJIN[1],
        'handat': han['handat'], 'hantim': han['hantim'],
        'siji_aru': han['aru'],
    }


def D40070_shiraberu(con, ire, kyou=None):
    """画面の入力をひととおり調べる。返りは誤りの一覧と、出力する値。"""
    ire = dict(ire or {})
    a = []

    def ng(ran, ban, chuki=''):
        a.append((ran, ban, chuki))

    seiban = _mo(ire.get('seiban'))
    ok, skydat = _a20010_hi(ire.get('skydat'))
    #   Ａ－４ 出荷予定日（ゼロならチェックしない）
    if not ok:
        ng('出荷予定日', 'ERR002')
    #   Ａ－３ 製番（ブランクならチェックしない）
    kami = E20030_kami(con, seiban) if seiban else None
    if seiban and not kami:
        ng('製番', 'ERR001')
    hatsu = D40070_hatsu(con, seiban, skydat, kyou)

    #   Ｂ－２〜Ｂ－４ 荷受人（製番ブランクなら入力、あれば受注（鑑）から）
    if seiban and kami:
        adrs1, adrs2 = hatsu['adrs1'], hatsu['adrs2']
        name, tel = hatsu['name'], hatsu['tel']
    else:
        adrs1 = _mo(ire.get('adrs1'))
        adrs2 = _mo(ire.get('adrs2'))
        name = _mo(ire.get('name'))
        tel = _mo(ire.get('tel'))
    #   荷受人は画面で上書きできる（項目定義表「必要に応じて上書きする」）
    for na, moto in (('adrs1', adrs1), ('adrs2', adrs2), ('name', name),
                     ('tel', tel)):
        if na in ire and _mo(ire.get(na)):
            if na == 'adrs1':
                adrs1 = _mo(ire[na])
            elif na == 'adrs2':
                adrs2 = _mo(ire[na])
            elif na == 'name':
                name = _mo(ire[na])
            else:
                tel = _mo(ire[na])

    #   Ｂ－７ 品名（'1' 以外はエラー・3つの組合せ可）
    hinmei = []
    for i, na in enumerate(D40070_HINMEI, start=1):
        v = _mo(ire.get('hin%d' % i))
        if v and v != D40070_SENTAKU:
            ng('品名（%s）' % na, 'ERR003')
        hinmei.append(na if v == D40070_SENTAKU else '')

    #   Ｂ－１０ 到着日時
    ok, handat = _a20010_hi(ire.get('handat', hatsu['handat']))
    if not ok:
        ng('搬入日', 'ERR002')
    ok, hantim = _d40070_jikoku(ire.get('hantim', hatsu['hantim']))
    if not ok:
        ng('搬入時間', 'ERR007', D40070_MOTO['搬入時間'])
    ampm = []
    for i, na in enumerate(D40070_AMPM, start=1):
        v = _mo(ire.get('ampm%d' % i))
        if v and v != D40070_SENTAKU:
            ng('午前午後（%s）' % na, 'ERR008')
        ampm.append(na if v == D40070_SENTAKU else '')
    erabi = [x for x in ampm if x]
    if len(erabi) > 1:
        ng('午前午後', 'ERR004')
    if handat and not erabi:
        ng('午前午後', 'ERR009', D40070_MOTO['午前午後'])

    #   Ｂ－１１ 車種（組合せ選択はできない）
    syasyu = []
    for i, na in enumerate(D40070_SYASYU, start=1):
        v = _mo(ire.get('sya%d' % i))
        if v and v != D40070_SENTAKU:
            ng('車種（%s）' % na, 'ERR003')
        syasyu.append(na if v == D40070_SENTAKU else '')
    eranda = [x for x in syasyu if x]
    if len(eranda) > 1:
        ng('車種', 'ERR004', D40070_MOTO['車種（組合せ）'])

    #   Ｂ－１２ 依頼先／Ｂ－１３ 運送業者
    def saki(cdna, nana, ran, ban):
        cd = _mo(ire.get(cdna))
        if not cd:
            return _mo(ire.get(nana))
        na = D40070_meisho_na(con, cd)
        if not na:
            ng(ran, ban, D40070_MOTO[ran])
        return na

    isaki = saki('isakicd', 'isaki', '依頼先', 'ERR005')
    unso = saki('unsocd', 'unso', '運送業者', 'ERR006')

    return {'ayamari': a, 'kami': kami, 'seiban': seiban, 'skydat': skydat,
            'kenmei': hatsu['kenmei'], 'hakkbi': hatsu['hakkbi'],
            'adrs1': adrs1, 'adrs2': adrs2, 'name': name, 'tel': tel,
            'sadrs1': _mo(ire.get('sadrs1', hatsu['sadrs1'])),
            'sadrs2': _mo(ire.get('sadrs2', hatsu['sadrs2'])),
            'sname': _mo(ire.get('sname', hatsu['sname'])),
            'hinmei': hinmei,
            'jyuryo': _su(ire.get('jyuryo')), 'kosu': _su(ire.get('kosu')),
            'handat': handat, 'hantim': hantim,
            'ampm': erabi[0] if erabi else '',
            'syasyu': eranda[0] if eranda else '',
            'isaki': isaki, 'unso': unso, 'hatsu': hatsu}


def D40070_dasu(con, shirabe, wsid='GAMEN', kyou=None):
    """2.0.3.1 データ出力処理（送り状ファイルへ追加）。"""
    Q = cimdb.Q
    if shirabe['ayamari']:
        raise ValueError('誤りがあるので出力しません')
    hi, ji = _nichiji(kyou)
    ran = [('SEIBAN', shirabe['seiban']), ('SKJDAT', shirabe['skydat']),
           ('ADRS1', shirabe['adrs1']), ('ADRS2', shirabe['adrs2']),
           ('NAME', shirabe['name']), ('TEL', shirabe['tel']),
           ('SADRS1', shirabe['sadrs1']), ('SADRS2', shirabe['sadrs2']),
           ('SNAME', shirabe['sname']),
           ('HINMEI_1', shirabe['hinmei'][0]),
           ('HINMEI_2', shirabe['hinmei'][1]),
           ('HINMEI_3', shirabe['hinmei'][2]),
           ('JYURYO', shirabe['jyuryo']), ('KOSU', shirabe['kosu']),
           ('HANDAT', shirabe['handat']), ('AMPM', shirabe['ampm']),
           ('HANTIM', shirabe['hantim']), ('SYASYU', shirabe['syasyu']),
           ('ISAKI', shirabe['isaki']), ('UNSO', shirabe['unso']),
           ('YOBI1', ''), ('YOBI2', ''),
           ('CRTDAY', hi), ('UPDDAY', hi), ('UPDTIM', ji), ('WSID', wsid)]
    cimdb.ex(con, 'INSERT INTO %s (%s) VALUES (%s)'
             % (Q(D40070_OKURI), ', '.join(Q(k) for k, _v in ran),
                ', '.join('?' for _k in ran)),
             tuple(v for _k, v in ran))
    return {'kensu': 1,
            'nani': '送り状ファイルへ 1件 追加（製番 %s・出荷日 %s・品名 %s）'
                    % (shirabe['seiban'] or '（ブランク）', shirabe['skydat'],
                       '／'.join(x for x in shirabe['hinmei'] if x) or 'なし')}


def D40080KP(con, kyou=None):
    """送り状（帳票 ＯＫＵＲＩＪＹＯ）。送り状ファイルを順次入力し1件1枚。"""
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    mai = []
    for r in cimdb.q(con, 'SELECT * FROM %s ORDER BY %s, %s'
                     % (Q(D40070_OKURI), Q('SEIBAN'), Q('SKJDAT'))):
        mai.append({
            'hakkbi': hi,                       # 発行日＝システム日付（西暦）
            'seiban': _seiban_hyouji(r['SEIBAN']),
            'skjdat': _su(r['SKJDAT']),
            'adrs1': _mo(r['ADRS1']), 'adrs2': _mo(r['ADRS2']),
            'name': _mo(r['NAME']), 'tel': _mo(r['TEL']),
            'sadrs1': _mo(r['SADRS1']), 'sadrs2': _mo(r['SADRS2']),
            'sname': _mo(r['SNAME']),
            'hinmei': [_mo(r['HINMEI_%d' % i]) for i in (1, 2, 3)],
            'jyuryo': _su(r['JYURYO']), 'kosu': _su(r['KOSU']),
            'handat': _su(r['HANDAT']), 'ampm': _mo(r['AMPM']),
            'hantim': _su(r['HANTIM']), 'syasyu': _mo(r['SYASYU']),
            'isaki': _mo(r['ISAKI']), 'unso': _mo(r['UNSO'])})
    return {'na': 'ＯＫＵＲＩＪＹＯ', 'midashi': '送り状',
            'hiduke': hi, 'jikan': ji, 'mai': mai, 'kazu': len(mai)}


def D40070_rei(con, kazu=8):
    """画面の練習用に、出荷指示のある製番・出荷予定日をいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS sb, %s AS hi, %s AS hd, %s AS ht FROM %s'
           ' WHERE %s <> 0 ORDER BY %s DESC, %s'
           % (Q('SEIBAN'), Q('SKYDAT'), Q('HANDAT'), Q('HANTIM'),
              Q(D40070_SIJI), Q('HANDAT'), Q('SKYDAT'), Q('SEIBAN')))
    return [{'seiban': _mo(r['sb']), 'skydat': _su(r['hi']),
             'handat': _su(r['hd']), 'hantim': _su(r['ht'])}
            for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu))]


def D40070_gamen(con, ire=None, kyou=None):
    """送り状作成の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    d = {'ire': ire, 'kyou': hi, 'err': D40070_ERR, 'moto': D40070_MOTO,
         'rei': D40070_rei(con), 'hinmei': D40070_HINMEI,
         'syasyu': D40070_SYASYU, 'ampm': D40070_AMPM,
         'nam_irai': D40070_NAM_IRAI,
         'irai_hyo': meisho_hiku(con, D40070_NAM_IRAI)}
    _ok, skydat = _a20010_hi(ire.get('skydat'))
    d['hatsu'] = D40070_hatsu(con, _mo(ire.get('seiban')), skydat, kyou)
    d['kami'] = d['hatsu']['kami']
    d['cho'] = D40080KP(con, kyou)
    return d


# ================================================================
#  E20190KP  出図明細表出力 … 工程195
# ================================================================
#   冊子6ページ（C1SS11 概要／修正履歴台帳93.12.01／C1PS11 ＣＡＰＥユニット定義／
#   C1PS15 出力項目仕様／B2UI12 帳票レイアウト／B1SA14 項目定義表）
#   ＋ＣＬ原文 ＣＥ２Ｄ０１９０．ＣＬ（パラメタ無し。ワークを作って ＥＣＡＬＬ するだけ）。
#
#   ■ 何をする帳票か
#     「完了実績ジャーナルを順次入力し、出図明細表を作成する。」
#     帳票の註：**当日出図計上となる項目**（出荷時点で計上された項目も含む）を
#     **職場単位に把握する**ための表。
#
#   ■ ＣＡＰＥユニット定義（3段）
#     選択ユニット     … **実績計上区分 ＝ 2** を選択
#     整列ユニット     … 実績完了日 ＞ 実績職場 ＞ 製番 ＞ 項目順
#     集計表印刷ユニット … 順次入力して印刷。
#                          **職場ブレイク時に職場計**を出力、
#                          **出図計上日ブレイク時に改頁**する。
#     ＋修正履歴台帳 93.12.01（赤松成美）「**製番計**を出力する様に修正した。」
#
#   ■ 出力項目仕様
#     1 月日   … 完了実績ジャーナルの実績完了日
#     2 職場   … 実績職場で組織マスタを検索し、**部所名漢字**を設定
#     3 製番   … 上1桁と下5桁をハイフンで編集（Ｘ－ＸＸＸＸＸ）
#     4 件名   … 製番で受注（鑑）を検索し、件名を設定
#     5 項目   … そのまま
#     6 製品名 … 製番・項目で受注（項目）を検索し、製品名を設定
#     7 受注金額 … 項目Ｎｏ.6 で検索した受注（項目）の**受注予定金額**
#     （帳票レイアウトに「金額：千円単位」とあるので**千円単位**で出す）
#     ＋完成品納期・ユニット納期（項目定義表 11・12）。
#       **ユニット納期＝ＢＯＸ納期・ＣＨ納期・ダクト納期より最早納期**。
E20190_JOURNAL = 'CKANJP'       # 完了実績ジャーナル ＣＫＡＮＪＬ１
E20190_KAMI = 'AJUGFP'          # 受注ファイル鑑 ＡＪＵＧＦＬ１
E20190_KOMOKU = 'AJUKFP'        # 受注ファイル項目 ＡＪＵＫＦＬ１
E20190_SOSMAS = 'ASOSMP'        # 組織マスタ ＡＳＯＳＭＬ１
E20190_JKKBN = '2'              # 選択ユニット：実績計上区分＝2
E20190_SENYEN = 1000            # 帳票は「金額：千円単位」
E20190_KENMEI_KETA = 15         # 件名 N(15)
E20190_SEIMEI_KETA = 15         # 製品名 N(15)


def E20190_unit_nouki(k):
    """ユニット納期＝ＢＯＸ納期・ＣＨ納期・ダクト納期より**最早**納期。

       0（未定）は選ばない。全部0なら0。
    """
    nokis = [_su(k['BOXNOK']), _su(k['CHNOKI']), _su(k['DCTNOK'])]
    aru = [x for x in nokis if x]
    return min(aru) if aru else 0


def E20190KP(con, kyou=None):
    """出図明細表（帳票）。"""
    Q = cimdb.Q
    hi, ji = _nichiji(kyou)
    sos = _e49_soshiki(con)
    #   選択ユニット（実績計上区分＝2）＋整列ユニット
    sql = ('SELECT * FROM %s WHERE TRIM(%s) = ? ORDER BY %s, %s, %s, %s'
           % (Q(E20190_JOURNAL), Q('JKKBN'), Q('KANRYD'), Q('JSKOFC'),
              Q('SEIBAN'), Q('KOMOKU')))
    gyo = []
    for r in cimdb.q(con, sql, (E20190_JKKBN,)):
        seiban, komoku = _mo(r['SEIBAN']), _su(r['KOMOKU'])
        kami = cimdb.q1(con, 'SELECT %s AS ke FROM %s WHERE TRIM(%s) = ?'
                        % (Q('KENMEI'), Q(E20190_KAMI), Q('SEIBAN')),
                        (seiban,))
        kom = cimdb.q1(con, 'SELECT * FROM %s'
                       ' WHERE TRIM(%s) = ? AND %s = ?'
                       % (Q(E20190_KOMOKU), Q('SEIBAN'), Q('JYUKOU')),
                       (seiban, komoku))
        gyo.append({
            'kanryd': _su(r['KANRYD']), 'jskofc': _mo(r['JSKOFC']),
            'shokuba': _e49_shokuba(sos, r['JSKOFC']),
            'seiban': seiban, 'seiban_h': _seiban_hyouji(seiban),
            'komoku': komoku,
            'kenmei': (_mo(kami['ke'])[:E20190_KENMEI_KETA]) if kami else '',
            'seimei': (_mo(kom['SEIMEI'])[:E20190_SEIMEI_KETA])
                      if kom else '',
            'jyotei': _su(kom['JYOTEI']) if kom else 0,
            'kannok': _su(kom['KANNOK']) if kom else 0,
            'unouki': E20190_unit_nouki(kom) if kom else 0})
    #   出図計上日（実績完了日）でページを割り、職場でブレイクして職場計、
    #   製番でブレイクして製番計（修正履歴93.12.01）を出す。
    pages = []
    for g in gyo:
        if not pages or pages[-1]['hi'] != g['kanryd']:
            pages.append({'hi': g['kanryd'], 'shokuba': []})
        p = pages[-1]
        if not p['shokuba'] or p['shokuba'][-1]['cd'] != g['jskofc']:
            p['shokuba'].append({'cd': g['jskofc'], 'na': g['shokuba'],
                                 'seiban': [], 'kei': 0})
        sk = p['shokuba'][-1]
        if not sk['seiban'] or sk['seiban'][-1]['cd'] != g['seiban']:
            sk['seiban'].append({'cd': g['seiban'], 'h': g['seiban_h'],
                                 'kenmei': g['kenmei'], 'gyo': [], 'kei': 0})
        sb = sk['seiban'][-1]
        #   職場・製番は、そのかたまりの先頭の行にだけ印字する（帳票レイアウト）
        g['sh_hyoji'] = not sk['seiban'][0]['gyo'] and not sb['gyo']
        g['sb_hyoji'] = not sb['gyo']
        sb['gyo'].append(g)
        sb['kei'] += g['jyotei']
        sk['kei'] += g['jyotei']
    for i, p in enumerate(pages):
        p['page'] = i + 1
        p['kei'] = sum(s['kei'] for s in p['shokuba'])
    return {'na': '出図明細表', 'midashi': '出図明細表',
            'hiduke': hi, 'jikan': ji, 'pages': pages, 'kazu': len(gyo),
            'sen': E20190_SENYEN,
            'zenbu': sum(g['jyotei'] for g in gyo)}


def E20190_rei(con):
    """この帳票にどれだけ出るか（実績計上区分ごとの件数）。"""
    Q = cimdb.Q
    out = []
    for r in cimdb.q(con, 'SELECT %s AS k, COUNT(*) AS n FROM %s'
                     ' GROUP BY %s ORDER BY %s'
                     % (Q('JKKBN'), Q(E20190_JOURNAL), Q('JKKBN'),
                        Q('JKKBN'))):
        out.append({'jkkbn': _mo(r['k']) or '（空）', 'kazu': _su(r['n'])})
    return out


# ================================================================
#  B11310KO  物件検索（一覧・詳細）… 工程333
# ================================================================
#   冊子9ページ（C1SS11 概要／C1PS11 ＣＡＰＥユニット定義／C1PS13 処理定義／
#   C1PS14 画面項目仕様（一覧 Ｂ１１３１０Ｄ１・詳細 Ｂ１１３１０Ｄ２）／
#   C1PS18 画面メッセージ定義／B2UI11 画面遷移図）
#   ＋ＣＬ原文 ＣＢ１Ｚ１３００．ＣＬ。
#
#   ■ ＣＬの手順（ＣＢ１Ｚ１３００）
#     STEP2 **ＳＴＲＤＰＳＤ Ｂ１１３００ＵＳ**（ＤＰＳ＝対話型の抽出）で
#           ワーク Ｂ１１３００Ｓ１ を作る
#     STEP3 ＳＥＴＩＳＦ で索引付きの**検索用ファイル Ｂ１１３１０Ｉ１**にする
#     STEP4 ＣＡＬＬ Ｂ１１３１０ＫＯ。ＰＦ５（抽出へ）で戻ると STEP2 からやり直し
#     ※ 検索用ファイルは **レコード長56・キーは41桁目から6桁** と書いてあり、
#        画面項目仕様の項目を並べると
#        件名N(20)=40＋製番X(6)＋受注先コードX(5)＋仕様1X(2)＋仕様2X(2)＋状態区分X(1)
#        ＝ちょうど56桁で、**キーは製番**。つまり**製番順**に読む。
#
#   ■ ＤＰＳ（対話型抽出）は手元に無い
#     Ｂ１１３００ＵＳ の抽出条件は原文が無いので、試作では
#     **物件検索ファイル ＡＢＫＮＦＰ そのものを検索用ファイルの代わり**にして、
#     画面で入れた条件（製番・件名・受注先・仕様・状態区分）で絞り、
#     **製番順**に並べている。ページ送りの決まりは仕様書どおりに写した。
#
#   ■ 処理定義（ページ送り）
#     前処理   … 検索用ファイルの先頭から順に読み、**ＥＯＤか20明細**になるまで
#                1ページ目を編集。キー保存ファイルに1ページ目の先頭の製番を
#                キー＝ページ数で出力する。
#     ＰＦ１(↑) … 1ページ目なら「先頭ページです。」（ＥＲＲ００１）。
#                そうでなければ**ページ数−1**をキーにキー保存ファイルを読み、
#                その製番で検索用ファイルを位置付けて20明細編集。
#     ＰＦ２(↓) … **20明細目の製番が空白**なら「最終ページです。」（ＥＲＲ００２）。
#                そうでなければ**20明細目の製番より大きい**ところへ位置付け。
#                位置付けが正常でなければ同じく「最終ページです。」。
#     実行キー … システムサブルーチン **'ＸＢＳＣＣＳＲＰ'** でカーソル位置を取り、
#                **3行≦カーソル位置≦22行**の外、または
#                その行の製番が空白なら「カーソル位置に誤りがあります。」（ＥＲＲ００３）。
#                よければその製番を**物件検索ファイル**から読んで詳細画面へ。
#     詳細の実行キー … 直前の一覧のページ数をキーにキー保存ファイルを読み、一覧へ戻る。
#     ＰＦ５ … 連絡域に'Ｙ'（＝ＣＬが抽出からやり直す）／ＰＦ１０ … 空白（終了）
B11310_KENSAKU = 'ABKNFP'       # 物件検索ファイル ＡＢＫＮＦＬ１
B11310_SIYMAS = 'ASIYMP'        # 仕様マスタ ＡＳＩＹＭＬ１
B11310_TORMAS = 'ATORMP'        # 取引先マスタ ＡＴＯＲＭＬ１
B11310_SOSMAS = 'ASOSMP'        # 組織マスタ ＡＳＯＳＭＬ１
B11310_NAM_SEDI = '00'          # 施主大分類の名称区分（'00'＋施主大分類コード）
B11310_GYO = 20                 # 一覧の明細は20行
B11310_CURSOR = (3, 22)         # カーソル位置は3行〜22行
B11310_JYOKBN = {'1': '受注', '3': '受注', '2': '完納'}
B11310_NINTEI_ARI = '1'

B11310_MSG = {
    'MSG001': '行にカーソルを合わせ入力／実行を押して下さい→詳細情報画面へ',
    'MSG002': '入力／実行キーで一覧画面に戻ります',
}
B11310_ERR = {
    'ERR001': '先頭ページです。',
    'ERR002': '最終ページです。',
    'ERR003': 'カーソル位置に誤りがあります。',
}
B11310_DPS_CHUKI = (
    '検索用ファイルは ＣＬ の ＳＴＲＤＰＳＤ Ｂ１１３００ＵＳ（ＤＰＳ＝対話型の抽出）'
    'が作るもので、その抽出条件の原文は手元にありません。試作では'
    '**物件検索ファイル ＡＢＫＮＦＰ そのもの**を検索用ファイルの代わりにして、'
    'この画面で条件を入れて絞っています（並びは仕様書どおり**製番順**）。'
)


def _b11310_siyo_hyo(con):
    """仕様マスタを 仕様コード→仕様名称 の辞書に。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('SIYOCD'), Q('SIYONA'), Q(B11310_SIYMAS))):
        d[_mo(r['cd'])] = _mo(r['na'])
    return d


def _b11310_tori_hyo(con):
    """取引先マスタを 取引先コード→取引略名 の辞書に。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS na FROM %s'
                     % (Q('TORICD'), Q('TORNAR'), Q(B11310_TORMAS))):
        d[_mo(r['cd'])] = _mo(r['na'])
    return d


def B11310_kensaku(con, joken=None):
    """検索用ファイルの代わり。条件で絞って**製番順**に並べる。"""
    Q = cimdb.Q
    j = dict(joken or {})
    doko, atai = [], []
    for ran, col in (('seiban', 'SEIBAN'), ('jcyucd', 'JCYUCD'),
                     ('siyou1', 'SIYOU1'), ('siyou2', 'SIYOU2'),
                     ('jyokbn', 'JYOKBN')):
        v = _mo(j.get(ran))
        if v:
            doko.append('TRIM(%s) = ?' % Q(col))
            atai.append(v)
    kenmei = _mo(j.get('kenmei'))
    if kenmei:
        doko.append('%s LIKE ?' % Q('KENMEI'))
        atai.append('%' + kenmei + '%')
    sql = ('SELECT %s AS sb, %s AS ke, %s AS ju, %s AS s1, %s AS s2,'
           ' %s AS jk FROM %s%s ORDER BY %s'
           % (Q('SEIBAN'), Q('KENMEI'), Q('JCYUCD'), Q('SIYOU1'),
              Q('SIYOU2'), Q('JYOKBN'), Q(B11310_KENSAKU),
              (' WHERE ' + ' AND '.join(doko)) if doko else '',
              Q('SEIBAN')))
    siyo = _b11310_siyo_hyo(con)
    tori = _b11310_tori_hyo(con)
    out = []
    for r in cimdb.q(con, sql, tuple(atai)):
        jk = _mo(r['jk'])
        out.append({
            'seiban': _mo(r['sb']), 'seiban_h': _seiban_hyouji(r['sb']),
            'kenmei': _mo(r['ke']),
            'jcyucd': _mo(r['ju']), 'jcyuna': tori.get(_mo(r['ju']), ''),
            'siyou1': _mo(r['s1']), 'siyo1na': siyo.get(_mo(r['s1']), ''),
            'siyou2': _mo(r['s2']), 'siyo2na': siyo.get(_mo(r['s2']), ''),
            'jyokbn': jk, 'jyokna': B11310_JYOKBN.get(jk, '')})
    return out


def B11310_ichiran(con, joken=None, page=1, zenbu=None):
    """一覧画面1ページぶん（20明細）。ページ送りの誤りも返す。"""
    if zenbu is None:
        zenbu = B11310_kensaku(con, joken)
    saidai = max(1, -(-len(zenbu) // B11310_GYO)) if zenbu else 1
    #   ページ数が指定されていなければ1ページ目。
    #   0以下が来たら「1ページ目でＰＦ１を押した」＝ＥＲＲ００１。
    p = _su(page)
    if not _mo(page):
        p = 1
    a = []
    if p < 1:
        a.append(('ページ', 'ERR001', ''))      # 先頭ページです。
        p = 1
    if p > saidai:
        a.append(('ページ', 'ERR002', ''))      # 最終ページです。
        p = saidai
    gyo = zenbu[(p - 1) * B11310_GYO:p * B11310_GYO]
    #   20明細に満たないぶんは空白行（＝製番が空白なので次ページは無い）
    aki = [None] * (B11310_GYO - len(gyo))
    return {'page': p, 'saidai': saidai, 'kazu': len(zenbu),
            'gyo': gyo, 'aki': len(aki), 'ayamari': a,
            'sentou': gyo[0]['seiban'] if gyo else '',
            'owari': gyo[-1]['seiban'] if len(gyo) == B11310_GYO else ''}


def B11310_cursor(ichiran, gyoban):
    """実行キーのカーソル位置チェック（3行≦カーソル位置≦22行）。

      一覧の明細は画面の3行目から22行目なので、
      明細の1行目＝3行、20行目＝22行。
    """
    n = _su(gyoban)
    ue, shita = B11310_CURSOR
    if n < ue or n > shita:
        return None, [('カーソル位置', 'ERR003', '3行〜22行の外です')]
    i = n - ue
    if i >= len(ichiran['gyo']):
        return None, [('カーソル位置', 'ERR003', 'その行の製番が空白です')]
    return ichiran['gyo'][i], []


def B11310_shousai(con, seiban):
    """詳細画面＝物件検索ファイルの1件。"""
    Q = cimdb.Q
    if not _mo(seiban):
        return None
    r = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ?'
                 % (Q(B11310_KENSAKU), Q('SEIBAN')), (_mo(seiban),))
    if not r:
        return None
    siyo = _b11310_siyo_hyo(con)
    tori = _b11310_tori_hyo(con)
    sos = _e49_soshiki(con)
    sedi = meisho_hiku(con, B11310_NAM_SEDI)
    bsy, kkr = _mo(r['BSYOCD']), _mo(r['KKRICD'])
    jk = _mo(r['JYOKBN'])
    return {
        'seiban': _mo(r['SEIBAN']), 'seiban_h': _seiban_hyouji(r['SEIBAN']),
        'kenmei': _mo(r['KENMEI']),
        'siyou1': _mo(r['SIYOU1']), 'siyo1na': siyo.get(_mo(r['SIYOU1']), ''),
        'siyou2': _mo(r['SIYOU2']), 'siyo2na': siyo.get(_mo(r['SIYOU2']), ''),
        'nintei': 'あり' if _mo(r['NINTEI']) == B11310_NINTEI_ARI else 'なし',
        'bsyocd': bsy, 'kkricd': kkr,
        'bsynam': sos.get((bsy, kkr), ('', ''))[0],
        'tannam': sos.get((bsy, kkr), ('', ''))[1],
        'sedicd': _mo(r['SEDICD']),
        'sedina': _meisho_atari(sedi, _mo(r['SEDICD'])),
        'sesycd': _mo(r['SESYCD']), 'sesyna': tori.get(_mo(r['SESYCD']), ''),
        'skeicd': _mo(r['SKEICD']), 'skeina': tori.get(_mo(r['SKEICD']), ''),
        'kengcd': _mo(r['KENGCD']), 'kengna': tori.get(_mo(r['KENGCD']), ''),
        'jcyucd': _mo(r['JCYUCD']), 'jcyuna': tori.get(_mo(r['JCYUCD']), ''),
        'dengcd': _mo(r['DENGCD']), 'dengna': tori.get(_mo(r['DENGCD']), ''),
        'jyokbn': jk, 'jyokna': B11310_JYOKBN.get(jk, ''),
        'jyohzk': _su(r['JYOHZK']), 'mituno': _mo(r['MITUNO']),
        'okurim': _mo(r['OKURIM']), 'okrad1': _mo(r['OKRAD1']),
        'okrad2': _mo(r['OKRAD2']), 'okrtel': _mo(r['OKRTEL']),
        'jyotei': _su(r['JYOTEI']), 'jritu': r['JRITU'],
        'urikin': _su(r['URIKIN'])}


def B11310_rei(con, kazu=6):
    """画面の練習用に、受注（状態区分1）の物件をいくつか。"""
    Q = cimdb.Q
    sql = ("SELECT %s AS sb, %s AS ke FROM %s WHERE TRIM(%s) = '1'"
           ' ORDER BY %s DESC'
           % (Q('SEIBAN'), Q('KENMEI'), Q(B11310_KENSAKU), Q('JYOKBN'),
              Q('SEIBAN')))
    return [{'seiban': _mo(r['sb']), 'kenmei': _mo(r['ke'])}
            for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu))]


def B11310_gamen(con, ire=None, kyou=None):
    """物件検索（一覧・詳細）の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    joken = dict((k, ire.get(k)) for k in
                 ('seiban', 'kenmei', 'jcyucd', 'siyou1', 'siyou2',
                  'jyokbn'))
    zenbu = B11310_kensaku(con, joken)
    ichi = B11310_ichiran(con, joken, ire.get('page') or 1, zenbu)
    d = {'ire': ire, 'kyou': hi, 'msg': B11310_MSG, 'err': B11310_ERR,
         'gyo': B11310_GYO, 'cursor': B11310_CURSOR,
         'chuki': B11310_DPS_CHUKI, 'rei': B11310_rei(con),
         'siyo_hyo': _b11310_siyo_hyo(con),
         'jyokbn_hyo': B11310_JYOKBN,
         'ichiran': ichi, 'joken': joken}
    #   実行キー（カーソル位置）→ 詳細画面
    d['shousai'], d['cursor_err'] = None, []
    if _mo(ire.get('gyoban')):
        eranda, a = B11310_cursor(ichi, ire.get('gyoban'))
        d['cursor_err'] = a
        if eranda:
            d['shousai'] = B11310_shousai(con, eranda['seiban'])
    elif _mo(ire.get('shousai')):
        d['shousai'] = B11310_shousai(con, ire.get('shousai'))
    return d


# ================================================================
#  C10010KO  工程進捗照会 … 工程335
# ================================================================
#   冊子8ページ（C1SS11 概要／C1PS13 処理定義／B2UI11 画面遷移図／
#   B2UI11 画面レイアウト（一覧 Ｃ１００１０Ｄ１・詳細 Ｃ１００１０Ｄ２）／
#   C1PS14 画面項目仕様（一覧1ページ・詳細2ページ））
#   ＋ＣＬ原文 ＣＣ１Ｚ００１０．ＣＬ。
#
#   ■ 何をする画面か（C1SS11 処理概要）
#     1. ヘッド部で製番・項目を入力し、**作業指示・実績日を一覧で照会**する。
#     2. ヘッド部又はボディ部より**項目の詳細情報表示画面**に推移する。
#     3. 一覧・詳細画面で照会する作業と画面上の見出しは、
#        **工程進捗照会コントロールを自プロフィール名で参照し決定する**。
#     4. ヘッド部の製番に ＳＥＴＵＰ１／２／３ を入れるとカスタマイズ画面
#        （Ｃ１００１１ＫＯ／Ｃ１００１２ＫＯ）を呼び出す。
#        ※ その2本は冊子が無いので、試作では**呼び出すところまで**（村上様へのご確認）。
#
#   ■ 工程進捗照会コントロール ＣＣＴＬＭＰ（この画面の肝）
#     キーは ①自プロフィール名（ＣＬより受け取る＝端末ごと）
#            ②コントロール区分（**1:一覧見出／2:設計見出／3:生産見出**）
#     「インバリッドの時はプロフィールに空白をセットして参照する。
#       プロフィール空白のレコードは**汎用レコード**であり、端末で見出を
#       設定していない場合に参照するレコードである。」
#     実データは34本（区分1が23・区分2が9・区分3が2）で、
#     **プロフィール空白の汎用レコードが区分1・2・3 とも1本ずつ**ある。
#
#   ■ 一覧画面（Ｃ１００１０Ｄ１）
#     ・製番は必須（ＥＲＲ：製番は省略できません／受注（鑑）に無ければ
#       「製番が存在しません 再入力して下さい」）。
#     ・項目を入れたら受注（項目）の製番＋項目を、入れなければ製番を存在チェック。
#     ・見出×11 ＝ コントロール（区分1）の作業名称。
#     ・完了予定日／完了実績日×11 ＝ 作業実績ファイルを
#       （キー1:製番、2:受注項目、3:作業コード）で引き、
#       **完了実績日が零なら完了予定日**を見る。
#       表示色は **完了実績日⇒白（＝実績）／完了予定日⇒青（＝指示）**、
#       年月日を**月／日に二桁編集**。
#     ・先出納期＝受注（項目）のＢＯＸ納期・ＣＨ納期・ダクト納期の**最早納期**（月日）。
#       完成品納期も月日。
#
#   ■ 詳細画面（Ｃ１００１０Ｄ２）設計／生産の2モード
#     ・標準工数＝原価項目ファイル（キー 製番・受注項目）の
#       **設計＝社内合計工数(1)／生産＝社内組立工数(1)**。
#     ・実績工数＝**設計＝社内合計工数(3)+(4)+社外合計工数(3)+(4)**、
#                 **生産＝社内組立工数(3)+(4)+社外組立工数(3)+(4)**。
#     ・作業工程は**コントロール区分2（設計）／区分3（生産）**の作業コード。
#       各工程に 指示変更回数ＯＲ保留月／実績変更回数ＯＲ保留日／
#       着手指示日／完了指示日／着手実績日／完了実績日。
#       生産側の保留は「保留フラグが1の時→赤、2の時→黄」で表示する。
C10010_CONTROL = 'CCTLMP'       # 工程進捗照会コントロール ＣＣＴＬＭＬ１
C10010_KAMI = 'AJUGFP'          # 受注ファイル鑑
C10010_KOMOKU = 'AJUKFP'        # 受注ファイル項目
C10010_JISSEKI = 'CJISFP'       # 作業実績ファイル
C10010_GENKA = 'AGEKFP'         # 原価項目ファイル
C10010_SIYMAS = 'ASIYMP'        # 仕様マスタ
C10010_SOSMAS = 'ASOSMP'        # 組織マスタ
C10010_ICHIRAN_KU = 1           # コントロール区分 1＝一覧見出
C10010_SEKKEI_KU = 2            # 　〃　　　　　　 2＝設計見出
C10010_SEISAN_KU = 3            # 　〃　　　　　　 3＝生産見出
C10010_ICHIRAN_GYO = 11         # 一覧の作業は11
C10010_SHOUSAI_GYO = 26         # 詳細の作業工程は 13×2
C10010_SETUP = {
    'SETUP1': ('一覧照会カスタマイズ', 'C10011KO'),
    'SETUP2': ('設計詳細カスタマイズ', 'C10012KO'),
    'SETUP3': ('生産詳細カスタマイズ', 'C10012KO'),
}
C10010_SETUP_CHUKI = (
    'ヘッドの製番に ＳＥＴＵＰ１／２／３ を入れると見出のカスタマイズ画面'
    '（Ｃ１００１１ＫＯ／Ｃ１００１２ＫＯ）を呼び出します。その2本は冊子が'
    '手元に無いので、試作では**呼び出すところまで**にしてあります。'
)
C10010_ERR = {
    'ERR001': '製番は省略できません',
    'ERR002': '製番が存在しません 再入力して下さい',
    'ERR003': '項目が存在しません 再入力して下さい',
}
C10010_SHIKI = {'jisseki': '白（実績）', 'shiji': '青（指示）'}


def _c10010_tsuki_hi(v):
    """年月日を 月／日 に二桁編集（画面項目仕様 14・15・16）。"""
    n = _su(v)
    if not n:
        return ''
    s = str(n).zfill(8)
    return '%s/%s' % (s[4:6], s[6:8])


def C10010_control(con, wsid, ctlku):
    """工程進捗照会コントロールを（自プロフィール名, 区分）で引く。

      インバリッドの時はプロフィールに空白をセットして参照する
      （＝端末で見出を設定していない場合の汎用レコード）。
    """
    Q = cimdb.Q
    sql = ('SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
           % (Q(C10010_CONTROL), Q('WSID'), Q('CTLKU')))
    r = cimdb.q1(con, sql, (_mo(wsid), _su(ctlku)))
    hanyou = False
    if not r:
        r = cimdb.q1(con, sql, ('', _su(ctlku)))
        hanyou = True
    if not r:
        return {'aru': False, 'hanyou': False, 'wsid': _mo(wsid),
                'ctlku': _su(ctlku), 'sagyo': []}
    sagyo = []
    for i in range(1, 31):
        cd = _mo(r['WORKCD_%d' % i])
        na = _mo(r['WORKNM_%d' % i])
        if not (cd or na):
            continue
        sagyo.append({'cd': cd, 'na': na})
    return {'aru': True, 'hanyou': hanyou, 'wsid': _mo(r['WSID']),
            'ctlku': _su(r['CTLKU']), 'sagyo': sagyo}


def C10010_jisseki_hyo(con, seiban):
    """作業実績ファイルを**製番で1回だけ読んで**（項目, 作業コード）の辞書にする。

      1件ずつ引くと 817,223件のファイルを何十回も走査して画面が1分以上かかる。
      製番は char(06) でぴったり6桁なので TRIM を使わずに索引
      （ＩＸ＿ＣＪＩＳＦＰ＿３：製番＋項目＋作業コード）に乗せる。
    """
    Q = cimdb.Q
    d = {}
    if not _mo(seiban):
        return d
    for r in cimdb.q(con, 'SELECT * FROM %s WHERE %s = ?'
                     % (Q(C10010_JISSEKI), Q('SEIBAN')), (_mo(seiban),)):
        d[(_su(r['KOMOKU']), _mo(r['WORKCD']))] = r
    return d


def C10010_jisseki(con, seiban, komoku, workcd):
    """作業実績ファイルを（製番・受注項目・作業コード）で1本。"""
    Q = cimdb.Q
    if not (_mo(seiban) and _mo(workcd)):
        return None
    return cimdb.q1(con, 'SELECT * FROM %s'
                    ' WHERE TRIM(%s) = ? AND %s = ? AND TRIM(%s) = ?'
                    % (Q(C10010_JISSEKI), Q('SEIBAN'), Q('KOMOKU'),
                       Q('WORKCD')), (_mo(seiban), _su(komoku), _mo(workcd)))


def C10010_shiraberu(con, ire):
    """ヘッド部の入力チェック（製番・項目）。"""
    Q = cimdb.Q
    ire = dict(ire or {})
    a = []
    seiban = _mo(ire.get('seiban'))
    komoku = _mo(ire.get('komoku'))
    setup = C10010_SETUP.get(seiban.upper())
    if setup:
        return {'ayamari': [], 'setup': setup, 'seiban': seiban,
                'komoku': komoku, 'kami': None}
    if not seiban:
        a.append(('製番', 'ERR001', ''))
        return {'ayamari': a, 'setup': None, 'seiban': seiban,
                'komoku': komoku, 'kami': None}
    kami = E20030_kami(con, seiban)
    if not kami:
        a.append(('製番', 'ERR002', ''))
        return {'ayamari': a, 'setup': None, 'seiban': seiban,
                'komoku': komoku, 'kami': None}
    if komoku:
        if not cimdb.q1(con, 'SELECT %s AS k FROM %s'
                        ' WHERE TRIM(%s) = ? AND %s = ?'
                        % (Q('JYUKOU'), Q(C10010_KOMOKU), Q('SEIBAN'),
                           Q('JYUKOU')), (seiban, _su(komoku))):
            a.append(('項目', 'ERR003', ''))
    return {'ayamari': a, 'setup': None, 'seiban': seiban,
            'komoku': komoku, 'kami': kami}


def C10010_ichiran(con, seiban, komoku='', wsid=''):
    """一覧画面（Ｃ１００１０Ｄ１）。項目省略時は先頭から。"""
    Q = cimdb.Q
    ctl = C10010_control(con, wsid, C10010_ICHIRAN_KU)
    midashi = ctl['sagyo'][:C10010_ICHIRAN_GYO]
    kami = E20030_kami(con, seiban)
    siyo = _b11310_siyo_hyo(con)
    sos = _e49_soshiki(con)
    atama = {}
    if kami:
        s1, s2 = _mo(kami['SIYOU1']), _mo(kami['SIYOU2'])
        #   仕様1が設定されておらず、仕様2が設定されている場合は仕様2を仕様1に表示
        if not s1 and s2:
            s1, s2 = s2, ''
        bsy, kkr = _mo(kami['BSYOCD']), _mo(kami['KKRICD'])
        tan = sos.get((bsy, kkr))
        atama = {
            'seiban': _mo(kami['SEIBAN']),
            'kenmei': _mo(kami['KENMEI']),
            'siyou1': s1, 'siyou2': s2,
            'siyo1na': siyo.get(s1, '？？？？？') if s1 else '',
            'siyo2na': siyo.get(s2, '？？？？？') if s2 else '',
            'siyo_midashi': '仕様' if (s1 or s2) else '',
            'tan_midashi': '担当者' if (bsy or kkr) else '',
            #   担当者名係名漢字。空白なら部署名漢字。無ければ ？×10
            'tannam': (tan[1] or tan[0]) if tan else '？？？？？？？？？？',
            'lastnk': _su(kami['LASTNK']),
            'lastnk_midashi': '最終納期' if _su(kami['LASTNK']) else ''}
    #   明細＝受注（項目）。項目を入れたらそこから、省略なら先頭から。
    doko = [('TRIM(%s) = ?' % Q('SEIBAN'), _mo(seiban))]
    if _mo(komoku):
        doko.append(('%s >= ?' % Q('JYUKOU'), _su(komoku)))
    sql = ('SELECT * FROM %s WHERE %s ORDER BY %s'
           % (Q(C10010_KOMOKU), ' AND '.join(x for x, _v in doko),
              Q('JYUKOU')))
    gyo = []
    jhyo = C10010_jisseki_hyo(con, seiban)
    for r in cimdb.q(con, sql, tuple(v for _x, v in doko)):
        hi = []
        for m in midashi:
            j = jhyo.get((_su(r['JYUKOU']), m['cd']))
            if not j:
                hi.append({'hi': '', 'shiki': ''})
                continue
            #   完了実績日が零の場合、完了予定日を参照する
            if _su(j['KJSKBI']):
                hi.append({'hi': _c10010_tsuki_hi(j['KJSKBI']),
                           'shiki': 'jisseki'})
            else:
                hi.append({'hi': _c10010_tsuki_hi(j['KYOTEI']),
                           'shiki': 'shiji'})
        gyo.append({
            'komoku': _su(r['JYUKOU']), 'seimei': _mo(r['SEIMEI']),
            'hi': hi,
            'sakide': _c10010_tsuki_hi(E20190_unit_nouki(r)),
            'kannok': _c10010_tsuki_hi(r['KANNOK'])})
    return {'ctl': ctl, 'midashi': midashi, 'atama': atama, 'gyo': gyo,
            'kazu': len(gyo), 'shiki': C10010_SHIKI}


def _c10010_kosu(r, na, i):
    """原価項目ファイルの工数（添字つき）。"""
    return _kosu(r['%s_%d' % (na, i)]) if r else decimal.Decimal(0)


def C10010_shousai(con, seiban, komoku, mode='2', wsid=''):
    """詳細画面（Ｃ１００１０Ｄ２）。mode 2＝設計工程照会／3＝生産工程照会。"""
    Q = cimdb.Q
    ku = C10010_SEISAN_KU if _mo(mode) == '3' else C10010_SEKKEI_KU
    ctl = C10010_control(con, wsid, ku)
    kom = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                   % (Q(C10010_KOMOKU), Q('SEIBAN'), Q('JYUKOU')),
                   (_mo(seiban), _su(komoku)))
    if not kom:
        return None
    #   原価項目ファイルのキーは 製番＋**項目**（ＫＯＭＯＫＵ）
    gen = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                   % (Q(C10010_GENKA), Q('SEIBAN'), Q('KOMOKU')),
                   (_mo(seiban), _su(komoku)))
    if ku == C10010_SEISAN_KU:
        hyojun = _c10010_kosu(gen, 'IKMIKO', 1)
        jisseki = (_c10010_kosu(gen, 'IKMIKO', 3)
                   + _c10010_kosu(gen, 'IKMIKO', 4)
                   + _c10010_kosu(gen, 'OKMIKO', 3)
                   + _c10010_kosu(gen, 'OKMIKO', 4))
    else:
        hyojun = _c10010_kosu(gen, 'IGSEKO', 1)
        jisseki = (_c10010_kosu(gen, 'IGSEKO', 3)
                   + _c10010_kosu(gen, 'IGSEKO', 4)
                   + _c10010_kosu(gen, 'OGSEKO', 3)
                   + _c10010_kosu(gen, 'OGSEKO', 4))
    kotei = []
    jhyo = C10010_jisseki_hyo(con, seiban)
    for m in ctl['sagyo'][:C10010_SHOUSAI_GYO]:
        j = jhyo.get((_su(komoku), m['cd']))
        if ku == C10010_SEISAN_KU:
            #   生産は「保留月／保留日」。保留フラグ1→赤、2→黄
            hoyd = str(_su(j['HOYMD'])).zfill(8) if j else ''
            ue = hoyd[4:6] if hoyd and _su(hoyd) else ''
            shita = hoyd[6:8] if hoyd and _su(hoyd) else ''
            flg = _mo(j['HOFLG']) if j else ''
            iro = {'1': '赤', '2': '黄'}.get(flg, '')
        else:
            ue = str(_su(j['SIJIHE'])) if j else ''
            shita = str(_su(j['JISEHE'])) if j else ''
            iro = ''
        kotei.append({
            'cd': m['cd'], 'na': m['na'], 'aru': bool(j),
            'ue': ue, 'shita': shita, 'iro': iro,
            'tyotei': _c10010_tsuki_hi(j['TYOTEI']) if j else '',
            'kyotei': _c10010_tsuki_hi(j['KYOTEI']) if j else '',
            'tjskbi': _c10010_tsuki_hi(j['TJSKBI']) if j else '',
            'kjskbi': _c10010_tsuki_hi(j['KJSKBI']) if j else ''})
    naisu = (_mo(kom['NAISU1']) + str(_su(kom['NAISU2'])
                                      if _su(kom['NAISU2']) else ''))
    return {
        'mode': '生産' if ku == C10010_SEISAN_KU else '設計',
        'ctl': ctl, 'seiban': _mo(seiban),
        'seiban_h': _seiban_hyouji(seiban), 'komoku': _su(komoku),
        'seimei': _mo(kom['SEIMEI']), 'suryo': _su(kom['SURYO']),
        'kingaku': _su(kom['JYOTEI']), 'naisu': naisu,
        'kosu_midashi': '生産工数' if ku == C10010_SEISAN_KU else '設計工数',
        'hyojun': hyojun, 'jisseki': jisseki,
        'seijtd': _su(kom['SEIJTD']), 'szuday': _su(kom['SZUDAY']),
        'seiday': _su(kom['SEIDAY']), 'uriday': _su(kom['URIDAY']),
        'kannok': _su(kom['KANNOK']), 'boxnok': _su(kom['BOXNOK']),
        'chnoki': _su(kom['CHNOKI']), 'dctnok': _su(kom['DCTNOK']),
        'triday': _c10010_tsuki_hi(kom['TRIDAY']),
        'naimen': _mo(kom['NAIMEN']), 'gaimen': _mo(kom['GAIMEN']),
        'tobura': _mo(kom['TOBURA']), 'sonota': _mo(kom['SONOTA']),
        'makatu': _su(kom['MAKATU']), 'kotei': kotei}


def C10010_rei(con, kazu=6):
    """画面の練習用に、作業実績のある製番をいくつか。"""
    Q = cimdb.Q
    sql = ('SELECT %s AS sb, %s AS ke FROM %s'
           " WHERE TRIM(%s) = '' AND %s <> 0 ORDER BY %s DESC"
           % (Q('SEIBAN'), Q('KENMEI'), Q(C10010_KAMI), Q('DELFLG'),
              Q('GOKE'), Q('SEIBAN')))
    return [{'seiban': _mo(r['sb']), 'kenmei': _mo(r['ke'])}
            for r in cimdb.q(con, cimdb.kagiri_sql(sql, kazu))]


def C10010_gamen(con, ire=None, kyou=None):
    """工程進捗照会の画面1枚ぶん。"""
    ire = dict(ire or {})
    hi, _ji = _nichiji(kyou)
    wsid = _mo(ire.get('wsid'))
    d = {'ire': ire, 'kyou': hi, 'err': C10010_ERR, 'rei': C10010_rei(con),
         'wsid': wsid, 'setup_hyo': C10010_SETUP,
         'setup_chuki': C10010_SETUP_CHUKI,
         'profile': [_mo(r['w']) for r in cimdb.q(
             con, 'SELECT DISTINCT %s AS w FROM %s ORDER BY %s'
             % (cimdb.Q('WSID'), cimdb.Q(C10010_CONTROL),
                cimdb.Q('WSID')))]}
    sh = C10010_shiraberu(con, ire)
    d['shirabe'] = sh
    d['ichiran'], d['shousai'] = None, None
    if sh['setup'] or sh['ayamari']:
        return d
    if sh['kami']:
        d['ichiran'] = C10010_ichiran(con, sh['seiban'], sh['komoku'], wsid)
        if _mo(ire.get('mode')) and _mo(ire.get('skomoku')):
            d['shousai'] = C10010_shousai(con, sh['seiban'],
                                          ire.get('skomoku'),
                                          ire.get('mode'), wsid)
    return d
