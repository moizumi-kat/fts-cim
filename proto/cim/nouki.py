# -*- coding: utf-8 -*-
"""納期の見通し ＝ **売上がまだ立っていない受注**を納期の月で並べる。

茂泉様ご指示（2026-12-20）「他にも作れる画面があればドシドシと作って下さい」

■ ★はじめ見せ方を誤った（2026-12-21・直した）
  ＳＨＯＫＩＳＦ を「いま動いている受注」と書いて、最終納期が今日より
  前のものを「納期が過ぎている」として出した。ところが実測すると
      受注鑑 5,414件 ＝ 売上あり 5,065件／売上なし 349件
      納期が過ぎている 5,241件のうち **5,057件は売上が立っている**
  ＝ ほとんどは**遅れではなく、終わったもの**だった。
  これでは「5,241件も納期が過ぎている」と読めてしまう。
  そこで**売上の有無**で分け、まだ売上の立っていないものを主にする。

■ どの表を使うか（2026-12-20 実測）
  ＳＨＯＫＩＳＦ（製番・部所・担当者・受注先・最終納期・受注予定金額・
  受注率）＝ 5,414件で受注鑑と同数、製番も全件が受注鑑にある。
  売上金額・件名は受注鑑（ＡＪＵＧＦＰ）から引く。

■ 言い切らないこと
  売上が立っていなくて納期が過ぎているものも「**納期が過ぎている**」と
  だけ書く。遅れているのか、締めの処理が済んでいないだけなのかは、
  このデータだけでは分からない。
"""
import datetime

from . import db as cimdb
from . import repo

Q = cimdb.Q


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _kyou():
    t = datetime.date.today()
    return t.year * 10000 + t.month * 100 + t.day


_URI_ARI = 'u.%s > 0' % Q('URIKIN')
_URI_NASHI = '(u.%s IS NULL OR u.%s = 0)' % (Q('URIKIN'), Q('URIKIN'))
_FROM = ('FROM SHOKISF s LEFT JOIN AJUGFP u ON u.%s = s.%s'
         % (Q('SEIBAN'), Q('SEIBAN')))


def tsuki_betsu():
    """売上がまだ立っていない受注を、最終納期の月ごとに。"""
    con = cimdb.connect()
    try:
        kyou = _kyou()
        d = {'kyou_h': '%d年%d月%d日' % (kyou // 10000, kyou // 100 % 100,
                                        kyou % 100)}
        zen = _q(con, 'SELECT COUNT(*) AS KEN, SUM(s.%s) AS GAKU %s'
                 % (Q('JUKING'), _FROM))
        ari = _q(con, 'SELECT COUNT(*) AS KEN, SUM(s.%s) AS GAKU %s WHERE %s'
                 % (Q('JUKING'), _FROM, _URI_ARI))
        d['zen'] = {'ken': int((zen[0]['KEN'] if zen else 0) or 0),
                    'gaku': int((zen[0]['GAKU'] if zen else 0) or 0)}
        d['uriari'] = {'ken': int((ari[0]['KEN'] if ari else 0) or 0),
                       'gaku': int((ari[0]['GAKU'] if ari else 0) or 0)}
        gyo = _q(con,
                 'SELECT s.%s / 100 AS YM, COUNT(*) AS KEN, SUM(s.%s) AS GAKU'
                 ' %s WHERE %s AND s.%s > 19000000'
                 ' GROUP BY s.%s / 100 ORDER BY YM'
                 % (Q('SAINOK'), Q('JUKING'), _FROM, _URI_NASHI,
                    Q('SAINOK'), Q('SAINOK')))
        kym = kyou // 100
        kore, sugi = [], []
        for r in gyo:
            ym = int(r['YM'] or 0)
            r['ym'] = ym
            r['ym_h'] = '%d年%d月' % (ym // 100, ym % 100)
            r['gaku'] = int(r['GAKU'] or 0)
            (kore if ym >= kym else sugi).append(r)
        nashi = _q(con, 'SELECT COUNT(*) AS KEN, SUM(s.%s) AS GAKU %s'
                   ' WHERE %s AND (s.%s IS NULL OR s.%s <= 19000000)'
                   % (Q('JUKING'), _FROM, _URI_NASHI, Q('SAINOK'),
                      Q('SAINOK')))
        d['kore'] = kore
        d['sugi'] = list(reversed(sugi))
        d['kore_kei'] = {'ken': sum(x['KEN'] for x in kore),
                         'gaku': sum(x['gaku'] for x in kore)}
        d['sugi_kei'] = {'ken': sum(x['KEN'] for x in sugi),
                         'gaku': sum(x['gaku'] for x in sugi)}
        d['nashi'] = {'ken': int((nashi[0]['KEN'] if nashi else 0) or 0),
                      'gaku': int((nashi[0]['GAKU'] if nashi else 0) or 0)}
        d['uri_nashi'] = {
            'ken': d['kore_kei']['ken'] + d['sugi_kei']['ken'] + d['nashi']['ken'],
            'gaku': d['kore_kei']['gaku'] + d['sugi_kei']['gaku'] + d['nashi']['gaku'],
        }
        return d
    finally:
        con.close()


def hitotsuki(ym, uri=None, kagiri=400):
    """その月（YYYYMM）に最終納期がある製番の一覧。

       uri … 'nashi' で売上がまだ立っていないものだけ。None なら全部。
    """
    try:
        ym = int(ym)
    except (TypeError, ValueError):
        return None
    con = cimdb.connect()
    try:
        joken = 's.%s / 100 = ?' % Q('SAINOK')
        if uri == 'nashi':
            joken += ' AND ' + _URI_NASHI
        gyo = _q(con, cimdb.kagiri_sql(
            'SELECT s.%s AS SEIBAN, s.%s AS SAINOK, s.%s AS JUKING,'
            ' s.%s AS JURITU, s.%s AS BUSYOC, s.%s AS TANTOU, s.%s AS JYUCOD,'
            ' u.%s AS KENMEI, u.%s AS URIKIN, u.%s AS JYOKBN %s'
            ' WHERE %s ORDER BY s.%s'
            % (Q('SEIBAN'), Q('SAINOK'), Q('JUKING'), Q('JURITU'),
               Q('BUSYOC'), Q('TANTOU'), Q('JYUCOD'), Q('KENMEI'),
               Q('URIKIN'), Q('JYOKBN'), _FROM, joken, Q('SAINOK')),
            kagiri), (ym,))
        zen = _q(con, 'SELECT COUNT(*) AS KEN, SUM(s.%s) AS GAKU %s WHERE %s'
                 % (Q('JUKING'), _FROM, joken), (ym,))
        na = {}
        for r in _q(con, 'SELECT %s AS B, %s AS T, %s AS BN, %s AS TN FROM ASOSMP'
                    % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('TANNAM'))):
            na[((r['B'] or '').strip(), (r['T'] or '').strip())] = (
                (r['BN'] or '').strip(), (r['TN'] or '').strip())
        tori = {}
        for x in _q(con, 'SELECT %s AS C, %s AS N FROM ATORMP'
                    % (Q('TORICD'), Q('TORNAS'))):
            tori[(x['C'] or '').strip()] = (x['N'] or '').strip()
        for d2 in gyo:
            b = (d2.get('BUSYOC') or '').strip()
            t = (d2.get('TANTOU') or '').strip()
            bn, tn = na.get((b, t), ('', ''))
            if not bn:
                bn = next((v[0] for (bb, _x), v in na.items() if bb == b), '')
            d2['seiban_h'] = repo.sb(d2.get('SEIBAN'))
            d2['sainok_h'] = repo.dt(d2.get('SAINOK'))
            d2['busyo_nm'] = bn
            d2['tantou_nm'] = tn
            d2['busyo'] = b
            d2['tantou'] = t
            d2['jcyunm'] = tori.get((d2.get('JYUCOD') or '').strip(), '')
        return {'ym': ym, 'ym_h': '%d年%d月' % (ym // 100, ym % 100),
                'gyo': gyo, 'kagiri': kagiri, 'uri': uri,
                'kei': {'ken': int((zen[0]['KEN'] if zen else 0) or 0),
                        'gaku': int((zen[0]['GAKU'] if zen else 0) or 0)},
                'sugita': ym < _kyou() // 100}
    finally:
        con.close()
