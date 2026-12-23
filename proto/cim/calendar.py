# -*- coding: utf-8 -*-
"""カレンダーマスタ（ＣＡＳＥＴ仕様書から起こした分）。

 ■ どの2本か
   M20040KB  カレンダマスタ作成・削除（工程370）… バッチ。1年分を作る／消す
   M20050KO  カレンダマスタメンテ  （工程371）… 画面。月ごとに稼働フラグを直す

   どちらも**ＣＯＢＯＬ の原文が無い**（ＣＡＳＥＴ）。
   村上様のご回答（2026-11-28）「上記は全て以前に提供したCASET仕様書を
   もとに作成してください。」に従い、仕様書（1冊のＰＤＦ）から起こした。

 ■ 仕様書のどこに書いてあるか
   M20040KB  C1SS11 プログラム概要定義 … 受取パラメタ 処理年度4桁／処理区分 1:作成 2:削除
             C1PS13 プログラム処理定義 1/2 … 作成の手順①〜⑤
             C1PS13 プログラム処理定義 2/2 … **曜日計算ＳＵＢ**と**通算日取得ＳＵＢ**の流れ図
             C1PS15 出力項目仕様 … 年・月日・稼働フラグ・旬月／共通仕様（更新日・時間・端末ＩＤ）
   M20050KO  C1PS14 画面項目仕様 … 年月（必須・マスタに存在すること）／稼働フラグ（0,1のみ）
             C1PS18 画面メッセージ定義 … 0010/0020/0030/0510/0530/0540
             B2UI16 画面遷移図 … 年月入力 →(ENT)→ 稼動フラグ入力 →(ENT)→ ダミー入力 →(ENT)→ 年月入力
                                 ＰＦ１０で終了、ＰＦ５で1つ戻る
             画面レイアウト M20050D1 … 日月火水木金土の7列、下に稼働フラグ（1:休日 0:稼働）

 ■ 仕様書のかすれを**実データで決めた**（2026-12-23・ここが肝）
   曜日計算ＳＵＢの「月<3のとき ワーク月 ← 月 ＋ ?」が、紙の傷みで1桁目しか読めない。
   そこで **カレンダマスタの実データ 12,418件（2005〜2038年）で総当たり**した：

       ワーク月＝月＋ 1 → 10,404/12,418 一致（1〜2月が全部ずれる）
       ワーク月＝月＋10 → **12,418/12,418 一致** ★
       ワーク月＝月＋11 → 10,404/12,418
       ワーク月＝月＋12 → 10,404/12,418

   ＝ **月＋10** が正。3月を1とする並べ替え（1月→11、2月→12）と同じになる。
   注2の「余り＋1」は ＣＯＢＯＬ の表が1から始まるためで、
   こちらの 0 から始まる表では**余りをそのまま**使う（これも12,418件で確認）。

 ■ ほかも実データで裏を取った（いずれも 12,418/12,418 一致）
   ・曜日コード 0=日 1=月 2=火 3=水 4=木 5=金 6=土（仕様書の表と同じ）
   ・**稼働通算日 ＝ 稼働フラグが 0 の日だけを数えた通し番号**
     （年をまたいで続く。日付の通し番号ではない）
   ・旬月・旬 ＝ 1〜10日→(その月, 2)／11〜20日→(その月, 3)／21日〜→(翌月, 1)

 ■ 気づいたこと（村上様へご確認したい）
   仕様書の作成処理は「休日は**日曜日のみ**設定」と書いてあるが、実データでは
   土曜 717日・月曜 188日なども休日になっている（＝あとから画面で直したもの）。
   そのうえで**稼働通算日は今の稼働フラグで数え直すとぴたり合う**。
   画面（M20050KO）の出力項目仕様には稼働フラグと共通項目しか書いていないので、
   フラグを直したときに通算日を数え直しているのかどうかは仕様書から読み取れない。
   ここでは**仕様書のとおり**、作成でだけ通算日を振り、画面では振り直さない。
"""
import datetime

from . import db as cimdb

HYO = 'CCALMP'
YOUBI_NA = ('日', '月', '火', '水', '木', '金', '土')
KUBUN = {'1': '作成', '2': '削除'}

# 画面メッセージ定義（C1PS18）
MSG = {
    '0010': '年月日を入力して下さい',
    '0020': '項目を入力又は修正して下さい',
    '0030': '内容を確認して下さい',
    '0510': '未入力です',
    '0530': 'カレンダーマスタに存在しません',
    '0540': '稼動フラグにエラーがあります',
}


def youbi(nen, tsuki, hi):
    """曜日計算ＳＵＢ（M20040KB 仕様書 C1PS13 2/2）。0=日 … 6=土。

       月<3 のとき ワーク年←年−1・ワーク月←月＋10、そうでなければ
       ワーク年←年・ワーク月←月−2。
       Ａ ＝ ワーク年 ＋ ワーク年/4 − ワーク年/100 ＋ ワーク年/400
             ＋ (260×ワーク月 − 20)/100 ＋ 日   （いずれも整数で切り捨て）
       曜日 ＝ Ａ を 7 で割った余り。
    """
    nen, tsuki, hi = int(nen), int(tsuki), int(hi)
    if tsuki < 3:
        wn, wt = nen - 1, tsuki + 10
    else:
        wn, wt = nen, tsuki - 2
    a = wn + wn // 4 - wn // 100 + wn // 400 + (260 * wt - 20) // 100 + hi
    return a % 7


def jun(nen, tsuki, hi):
    """旬月・旬（実データ 12,418件で確かめた）。

       1〜10日 → (その月, 2)／11〜20日 → (その月, 3)／21日〜 → (翌月, 1)
       12月21日以降は翌年1月になるので、旬月は 1 に戻る。
    """
    tsuki, hi = int(tsuki), int(hi)
    if hi <= 10:
        return tsuki, 2
    if hi <= 20:
        return tsuki, 3
    t = tsuki + 1
    return (1 if t == 13 else t), 1


def _nichiji(kyou=None):
    t = kyou or datetime.datetime.now()
    return (t.year * 10000 + t.month * 100 + t.day,
            t.hour * 10000 + t.minute * 100 + t.second)


def _su(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


# ================================================================
#  M20040KB カレンダマスタ作成・削除
# ================================================================
def mae_no_tsusan(con, nendo):
    """その年度より前で、いちばん大きい稼働通算日。

       作成は1年ずつ行い、**通算日は年をまたいで続く**（実データで確認）。
    """
    Q = cimdb.Q
    r = cimdb.q1(con, 'SELECT MAX(%s) AS m FROM %s WHERE %s < ?'
                 % (Q('KADOUH'), Q(HYO), Q('NEN')), (int(nendo),))
    return _su(dict(r or {}).get('m'))


def ichinen(nendo, hajime_tsusan=0):
    """1年分のカレンダを組み立てる（まだ書き込まない）。

       仕様書 C1PS13 1/2 の①〜⑤：
         ①通算日取得ＳＵＢから稼働通算日を求める（0:稼動 1:休日＝日曜日のみ）
         ②曜日計算ＳＵＢより曜日を求める
         ③月日設定ＳＵＢより月日を求める
         ④月日より旬月を求める
         ⑤以上の結果よりカレンダマスタを編集する
    """
    nendo = int(nendo)
    tsusan = int(hajime_tsusan)
    out = []
    d = datetime.date(nendo, 1, 1)
    owari = datetime.date(nendo, 12, 31)
    while d <= owari:
        y = youbi(d.year, d.month, d.day)
        kadou = '1' if y == 0 else '0'          # 休日は日曜日のみ（仕様書）
        if kadou == '0':
            tsusan += 1
        jt, jj = jun(d.year, d.month, d.day)
        out.append({'NEN': d.year, 'TSUKI': d.month, 'HIZUKE': d.day,
                    'YOUBI': y, 'KADOUF': kadou, 'KADOUH': tsusan,
                    'JTSUKI': jt, 'JYUN': jj})
        d += datetime.timedelta(days=1)
    return out


def tsukuru(con, nendo, wsid='', kyou=None):
    """処理区分 1（作成）。その年度の1年分を作り直す。

       同じ年度が既にあれば消してから入れる（＝作成し直し）。
       仕様書は「レコード作成または、更新」なので、結果は同じ。
    """
    Q = cimdb.Q
    nendo = int(nendo)
    hi, ji = _nichiji(kyou)
    saki = mae_no_tsusan(con, nendo)
    kesu = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ?'
                    % (Q(HYO), Q('NEN')), (nendo,)).rowcount
    gyo = ichinen(nendo, saki)
    retsu = ['NEN', 'TSUKI', 'HIZUKE', 'YOUBI', 'KADOUF', 'KADOUH',
             'JTSUKI', 'JYUN', 'CRTDAY', 'UPDDAY', 'UPDTIM', 'WSID']
    sql = ('INSERT INTO %s (%s) VALUES (%s)'
           % (Q(HYO), ', '.join(Q(c) for c in retsu),
              ', '.join('?' for _ in retsu)))
    for x in gyo:
        cimdb.ex(con, sql, (x['NEN'], x['TSUKI'], x['HIZUKE'], x['YOUBI'],
                            x['KADOUF'], x['KADOUH'], x['JTSUKI'], x['JYUN'],
                            hi, hi, ji, wsid))
    return {'kubun': '1', 'nendo': nendo, 'tsukutta': len(gyo),
            'keshita': kesu, 'hajime_tsusan': saki}


def kesu(con, nendo):
    """処理区分 2（削除）。受け取った処理年度の全データを消す。"""
    Q = cimdb.Q
    n = cimdb.ex(con, 'DELETE FROM %s WHERE %s = ?'
                 % (Q(HYO), Q('NEN')), (int(nendo),)).rowcount
    return {'kubun': '2', 'nendo': int(nendo), 'keshita': n}


def M20040KB(con, nendo, kubun, wsid='', kyou=None):
    """カレンダマスタ作成・削除（工程370）。

       処理年度 4桁／処理区分 1:作成 2:削除
    """
    k = str(kubun).strip()
    if k not in ('1', '2'):
        raise ValueError('処理区分は 1(作成) か 2(削除) です： %r' % (kubun,))
    try:
        n = int(str(nendo).strip())
    except ValueError:
        raise ValueError('処理年度は4桁の数字です： %r' % (nendo,))
    if not (1000 <= n <= 9999):
        raise ValueError('処理年度は4桁の数字です： %r' % (nendo,))
    return tsukuru(con, n, wsid, kyou) if k == '1' else kesu(con, n)


# ================================================================
#  M20050KO カレンダマスタメンテ
# ================================================================
def aru_toshi(con):
    """マスタにある年の並び（画面の選択肢に使う）。"""
    Q = cimdb.Q
    return [_su(dict(r)['n']) for r in cimdb.q(
        con, 'SELECT DISTINCT %s AS n FROM %s ORDER BY n'
        % (Q('NEN'), Q(HYO)))]


def tsuki_yomu(con, nen, tsuki):
    """1ヶ月ぶんを読む。画面レイアウト（日月火水木金土の7列）の形にして返す。

       返り値 {'gyo': [[{日・稼働フラグ…} or None]×7]×週, 'hi': [...], ...}
    """
    Q = cimdb.Q
    nen, tsuki = int(nen), int(tsuki)
    hi = [dict(r) for r in cimdb.q(
        con, 'SELECT * FROM %s WHERE %s = ? AND %s = ? ORDER BY %s'
        % (Q(HYO), Q('NEN'), Q('TSUKI'), Q('HIZUKE')), (nen, tsuki))]
    if not hi:
        return None
    masu = {_su(x['HIZUKE']): x for x in hi}
    shu, gyo = [], [None] * 7
    for d in sorted(masu):
        x = masu[d]
        y = _su(x['YOUBI'])
        if d > 1 and y == 0:
            shu.append(gyo)
            gyo = [None] * 7
        gyo[y] = {'hi': d, 'kadouf': str(x['KADOUF']).strip(),
                  'kadouh': _su(x['KADOUH']), 'youbi': y,
                  'jtsuki': _su(x['JTSUKI']), 'jyun': _su(x['JYUN'])}
    shu.append(gyo)
    atama = hi[0]
    return {'nen': nen, 'tsuki': tsuki, 'shu': shu, 'kazu': len(hi),
            'kadou': sum(1 for x in hi if str(x['KADOUF']).strip() == '0'),
            'crtday': _su(atama.get('CRTDAY')),
            'updday': _su(atama.get('UPDDAY')),
            'updtim': _su(atama.get('UPDTIM'))}


def tsuki_shiraberu(nen, tsuki, hata):
    """稼働フラグの入力チェック（画面項目仕様 B-1 → メッセージ 0540）。

       hata は {日: '0' or '1'}。0・1 以外が1つでもあれば誤り。
    """
    warui = [d for d, v in (hata or {}).items()
             if str(v).strip() not in ('0', '1')]
    return sorted(warui)


def tsuki_kousin(con, nen, tsuki, hata, wsid='', kyou=None):
    """1ヶ月ぶんの稼働フラグを更新する（出力項目仕様 C1PS15）。

       変えるのは**稼働フラグと共通項目（更新日・更新時間・端末ＩＤ）だけ**。
       仕様書に稼働通算日の振り直しは書かれていないので、触らない。
    """
    Q = cimdb.Q
    nen, tsuki = int(nen), int(tsuki)
    warui = tsuki_shiraberu(nen, tsuki, hata)
    if warui:
        return {'ok': False, 'msg': MSG['0540'], 'warui': warui, 'naoshita': 0}
    hi, ji = _nichiji(kyou)
    n = 0
    for d, v in sorted((hata or {}).items()):
        n += cimdb.ex(
            con, 'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?'
            ' WHERE %s = ? AND %s = ? AND %s = ?'
            % (Q(HYO), Q('KADOUF'), Q('UPDDAY'), Q('UPDTIM'), Q('WSID'),
               Q('NEN'), Q('TSUKI'), Q('HIZUKE')),
            (str(v).strip(), hi, ji, wsid, nen, tsuki, int(d))).rowcount
    return {'ok': True, 'msg': MSG['0030'], 'warui': [], 'naoshita': n}
