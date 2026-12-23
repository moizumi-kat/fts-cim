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
