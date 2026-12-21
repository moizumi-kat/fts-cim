# -*- coding: utf-8 -*-
"""在庫（倉庫にあるもの）＝ 在庫マスタ ＦＺＩＫＭＰ。

茂泉様ご指示（2026-12-21）「先ずは出来るところまで画面を作って下さい」

■ 中身（2026-12-21 実測）
  1,990件・部品コード 716種類。**製番は全件ブランク**＝製番に紐づかない
  共通在庫のファイル。営業所コードも全件ブランク。
  数量と単価が3組ある：
      在庫数量 ＋ 在庫部品単価   … いまの数
      締在庫数 ＋ 締部品単価     … 締めたときの数
      棚卸在庫数 ＋ 棚卸部品単価 … 棚卸の数
  実測すると **棚卸＝締（違う行 0件）**。Ｆ２０１１１ＰＢ が締の値を
  そのまま棚卸へ写しているのと合う。いまの在庫と締が違う行は 339件。

■ ★ 「在庫金額」は現行プログラムが出していない
  手元の原文で **在庫数量×在庫部品単価 を金額にしている本は無い**
  （全 .COB を検索。棚卸表 Ｆ２０１５０ＰＰ は単価を列として刷るだけ）。
  そこでこの画面では
      ・数量と単価は**そのまま**出す（現行と同じ）
      ・掛けた値は出すが、**「掛けてみた値」とはっきり書く**
  単位の取り方（1本あたりか、100本あたりか等）は確かめていないので、
  **会社の在庫金額として扱わない**。

■ 言い切らないこと
  在庫数量がマイナスの行が 24件ある（いちばん古い更新は2011年）。
  払い出しが先に立ったのか、入力の誤りかは分からないので
  「マイナスになっている」とだけ出す。
"""
from . import db as cimdb
from . import repo

Q = cimdb.Q

# 掛けた値（在庫数量 × 在庫部品単価）
_KAKE = '%s * %s' % (Q('ZIKSUR'), Q('BHNTNK'))


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else {}


def _i(v):
    return int(v or 0)


def _f(v):
    return round(float(v or 0), 2)


def _torinm(con):
    na = {}
    for x in _q(con, 'SELECT %s AS C, %s AS N FROM ATORMP'
                % (Q('TORICD'), Q('TORNAS'))):
        na[(x['C'] or '').strip()] = (x['N'] or '').replace('\u3000',
                                                            ' ').strip()
    return na


def ichiran(kagiri=50):
    con = cimdb.connect()
    try:
        d = {'kagiri': kagiri}
        a = _q1(con, 'SELECT COUNT(*) AS KEN, COUNT(DISTINCT %s) AS BUHIN,'
                ' SUM(%s) AS KAKE, SUM(%s * %s) AS SIME,'
                ' SUM(%s * %s) AS TANA,'
                ' SUM(CASE WHEN %s < 0 THEN 1 ELSE 0 END) AS MAINASU,'
                ' SUM(CASE WHEN %s <> %s THEN 1 ELSE 0 END) AS SIMECHIGAI,'
                ' SUM(CASE WHEN %s <> %s OR %s <> %s THEN 1 ELSE 0 END)'
                ' AS TANACHIGAI FROM FZIKMP'
                % (Q('BUHNCD'), _KAKE, Q('SZAISU'), Q('SBUTAN'),
                   Q('TZAISU'), Q('TBUTAN'), Q('ZIKSUR'),
                   Q('ZIKSUR'), Q('SZAISU'),
                   Q('TZAISU'), Q('SZAISU'), Q('TBUTAN'), Q('SBUTAN')))
        d['kei'] = {'ken': _i(a.get('KEN')), 'buhin': _i(a.get('BUHIN')),
                    'kake': _i(a.get('KAKE')), 'sime': _i(a.get('SIME')),
                    'tana': _i(a.get('TANA')),
                    'mainasu': _i(a.get('MAINASU')),
                    'sime_chigai': _i(a.get('SIMECHIGAI')),
                    'tana_chigai': _i(a.get('TANACHIGAI'))}
        # 製番・営業所が本当に全件ブランクか、毎回数え直す
        b = _q1(con, "SELECT SUM(CASE WHEN %s <> '      ' THEN 1 ELSE 0 END)"
                " AS SEIBAN, SUM(CASE WHEN %s <> '  ' THEN 1 ELSE 0 END)"
                ' AS EIGYO FROM FZIKMP' % (Q('SEIBAN'), Q('EIGYCD')))
        d['kei']['seiban_ari'] = _i(b.get('SEIBAN'))
        d['kei']['eigyo_ari'] = _i(b.get('EIGYO'))

        # 品名ごと
        d['hinmei'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS H, COUNT(*) AS KEN, SUM(%s) AS SU, SUM(%s) AS KAKE'
            ' FROM FZIKMP GROUP BY %s ORDER BY SUM(%s) DESC'
            % (Q('HINMEI'), Q('ZIKSUR'), _KAKE, Q('HINMEI'), _KAKE), 30))
        for r in d['hinmei']:
            r['h'] = (r['H'] or '').strip() or '（品名なし）'
            r['ken'] = _i(r['KEN'])
            r['su'] = _f(r['SU'])
            r['kake'] = _i(r['KAKE'])

        # 仕入先ごと
        na = _torinm(con)
        d['shiire'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS C, COUNT(*) AS KEN, SUM(%s) AS KAKE FROM FZIKMP'
            ' GROUP BY %s ORDER BY SUM(%s) DESC'
            % (Q('SIRECD'), _KAKE, Q('SIRECD'), _KAKE), 25))
        for r in d['shiire']:
            cd = (r['C'] or '').strip()
            r['cd'] = cd
            r['nm'] = na.get(cd, '')
            r['ken'] = _i(r['KEN'])
            r['kake'] = _i(r['KAKE'])

        # 明細（掛けた値の大きい順）
        d['gyo'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS BUHNCD, %s AS HINMEI, %s AS SEIKAT, %s AS ZIKSUR,'
            ' %s AS BHNTNK, %s AS SZAISU, %s AS SBUTAN, %s AS SIRECD,'
            ' %s AS UPDDAY, %s AS KAKE FROM FZIKMP ORDER BY %s DESC'
            % (Q('BUHNCD'), Q('HINMEI'), Q('SEIKAT'), Q('ZIKSUR'),
               Q('BHNTNK'), Q('SZAISU'), Q('SBUTAN'), Q('SIRECD'),
               Q('UPDDAY'), _KAKE, _KAKE), kagiri))
        for r in d['gyo']:
            _kazari(r, na)

        # マイナス在庫
        d['mainasu'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS BUHNCD, %s AS HINMEI, %s AS SEIKAT, %s AS ZIKSUR,'
            ' %s AS BHNTNK, %s AS SZAISU, %s AS SBUTAN, %s AS SIRECD,'
            ' %s AS UPDDAY, %s AS KAKE FROM FZIKMP WHERE %s < 0'
            ' ORDER BY %s'
            % (Q('BUHNCD'), Q('HINMEI'), Q('SEIKAT'), Q('ZIKSUR'),
               Q('BHNTNK'), Q('SZAISU'), Q('SBUTAN'), Q('SIRECD'),
               Q('UPDDAY'), _KAKE, Q('ZIKSUR'), Q('ZIKSUR')), 40))
        for r in d['mainasu']:
            _kazari(r, na)
        return d
    finally:
        con.close()


def _kazari(r, na):
    r['buhncd'] = (r.get('BUHNCD') or '').strip()
    r['hinmei'] = (r.get('HINMEI') or '').strip()
    r['seikat'] = (r.get('SEIKAT') or '').strip()
    r['su'] = _f(r.get('ZIKSUR'))
    r['tanka'] = _f(r.get('BHNTNK'))
    r['sime_su'] = _f(r.get('SZAISU'))
    r['sime_tanka'] = _f(r.get('SBUTAN'))
    r['shiire'] = na.get((r.get('SIRECD') or '').strip(), '')
    r['koshin'] = repo.dt(r.get('UPDDAY'))
    r['kake'] = _i(r.get('KAKE'))
    return r
