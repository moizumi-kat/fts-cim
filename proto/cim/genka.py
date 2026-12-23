# -*- coding: utf-8 -*-
"""原価（標準・限度・実績）の画面。

   ■ どのファイルを読むか
       AGEGFP  原価ファイル（鑑）  8,175件 … 製番・件名
       AGEKFP  原価ファイル（項目）105,838件 … 製番＋項目ごとの費目

   ■ 1行に同じ形の枠が4組ある（**実測と原文で確かめた**・2026-12-23）
     `schema_gen` の繰返しは 30費目 × 4組。4組が何かは
     **現行の原文がそう書いていた**ので、推測ではない。

       (1) 標準 … B10020PB.COB 1195行
             MOVE 仮前項－標準主材費 TO 原価項－主材費(1)
       (2) 限度 … 同 1196行
             MOVE 仮前項－限度主材費 TO 原価項－主材費(2)
       (3)(4) 実績 … GENKA5CS.COB 2778行「実績額計算格納」で
             (3) と (4) の両方を実績へ足し込んでいる。
             B10225PB.COB 206行でも (3)+(4) をまとめて製造原価に足す。

     (3)=新規実績／(4)=変更実績（**村上様ご回答**。`repo.py` 246行にも
     同じ回答を書いてある）。社内の呼び方もこの対で、`schema_gen` の
     ＡＫＯＳＵＦＰ に 打図新規実績工数(UTIJK1)／打図変更実績工数(UTIJK2)、
     承図・製図も同じ並びがある＝「新規ぶん／変更ぶん」で分ける流儀。
     実測でも裏が取れている：
       ・(4) だけあって (3) が無い製番は **0件**＝必ず (3) が先にある
       ・(4) に値がある製番 2,591 のうち 2,223 は**増減計上が無い**
         ＝「変更実績」は増減計上（ＫＳＡＧＡＫＦＰ の増減）とは別物
     実績＝(3)+(4) で足す（GENKA5CS.COB 2778行・B10225PB.COB 206行と同じ）。

   ■ 金額の桁
     9(11) の整数。工数だけ 9(04)V9(01)＝小数1桁。
"""
import re

from . import db as cimdb
from . import repo
from . import schema_gen as sg

# 費目（schema_gen の繰返しから起こす。名前を手で書かない）
_KUMI = [(na, kuri) for na, kuri, _b in sg.TABLES['AGEKFP']['kuri']]
_WAMEI = {}
for _c in sg.TABLES['AGEKFP']['cols']:
    _m = re.match(r'^(.+?)_+1$', _c[0])
    if _m:
        _WAMEI[_m.group(1)] = (_c[2], _c[3])

# 画面に出す費目の並び（お金→工数の順。現行の帳票と同じ並び）
KANE = ['SYZAI', 'HOZAI', 'HOZAIA', 'HOZAIB', 'BANKIN', 'TOSOU', 'AEN',
        'IKUMI', 'OKUMI', 'KUBMON', 'KABMON', 'SIBMON', 'ISEKEI', 'OSEKEI',
        'SZGEN', 'NIZUN', 'HANBAI', 'KANRI', 'SOGEN']
KOSU = ['IKMIKO', 'OKMIKO', 'IUSEKO', 'IYSEKO', 'ISSEKO', 'IGSEKO',
        'OUSEKO', 'OYSEKO', 'OSSEKO', 'OGSEKO']
SONOTA = ['HEIBEI']

KUMI_NA = {1: '標準', 2: '限度', 3: '新規実績', 4: '変更実績'}


def _retsu(na, i):
    """列名を作る。schema_gen の綴り（_ の数）に合わせる。"""
    for c in sg.TABLES['AGEKFP']['cols']:
        m = re.match(r'^(.+?)_+(\d)$', c[0])
        if m and m.group(1) == na and int(m.group(2)) == i:
            return c[0]
    return None


def wamei(na):
    return _WAMEI.get(na, (na, ''))[0]


def _su(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


# ── 一覧（製番ごとの合計）──────────────────────────
def ichiran(q='', narabi='seiban', kagiri=60):
    """製番ごとに 標準・限度・実績 の総原価を足して出す。

       narabi … 'seiban'＝製番順（既定）／'sa'＝差（実績−標準）の大きい順
                ／'jisseki'＝実績の大きい順

       ＊差の大きい順は「まだ実績が上がっていない製番」が上に来る。
         仕掛かりが多いので、既定は製番順にしてある。
    """
    Q = cimdb.Q
    con = cimdb.connect()
    try:
        hiki = []
        where = ''
        if q:
            key = repo.key(q)
            where = ' WHERE RTRIM(k.%s) LIKE ?' % Q('SEIBAN')
            hiki.append('%' + key + '%')
        sql = ('SELECT k.%s AS SEIBAN,'
               ' SUM(k.%s) AS HYO, SUM(k.%s) AS GEN,'
               ' SUM(k.%s) + SUM(k.%s) AS JIS,'
               ' COUNT(*) AS KEN'
               % (Q('SEIBAN'), Q(_retsu('SOGEN', 1)), Q(_retsu('SOGEN', 2)),
                  Q(_retsu('SOGEN', 3)), Q(_retsu('SOGEN', 4))))
        sql += ' FROM %s k%s GROUP BY k.%s' % (Q('AGEKFP'), where, Q('SEIBAN'))
        if narabi == 'jisseki':
            sql += ' ORDER BY SUM(k.%s) + SUM(k.%s) DESC' % (
                Q(_retsu('SOGEN', 3)), Q(_retsu('SOGEN', 4)))
        elif narabi == 'sa':
            sql += ' ORDER BY ABS(SUM(k.%s) + SUM(k.%s) - SUM(k.%s)) DESC' % (
                Q(_retsu('SOGEN', 3)), Q(_retsu('SOGEN', 4)),
                Q(_retsu('SOGEN', 1)))
        else:
            sql += ' ORDER BY k.%s DESC' % Q('SEIBAN')
        sql = cimdb.kagiri_sql(sql, kagiri)
        gyo = []
        for r in cimdb.q(con, sql, tuple(hiki)):
            d = dict(r)
            sb = (d.get('SEIBAN') or '').strip()
            hyo, jis = _su(d.get('HYO')), _su(d.get('JIS'))
            gyo.append({
                'seiban': sb, 'sb': repo.sb(sb),
                'hyojun': hyo, 'gendo': _su(d.get('GEN')), 'jisseki': jis,
                'sa': jis - hyo,
                'ritsu': (jis * 100.0 / hyo) if hyo else None,
                'ken': _su(d.get('KEN')),
                'kenmei': '',
            })
        # 件名は鑑から引く（1回のSQLでまとめて）
        if gyo:
            ins = ','.join('?' for _ in gyo)
            sql2 = ('SELECT %s, %s FROM %s WHERE RTRIM(%s) IN (%s)'
                    % (Q('SEIBAN'), Q('KENMEI'), Q('AGEGFP'), Q('SEIBAN'), ins))
            na = {}
            for r in cimdb.q(con, sql2, tuple(x['seiban'] for x in gyo)):
                d = dict(r)
                na[(d.get('SEIBAN') or '').strip()] = (d.get('KENMEI') or '').strip()
            for x in gyo:
                x['kenmei'] = na.get(x['seiban'], '')
        zen = cimdb.q1(con, 'SELECT COUNT(DISTINCT %s) AS n FROM %s'
                       % (Q('SEIBAN'), Q('AGEKFP')))
        return gyo, _su(dict(zen).get('n') if zen else 0)
    finally:
        con.close()


# ── 1製番の中身 ───────────────────────────────
def hitotsu(seiban):
    """1製番の原価を、項目ごと・費目ごとに出す。"""
    Q = cimdb.Q
    key = repo.key(seiban)
    con = cimdb.connect()
    try:
        kagami = cimdb.q1(con, 'SELECT * FROM %s WHERE RTRIM(%s) = ?'
                          % (Q('AGEGFP'), Q('SEIBAN')), (key,))
        kagami = dict(kagami) if kagami else None
        gyo = [dict(r) for r in cimdb.q(
            con, 'SELECT * FROM %s WHERE RTRIM(%s) = ? ORDER BY %s'
            % (Q('AGEKFP'), Q('SEIBAN'), Q('KOMOKU')), (key,))]
        if not gyo:
            return None

        def hiku(d, na, i):
            r = _retsu(na, i)
            return _su(d.get(r)) if r else 0

        koumoku = []
        for d in gyo:
            hin = {}
            for na in KANE + KOSU + SONOTA:
                hin[na] = [hiku(d, na, i) for i in (1, 2, 3, 4)]
            koumoku.append({
                'no': _su(d.get('KOMOKU')),
                'seikbn': (d.get('SEIKBN') or '').strip(),
                'seimei': (d.get('SEIMEI') or '').strip(),
                'suryo': _su(d.get('SURYO')),
                'hin': hin,
                'sogen': (hin['SOGEN'][0], hin['SOGEN'][1],
                          hin['SOGEN'][2] + hin['SOGEN'][3]),
            })
        # 合計（費目ごと）
        goukei = {}
        for na in KANE + KOSU + SONOTA:
            goukei[na] = [sum(k['hin'][na][i] for k in koumoku)
                          for i in range(4)]
        return {
            'seiban': key, 'sb': repo.sb(key),
            'kenmei': ((kagami or {}).get('KENMEI') or '').strip(),
            'kagami': kagami,
            'koumoku': koumoku,
            'goukei': goukei,
            'kane': [(na, wamei(na)) for na in KANE],
            'kosu': [(na, wamei(na)) for na in KOSU],
            'sonota': [(na, wamei(na)) for na in SONOTA],
        }
    finally:
        con.close()


def aru(seiban):
    """この製番に原価があるか（ほかの画面からの行き来用）。"""
    Q = cimdb.Q
    con = cimdb.connect()
    try:
        r = cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s WHERE RTRIM(%s) = ?'
                     % (Q('AGEKFP'), Q('SEIBAN')), (repo.key(seiban),))
        return _su(dict(r).get('n') if r else 0)
    finally:
        con.close()
