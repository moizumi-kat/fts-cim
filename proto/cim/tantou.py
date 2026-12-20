# -*- coding: utf-8 -*-
"""担当者カルテ ＝ 「自分（この人）の持ち物」を1枚で。

茂泉様ご指示（2026-12-20）「他にも作れる画面があればドシドシと作って下さい」

■ どの表を使うか（推測していない・2026-12-20 実測）
  ＳＨＯＫＩＳＦ（製番・部所コード・担当者コード・受注先コード・
  最終納期・受注予定金額・受注率）が **5,414件 ＝ 受注鑑と同数**で、
  製番も**全件**受注鑑にある。＝ いま動いている受注の担当者表。
  件名は受注鑑（ＡＪＵＧＦＰ）から、名前は組織マスタ（ＡＳＯＳＭＰ）から引く。

  ＊受注残（ＪＵＺＡＮＦＰ）は使っていない。年月に 2506年23月 のような
    実在しない組があり、「最新の月」を機械的に決められないため
    （決めつけると黙って違う月を出す）。
"""
from . import db as cimdb
from . import repo

Q = cimdb.Q


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def ichiran():
    """担当者ごとの持ち物（件数・金額）。部所の順。"""
    con = cimdb.connect()
    try:
        gyo = _q(con,
                 'SELECT s.%s AS BUSYOC, s.%s AS TANTOU, COUNT(*) AS KEN,'
                 ' SUM(s.%s) AS GAKU, MIN(s.%s) AS HAYAI, MAX(s.%s) AS OSOI'
                 ' FROM SHOKISF s GROUP BY s.%s, s.%s'
                 ' ORDER BY s.%s, s.%s'
                 % (Q('BUSYOC'), Q('TANTOU'), Q('JUKING'), Q('SAINOK'),
                    Q('SAINOK'), Q('BUSYOC'), Q('TANTOU'),
                    Q('BUSYOC'), Q('TANTOU')))
        na = {}
        for r in _q(con, 'SELECT %s AS B, %s AS T, %s AS BN, %s AS TN FROM ASOSMP'
                    % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('TANNAM'))):
            na[((r['B'] or '').strip(), (r['T'] or '').strip())] = (
                (r['BN'] or '').strip(), (r['TN'] or '').strip())
        dai = []
        ima = None
        for r in gyo:
            b = (r['BUSYOC'] or '').strip()
            t = (r['TANTOU'] or '').strip()
            bn, tn = na.get((b, t), ('', ''))
            if not bn:
                bn = next((x[0] for (bb, _t), x in na.items() if bb == b), '')
            r['busyo_nm'] = bn
            r['tantou_nm'] = tn
            r['hayai'] = repo.dt(r.get('HAYAI'))
            r['osoi'] = repo.dt(r.get('OSOI'))
            if ima is None or ima['cd'] != b:
                ima = {'cd': b, 'nm': bn, 'hito': [], 'ken': 0, 'gaku': 0}
                dai.append(ima)
            ima['hito'].append(r)
            ima['ken'] += r['KEN']
            ima['gaku'] += int(r['GAKU'] or 0)
        return dai
    finally:
        con.close()


def motimono(busyo, tantou, kagiri=300):
    """その担当者の持ち物（製番の一覧）。"""
    con = cimdb.connect()
    try:
        b, t = (busyo or '').strip(), (tantou or '').strip()
        r = _q(con, 'SELECT %s AS BN, %s AS TN FROM ASOSMP WHERE %s = ? AND %s = ?'
               % (Q('BSYNAM'), Q('TANNAM'), Q('BSYOCD'), Q('TANCD')), (b, t))
        bn = (r[0]['BN'] or '').strip() if r else ''
        tn = (r[0]['TN'] or '').strip() if r else ''
        if not bn:
            r2 = _q(con, 'SELECT %s AS BN FROM ASOSMP WHERE %s = ?'
                    % (Q('BSYNAM'), Q('BSYOCD')), (b,))
            bn = (r2[0]['BN'] or '').strip() if r2 else ''
        gyo = _q(con, cimdb.kagiri_sql(
            'SELECT s.%s AS SEIBAN, s.%s AS JUKING, s.%s AS JURITU,'
            ' s.%s AS SAINOK, s.%s AS JYUCOD, s.%s AS TOROKU,'
            ' u.%s AS KENMEI, u.%s AS MITUNO, u.%s AS URIKIN, u.%s AS JYOKBN'
            ' FROM SHOKISF s LEFT JOIN AJUGFP u ON u.%s = s.%s'
            ' WHERE s.%s = ? AND s.%s = ?'
            ' ORDER BY s.%s'
            % (Q('SEIBAN'), Q('JUKING'), Q('JURITU'), Q('SAINOK'),
               Q('JYUCOD'), Q('TOROKU'), Q('KENMEI'), Q('MITUNO'),
               Q('URIKIN'), Q('JYOKBN'), Q('SEIBAN'), Q('SEIBAN'),
               Q('BUSYOC'), Q('TANTOU'), Q('SAINOK')), kagiri), (b, t))
        tori = {}
        for x in _q(con, 'SELECT %s AS C, %s AS N FROM ATORMP'
                    % (Q('TORICD'), Q('TORNAS'))):
            tori[(x['C'] or '').strip()] = (x['N'] or '').strip()
        # ■ 合計は**全件**で出す（2026-12-20）
        #   一覧は上限（既定300件）で切るので、出した行だけを足すと
        #   「606件の人が300件」と**少なく見えて**しまう。
        #   件数・金額は表に数えさせる。
        zen = _q(con, 'SELECT COUNT(*) AS KEN, SUM(%s) AS GAKU FROM SHOKISF'
                 ' WHERE %s = ? AND %s = ?'
                 % (Q('JUKING'), Q('BUSYOC'), Q('TANTOU')), (b, t))
        uri = _q(con, 'SELECT SUM(u.%s) AS URI FROM SHOKISF s'
                 ' LEFT JOIN AJUGFP u ON u.%s = s.%s'
                 ' WHERE s.%s = ? AND s.%s = ?'
                 % (Q('URIKIN'), Q('SEIBAN'), Q('SEIBAN'),
                    Q('BUSYOC'), Q('TANTOU')), (b, t))
        kei = {'ken': int((zen[0]['KEN'] if zen else 0) or 0),
               'gaku': int((zen[0]['GAKU'] if zen else 0) or 0),
               'uri': int((uri[0]['URI'] if uri else 0) or 0)}
        for d in gyo:
            d['seiban_h'] = repo.sb(d.get('SEIBAN'))
            d['sainok_h'] = repo.dt(d.get('SAINOK'))
            d['toroku_h'] = repo.dt(d.get('TOROKU'))
            d['jcyunm'] = tori.get((d.get('JYUCOD') or '').strip(), '')
        return {'busyo': b, 'tantou': t, 'busyo_nm': bn, 'tantou_nm': tn,
                'gyo': gyo, 'kei': kei, 'kagiri': kagiri}
    finally:
        con.close()
