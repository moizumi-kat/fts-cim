# -*- coding: utf-8 -*-
"""製番カルテ ＝ 1つの製番を**全部門ぶん1枚で**見る。

茂泉様ご指示（2026-12-20）「他にも作れる画面があればドシドシと作って下さい」

■ なぜこれを作るか
  実データは**製番**で全部門がつながっている。受注してからの
  作図・手配・製造・原価・売上は、どれも製番がキー（2.4184）。
  ところが現行の画面は工程ごとに分かれていて、
  **1つの案件がいまどうなっているか**を1枚で見るところが無い。

■ 出すのは実データだけ
  表に無いものは「ありません」と書く。それらしい値を埋めない
  （方針1-3「迷ったら安全側」）。
  列の意味は**ファイル定義体の和名**をそのまま使う（こちらで考えた
  名前は1つも無い）。

■ 実測（製番 3-21113 聖路加ガーデン・2026-12-20）
  受注項目 358／作業実績 3,630／部品手配 12,707／入庫 1,395／
  ユニット 981／売上計上 1,973。
"""
from . import db as cimdb
from . import repo
from . import sekkei

Q = cimdb.Q


_SHIPPAI = []          # 読めなかった問い合わせ（画面に出して隠さない）


def _q(con, sql, hiki=()):
    """読めなかったときは**黙って空にしない**。

       ■ なぜ（2026-12-20 実測）
         原価の列名を当てずっぽうで書いていて（SYUZAI／HOZAI。本当は
         SYZAI__1／HOZAI__1）、例外を握りつぶしていたので
         **原価だけ空の画面**が出た。空は「データが無い」と読めてしまう。
         読めなかったことを残して、画面にそう書く。
    """
    try:
        return [dict(r) for r in cimdb.q(con, sql, hiki)]
    except Exception as e:
        _SHIPPAI.append('%s: %s' % (type(e).__name__, str(e)[:120]))
        return []


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else None


def _kazu(con, hyo, seiban, retsu='SEIBAN'):
    r = _q1(con, 'SELECT COUNT(*) AS n FROM %s WHERE %s = ?'
            % (Q(hyo), Q(retsu)), (seiban,))
    return (r or {}).get('n') or 0


def ichiran(q='', kagiri=40):
    """製番をさがす（製番・件名・受注先名）。"""
    con = cimdb.connect()
    try:
        hon = ('SELECT %s AS SEIBAN, %s AS MITUNO, %s AS KENMEI,'
               ' %s AS JCYUCD, %s AS JYOTEI, %s AS LASTNK, %s AS JYOKBN'
               ' FROM AJUGFP'
               % (Q('SEIBAN'), Q('MITUNO'), Q('KENMEI'), Q('JCYUCD'),
                  Q('JYOTEI'), Q('LASTNK'), Q('JYOKBN')))
        hiki = ()
        q = (q or '').strip()
        if q:
            hon += (' WHERE %s LIKE ? OR %s LIKE ?'
                    % (Q('SEIBAN'), Q('KENMEI')))
            hiki = (repo.key(q) + '%', '%' + q + '%')
        hon += ' ORDER BY %s DESC' % Q('SEIBAN')
        gyo = _q(con, cimdb.kagiri_sql(hon, kagiri), hiki)
        for d in gyo:
            d['seiban_h'] = repo.sb(d.get('SEIBAN'))
            d['lastnk_h'] = repo.dt(d.get('LASTNK'))
            d['jcyunm'] = _torinm(con, d.get('JCYUCD'))
        zen = (_q1(con, 'SELECT COUNT(*) AS n FROM AJUGFP') or {}).get('n') or 0
        return gyo, zen
    finally:
        con.close()


def _torinm(con, cd):
    cd = (cd or '').strip()
    if not cd:
        return ''
    r = _q1(con, 'SELECT %s AS n FROM ATORMP WHERE %s = ?'
            % (Q('TORNAS'), Q('TORICD')), (cd,))
    return ((r or {}).get('n') or '').strip()


def karute(seiban):
    """製番1つぶんの全部門まとめ。無ければ None。"""
    s = repo.key(seiban)
    if not s:
        return None
    del _SHIPPAI[:]
    con = cimdb.connect()
    try:
        d = {'seiban': s, 'seiban_h': repo.sb(s)}
        # ── 受注鑑（いま動いているもの）／無ければ受注管理（完了も残る）
        u = _q1(con, 'SELECT * FROM AJUGFP WHERE %s = ?' % Q('SEIBAN'), (s,))
        d['jutyu'] = u
        d['kanri'] = None
        if u is None:
            d['kanri'] = _q1(
                con, 'SELECT * FROM JYUKANFP WHERE %s = ? ORDER BY %s DESC'
                % (Q('SEIBAN'), Q('NENDO')), (s,))
        atama = u or d['kanri']
        if atama is None:
            return None
        d['kenmei'] = (atama.get('KENMEI') or '').strip()
        d['mituno'] = (atama.get('MITUNO') or '').strip()
        d['jcyunm'] = _torinm(con, atama.get('JCYUCD') or atama.get('TORICD'))
        d['lastnk'] = repo.dt(atama.get('LASTNK'))

        # ── 営業：受注項目
        d['jutyu_kazu'] = _kazu(con, 'AJUKFP', s)
        d['jutyu_koumoku'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s FROM AJUKFP WHERE %s = ? ORDER BY %s'
            % (', '.join(Q(x) for x in
                         ('JYUKOU', 'SEIMEI', 'SURYO', 'SEIKBN', 'JYOTEI',
                          'HYOJUN', 'GAIMEN', 'KANNOK')),
               Q('SEIBAN'), Q('JYUKOU')), 12), (s,))
        for r in d['jutyu_koumoku']:
            r['kannok_h'] = repo.dt(r.get('KANNOK'))

        # ── 設計・作図：工数（標準と実績）
        d['zumen'] = _q1(con, 'SELECT * FROM CSTLFP WHERE %s = ?'
                         % Q('SEIBAN'), (s,))

        # ── 製造：作業実績（職場ごとにまとめる）
        #   ★作業コード 0000 の行は**作業ではない**。項目ごとにちょうど1本
        #     あって、その項目の図面状況区分を持つだけ（2026-12-21 実測。
        #     0000 の行 82,285件 ＝ 製番項目の数と一致）。
        #     数にも職場別にも混ぜない。取消（取消区分1）も分けて数える。
        d['zenbu_kazu'] = _kazu(con, 'CJISFP', s)
        d['zumen_gyo_kazu'] = int((_q1(
            con, "SELECT COUNT(*) AS n FROM CJISFP WHERE %s = ?"
            " AND %s = '0000'" % (Q('SEIBAN'), Q('WORKCD')), (s,))
            or {}).get('n') or 0)
        d['torikeshi_kazu'] = int((_q1(
            con, "SELECT COUNT(*) AS n FROM CJISFP WHERE %s = ?"
            " AND %s = '1'" % (Q('SEIBAN'), Q('KUBUN')), (s,))
            or {}).get('n') or 0)
        #   ★取消区分 1 の行は**全部が 0000 の行**（2026-12-21 実測。
        #     14,032件が一致）。取消は「項目が取消」という印なので、
        #     0000 の数から**さらに引くと二重引き**になる。
        d['sagyo_kazu'] = d['zenbu_kazu'] - d['zumen_gyo_kazu']
        d['sagyo'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS OFC, COUNT(*) AS KEN, SUM(%s) AS KOSU,'
            ' MIN(NULLIF(%s, 0)) AS HAJIME, MAX(%s) AS OWARI'
            " FROM CJISFP WHERE %s = ? AND %s <> '0000'"
            ' GROUP BY %s ORDER BY COUNT(*) DESC'
            % (Q('SJIOFC'), Q('JSKOSU'), Q('TJSKBI'), Q('KJSKBI'),
               Q('SEIBAN'), Q('WORKCD'), Q('SJIOFC')), 15), (s,))
        # 職場コード4桁＝組織マスタの部所2桁＋係2桁（sekkei.shokuba_mei）
        shoku = sekkei.shokuba_mei(con)
        for r in d['sagyo']:
            r['hajime_h'] = repo.dt(r.get('HAJIME'))
            r['owari_h'] = repo.dt(r.get('OWARI'))
            r['ofc'] = (r.get('OFC') or '').strip()
            r['ofc_nm'] = shoku.get(r['ofc'], '')
        d['unit_kazu'] = _kazu(con, 'CUNIFP', s)

        # ── 購買：手配・入庫・支払
        d['tehai_kazu'] = _kazu(con, 'FSKKMP', s)
        d['nyuko_kazu'] = _kazu(con, 'FNYUJP', s)
        d['nyuko'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s FROM FNYUJP WHERE %s = ? ORDER BY %s DESC'
            % (', '.join(Q(x) for x in
                         ('NYUKBI', 'HINMEI', 'NYUSUR', 'NYUTNK', 'SIRECD')),
               Q('SEIBAN'), Q('NYUKBI')), 10), (s,))
        for r in d['nyuko']:
            r['nyukbi_h'] = repo.dt(r.get('NYUKBI'))
            r['sirenm'] = _torinm(con, r.get('SIRECD'))
        d['shiharai_kazu'] = _kazu(con, 'FSHRFP', s)

        # ── 原価
        #   ★ここは**自分で組まない**。費目の積み上げは GENKA1CS.COB を
        #     写した `cobol/genka1cs.py` があり、原価項目情報(1)〜(4)の
        #     意味は村上様ご回答で確定している（(1)標準 (2)限度
        #     (3)新規実績 (4)変更実績）。同じものを2通りに書くと必ずずれる。
        d['genka_kazu'] = _kazu(con, 'AGEKFP', s)
        d['yosan'] = repo.yosan(con, s)
        if d['yosan']:
            m = d['yosan'].get('meisai') or []
            d['genka_kei'] = {
                'sougenka': sum(int(x.get('sougenka') or 0) for x in m),
                'jikkou': sum(int(x.get('jikkou') or 0) for x in m),
                'jisseki': sum(int(x.get('jisseki') or 0) for x in m),
            }
        d['sagaku'] = _q1(con, 'SELECT * FROM KSAGAKFP WHERE %s = ?'
                          % Q('SEIBAN'), (s,))

        # ── 売上：計上
        #   ★2026-12-21 直した。ここは ＺＫＥＩＪＯＦＰ を「売上 計上」として
        #     読んでいたが、ＺＫＥＩＪＯＦＰ は **増減実績計上ファイル**で
        #     売上のファイルではない（製番 3-21113 で 1,973件・996,635,824 に
        #     なり、受注鑑の売上 151,033,824 と桁が合わなかった）。
        #     売上計上ファイルは **ＵＫＥＩＪＯＦＰ**。両方を別々に出す。
        d['uriage_kazu'] = _kazu(con, 'UKEIJOFP', s)
        d['uriage'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS HI, COUNT(*) AS KEN, SUM(%s) AS GAKU'
            ' FROM UKEIJOFP WHERE %s = ? GROUP BY %s ORDER BY %s DESC'
            % (Q('JKHIZK'), Q('JKGAKU'), Q('SEIBAN'), Q('JKHIZK'),
               Q('JKHIZK')), 10), (s,))
        d['zougen_kazu'] = _kazu(con, 'ZKEIJOFP', s)
        d['zougen'] = _q(con, cimdb.kagiri_sql(
            'SELECT %s AS HI, COUNT(*) AS KEN, SUM(%s) AS GAKU'
            ' FROM ZKEIJOFP WHERE %s = ? GROUP BY %s ORDER BY %s DESC'
            % (Q('JKHIZK'), Q('ZGAKU'), Q('SEIBAN'), Q('JKHIZK'),
               Q('JKHIZK')), 10), (s,))
        for r in d['uriage'] + d['zougen']:
            r['hi_h'] = repo.dt(r.get('HI'))
        d['yomenai'] = list(_SHIPPAI)
        return d
    finally:
        con.close()
