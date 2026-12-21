# -*- coding: utf-8 -*-
"""設計・製造の進み具合 ＝ 作業実績ファイル（ＣＪＩＳＦＰ）を**会社ぜんたい**で見る。

茂泉様ご指示（2026-12-21）「設計・製造の画面も作って下さい」

■ なぜ
  製番1つぶんの工程進捗は現行にもある（営業日報照会の「工程進捗」＝
  ＳＩＮＳＹＯＲＩ.ＣＯＢ を写した `/go/S/<製番>`）。製番カルテにも
  設計工数と職場別の作業実績を載せた。
  無いのは「**いま会社ぜんたいで作図はどこまで来ているか／どの作業が
  残っているか**」を一目で見るところ。ここを作る。

■ 使う表（2026-12-21 実測）
  ＣＪＩＳＦＰ 作業実績ファイル 817,223件
    製番＋項目＋作業コードが鍵。指示（指示日・指示職場・着手/完了予定日）と
    実績（実績職場・着手/完了実績日・実績工数）が1行に入っている。
    **作業コード 0000 の行は項目ごとにちょうど1本（82,285件＝製番項目の数と
    一致）**で、その項目の**図面状況区分**を持つ。作業の行ではない。
  ＣＳＡＧＭＰ 作業マスタ 39件（作業コード→作業名称・原価科目・図面状況）
  ＡＮＡＭＭＰ 名称マスタ 区分46 ＝ 図面状況区分の名前（00作図指示無〜99出図済）
  ＡＳＯＳＭＰ 組織マスタ ＝ **職場コード4桁は 部所コード2桁＋係コード2桁**
    （実測：8100→古川工業㈱、6200→設計部２課、7210→配電盤職場、
     9113→㈲高橋製作所。外注先も職場コードで入る）

■ ★取消区分は「行」ではなく「項目」に付く（2026-12-21 実測・数え方を直した）
  取消区分 1 の行は 14,032件あるが、**その全部が作業コード 0000 の行**
  （＝項目ごとの図面状況の行）だった。つまり取消は**項目が取消**という印で、
  その項目にぶら下がる作業の行（31,278件）には印が付かない。
  はじめ「0000 の行」と「取消の行」を別々に引いて数えたが、重なっているので
  二重に引いていた。**取消になった項目の作業**という数え方に直した。

■ ★納期の画面と同じ落とし穴を先に避けた
  「完了実績日が入っていない＝残っている作業」をそのまま出すと 24,817件。
  分けると
      指示がまだ出ていない 18,646件／指示が出ている 6,171件
      指示が出ている 6,171件のうち **2,525件は製番の売上が立っている**
  ＝ 仕事は終わっていて記録が閉じていないだけ、と見られるもの。
  そこで**指示の有無**と**売上の有無**で分け、
  「指示が出ていて、まだ売上が立っていない製番の作業」3,646件を主に出す。

■ 取消になった項目の作業を、どこで外してどこで入れるか
  ・**残っている作業**＝外す（項目が取消なのでもう残っていない）。
  ・**実績（作業ごと・職場ごと）**＝入れる。25,774件は完了実績日が入っていて
    実際に手が動いているため。`/kosu` の突き合わせも、製番別設計実績ファイルが
    それを含んだ数になっているので入れたまま（外すと一致しなくなる）。

■ 言い切らないこと
  ・売上が立っていない製番の未完了作業でも、遅れているのか、実績の入力が
    済んでいないだけなのかは、このデータだけでは分からない。「残っている」
    とだけ書く。
  ・実績工数が 0 の職場がある（例 8100 古川工業㈱ 95,228件・工数0）。
    外注先は工数を入れない運用と見られるが、確かめていないので
    画面には「工数の記録なし」とだけ出す。
"""
from . import db as cimdb
from . import repo

Q = cimdb.Q

# 作業の行ではない（項目ごとの図面状況を持つ行）
_ZUMEN_GYO = "%s = '0000'" % Q('WORKCD')


def _sagyo(p=''):
    """作業の行（項目ごとの図面状況の行ではない）。p は表の別名。"""
    return "%s%s <> '0000'" % (p, Q('WORKCD'))


_SAGYO = _sagyo()

# 取消になった項目（取消区分は 0000 の行＝項目に付く）
_TORI = ("SELECT %s AS SEIBAN, %s AS KOMOKU FROM CJISFP"
         " WHERE %s = '0000' AND %s = '1'"
         % (Q('SEIBAN'), Q('KOMOKU'), Q('WORKCD'), Q('KUBUN')))


def _tori_join(p='j'):
    return (' LEFT JOIN (%s) tk ON tk.SEIBAN = %s.%s AND tk.KOMOKU = %s.%s'
            % (_TORI, p, Q('SEIBAN'), p, Q('KOMOKU')))


_IKITERU = 'tk.SEIBAN IS NULL'      # 取消になっていない項目
# まだ売上が立っていない製番（受注鑑に在り、売上金額が 0）
_URI_NASHI = '(u.%s IS NULL OR u.%s = 0)' % (Q('URIKIN'), Q('URIKIN'))
_URI_ARI = 'u.%s > 0' % Q('URIKIN')

# 図面状況区分のはしご（名称マスタ 区分46 の順）
_ZU_JUN = ['  ', '00', '10', '20', '30', '40', '50', '60', '70', '71', '80',
           '99']


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else {}


def _ken(con, where, hiki=()):
    r = _q1(con, 'SELECT COUNT(*) AS KEN FROM CJISFP WHERE ' + where, hiki)
    return int(r.get('KEN') or 0)


def sagyo_mei(con):
    """作業コード → 作業名称（作業マスタ）。"""
    na = {}
    for x in _q(con, 'SELECT %s AS C, %s AS N, %s AS R FROM CSAGMP'
                % (Q('WORKCD'), Q('WNEI'), Q('RYAKU'))):
        cd = (x['C'] or '').strip()
        na[cd] = {'nm': (x['N'] or '').replace('\u3000', '').strip(),
                  'ryaku': (x['R'] or '').replace('\u3000', '').strip()}
    return na


def shokuba_mei(con):
    """職場コード4桁 → 職場名（組織マスタ 部所2桁＋係2桁）。"""
    na = {}
    for x in _q(con, 'SELECT %s AS B, %s AS T, %s AS BN, %s AS TN FROM ASOSMP'
                % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('TANNAM'))):
        cd = (x['B'] or '').strip() + (x['T'] or '').strip().zfill(2)
        bn = (x['BN'] or '').replace('\u3000', ' ').strip()
        tn = (x['TN'] or '').replace('\u3000', ' ').strip()
        na[cd] = bn if (not tn or tn == bn) else '%s %s' % (bn, tn)
    return na


def zumen_mei(con):
    """図面状況区分 → 名前（名称マスタ 区分46）。"""
    na = {}
    for x in _q(con, "SELECT %s AS C, %s AS N FROM ANAMMP WHERE %s = '46'"
                % (Q('NAMCD'), Q('SESIKI'), Q('NAMKBN'))):
        na[(x['C'] or '').strip()] = (x['N'] or '').replace('\u3000',
                                                            '').strip()
    return na


# ------------------------------------------------------------ 進み具合（全体）
def susumi(kagiri=60):
    con = cimdb.connect()
    try:
        d = {}
        sagyo, shoku, zu = sagyo_mei(con), shokuba_mei(con), zumen_mei(con)

        # ── まず数を正直に分ける
        #   取消区分は**項目**に付く（0000 の行）。作業の行には付かないので、
        #   取消になった項目にぶら下がる作業は「取消項目の作業」として数える。
        jo = 'FROM CJISFP j' + _tori_join() + ' WHERE ' + _sagyo('j.')

        def ken(ato=''):
            return int((_q1(con, 'SELECT COUNT(*) AS KEN %s %s'
                            % (jo, ato))).get('KEN') or 0)

        iki = ' AND ' + _IKITERU
        d['kazu'] = {
            'zen': _ken(con, '1 = 1'),
            'zumen_gyo': _ken(con, _ZUMEN_GYO),
            'torikeshi': _ken(con, "%s = '0000' AND %s = '1'"
                              % (Q('WORKCD'), Q('KUBUN'))),
            'sagyo': ken(),
            'tori_sagyo': ken(' AND tk.SEIBAN IS NOT NULL'),
            'iki_sagyo': ken(iki),
            'tori_kanryo': ken(' AND tk.SEIBAN IS NOT NULL AND j.%s > 0'
                               % Q('KJSKBI')),
            'kanryo': ken(iki + ' AND j.%s > 0' % Q('KJSKBI')),
            'mikan': ken(iki + ' AND j.%s = 0' % Q('KJSKBI')),
            'shiji_nashi': ken(iki + ' AND j.%s = 0 AND j.%s = 0'
                               % (Q('KJSKBI'), Q('SIJIHI'))),
            'shiji_ari': ken(iki + ' AND j.%s = 0 AND j.%s > 0'
                             % (Q('KJSKBI'), Q('SIJIHI'))),
        }
        # 残っている作業（生きている項目・指示あり・未完了）を売上の有無で
        nokori = ('FROM CJISFP j LEFT JOIN AJUGFP u ON u.%s = j.%s%s'
                  ' WHERE %s AND %s AND j.%s = 0 AND j.%s > 0'
                  % (Q('SEIBAN'), Q('SEIBAN'), _tori_join(), _sagyo('j.'),
                     _IKITERU, Q('KJSKBI'), Q('SIJIHI')))
        d['kazu']['nokori_uriari'] = int(
            (_q1(con, 'SELECT COUNT(*) AS KEN ' + nokori + ' AND ' + _URI_ARI)
             ).get('KEN') or 0)
        d['kazu']['nokori'] = int(
            (_q1(con, 'SELECT COUNT(*) AS KEN ' + nokori + ' AND '
                 + _URI_NASHI)).get('KEN') or 0)

        # ── 図面の進み具合（項目ごと・取消でない・まだ売上が立っていない製番）
        zgyo = ('FROM CJISFP j LEFT JOIN AJUGFP u ON u.%s = j.%s'
                " WHERE j.%s = '0000' AND j.%s <> '1'"
                % (Q('SEIBAN'), Q('SEIBAN'), Q('WORKCD'), Q('KUBUN')))
        hako = {}
        for r in _q(con, 'SELECT j.%s AS Z, COUNT(*) AS KEN %s AND %s'
                    ' GROUP BY j.%s' % (Q('ZUMEN'), zgyo, _URI_NASHI,
                                        Q('ZUMEN'))):
            hako[(r['Z'] or '  ')] = int(r['KEN'] or 0)
        d['zumen'] = []
        for k in _ZU_JUN:                       # はしごは 0 件の段も出す
            d['zumen'].append({'cd': k.strip(), 'nm': zu.get(k.strip(), ''),
                               'ken': hako.pop(k, 0)})
        for k, n in sorted(hako.items()):      # 表に無い区分も黙って落とさない
            d['zumen'].append({'cd': k.strip(), 'nm': zu.get(k.strip(), ''),
                               'ken': n, 'shiranai': True})
        d['zumen_kei'] = sum(x['ken'] for x in d['zumen'])
        d['zumen_uriari'] = int(
            (_q1(con, 'SELECT COUNT(*) AS KEN ' + zgyo + ' AND '
                 + _URI_ARI)).get('KEN') or 0)

        # ── 作業（工程）ごとの実績
        gyo = _q(con, 'SELECT %s AS W, COUNT(*) AS KEN,'
                 ' SUM(CASE WHEN %s > 0 THEN 1 ELSE 0 END) AS KAN,'
                 ' SUM(%s) AS KOSU, MAX(%s) AS OWARI'
                 ' FROM CJISFP WHERE %s GROUP BY %s ORDER BY %s'
                 % (Q('WORKCD'), Q('KJSKBI'), Q('JSKOSU'), Q('KJSKBI'),
                    _SAGYO, Q('WORKCD'), Q('WORKCD')))
        for r in gyo:
            w = (r['W'] or '').strip()
            r['cd'] = w
            r['nm'] = sagyo.get(w, {}).get('nm', '')
            r['ken'] = int(r['KEN'] or 0)
            r['kan'] = int(r['KAN'] or 0)
            r['kosu'] = round(float(r['KOSU'] or 0), 1)
            r['owari'] = repo.dt(r.get('OWARI'))
        d['sagyo'] = gyo

        # ── 残っている作業（指示あり・まだ売上なし）を製番ごとに
        d['nokori'] = _q(con, cimdb.kagiri_sql(
            'SELECT j.%s AS SEIBAN, COUNT(*) AS KEN,'
            ' MIN(NULLIF(j.%s, 0)) AS YOTEI, MIN(j.%s) AS SHIJI,'
            ' MAX(u.%s) AS KENMEI, MAX(u.%s) AS NOUKI'
            ' %s AND %s GROUP BY j.%s'
            ' ORDER BY CASE WHEN MIN(NULLIF(j.%s, 0)) IS NULL THEN 1 ELSE 0 END,'
            ' MIN(NULLIF(j.%s, 0)), j.%s'
            % (Q('SEIBAN'), Q('KYOTEI'), Q('SIJIHI'), Q('KENMEI'),
               Q('LASTNK'), nokori, _URI_NASHI, Q('SEIBAN'), Q('KYOTEI'),
               Q('KYOTEI'), Q('SEIBAN')), kagiri))
        for r in d['nokori']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['kenmei'] = (r.get('KENMEI') or '').strip()
            r['yotei'] = repo.dt(r.get('YOTEI'))
            r['shiji'] = repo.dt(r.get('SHIJI'))
            r['nouki'] = repo.dt(r.get('NOUKI'))
            r['ken'] = int(r['KEN'] or 0)

        # ── 残っている作業を作業コードごとに
        waki = _q(con, 'SELECT j.%s AS W, COUNT(*) AS KEN %s AND %s'
                  ' GROUP BY j.%s ORDER BY COUNT(*) DESC'
                  % (Q('WORKCD'), nokori, _URI_NASHI, Q('WORKCD')))
        for r in waki:
            w = (r['W'] or '').strip()
            r['cd'] = w
            r['nm'] = sagyo.get(w, {}).get('nm', '')
            r['ken'] = int(r['KEN'] or 0)
        d['nokori_sagyo'] = waki
        d['kagiri'] = kagiri
        d['shoku_kazu'] = len(shoku)
        return d
    finally:
        con.close()


# ------------------------------------------------------------ 職場別の実績
def shokuba_ichiran(kagiri=60):
    """職場（実績職場）ごとの作業実績。件数の多い順。"""
    con = cimdb.connect()
    try:
        na = shokuba_mei(con)
        gyo = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS CD, COUNT(*) AS KEN, SUM(%s) AS KOSU,'
            ' MIN(NULLIF(%s, 0)) AS HAJIME, MAX(%s) AS OWARI'
            ' FROM CJISFP WHERE %s AND %s > 0 GROUP BY %s'
            ' ORDER BY COUNT(*) DESC'
            % (Q('JSKOFC'), Q('JSKOSU'), Q('KJSKBI'), Q('KJSKBI'),
               _SAGYO, Q('KJSKBI'), Q('JSKOFC')), kagiri))
        out = []
        for r in gyo:
            cd = (r['CD'] or '').strip()
            if not cd:
                continue                       # 実績職場が空の行は職場別に出せない
            r['cd'] = cd
            r['nm'] = na.get(cd, '')
            r['ken'] = int(r['KEN'] or 0)
            r['kosu'] = round(float(r['KOSU'] or 0), 1)
            r['hajime'] = repo.dt(r.get('HAJIME'))
            r['owari'] = repo.dt(r.get('OWARI'))
            out.append(r)
        kei = _q1(con, 'SELECT COUNT(*) AS KEN, SUM(%s) AS KOSU FROM CJISFP'
                  ' WHERE %s AND %s > 0' % (Q('JSKOSU'), _SAGYO, Q('KJSKBI')))
        kara = _ken(con, _SAGYO + ' AND %s > 0 AND (%s IS NULL OR %s = %s)'
                    % (Q('KJSKBI'), Q('JSKOFC'), Q('JSKOFC'), "'    '"))
        return {'gyo': out, 'kagiri': kagiri,
                'kei': {'ken': int(kei.get('KEN') or 0),
                        'kosu': round(float(kei.get('KOSU') or 0), 1)},
                'shokuba_nashi': kara}
    finally:
        con.close()


def shokuba_hitotsu(cd, kagiri=40):
    """職場1つぶん。作業ごとの内訳と、製番ごとのまとめ。"""
    cd = (cd or '').strip()
    if not cd:
        return None
    con = cimdb.connect()
    try:
        na, sagyo = shokuba_mei(con), sagyo_mei(con)
        where = ('%s AND %s > 0 AND %s = ?'
                 % (_SAGYO, Q('KJSKBI'), Q('JSKOFC')))
        kei = _q1(con, 'SELECT COUNT(*) AS KEN, SUM(%s) AS KOSU,'
                  ' MIN(NULLIF(%s, 0)) AS HAJIME, MAX(%s) AS OWARI'
                  ' FROM CJISFP WHERE %s'
                  % (Q('JSKOSU'), Q('KJSKBI'), Q('KJSKBI'), where),
                  (cd.ljust(4),))
        if not int(kei.get('KEN') or 0):
            return None
        d = {'cd': cd, 'nm': na.get(cd, ''),
             'kei': {'ken': int(kei.get('KEN') or 0),
                     'kosu': round(float(kei.get('KOSU') or 0), 1),
                     'hajime': repo.dt(kei.get('HAJIME')),
                     'owari': repo.dt(kei.get('OWARI'))}}
        d['sagyo'] = _q(con, 'SELECT %s AS W, COUNT(*) AS KEN, SUM(%s) AS KOSU'
                        ' FROM CJISFP WHERE %s GROUP BY %s'
                        ' ORDER BY COUNT(*) DESC'
                        % (Q('WORKCD'), Q('JSKOSU'), where, Q('WORKCD')),
                        (cd.ljust(4),))
        for r in d['sagyo']:
            w = (r['W'] or '').strip()
            r['cd'] = w
            r['nm'] = sagyo.get(w, {}).get('nm', '')
            r['ken'] = int(r['KEN'] or 0)
            r['kosu'] = round(float(r['KOSU'] or 0), 1)
        d['nen'] = _q(con, 'SELECT %s AS Y, COUNT(*) AS KEN, SUM(%s) AS KOSU'
                      ' FROM CJISFP WHERE %s GROUP BY %s ORDER BY %s DESC'
                      % (_toshi(), Q('JSKOSU'), where, _toshi(), _toshi()),
                      (cd.ljust(4),))
        for r in d['nen']:
            r['nen'] = int(r['Y'] or 0)
            r['ken'] = int(r['KEN'] or 0)
            r['kosu'] = round(float(r['KOSU'] or 0), 1)
        jwhere = ('%s AND j.%s > 0 AND j.%s = ?'
                  % (_sagyo('j.'), Q('KJSKBI'), Q('JSKOFC')))
        d['seiban'] = _q(con, cimdb.kagiri_sql(
            'SELECT j.%s AS SEIBAN, COUNT(*) AS KEN, SUM(j.%s) AS KOSU,'
            ' MAX(j.%s) AS OWARI, MAX(u.%s) AS KENMEI'
            ' FROM CJISFP j LEFT JOIN AJUGFP u ON u.%s = j.%s'
            ' WHERE %s GROUP BY j.%s ORDER BY MAX(j.%s) DESC'
            % (Q('SEIBAN'), Q('JSKOSU'), Q('KJSKBI'), Q('KENMEI'),
               Q('SEIBAN'), Q('SEIBAN'),
               jwhere, Q('SEIBAN'), Q('KJSKBI')), kagiri), (cd.ljust(4),))
        for r in d['seiban']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['kenmei'] = (r.get('KENMEI') or '').strip()
            r['ken'] = int(r['KEN'] or 0)
            r['kosu'] = round(float(r['KOSU'] or 0), 1)
            r['owari'] = repo.dt(r.get('OWARI'))
        d['kagiri'] = kagiri
        return d
    finally:
        con.close()


def _toshi():
    """完了実績日（9(08)）の年の部分。ＳＱＬ Ｓｅｒｖｅｒ でも同じ式で通る。"""
    return 'CAST(%s / 10000 AS INT)' % Q('KJSKBI')


# ------------------------------------------------------- 設計工数（標準と実績）
# 製番別設計実績ファイル（ＣＳＴＬＦＰ）の実績欄が、作業実績ファイル
# （ＣＪＩＳＦＰ）のどの作業コードの合計なのかは、**全製番で足し合わせて
# 突き合わせて確かめた**（2026-12-21 実測。2,885製番 × 6欄 ＝ 17,310件の
# うち、食い違うのは製番 9-21118 の「製図 新規実績」1件だけ）。
_KOSU = [
    ('打図', 'UTIHKO', 'UTIJK1', 'UTIJK2', ['1110', '1120'], ['1111', '1121']),
    ('承図', 'SYOHKO', 'SYOJK1', 'SYOJK2', ['1220'], ['1221']),
    ('製図', 'SEIHKO', 'SEIJK1', 'SEIJK2', ['1400'], ['1401', '1411']),
]


def _f(v):
    return round(float(v or 0), 1)


def kosu(kagiri=40):
    con = cimdb.connect()
    try:
        sagyo = sagyo_mei(con)
        d = {'kagiri': kagiri}
        fro = ('FROM CSTLFP t LEFT JOIN AJUGFP u ON u.%s = t.%s'
               % (Q('SEIBAN'), Q('SEIBAN')))
        erabi = ', '.join(
            'SUM(t.%s) AS %s, SUM(t.%s) AS %s, SUM(t.%s) AS %s'
            % (Q(h), h, Q(j1), j1, Q(j2), j2)
            for _n, h, j1, j2, _a, _b in _KOSU)

        def matome(cond):
            r = _q1(con, 'SELECT COUNT(*) AS KEN, %s %s WHERE %s'
                    % (erabi, fro, cond))
            out = {'ken': int(r.get('KEN') or 0), 'gyo': []}
            for nm, h, j1, j2, _a, _b in _KOSU:
                hh, a, b = _f(r.get(h)), _f(r.get(j1)), _f(r.get(j2))
                out['gyo'].append({'nm': nm, 'hyojun': hh, 'shinki': a,
                                   'henko': b, 'jisseki': round(a + b, 1),
                                   'wari': (round(100.0 * (a + b) / hh, 1)
                                            if hh else None)})
            return out

        d['uriari'] = matome(_URI_ARI)
        d['urinashi'] = matome('t.%s IS NOT NULL AND %s'
                               % (Q('SEIBAN'), _URI_NASHI))
        d['zen'] = matome('1 = 1')

        # ── 突き合わせ（ＣＳＴＬＦＰ の実績欄 ⇄ ＣＪＩＳＦＰ の作業工数）
        d['awase'] = []
        for nm, _h, j1, j2, a, b in _KOSU:
            for ran, col, ws in (('新規実績', j1, a), ('変更実績', j2, b)):
                inl = ', '.join("'%s'" % w for w in ws)
                sub = ('SELECT %s AS SEIBAN, SUM(%s) AS K FROM CJISFP'
                       ' WHERE %s IN (%s) AND %s <> \'1\' GROUP BY %s'
                       % (Q('SEIBAN'), Q('JSKOSU'), Q('WORKCD'), inl,
                          Q('KUBUN'), Q('SEIBAN')))
                chi = _q(con, cimdb.kagiri_sql(
                    'SELECT t.%s AS SEIBAN, t.%s AS T, COALESCE(j.K, 0) AS J'
                    ' FROM CSTLFP t LEFT JOIN (%s) j ON j.SEIBAN = t.%s'
                    ' WHERE ABS(t.%s - COALESCE(j.K, 0)) > 0.05 ORDER BY t.%s'
                    % (Q('SEIBAN'), Q(col), sub, Q('SEIBAN'), Q(col),
                       Q('SEIBAN')), 20))
                for x in chi:
                    x['seiban'] = (x.get('SEIBAN') or '').strip()
                    x['seiban_h'] = repo.sb(x.get('SEIBAN'))
                    x['t'] = _f(x.get('T'))
                    x['j'] = _f(x.get('J'))
                r = {'CHIGAU': len(chi)}
                kei = _q1(con, 'SELECT SUM(t.%s) AS T, SUM(COALESCE(j.K, 0))'
                          ' AS J FROM CSTLFP t LEFT JOIN (%s) j'
                          ' ON j.SEIBAN = t.%s' % (Q(col), sub, Q('SEIBAN')))
                d['awase'].append({
                    'nm': '%s %s' % (nm, ran), 'col': col,
                    'sagyo': ['%s %s' % (w, sagyo.get(w, {}).get('nm', ''))
                              for w in ws],
                    'cstl': _f(kei.get('T')), 'cjis': _f(kei.get('J')),
                    'chigau': int(r.get('CHIGAU') or 0), 'kuwashiku': chi})
        d['awase_kei'] = len(d['awase']) * d['zen']['ken']
        d['awase_chigau'] = sum(x['chigau'] for x in d['awase'])

        # ── 製番ごと（売上が立っている＝終わっている製番・実績の多い順）
        jkei = ' + '.join('t.%s + t.%s' % (Q(j1), Q(j2))
                          for _n, _h, j1, j2, _a, _b in _KOSU)
        hkei = ' + '.join('t.%s' % Q(h) for _n, h, _1, _2, _a, _b in _KOSU)
        d['seiban'] = _q(con, cimdb.kagiri_sql(
            'SELECT t.%s AS SEIBAN, %s AS HYOJUN, %s AS JISSEKI,'
            ' u.%s AS KENMEI %s WHERE %s AND (%s) > 0'
            ' ORDER BY (%s) DESC'
            % (Q('SEIBAN'), hkei, jkei, Q('KENMEI'), fro, _URI_ARI, jkei,
               jkei), kagiri))
        for r in d['seiban']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['kenmei'] = (r.get('KENMEI') or '').strip()
            r['hyojun'] = _f(r.get('HYOJUN'))
            r['jisseki'] = _f(r.get('JISSEKI'))
            r['wari'] = (round(100.0 * r['jisseki'] / r['hyojun'], 1)
                         if r['hyojun'] else None)
        return d
    finally:
        con.close()
