# -*- coding: utf-8 -*-
"""仕掛（しかかり）＝ 月末に工場に何が残っていたか。

茂泉様ご指示（2026-12-21）「はい、進めてくださいね」

■ 使う表
  ＳＩＫＲＵＦＰ 仕掛データ連携累積ファイル 3,005件
  鍵は **仕掛確定年月度＋製番＋項目**（重複ゼロを実測）。
  入っているのは 2026年7月度〜10月度 の4か月分。

■ ★★ 仕掛の「評価額」は元データでもゼロだった（2026-12-21 実測）
  この表には ハーネス／機器取付／配線／検査 × 労務／材料 の
  **仕掛率**と**評価額**、それに**仕掛評価額合計**の欄がある。
  ところが4つの仕掛ファイル（ＳＩＫＦＩＬＦＰ・ＳＩＫＫＡＮＦＰ・
  ＳＩＫＫＡＲＦＰ・ＳＩＫＲＵＦＰ）**全部で、これらの欄は1件残らず 0**。

  取り込みの不具合ではないことを**元データの生バイトで確かめた**。
      SFL.zip の SIKRUFP.SFL（レコード長286・有効3,005件）を直に読むと
      受注金額   00001721000c ＝ 1,721,000  （入っている）
      鈑金発注額 000196360c   ＝   196,360  （入っている）
      仕掛評価額 000000000c   ＝         0  （パック10進のゼロそのもの）
  ＝ 現行でもここは埋めていない。評価額は別のところ（積算か手計算）で
  出していると思われるが、確かめていないので**この画面では金額として
  「仕掛評価額」を出さない**。出せるのは
    ・受注金額（その項目の受注額）
    ・鈑金発注金額・塗装発注金額（外注に出した実額）
  の3つ。

■ 言い切らないこと
  受注金額は「その項目をいくらで受注したか」であって、
  **仕掛の評価額ではない**。画面にもそう書く。
"""
from . import db as cimdb
from . import repo
from . import sekkei

Q = cimdb.Q


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else {}


def _i(v):
    return int(v or 0)


def _seikbn(con):
    na = {}
    for x in _q(con, 'SELECT %s AS C, %s AS N FROM CSHKMP'
                % (Q('SEIKBN'), Q('SEINAM'))):
        na[(x['C'] or '').strip()] = (x['N'] or '').replace('\u3000',
                                                            '').strip()
    return na


_DAN = [('鈑金入荷', 'BJITDT'), ('塗装入荷', 'TJITST'), ('組立完了', 'KJITDT')]


def _tsuki_gyo(con):
    gyo = _q(con, 'SELECT %s AS YM, COUNT(*) AS KEN,'
             ' COUNT(DISTINCT %s) AS SEIBAN, SUM(%s) AS JYUTYU,'
             ' SUM(%s) AS BAN, SUM(%s) AS TSO, %s FROM SIKRUFP'
             ' GROUP BY %s ORDER BY %s'
             % (Q('KAKTYM'), Q('SEIBAN'), Q('JYOTEI'), Q('BKINGK'),
                Q('TKINGK'),
                ', '.join('SUM(CASE WHEN %s > 0 THEN 1 ELSE 0 END) AS %s'
                          % (Q(k), k) for _n, k in _DAN),
                Q('KAKTYM'), Q('KAKTYM')))
    for r in gyo:
        ym = _i(r['YM'])
        r['ym'] = ym
        r['ym_h'] = '%d年%d月度' % (ym // 100, ym % 100)
        r['ken'] = _i(r['KEN'])
        r['seiban'] = _i(r['SEIBAN'])
        r['jyutyu'] = _i(r['JYUTYU'])
        r['ban'] = _i(r['BAN'])
        r['tso'] = _i(r['TSO'])
        r['dan'] = [{'nm': n, 'ken': _i(r.get(k))} for n, k in _DAN]
    return gyo


def ichiran(kagiri=40):
    con = cimdb.connect()
    try:
        d = {'kagiri': kagiri, 'tsuki': _tsuki_gyo(con)}
        d['saishin'] = d['tsuki'][-1] if d['tsuki'] else None
        kei = _q1(con, 'SELECT COUNT(*) AS KEN, COUNT(DISTINCT %s) AS SEIBAN'
                  ' FROM SIKRUFP' % Q('SEIBAN'))
        d['kei'] = {'ken': _i(kei.get('KEN')), 'seiban': _i(kei.get('SEIBAN'))}
        # 評価額がぜんぶ 0 であることを、画面を開くたびに数え直す
        kara = ['HKIKRM', 'HKIKZI', 'HHANRM', 'HHANZI', 'HHAIRM', 'HHAIZI',
                'HKENRM', 'HKENZI', 'HYOKGK']
        z = _q1(con, 'SELECT %s FROM SIKRUFP'
                % ', '.join('SUM(CASE WHEN %s <> 0 THEN 1 ELSE 0 END) AS %s'
                            % (Q(k), k) for k in kara))
        d['hyoka_aru'] = sum(_i(z.get(k)) for k in kara)
        d['hyoka_retsu'] = len(kara)
        if d['saishin']:
            d.update(hitotsuki(d['saishin']['ym'], kagiri, con=con) or {})
        return d
    finally:
        con.close()


def hitotsuki(ym, kagiri=40, con=None):
    """1か月ぶんの内訳。"""
    try:
        ym = int(str(ym).strip())
    except (TypeError, ValueError):
        return None
    toji = con is None
    con = con or cimdb.connect()
    try:
        atama = _q1(con, 'SELECT COUNT(*) AS KEN, COUNT(DISTINCT %s) AS SEIBAN,'
                    ' SUM(%s) AS JYUTYU, SUM(%s) AS BAN, SUM(%s) AS TSO'
                    ' FROM SIKRUFP WHERE %s = ?'
                    % (Q('SEIBAN'), Q('JYOTEI'), Q('BKINGK'), Q('TKINGK'),
                       Q('KAKTYM')), (ym,))
        if not _i(atama.get('KEN')):
            return None
        d = {'ym': ym, 'ym_h': '%d年%d月度' % (ym // 100, ym % 100),
             'tsuki_kei': {'ken': _i(atama.get('KEN')),
                           'seiban': _i(atama.get('SEIBAN')),
                           'jyutyu': _i(atama.get('JYUTYU')),
                           'ban': _i(atama.get('BAN')),
                           'tso': _i(atama.get('TSO'))}}
        d['tsuki_dan'] = []
        for nm, k in _DAN:
            n = _q1(con, 'SELECT COUNT(*) AS KEN FROM SIKRUFP'
                    ' WHERE %s = ? AND %s > 0' % (Q('KAKTYM'), Q(k)), (ym,))
            d['tsuki_dan'].append({'nm': nm, 'ken': _i(n.get('KEN'))})
        na = _seikbn(con)
        d['seihin'] = _q(con, 'SELECT %s AS C, COUNT(*) AS KEN, SUM(%s) AS G'
                         ' FROM SIKRUFP WHERE %s = ? GROUP BY %s'
                         ' ORDER BY SUM(%s) DESC'
                         % (Q('SEIKBN'), Q('JYOTEI'), Q('KAKTYM'),
                            Q('SEIKBN'), Q('JYOTEI')), (ym,))
        for r in d['seihin']:
            cd = (r['C'] or '').strip()
            r['cd'] = cd
            r['nm'] = na.get(cd, '')
            r['ken'] = _i(r['KEN'])
            r['gaku'] = _i(r['G'])
        shoku = sekkei.shokuba_mei(con)
        d['shokuba'] = _q(con, 'SELECT %s AS C, COUNT(*) AS KEN, SUM(%s) AS G'
                          ' FROM SIKRUFP WHERE %s = ? GROUP BY %s'
                          ' ORDER BY COUNT(*) DESC'
                          % (Q('KSHIJI'), Q('JYOTEI'), Q('KAKTYM'),
                             Q('KSHIJI')), (ym,))
        for r in d['shokuba']:
            cd = (r['C'] or '').strip()
            r['cd'] = cd
            r['nm'] = shoku.get(cd, '')
            r['ken'] = _i(r['KEN'])
            r['gaku'] = _i(r['G'])
        d['seiban_gyo'] = _q(con, cimdb.kagiri_sql(
            'SELECT s.%s AS SEIBAN, COUNT(*) AS KEN, SUM(s.%s) AS G,'
            ' SUM(s.%s) AS BAN, SUM(s.%s) AS TSO,'
            ' SUM(CASE WHEN s.%s > 0 THEN 1 ELSE 0 END) AS KUMI,'
            ' MAX(u.%s) AS KENMEI'
            ' FROM SIKRUFP s LEFT JOIN AJUGFP u ON u.%s = s.%s'
            ' WHERE s.%s = ? GROUP BY s.%s ORDER BY SUM(s.%s) DESC'
            % (Q('SEIBAN'), Q('JYOTEI'), Q('BKINGK'), Q('TKINGK'),
               Q('KJITDT'), Q('KENMEI'), Q('SEIBAN'), Q('SEIBAN'),
               Q('KAKTYM'), Q('SEIBAN'), Q('JYOTEI')), kagiri), (ym,))
        for r in d['seiban_gyo']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['kenmei'] = (r.get('KENMEI') or '').strip()
            r['ken'] = _i(r['KEN'])
            r['gaku'] = _i(r['G'])
            r['ban'] = _i(r['BAN'])
            r['tso'] = _i(r['TSO'])
            r['kumi'] = _i(r['KUMI'])
        d['kagiri'] = kagiri
        return d
    finally:
        if toji:
            con.close()
