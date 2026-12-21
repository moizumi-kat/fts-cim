# -*- coding: utf-8 -*-
"""物件検討 ＝ 見積の手前。検討した案件の原価の組み立てと、その後。

茂泉様ご指示（2026-12-21）「先ずは出来るところまで画面を作って下さい」

■ 使う表（2026-12-21 実測）
  ＫＥＴＵＴＥＳＦ 検討決定ファイル 421件（製番の重複ゼロ・検討日 2017〜2026）
      主材費／補材費／板金費／塗装亜鉛費／組立費／製造間接費／設計費／運賃
      ＝ 製造原価、＋販売手数料＋販売管理費 ＝ 総原価
  ＫＥＮＴＯＵＳＦ 物件検討ファイル 421件（見積番号・件名・部所・担当・受注予定金額・受注率）
  421製番すべてが受注鑑（ＡＪＵＧＦＰ）にある。

■ ★ 読み方を2つ、実データで確かめた
  (1) **内訳の足し算が合う**
        主材＋補材＋板金＋塗装亜鉛＋組立＋製造間接＋設計＋運賃 ＝ 製造原価  **421/421**
        製造原価＋販売手数料＋販売管理費 ＝ 総原価                **421/421**
      ＝ 列の読み取りが正しいことの裏取り。
  (2) **金額は千円単位**
        検討の総原価は 421件で 27,998,330。1件あたり約66,500で、
        受注鑑の標準原価（億円台）と桁が合わない。
        そこで 標準原価 ÷ 検討総原価 を全件で見たところ
            1000±10% に **405件（96.2%）**／外れ 16件
        ＝ 千円単位。画面では**千円のまま出し、円に直した値も併記**する。

■ 言い切らないこと
  ・要望額・販売手数料・ＣＤ（コストダウン）各費目は **421件すべて 0**。
    使われていない欄なので出さない。
  ・見積済フラグも 421件すべて空白。
  ・検討の総原価と受注鑑の標準原価の差は、検討から受注までに変わったぶん。
    **どちらが正しいという話ではない**ので、差とだけ出す。
"""
from . import db as cimdb
from . import repo

Q = cimdb.Q

HIMOKU = [('HIYOU1', '主材費'), ('HIYOU2', '補材費'), ('HIYOU3', '板金費'),
          ('HIYOU4', '塗装亜鉛費'), ('HIYOU5', '組立費'),
          ('HIYOU6', '製造間接費'), ('HIYOU7', '設計費'), ('HIYOU8', '運賃')]
MAKE = [('HIYOU9', '製造原価'), ('HIYOUA', '販売手数料'),
        ('HIYOUB', '販売管理費'), ('HIYOUC', '総原価')]


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else {}


def _i(v):
    return int(v or 0)


def ichiran(kagiri=50):
    con = cimdb.connect()
    try:
        d = {'kagiri': kagiri}
        wa = ' + '.join(Q(k) for k, _n in HIMOKU)
        a = _q1(con, 'SELECT COUNT(*) AS KEN, %s,'
                ' MIN(NULLIF(%s, 0)) AS HAJIME, MAX(%s) AS OWARI,'
                ' SUM(CASE WHEN ABS((%s) - %s) < 1 THEN 1 ELSE 0 END)'
                ' AS WA_OK,'
                ' SUM(CASE WHEN ABS((%s + %s + %s) - %s) < 1 THEN 1 ELSE 0'
                ' END) AS SOU_OK FROM KETUTESF'
                % (', '.join('SUM(%s) AS %s' % (Q(k), k)
                             for k, _n in HIMOKU + MAKE),
                   Q('KENTOB'), Q('KENTOB'), wa, Q('HIYOU9'),
                   Q('HIYOU9'), Q('HIYOUA'), Q('HIYOUB'), Q('HIYOUC')))
        d['kei'] = {'ken': _i(a.get('KEN')),
                    'hajime': repo.dt(a.get('HAJIME')),
                    'owari': repo.dt(a.get('OWARI')),
                    'wa_ok': _i(a.get('WA_OK')), 'sou_ok': _i(a.get('SOU_OK'))}
        d['himoku'] = [{'nm': n, 'sen': _i(a.get(k))} for k, n in HIMOKU]
        d['make'] = [{'nm': n, 'sen': _i(a.get(k))} for k, n in MAKE]
        sou = _i(a.get('HIYOUC')) or 1
        for r in d['himoku']:
            r['wari'] = round(100.0 * r['sen'] / sou, 1)

        # ★ 千円単位であることの裏取り
        hi = _q1(con, 'SELECT COUNT(*) AS KEN,'
                 ' SUM(CASE WHEN a.%s * 1.0 / t.%s BETWEEN 900 AND 1100'
                 ' THEN 1 ELSE 0 END) AS CHIKAI FROM KETUTESF t'
                 ' JOIN AJUGFP a ON a.%s = t.%s'
                 ' WHERE t.%s > 0 AND a.%s > 0'
                 % (Q('HYOJN'), Q('HIYOUC'), Q('SEIBAN'), Q('SEIBAN'),
                    Q('HIYOUC'), Q('HYOJN')))
        d['sen'] = {'ken': _i(hi.get('KEN')), 'chikai': _i(hi.get('CHIKAI'))}
        d['sen']['wari'] = (round(100.0 * d['sen']['chikai']
                                  / d['sen']['ken'], 1)
                            if d['sen']['ken'] else 0)

        # 使われていない欄
        kara = _q1(con, 'SELECT %s FROM KETUTESF'
                   % ', '.join('SUM(CASE WHEN %s <> 0 THEN 1 ELSE 0 END)'
                               ' AS %s' % (Q(k), k)
                               for k in ('YOUBOU', 'HIYOUA', 'CDHIYC')))
        d['kara'] = {'youbou': _i(kara.get('YOUBOU')),
                     'tesuryo': _i(kara.get('HIYOUA')),
                     'cd': _i(kara.get('CDHIYC'))}

        # 年ごと
        toshi = 'CAST(%s / 10000 AS INT)' % Q('KENTOB')
        d['nen'] = _q(con, 'SELECT %s AS Y, COUNT(*) AS KEN, SUM(%s) AS SOU'
                      ' FROM KETUTESF WHERE %s > 0 GROUP BY %s ORDER BY %s'
                      % (toshi, Q('HIYOUC'), Q('KENTOB'), toshi, toshi))
        for r in d['nen']:
            r['nen'] = _i(r['Y'])
            r['ken'] = _i(r['KEN'])
            r['sou'] = _i(r['SOU'])

        # 製番ごと（検討の総原価の大きい順）
        d['seiban'] = _q(con, cimdb.kagiri_sql(
            'SELECT t.%s AS SEIBAN, t.%s AS KENTOB, t.%s AS SOU,'
            ' k.%s AS KENMEI, k.%s AS KJYUKIN, k.%s AS JYURIT,'
            ' a.%s AS JYOTEI, a.%s AS HYOJN, a.%s AS URIKIN'
            ' FROM KETUTESF t LEFT JOIN KENTOUSF k ON k.%s = t.%s'
            ' LEFT JOIN AJUGFP a ON a.%s = t.%s ORDER BY t.%s DESC'
            % (Q('SEIBAN'), Q('KENTOB'), Q('HIYOUC'), Q('KENMEI'),
               Q('JYUKIN'), Q('JYURIT'), Q('JYOTEI'), Q('HYOJN'),
               Q('URIKIN'), Q('SEIBAN'), Q('SEIBAN'), Q('SEIBAN'),
               Q('SEIBAN'), Q('HIYOUC')), kagiri))
        for r in d['seiban']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['kenmei'] = (r.get('KENMEI') or '').replace('\u3000',
                                                          ' ').strip()
            r['kentou'] = repo.dt(r.get('KENTOB'))
            r['sou'] = _i(r.get('SOU'))
            r['sou_en'] = r['sou'] * 1000
            r['hyojn'] = _i(r.get('HYOJN'))
            r['jyotei'] = _i(r.get('JYOTEI'))
            r['uri'] = _i(r.get('URIKIN'))
            r['ritsu'] = r.get('JYURIT')
            r['sa'] = r['hyojn'] - r['sou_en'] if r['hyojn'] else None
        return d
    finally:
        con.close()
