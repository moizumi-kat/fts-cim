# -*- coding: utf-8 -*-
"""営業の流れ（見積 → 受注）を、実データで1本つないで見せる。

茂泉様のご指示（2026-12-19）
  「どんな感じでシステムが出来上がるのを我々として一番興味があります。
    データの精度は相当上がっていると思うので、詳細のところは後に回し、
    画面作りに進んでもらえませんか？　そうすることで現場で必要な機能や
    画面の確認を行い、今の縮小版を作り上げ、第一段階の終了としたい」

■ ここが受け持つこと
  工程を1本ずつ動かす道具（/ugokasu）は「1工程＝1画面」までで、
  **見積№や製番が次の工程へ渡らない**。現場が見たいのは
  「この案件が、見積から受注までどう流れるか」なので、
  **1件の見積を選んで、関わる工程と実データを順に並べる**ようにする。

■ つながりは推測していない（実データで確かめた・2026-12-19）
  見積鑑 ＡＪＢＧＦＰ          12,955件
  受注鑑 ＡＪＵＧＦＰ           5,414件（**全件**の見積№が見積鑑に在る）
  ・ＡＪＵＧＦＰ.ＭＩＴＵＮＯ → 見積№（受注 → 見積）
  ・ＡＪＵＧＦＰ.ＳＥＩＢＡＮ → 製番（受注の背番号。以後の工程はこれで動く）
  ・ＡＪＢＫＦＰ.ＪＹＵＫＯＵ／ＳＥＩＢＡＮ → その見積項目が
    どの受注項目になったか（**項目単位**でも追える）
  ・ＡＪＵＫＦＰ.ＭＩＴＫＯＢ → 逆向き（受注項目 → 見積項番）

■ 出すのは実データだけ
  無い所は「まだ受注になっていません」と書く。
  それらしい値を埋めない（方針1-3「迷ったら安全側」）。
"""
from . import db as cimdb

# ── 流れの段（工程表の番号つき）──────────────────────────
#   no      … 405工程の番号（画面の左の並びと同じ）
#   na      … 工程名
#   te      … 'honban' 入力までできる画面／'kakunin' 動かして見るだけ／
#              'hyo' 実データを表から見せる／'chouhyou' 帳票で画面が無い／
#              'nashi' 原文が無くてまだ動かせない
SODAN = [
    {'no': 1,  'na': '見積登録（鑑）',       'te': 'honban'},
    {'no': 1,  'na': '見積登録（項目）',     'te': 'kakunin'},
    {'no': 1,  'na': '見積登録（項目明細）', 'te': 'kakunin'},
    {'no': 2,  'na': '見積書出力',           'te': 'chouhyou'},
    {'no': 15, 'na': '仮受注登録処理',       'te': 'kakunin'},
    {'no': 16, 'na': '納期・塗色入力',       'te': 'kakunin'},
    {'no': 22, 'na': '新規受注一覧照会',     'te': 'kakunin'},
]


def _hitotsu(con, sql, hiki=()):
    r = cimdb.q(con, sql, hiki)
    return dict(r[0]) if r else None


def _na(con, cd):
    """取引先コード → 取引名漢字（ＡＴＯＲＭＰ）。無ければ空。"""
    cd = (cd or '').strip()
    if not cd:
        return ''
    r = _hitotsu(con, 'SELECT %s AS n FROM ATORMP WHERE %s = ?'
                 % (cimdb.Q('TORNAS'), cimdb.Q('TORICD')), (cd,))
    return (r['n'] or '').strip() if r else ''


def _tan(con, bsyo, tan):
    """部所コード＋担当者係コード → 部所名・担当者名（ＡＳＯＳＭＰ）。"""
    bsyo, tan = (bsyo or '').strip(), (tan or '').strip()
    if not bsyo:
        return '', ''
    r = _hitotsu(con, 'SELECT %s AS b, %s AS t FROM ASOSMP WHERE %s = ? AND %s = ?'
                 % (cimdb.Q('BSYNAM'), cimdb.Q('TANNAM'),
                    cimdb.Q('BSYOCD'), cimdb.Q('TANCD')), (bsyo, tan))
    if not r:
        r = _hitotsu(con, 'SELECT %s AS b, %s AS t FROM ASOSMP WHERE %s = ?'
                     % (cimdb.Q('BSYNAM'), cimdb.Q('TANNAM'), cimdb.Q('BSYOCD')),
                     (bsyo,))
    if not r:
        return '', ''
    return (r['b'] or '').strip(), (r['t'] or '').strip()


def ichiran(q='', dake_jutyu=False, kagiri=40):
    """見積をさがす。件名・見積№・顧客名の部分一致。

       `dake_jutyu` ＝ 受注になったものだけ（流れを最後まで見たいとき）。
    """
    con = cimdb.connect()
    try:
        Q = cimdb.Q
        hon = ('SELECT g.%s AS MITUNO, g.%s AS KENME1, g.%s AS KENME2,'
               ' g.%s AS CRTBSY, g.%s AS CRTKKR, g.%s AS MITGAK,'
               ' g.%s AS IRAICD,'
               ' (SELECT MAX(k.%s) FROM AJBKFP k WHERE k.%s = g.%s'
               "  AND LTRIM(RTRIM(k.%s)) <> '') AS SEIBAN"
               ' FROM AJBGFP g'
               % (Q('MITUNO'), Q('KENME1'), Q('KENME2'), Q('CRTBSY'),
                  Q('CRTKKR'), Q('MITGAK_1'), Q('IRAICD'),
                  Q('SEIBAN'), Q('MITUNO'), Q('MITUNO'), Q('SEIBAN')))
        joken, hiki = [], []
        q = (q or '').strip()
        if q:
            joken.append('(g.%s LIKE ? OR g.%s LIKE ? OR g.%s LIKE ?)'
                         % (Q('MITUNO'), Q('KENME1'), Q('KNMEIK')))
            hiki += ['%' + q + '%'] * 3
        if dake_jutyu:
            # 受注まで進んだ＝見積項目に製番が入っている（受注鑑は
            # いま動いているぶんだけなので、そちらで絞ると取りこぼす）
            joken.append("EXISTS (SELECT 1 FROM AJBKFP k WHERE k.%s = g.%s"
                         " AND LTRIM(RTRIM(k.%s)) <> '')"
                         % (Q('MITUNO'), Q('MITUNO'), Q('SEIBAN')))
        if joken:
            hon += ' WHERE ' + ' AND '.join(joken)
        hon += ' ORDER BY g.%s DESC' % Q('MITUNO')
        gyo = [dict(r) for r in cimdb.q(con, cimdb.kagiri_sql(hon, kagiri),
                                        tuple(hiki))]
        for d in gyo:
            d['irainm'] = _na(con, d.get('IRAICD'))
            d['SEIBAN'] = (d.get('SEIBAN') or '').strip()
        kazu = {
            'mitsumori': cimdb.q1(con, 'SELECT COUNT(*) AS n FROM AJBGFP')['n'],
            'jutyu': cimdb.q1(con, 'SELECT COUNT(DISTINCT %s) AS n FROM AJBKFP'
                              " WHERE LTRIM(RTRIM(%s)) <> ''"
                              % (cimdb.Q('MITUNO'), cimdb.Q('SEIBAN')))['n'],
            'ima': cimdb.q1(con, 'SELECT COUNT(*) AS n FROM AJUGFP')['n'],
        }
        return gyo, kazu
    finally:
        con.close()


def nagare(mituno):
    """見積1件ぶんの流れ。鑑・項目・明細・受注・受注項目を実データで集める。"""
    con = cimdb.connect()
    try:
        Q = cimdb.Q
        g = _hitotsu(con, 'SELECT * FROM AJBGFP WHERE %s = ?' % Q('MITUNO'),
                     (mituno,))
        if not g:
            return None
        d = {'mituno': mituno, 'kagami': g}

        # 鑑の見出し（コードは名前に直して出す。直せないものはコードのまま）
        d['irainm'] = _na(con, g.get('IRAICD'))
        d['sesynm'] = _na(con, g.get('SESYCD'))
        d['sekenm'] = _na(con, g.get('SEKECD'))
        d['kengnm'] = _na(con, g.get('KENGCD'))
        d['bsyonm'], d['tannm'] = _tan(con, g.get('CRTBSY'), g.get('CRTKKR'))

        # 項目（ＡＪＢＫＦＰ）。受注項目・製番が入っていれば「受注へ進んだ」印。
        retsu = ('MITKOB', 'JYUKOU', 'SEIBAN', 'STATUS', 'SEIKBN_1',
                 'MITSEM_1', 'SEIMEI_1', 'SURYO__1', 'TANICD_1',
                 'KMKIN1_1', 'KMKIN2_1', 'KMKIN3_1',
                 'KMKIN4_1', 'KMKIN5_1', 'KMKIN6_1')
        ko = []
        for r in cimdb.q(con, cimdb.kagiri_sql(
                'SELECT %s FROM AJBKFP WHERE %s = ? ORDER BY %s'
                % (', '.join(Q(x) for x in retsu), Q('MITUNO'), Q('MITKOB')),
                200), (mituno,)):
            x = dict(r)
            x['kingaku'] = sum(int(x.get('KMKIN%d_1' % i) or 0)
                               for i in range(1, 7))
            ko.append(x)
        d['koumoku'] = ko
        d['koumoku_zen'] = cimdb.q1(
            con, 'SELECT COUNT(*) AS n FROM AJBKFP WHERE %s = ?'
            % Q('MITUNO'), (mituno,))['n']
        d['meisai_zen'] = cimdb.q1(
            con, 'SELECT COUNT(*) AS n FROM AJBMFP WHERE %s = ?'
            % Q('MITUNO'), (mituno,))['n']

        # ── 受注へ進んだか ────────────────────────────
        #   ■ 受注鑑（ＡＪＵＧＦＰ）だけ見ると取りこぼす（2026-12-19 実測）
        #     見積鑑               12,955件
        #     項目に製番が入る見積   5,634件 ＝ 受注まで進んだ案件
        #       うち受注鑑にある     5,411件（＝いま動いている受注）
        #       うち受注管理にある   5,596件（ＪＹＵＫＡＮＦＰ・完了分も残る）
        #       どちらにも無い           0件
        #     受注鑑は**いま動いているぶんだけ**で、終わった製番は落ちている。
        #     例：見積 92840026 の製番 928015 は受注鑑に無いが、
        #         受注管理・受注残・原価・売上の各ファイルには在る。
        #     そこで **製番は見積項目（ＡＪＢＫＦＰ.ＳＥＩＢＡＮ）から取り**、
        #     受注鑑→受注管理の順に引く。無い所は無いと書く。
        seiban = ''
        for x in ko:
            if (x.get('SEIBAN') or '').strip():
                seiban = x['SEIBAN'].strip()
                break
        if not seiban:
            r = _hitotsu(con, cimdb.kagiri_sql(
                'SELECT %s AS s FROM AJBKFP WHERE %s = ?'
                " AND LTRIM(RTRIM(%s)) <> ''"
                % (Q('SEIBAN'), Q('MITUNO'), Q('SEIBAN')), 1),
                (mituno,))
            seiban = ((r or {}).get('s') or '').strip()
        d['seiban'] = seiban
        u = None
        if seiban:
            u = _hitotsu(con, 'SELECT * FROM AJUGFP WHERE %s = ?' % Q('SEIBAN'),
                         (seiban,))
        if u is None:
            u = _hitotsu(con, 'SELECT * FROM AJUGFP WHERE %s = ?' % Q('MITUNO'),
                         (mituno,))
        d['jutyu'] = u
        d['jutyu_koumoku'] = []
        # 受注鑑に無い製番は受注管理（年度別・完了分も残る）から見出しを出す
        d['kanri'] = None
        if seiban and u is None:
            d['kanri'] = _hitotsu(
                con, 'SELECT * FROM JYUKANFP WHERE %s = ? ORDER BY %s DESC'
                % (Q('SEIBAN'), Q('NENDO')), (seiban,))
            if d['kanri']:
                d['kanri_tori'] = _na(con, d['kanri'].get('TORICD'))
        if u:
            seiban = (u.get('SEIBAN') or '').strip() or seiban
            d['seiban'] = seiban
            d['jcyunm'] = _na(con, u.get('JCYUCD'))
            d['dengnm'] = _na(con, u.get('DENGCD'))
            ur = ('JYUKOU', 'MITKOB', 'SEIMEI', 'SURYO', 'TANICD', 'SEIKBN',
                  'JYOTEI', 'HYOJUN', 'GENDO', 'GAIMEN', 'NAIMEN', 'TOBURA',
                  'MAKATU', 'KANNOK', 'TKENBI')
            d['jutyu_koumoku'] = [dict(r) for r in cimdb.q(con, cimdb.kagiri_sql(
                'SELECT %s FROM AJUKFP WHERE %s = ? ORDER BY %s'
                % (', '.join(Q(x) for x in ur), Q('SEIBAN'), Q('JYUKOU')),
                200), (seiban,))]
            d['jutyu_koumoku_zen'] = cimdb.q1(
                con, 'SELECT COUNT(*) AS n FROM AJUKFP WHERE %s = ?'
                % Q('SEIBAN'), (seiban,))['n']
        return d
    finally:
        con.close()
