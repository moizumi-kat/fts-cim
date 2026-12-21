# -*- coding: utf-8 -*-
"""仕入先カルテ ＝ 購買を**仕入先の側から**見る。

茂泉様ご指示（2026-12-20）「他にも作れる画面があればドシドシと作って下さい」

■ なぜ
  購買は55工程あるが、どれも「製番から部品を手配する」側の画面。
  **仕入先ごとにどれだけ出しているか**を見るところが無い。
  取引の重みが分かると、縮小版に何を残すかの判断材料になる。

■ 使う表（2026-12-20 実測）
  ＦＳＫＫＭＰ 部品手配  232,945件（仕入先コードあり）
  ＦＮＹＵＪＰ 入庫      135,559件（入庫日・入庫数・入庫単価）
  ＦＫＡＫＦＰ 見積依頼    8,767件（依頼日・決定日・見積額）
  名前は取引先マスタ（ＡＴＯＲＭＰ）から引く。

■ 言い切らないこと
  入庫の金額は **入庫数 × 入庫単価** を足したもの。値引や返品は
  別の表（ＦＳＨＲＦＰ の支払累計）にあり、ここでは混ぜない。
  画面にも「入庫数×入庫単価の合計」と書く。
"""
from . import db as cimdb
from . import repo

Q = cimdb.Q


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _namae(con):
    na = {}
    for x in _q(con, 'SELECT %s AS C, %s AS N FROM ATORMP'
                % (Q('TORICD'), Q('TORNAS'))):
        na[(x['C'] or '').strip()] = (x['N'] or '').strip()
    return na


def ichiran(kagiri=60):
    """仕入先ごとの手配・入庫（入庫金額の大きい順）。"""
    con = cimdb.connect()
    try:
        nyu = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS CD, COUNT(*) AS KEN, SUM(%s * %s) AS GAKU,'
            ' MAX(%s) AS SAISHIN'
            ' FROM FNYUJP GROUP BY %s ORDER BY SUM(%s * %s) DESC'
            % (Q('SIRECD'), Q('NYUSUR'), Q('NYUTNK'), Q('NYUKBI'),
               Q('SIRECD'), Q('NYUSUR'), Q('NYUTNK')), kagiri))
        tehai = {}
        for r in _q(con, 'SELECT %s AS CD, COUNT(*) AS KEN FROM FSKKMP'
                    ' GROUP BY %s' % (Q('SIRECD'), Q('SIRECD'))):
            tehai[(r['CD'] or '').strip()] = r['KEN']
        na = _namae(con)
        for r in nyu:
            cd = (r['CD'] or '').strip()
            r['cd'] = cd
            r['nm'] = na.get(cd, '')
            r['gaku'] = int(r['GAKU'] or 0)
            r['tehai'] = tehai.get(cd, 0)
            r['saishin'] = repo.dt(r.get('SAISHIN'))
        kei = _q(con, 'SELECT COUNT(*) AS KEN, SUM(%s * %s) AS GAKU FROM FNYUJP'
                 % (Q('NYUSUR'), Q('NYUTNK')))
        return {'gyo': nyu, 'kagiri': kagiri,
                'kei': {'ken': int((kei[0]['KEN'] if kei else 0) or 0),
                        'gaku': int((kei[0]['GAKU'] if kei else 0) or 0)},
                'tehai_kei': sum(tehai.values())}
    finally:
        con.close()


def hitotsu(cd, kagiri=60):
    """仕入先1社ぶん。入庫の新しい順と、製番ごとのまとめ。"""
    cd = (cd or '').strip()
    if not cd:
        return None
    con = cimdb.connect()
    try:
        na = _namae(con)
        d = {'cd': cd, 'nm': na.get(cd, '')}
        kei = _q(con, 'SELECT COUNT(*) AS KEN, SUM(%s * %s) AS GAKU,'
                 ' MIN(%s) AS HAJIME, MAX(%s) AS OWARI FROM FNYUJP WHERE %s = ?'
                 % (Q('NYUSUR'), Q('NYUTNK'), Q('NYUKBI'), Q('NYUKBI'),
                    Q('SIRECD')), (cd,))
        k = kei[0] if kei else {}
        d['nyuko_kei'] = {'ken': int(k.get('KEN') or 0),
                          'gaku': int(k.get('GAKU') or 0),
                          'hajime': repo.dt(k.get('HAJIME')),
                          'owari': repo.dt(k.get('OWARI'))}
        t = _q(con, 'SELECT COUNT(*) AS KEN FROM FSKKMP WHERE %s = ?'
               % Q('SIRECD'), (cd,))
        d['tehai_ken'] = int((t[0]['KEN'] if t else 0) or 0)
        m = _q(con, 'SELECT COUNT(*) AS KEN, SUM(%s) AS GAKU FROM FKAKFP'
               ' WHERE %s = ?' % (Q('NITUMG'), Q('SIRECD')), (cd,))
        d['mitsumori'] = {'ken': int((m[0]['KEN'] if m else 0) or 0),
                          'gaku': int((m[0]['GAKU'] if m else 0) or 0)}
        if d['nyuko_kei']['ken'] == 0 and d['tehai_ken'] == 0:
            return None
        d['seiban'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS SEIBAN, COUNT(*) AS KEN, SUM(%s * %s) AS GAKU,'
            ' MAX(%s) AS SAISHIN FROM FNYUJP WHERE %s = ?'
            ' GROUP BY %s ORDER BY SUM(%s * %s) DESC'
            % (Q('SEIBAN'), Q('NYUSUR'), Q('NYUTNK'), Q('NYUKBI'),
               Q('SIRECD'), Q('SEIBAN'), Q('NYUSUR'), Q('NYUTNK')),
            kagiri), (cd,))
        for r in d['seiban']:
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['gaku'] = int(r['GAKU'] or 0)
            r['saishin'] = repo.dt(r.get('SAISHIN'))
        d['nyuko'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS NYUKBI, %s AS HINMEI, %s AS NYUSUR, %s AS NYUTNK,'
            ' %s AS SEIBAN FROM FNYUJP WHERE %s = ? ORDER BY %s DESC'
            % (Q('NYUKBI'), Q('HINMEI'), Q('NYUSUR'), Q('NYUTNK'),
               Q('SEIBAN'), Q('SIRECD'), Q('NYUKBI')), 25), (cd,))
        for r in d['nyuko']:
            r['nyukbi_h'] = repo.dt(r.get('NYUKBI'))
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
        return d
    finally:
        con.close()
