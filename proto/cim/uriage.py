# -*- coding: utf-8 -*-
"""売上（受注と売上）＝ 受注鑑からみた、受注予定と売上の立ち方。

茂泉様ご指示（2026-12-21）「画面はドシドシと進めて下さい」

■ どの表を使うか（2026-12-21 実測）
  **受注鑑 ＡＪＵＧＦＰ 5,414製番**（製番の重複ゼロ）。
      受注予定金額 45,472,789,940 ／ 売上金額 38,209,812,936 ／ 売上あり 5,065製番
  受注先の名前は取引先マスタ（ＡＴＯＲＭＰ）、部所名は組織マスタ（ＡＳＯＳＭＰ）。

■ ★ 入金・回収の画面は作れない（欄が空）
  受注鑑回収用ファイル（ＪＹＵＣＵＧＦＰ 5,375製番）には
  **入金フラグ・入金日**の欄があるが、
      入金フラグ … 5,375件すべて空白
      入金日     … 5,375件すべて 0
  入金情報ファイル（ＮＹＫＩＮＦＰ）は 0件。
  入金情報更新ログ（ＮＹＫＬＦＰ）に 553件あるだけで、中身は
  2020〜2021年ぶんの入金日が「正常」で並び、作成日は全件 2026-09-01
  ＝ 一度きりの一括更新の記録。**日々の回収状況は入っていない。**
  よって「入金・回収」は画面にしない。

■ ★ 回収用ファイルは受注鑑より遅れている
  同じ製番の売上金額をくらべると **89製番で食い違う**（最大 45,122,078）。
  回収用は別のタイミングで作った控えなので、**受注鑑のほうを正**として使う。
  39製番は回収用に無い（売上は合わせて 996,195）。

■ ★ 売上計上ファイルの取り違え（2026-12-21 直した）
  製番カルテで「売上 計上」として読んでいた **ＺＫＥＩＪＯＦＰ は
  「増減実績計上ファイル」**で、売上のファイルではなかった。
  製番 3-21113 で 1,973件・996,635,824 になり、受注鑑の売上
  151,033,824 と桁が合わない。売上計上ファイルは **ＵＫＥＩＪＯＦＰ**
  （8,611件）。製番カルテの見出しを直した。
"""
from . import db as cimdb
from . import repo

Q = cimdb.Q


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else {}


def _i(v):
    return int(v or 0)


def _torinm(con):
    na = {}
    for x in _q(con, 'SELECT %s AS C, %s AS N FROM ATORMP'
                % (Q('TORICD'), Q('TORNAS'))):
        na[(x['C'] or '').strip()] = (x['N'] or '').replace('\u3000',
                                                            ' ').strip()
    return na


def _busyonm(con):
    na = {}
    for x in _q(con, 'SELECT %s AS B, %s AS N FROM ASOSMP WHERE %s = %s'
                % (Q('BSYOCD'), Q('BSYNAM'), Q('TANCD'), "'00'")):
        na[(x['B'] or '').strip()] = (x['N'] or '').replace('\u3000',
                                                            ' ').strip()
    if not na:                      # 係 00 が無い組織なら、部所の代表名を拾う
        for x in _q(con, 'SELECT %s AS B, MIN(%s) AS N FROM ASOSMP GROUP BY %s'
                    % (Q('BSYOCD'), Q('BSYNAM'), Q('BSYOCD'))):
            na[(x['B'] or '').strip()] = (x['N'] or '').replace(
                '\u3000', ' ').strip()
    return na


def ichiran(kagiri=50):
    con = cimdb.connect()
    try:
        d = {'kagiri': kagiri}
        a = _q1(con, 'SELECT COUNT(*) AS KEN, SUM(%s) AS YOTEI,'
                ' SUM(%s) AS URI, SUM(%s) AS HYOJN,'
                ' SUM(CASE WHEN %s > 0 THEN 1 ELSE 0 END) AS URIARI'
                ' FROM AJUGFP'
                % (Q('JYOTEI'), Q('URIKIN'), Q('HYOJN'), Q('URIKIN')))
        d['kei'] = {'ken': _i(a.get('KEN')), 'yotei': _i(a.get('YOTEI')),
                    'uri': _i(a.get('URI')), 'hyojn': _i(a.get('HYOJN')),
                    'uriari': _i(a.get('URIARI'))}
        d['kei']['urinashi'] = d['kei']['ken'] - d['kei']['uriari']

        # ★ 入金・回収の欄が空であることを、画面を開くたびに数え直す
        n = _q1(con, 'SELECT COUNT(*) AS KEN,'
                ' SUM(CASE WHEN %s > 0 THEN 1 ELSE 0 END) AS NYUDAY,'
                " SUM(CASE WHEN %s <> ' ' THEN 1 ELSE 0 END) AS NYUFLG"
                ' FROM JYUCUGFP' % (Q('NYUDAY'), Q('NYUFLG')))
        d['nyukin'] = {'ken': _i(n.get('KEN')), 'hi': _i(n.get('NYUDAY')),
                       'flg': _i(n.get('NYUFLG'))}
        d['nyukin']['log'] = _i((_q1(
            con, 'SELECT COUNT(*) AS KEN FROM NYKLFP')).get('KEN'))

        # ★ 回収用ファイルとの食い違いも数え直す
        z = _q1(con, 'SELECT COUNT(*) AS KEN,'
                ' SUM(CASE WHEN g.%s IS NULL THEN 1 ELSE 0 END) AS NAI'
                ' FROM AJUGFP a LEFT JOIN JYUCUGFP g ON g.%s = a.%s'
                % (Q('SEIBAN'), Q('SEIBAN'), Q('SEIBAN')))
        chi = _q1(con, 'SELECT COUNT(*) AS KEN, MAX(ABS(a.%s - g.%s)) AS SA'
                  ' FROM AJUGFP a JOIN JYUCUGFP g ON g.%s = a.%s'
                  ' WHERE ABS(a.%s - g.%s) >= 1'
                  % (Q('URIKIN'), Q('URIKIN'), Q('SEIBAN'), Q('SEIBAN'),
                     Q('URIKIN'), Q('URIKIN')))
        d['kaishu'] = {'ken': _i(z.get('KEN')), 'nai': _i(z.get('NAI')),
                       'chigau': _i(chi.get('KEN')), 'sa': _i(chi.get('SA'))}

        # 売上回数ごと
        d['kaisu'] = _q(con, 'SELECT %s AS K, COUNT(*) AS KEN, SUM(%s) AS URI'
                        ' FROM AJUGFP GROUP BY %s ORDER BY %s'
                        % (Q('URIKSU'), Q('URIKIN'), Q('URIKSU'),
                           Q('URIKSU')))
        for r in d['kaisu']:
            r['k'] = _i(r['K'])
            r['ken'] = _i(r['KEN'])
            r['uri'] = _i(r['URI'])

        # 受注先ごと（売上の大きい順）
        na = _torinm(con)
        d['saki'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS C, COUNT(*) AS KEN, SUM(%s) AS YOTEI,'
            ' SUM(%s) AS URI FROM AJUGFP GROUP BY %s ORDER BY SUM(%s) DESC'
            % (Q('JCYUCD'), Q('JYOTEI'), Q('URIKIN'), Q('JCYUCD'),
               Q('URIKIN')), kagiri))
        for r in d['saki']:
            cd = (r['C'] or '').strip()
            r['cd'] = cd
            r['nm'] = na.get(cd, '')
            r['ken'] = _i(r['KEN'])
            r['yotei'] = _i(r['YOTEI'])
            r['uri'] = _i(r['URI'])

        # 部所ごと
        bu = _busyonm(con)
        d['busyo'] = _q(con, 'SELECT %s AS C, COUNT(*) AS KEN,'
                        ' SUM(%s) AS YOTEI, SUM(%s) AS URI,'
                        ' SUM(CASE WHEN %s > 0 THEN 1 ELSE 0 END) AS URIARI'
                        ' FROM AJUGFP GROUP BY %s ORDER BY SUM(%s) DESC'
                        % (Q('BSYOCD'), Q('JYOTEI'), Q('URIKIN'), Q('URIKIN'),
                           Q('BSYOCD'), Q('URIKIN')))
        for r in d['busyo']:
            cd = (r['C'] or '').strip()
            r['cd'] = cd
            r['nm'] = bu.get(cd, '')
            r['ken'] = _i(r['KEN'])
            r['yotei'] = _i(r['YOTEI'])
            r['uri'] = _i(r['URI'])
            r['uriari'] = _i(r['URIARI'])

        # 製番ごと（売上の大きい順）
        d['seiban'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS SEIBAN, %s AS KENMEI, %s AS JCYUCD, %s AS BSYOCD,'
            ' %s AS JYOTEI, %s AS URIKIN, %s AS URIKSU, %s AS LASTNK'
            ' FROM AJUGFP WHERE %s > 0 ORDER BY %s DESC'
            % (Q('SEIBAN'), Q('KENMEI'), Q('JCYUCD'), Q('BSYOCD'),
               Q('JYOTEI'), Q('URIKIN'), Q('URIKSU'), Q('LASTNK'),
               Q('URIKIN'), Q('URIKIN')), kagiri))
        for r in d['seiban']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['kenmei'] = (r.get('KENMEI') or '').strip()
            r['saki'] = na.get((r.get('JCYUCD') or '').strip(), '')
            r['busyo'] = bu.get((r.get('BSYOCD') or '').strip(), '')
            r['yotei'] = _i(r['JYOTEI'])
            r['uri'] = _i(r['URIKIN'])
            r['kaisu'] = _i(r['URIKSU'])
            r['nouki'] = repo.dt(r.get('LASTNK'))
        return d
    finally:
        con.close()
