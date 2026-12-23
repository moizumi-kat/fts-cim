# -*- coding: utf-8 -*-
"""納期・出荷の画面。

   ■ どのファイルを読むか（行数は 2026-12-23 の実測）
       NOKIKBSF 納期物件管理ファイル１ 3,024件 … **５日締切り分**
       NOKIBKSF 納期物件管理ファイル１ 2,554件 … **２０締め分**
       NOKIIDSF 納期移動ファイル      13,455件 … 納期が動いた金額
       NOKIJTSF 納期管理実績ファイル   2,461件 … 売上・出図の実績
       CSSJFP   出荷指示ファイル         320件
       CTSJFP   取消出荷指示ファイル    8,099件
       CJSHFP   出荷実績ヘッダーファイル 16,368件
       CSJRFP   出荷実績累積ファイル    1,973件

   ■ 同じ和名の２本（NOKIKBSF と NOKIBKSF）は締日が違う
     現行のＣＬの見出しにそう書いてある（推測ではない）：
       PNNOKI71.CL 「納期物件管理ファイル作成（５日締切り分）」→ NOKIKBL1(NOKIKBSF)
       NOKICL20.CL 「納期物件管理ファイル作成（２０締め時）」  → NOKIBKL1(NOKIBKSF)
     作るのは NNOKI71S.COB / NOKIK51S.COB。どちらも
       受注ファイル(AJUKFL2)＋作業実績ファイル(CJISFL1) を読んで
       製番＋項目ごとに1行を書く。

   ■ このファイルは**締日の写し**（スナップショット）
     受注ファイル・作業実績ファイルは今の姿だが、納期物件管理ファイルは
     締めた時点の姿なので、突き合わせると差が出る。**差が出ること自体は誤りではない**。
     実測（点検/chk_noki.py）で向きを確かめた：
       ・ファイルの中だけの辻褄（区分03-06と保存日付、区分01・02の先出納期＝完成品納期、
         区分01の実先出納期ゼロ）は **5,578行すべてぴたり**（食い違い0）
       ・今の作業実績と比べて日付が違う行は 41（５日締）／258（２０締）で、
         **全部が「保存ではゼロ・今は日付あり」＝あとで進んだ**。逆向きは0件。
       ・保存時の区分に必要だった日付が今ゼロになっている行も0件。
     ∴ 読み方は合っていて、差は写しの時期のぶんだけ。
     なお SHITE1/SHITE2（作成開始・終了年月日）は**ＣＬで人が入れた抽出期間**で、
     ファイルを作った日ではない（PNNOKI71.CL の ?SJKDAY/?EJKDAY）。

   ■ 工程状況区分（JYOTAI）＝ NNOKI71S.COB 264-291行の順どおり
     上から順に当てはまったところで決まる（原文のコメントをそのまま使う）：
       01 完成品未出荷 … 生産計上日があり、出荷計上日が無い
       02 出図済       … 出図計上日がある
       03 出図指示     … 作図指示日がある
       05 承認図２実績 … 承認図２の完了実績がある（作業コード 1220）
       04 承認図２指示 … 承認図２の指示がある
       06 承認図２未指示… 作図指示日が無い
       00 いずれでもない
     作図指示日・承認図２指示日・承認図２実績日は**受注ファイルではなく
     作業実績ファイル(CJISFP)の完了実績日**で、作業コードは
     1402＝作図指示／1222＝承認図２指示／1220＝承認図２実績（同 221-262行）。
     ２０締のほう（NOKIK51S.COB 206-272行）も**判定の文は同じ**。
     抽出対象外＝売上計上日あり・削除フラグあり・受注予定金額ゼロ（同 206-213行）。
     先出納期は ＢＯＸ納期とＣＨ納期の**早いほう**。ただし 01・02 のときは
     先出納期を管理せず完成品納期を入れる（同 295-330行）。
     実先出納期は 01 のときゼロ。

   ■ 納期移動ファイルの検算（実測で裏を取った）
     1行は「ある製番の受注金額が、どの月からどの月へ動いたか」で、
     6つの枠（当月以前・当月・1ケ月先・2ケ月先・3ケ月先・それ以降）の
     **合計は必ず 0**。13,455行すべてで 0 だった＝読み方は正しい。
     例）製番 521215 は 当月 -259,000／3ケ月先 +259,000
         ＝ 2億… ではなく「25万9千円ぶんの納期が3ケ月うしろへ動いた」。
     **1つの動きが3行に入っている**（実測で確かめた・足すと3重になる）：
       所属21・担当20 ＝ 明細（担当者の行）
       所属21・担当99 ＝ その部所の小計
       所属99・担当99 ＝ 全社計
     実測：所属99 が 4,485行、それ以外が 8,970行＝ちょうど2倍。
     当月分の絶対値合計も 22.8億 対 45.6億 でちょうど2倍だった。
     ∴ **金額を足すときは明細（担当≠99 かつ 所属≠99）だけ**。
     画面では行ごとに「明細／部所計／全社計」の印を付け、既定では明細だけ
     足す（所属99 は NOKID1CF.COB 233行でも部所の読み替えをしない特別扱い）。

   ■ 出荷実績日に未来日が入っている行がある（実測で 352件／2026-12-23 時点）
     2027〜2089年。入力ミスと思われるが**勝手に捨てない**。
     画面では「日付を確かめてください」の印を付けて人に見せる（方針1-3）。
     印を付ける境目は**その日の日付**（動かすたびに変わるので固定しない）。
"""
import datetime

from . import db as cimdb
from . import repo
from . import schema_gen as sg

# 締の2本。画面の選択肢にもこの順で出す。
SHIME = [('5', 'NOKIKBSF', '５日締切り分', 'PNNOKI71.CL／NNOKI71S.COB'),
         ('20', 'NOKIBKSF', '２０締め分', 'NOKICL20.CL／NOKIK51S.COB')]
_SHIME = {s[0]: s for s in SHIME}

# 工程状況区分（NNOKI71S.COB 264-291行。コメントの文言そのまま）
JYOTAI = [
    (1, '完成品未出荷', '生産計上日があり、出荷計上日が無い'),
    (2, '出図済', '出図計上日がある'),
    (3, '出図指示', '作図指示日がある'),
    (5, '承認図２実績', '承認図２の完了実績がある（作業コード1220）'),
    (4, '承認図２指示', '承認図２の指示がある'),
    (6, '承認図２未指示', '作図指示日が無い'),
    (0, 'いずれでもない', '上のどれにも当てはまらない'),
]
JYOTAI_NA = {k: na for k, na, _ in JYOTAI}

# 納期移動の6つの枠（列名, 見出し, 年月の列名）
IDOU = [('IZEN', '当月以前', 'IZENTK'), ('TOGETU', '当月', 'TOGETK'),
        ('ICHSAK', '１ケ月先', 'SAKI1K'), ('NISAKI', '２ケ月先', 'SAKI2K'),
        ('SANSAK', '３ケ月先', 'SAKI3K'), ('IKOU', 'それ以降', 'SOMAEK')]

# 納期物件管理の日付（列名, 見出し）
HIZUKE = [('SAKINK', '先出納期'), ('KANNOK', '完成品納期'),
          ('JTSAKN', '実先出納期'), ('SYUTZU', '出図計上'),
          ('SEISNB', '生産計上'), ('SYUKAB', '出荷計上'),
          ('ZUSHIJ', '作図指示'), ('SYOSIJ', '承認図２指示'),
          ('SYOJIT', '承認図２実績')]


def _su(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def kyou():
    """その日の日付を 9(08) の形で返す（未来日の印を付ける境目）。"""
    t = datetime.date.today()
    return t.year * 10000 + t.month * 100 + t.day


def hi(v):
    """9(08) の日付を 2026/12/23 の形にする。0 は空。"""
    n = _su(v)
    if n < 10000101 or n > 99991231:
        return '' if n == 0 else str(n)
    return '%04d/%02d/%02d' % (n // 10000, n // 100 % 100, n % 100)


def tsuki(v):
    """9(06) の年月を 2026/08 の形にする。"""
    n = _su(v)
    if n < 100001 or n > 999912:
        return '' if n == 0 else str(n)
    return '%04d/%02d' % (n // 100, n % 100)


def _na(con):
    """製番→件名。受注鑑 AJUGFP から。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS s, %s AS k FROM %s'
                     % (Q('SEIBAN'), Q('KENMEI'), Q('AJUGFP'))):
        x = dict(r)
        d[(x.get('s') or '').strip()] = (x.get('k') or '').strip()
    return d


def _busyo(con):
    """所属コード→部所名（ASOSMP。担当者係コード 00 の行を優先）。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS tan, %s AS nm FROM %s'
                     % (Q('BSYOCD'), Q('TANCD'), Q('BSYNAM'), Q('ASOSMP'))):
        x = dict(r)
        cd = (x.get('cd') or '').strip()
        nm = (x.get('nm') or '').replace('\u3000', '').strip()
        if not cd or not nm:
            continue
        if cd not in d or (x.get('tan') or '').strip() == '00':
            d[cd] = nm
    return d


# ── 納期物件管理の一覧 ────────────────────────────
def ichiran(shime='5', jyotai='', q='', narabi='nouki', kagiri=80):
    """締（5日／20日）ごとに、製番＋項目の納期を出す。

       narabi … 'nouki'＝完成品納期順（既定）／'kin'＝受注金額順
                ／'seiban'＝製番順
    """
    Q = cimdb.Q
    s = _SHIME.get(shime) or SHIME[0]
    hyo = s[1]
    con = cimdb.connect()
    try:
        joken, hiki = [], []
        if jyotai != '':
            joken.append('%s = ?' % Q('JYOTAI'))
            hiki.append(_su(jyotai))
        if q:
            joken.append('RTRIM(%s) LIKE ?' % Q('SEIBAN'))
            hiki.append('%' + repo.key(q) + '%')
        where = (' WHERE ' + ' AND '.join(joken)) if joken else ''
        zen = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s%s'
                                % (Q(hyo), where), hiki) or {}).get('n'))
        kin = _su(dict(cimdb.q1(con, 'SELECT SUM(%s) AS g FROM %s%s'
                                % (Q('JYUKIN'), Q(hyo), where),
                                hiki) or {}).get('g'))
        narabi_sql = {'nouki': '%s, %s' % (Q('KANNOK'), Q('SEIBAN')),
                      'kin': '%s DESC' % Q('JYUKIN'),
                      'seiban': '%s, %s' % (Q('SEIBAN'), Q('KOMOKU'))}.get(
                          narabi, Q('KANNOK'))
        sql = ('SELECT * FROM %s%s ORDER BY %s'
               % (Q(hyo), where, narabi_sql))
        sql = cimdb.kagiri_sql(sql, kagiri)
        gyo = [dict(r) for r in cimdb.q(con, sql, hiki)]
        na = _na(con)
        out = []
        for r in gyo:
            sb = (r.get('SEIBAN') or '').strip()
            out.append({
                'seiban': sb, 'seiban_h': repo.sb(sb),
                'kenmei': na.get(sb, ''),
                'komoku': _su(r.get('KOMOKU')),
                'jyotai': _su(r.get('JYOTAI')),
                'jyotai_na': JYOTAI_NA.get(_su(r.get('JYOTAI')), ''),
                'jyukin': _su(r.get('JYUKIN')),
                'hi': [(mi, hi(r.get(c))) for c, mi in HIZUKE],
            })
        # 区分ごとの件数と金額（絞り込みの外。締ぜんたい）
        uchi = []
        for k, kna, setsu in JYOTAI:
            rr = dict(cimdb.q1(
                con, 'SELECT COUNT(*) AS n, SUM(%s) AS g FROM %s WHERE %s = ?'
                % (Q('JYUKIN'), Q(hyo), Q('JYOTAI')), (k,)) or {})
            uchi.append({'cd': k, 'na': kna, 'setsu': setsu,
                         'ken': _su(rr.get('n')), 'kin': _su(rr.get('g'))})
        kikan = dict(cimdb.q1(con, 'SELECT MIN(%s) AS a, MAX(%s) AS b FROM %s'
                              % (Q('SHITE1'), Q('SHITE2'), Q(hyo))) or {})
        return {'shime': s, 'gyo': out, 'zen': zen, 'kin': kin, 'uchi': uchi,
                'kara': hi(kikan.get('a')), 'made': hi(kikan.get('b')),
                'midashi': [mi for _c, mi in HIZUKE]}
    finally:
        con.close()


# ── 1製番の納期と出荷 ────────────────────────────
def hitotsu(seiban):
    """1製番の 納期物件管理・納期移動・出荷指示・出荷実績 をまとめて出す。"""
    Q = cimdb.Q
    key = repo.key(seiban)
    con = cimdb.connect()
    try:
        atama = dict(cimdb.q1(con, 'SELECT %s AS k FROM %s WHERE RTRIM(%s)=?'
                              % (Q('KENMEI'), Q('AJUGFP'), Q('SEIBAN')),
                              (key,)) or {})
        noki = []
        for cd, hyo, setsu, moto in SHIME:
            for r in cimdb.q(con, 'SELECT * FROM %s WHERE RTRIM(%s)=? ORDER BY %s'
                             % (Q(hyo), Q('SEIBAN'), Q('KOMOKU')), (key,)):
                x = dict(r)
                noki.append({
                    'shime': setsu, 'hyo': hyo,
                    'komoku': _su(x.get('KOMOKU')),
                    'jyotai': _su(x.get('JYOTAI')),
                    'jyotai_na': JYOTAI_NA.get(_su(x.get('JYOTAI')), ''),
                    'jyukin': _su(x.get('JYUKIN')),
                    'hi': [(mi, hi(x.get(c))) for c, mi in HIZUKE]})

        jt = []
        for r in cimdb.q(con, 'SELECT * FROM %s WHERE RTRIM(%s)=? ORDER BY %s'
                         % (Q('NOKIJTSF'), Q('SEIBAN'), Q('KOMOKU')), (key,)):
            x = dict(r)
            jt.append({'komoku': _su(x.get('KOMOKU')),
                       'uridat': hi(x.get('URIDAT')),
                       'urikin': _su(x.get('URIKIN')),
                       'shijih': hi(x.get('SHIJIH')),
                       'shikin': _su(x.get('SHIKIN')),
                       'syutub': hi(x.get('SYUTUB')),
                       'syukin': _su(x.get('SYUKIN'))})

        bu = _busyo(con)
        idou = []
        for r in cimdb.q(con, 'SELECT * FROM %s WHERE RTRIM(%s)=?'
                         ' ORDER BY %s, %s, %s, %s'
                         % (Q('NOKIIDSF'), Q('SEIBAN'), Q('HASETK'),
                            Q('HENMAE'), Q('BUSYO'), Q('TANTOU')), (key,)):
            x = dict(r)
            waku = [{'mi': mi, 'tsuki': tsuki(x.get(tc)), 'kin': _su(x.get(c))}
                    for c, mi, tc in IDOU]
            b, t = _su(x.get('BUSYO')), _su(x.get('TANTOU'))
            dan = '全社計' if b == 99 else ('部所計' if t == 99 else '明細')
            idou.append({
                'dan': dan,
                'hasetk': tsuki(x.get('HASETK')),
                'henmae': tsuki(x.get('HENMAE')),
                'busyo': _su(x.get('BUSYO')),
                'busyo_na': bu.get('%02d' % _su(x.get('BUSYO')), ''),
                'tantou': _su(x.get('TANTOU')),
                'waku': waku,
                'kei': sum(w['kin'] for w in waku),
                'ugoki': any(w['kin'] for w in waku)})

        shiji, torikeshi = [], []
        for hyo, ire in (('CSSJFP', shiji), ('CTSJFP', torikeshi)):
            for r in cimdb.q(con, 'SELECT * FROM %s WHERE RTRIM(%s)=? ORDER BY %s, %s'
                             % (Q(hyo), Q('SEIBAN'), Q('SKYDAT'), Q('KOMOKU')),
                             (key,)):
                x = dict(r)
                ire.append({
                    'skydat': hi(x.get('SKYDAT')),
                    'komoku': _su(x.get('KOMOKU')),
                    'srkbn': (x.get('SRKBN') or '').strip(),
                    'skkbn': (x.get('SKKBN') or '').strip(),
                    'kmsyok': (x.get('KMSYOK') or '').strip(),
                    'suryo': _su(x.get('SURYO')),
                    'handat': hi(x.get('HANDAT')),
                    'hantim': _su(x.get('HANTIM')),
                    'tacdat': hi(x.get('TACDAT')),
                    'unit': [(x.get('UNITCD_%d' % i) or '').strip()
                             for i in range(1, 11)
                             if (x.get('UNITCD_%d' % i) or '').strip()],
                    'shakof': (x.get('SHAKOF') or '').strip(),
                    'jnyuf': (x.get('JNYUF') or '').strip(),
                    'sjdnno': _su(x.get('SJDNNO'))})

        jisseki = []
        for r in cimdb.q(con, 'SELECT * FROM %s WHERE RTRIM(%s)=? ORDER BY %s'
                         % (Q('CJSHFP'), Q('SEIBAN'), Q('SKJDAT')), (key,)):
            x = dict(r)
            d = _su(x.get('SKJDAT'))
            jisseki.append({
                'denpno': _su(x.get('DENPNO')),
                'skjdat': hi(d), 'ayashii': d > kyou(),
                'name': (x.get('NAME') or '').replace('\u3000', '').strip(),
                'adrs': ((x.get('ADRS1') or '') + (x.get('ADRS2') or ''))
                        .replace('\u3000', '').strip(),
                'tel': (x.get('TEL') or '').strip(),
                'nkosu': _su(x.get('NKOSU')),
                'hanhh': (x.get('HANHH') or '').strip(),
                'kensu': _su(x.get('KENSU'))})

        if not (noki or jt or idou or shiji or torikeshi or jisseki
                or atama.get('k')):
            return None
        return {'seiban': key, 'seiban_h': repo.sb(key),
                'kenmei': (atama.get('k') or '').strip(),
                'noki': noki, 'jt': jt, 'idou': idou, 'shiji': shiji,
                'torikeshi': torikeshi, 'jisseki': jisseki,
                'midashi': [mi for _c, mi in HIZUKE],
                'idou_midashi': [mi for _c, mi, _t in IDOU]}
    finally:
        con.close()


# ── 出荷の一覧（指示と実績）───────────────────────
def syukka(mado='jisseki', q='', mirai='', kagiri=80):
    """出荷の一覧。mado … 'jisseki'＝出荷実績／'shiji'＝出荷指示
       ／'torikeshi'＝取消出荷指示

       mirai … 出荷実績の日付がきょうより先の行の扱い。
               ''＝出さない（既定）／'dake'＝その行だけ／'all'＝全部。
               **捨てているのではない**。日付順に並べると未来日ばかりが
               先頭を占めて、ふだん見たい新しい実績が見えなくなるため、
               既定では外し、件数と行き先を画面の帯で知らせる。
    """
    Q = cimdb.Q
    kyo = kyou()
    con = cimdb.connect()
    try:
        na = _na(con)
        hiki = []
        where = ''
        if mado == 'jisseki':
            hyo, hiduke = 'CJSHFP', 'SKJDAT'
        elif mado == 'shiji':
            hyo, hiduke = 'CSSJFP', 'SKYDAT'
        else:
            mado, hyo, hiduke = 'torikeshi', 'CTSJFP', 'SKYDAT'
        joken = []
        if q:
            joken.append('RTRIM(%s) LIKE ?' % Q('SEIBAN'))
            hiki.append('%' + repo.key(q) + '%')
        if mado == 'jisseki' and mirai != 'all':
            joken.append('%s %s ?' % (Q(hiduke), '>' if mirai == 'dake' else '<='))
            hiki.append(kyo)
        where = (' WHERE ' + ' AND '.join(joken)) if joken else ''
        zen = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s%s'
                                % (Q(hyo), where), hiki) or {}).get('n'))
        sql = ('SELECT * FROM %s%s ORDER BY %s DESC, %s'
               % (Q(hyo), where, Q(hiduke), Q('SEIBAN')))
        sql = cimdb.kagiri_sql(sql, kagiri)
        gyo = []
        for r in cimdb.q(con, sql, hiki):
            x = dict(r)
            sb = (x.get('SEIBAN') or '').strip()
            d = _su(x.get(hiduke))
            g = {'seiban': sb, 'seiban_h': repo.sb(sb),
                 'kenmei': na.get(sb, ''), 'hi': hi(d),
                 'ayashii': mado == 'jisseki' and d > kyo}
            if mado == 'jisseki':
                g.update({
                    'denpno': _su(x.get('DENPNO')),
                    'name': (x.get('NAME') or '').replace('\u3000', '').strip(),
                    'nkosu': _su(x.get('NKOSU')),
                    'hanhh': (x.get('HANHH') or '').strip(),
                    'kensu': _su(x.get('KENSU'))})
            else:
                g.update({
                    'komoku': _su(x.get('KOMOKU')),
                    'skkbn': (x.get('SKKBN') or '').strip(),
                    'kmsyok': (x.get('KMSYOK') or '').strip(),
                    'suryo': _su(x.get('SURYO')),
                    'handat': hi(x.get('HANDAT')),
                    'tacdat': hi(x.get('TACDAT')),
                    'shakof': (x.get('SHAKOF') or '').strip(),
                    'jnyuf': (x.get('JNYUF') or '').strip()})
            gyo.append(g)
        ayashii = _su(dict(cimdb.q1(
            con, 'SELECT COUNT(*) AS n FROM %s WHERE %s > ?'
            % (Q('CJSHFP'), Q('SKJDAT')), (kyo,)) or {}).get('n'))
        kazu = {}
        for k, t in (('jisseki', 'CJSHFP'), ('shiji', 'CSSJFP'),
                     ('torikeshi', 'CTSJFP')):
            kazu[k] = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                                        % Q(t)) or {}).get('n'))
        return {'mado': mado, 'hyo': hyo, 'gyo': gyo, 'zen': zen,
                'ayashii': ayashii, 'kazu': kazu, 'mirai': mirai,
                'wamei': sg.TABLES[hyo].get('nm', '')}
    finally:
        con.close()


def aru(seiban):
    """この製番に納期・出荷のデータがあるか（ほかの画面からの行き来用）。"""
    Q = cimdb.Q
    key = repo.key(seiban)
    con = cimdb.connect()
    try:
        for hyo in ('NOKIKBSF', 'NOKIBKSF', 'CJSHFP', 'CSSJFP', 'NOKIIDSF'):
            r = dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s WHERE RTRIM(%s)=?'
                              % (Q(hyo), Q('SEIBAN')), (key,)) or {})
            if _su(r.get('n')):
                return True
        return False
    finally:
        con.close()
