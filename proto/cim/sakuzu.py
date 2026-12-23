# -*- coding: utf-8 -*-
"""作図指示の画面。

   ■ ここは何か（すでにある画面との棲み分け）
     `/sekkei` 設計・製造の進み具合 ＝ **作業実績ファイル(CJISFP 817,223件)** を
     会社ぜんたいで見るところ。作図の「進み具合」はそちら。
     ここは**作図指示そのもの**＝指示書が何枚出て、どの製番・項目に
     どの作業を指示したか、ＰＣへ渡した中身は何か、を見る。

   ■ どのファイルを読むか（行数は 2026-12-23 の実測）
       CZSJFP   作図指示ファイル      3,993件（指示の本体）
       SAKZPCSF 作図指示連携ファイル  3,171件（ＰＣへ渡す中身・1本の固定長）
       SAKUZUYF 作図指示状況照会ファイル 526件（製番＋作業＋指示番号でまとめたもの）
       CSAGMP   作業マスタ 39件（作業コード→作業名称・略式名称）
       CSHKMP   製品区分マスタ 12件（01配電盤 02制御盤 03分電盤 …）

   ■ **作図指示ＮＯは1枚の指示書**（実測で確かめた）
     3,993行に対して作図指示ＮＯは **320種**。つまり1枚の指示書が
     たくさんの製番・項目をまとめて指示している。画面も指示書単位で見られるようにした。

   ■ 連携ファイルの中身は、どこから来ているか（SAKZU1CF.COB 400-520行）
     ＷＫ作図指示(WKSIJIFP)を1行ずつ読み、
       件名        ← 受注鑑 AJUGFP
       仕様名１・２ ← 仕様マスタ ASIYMP（鑑の仕様１・仕様２）
       営業担当者名 ← 組織マスタ ASOSMP（鑑の部所コード＋係コード）
       作業略名称   ← 作業マスタ CSAGMP
       製品名・内容数１・数量・受注金額・立会検査日・完成品納期・外面/内面/扉裏/その他
                  ← 受注明細 AJUKFP
       設計工数    ← 原価 AGEKFP の **(1)＝標準** を作業コードで選ぶ（同 466-481行）
                      1112/1113/1122/1123 → 社内打合図工数
                      1212/1213/1222/1223 → 社内承認図工数
                      1402/1403          → 社内製作図工数
       先出納期    ← **ＢＯＸ・ＣＨ・ダクトの3つの早いほう**（同 482-523行）
                      ※納期物件管理ファイルの先出納期は**ＢＯＸとＣＨの2つだけ**。
                        同じ名前でも中身が違うので、混ぜないこと。

   ■ 連携ファイルの先出納期だけ**年の上2桁が落ちる**（原文で確定・実測とも一致）
     SAKZU1CF.COB 141行 `77 CH-NOUKI PIC 9(06)`。8桁の納期を6桁の作業領域に
     入れるので下6桁＝ＹＹＭＭＤＤになり、それを 9(08) の連携－先出納期へ移すため
     `00251001` の形で残る。実データでも**値のある908行すべてが6桁**で、
     受注明細のＣＨ納期 20251001 ↔ 連携の先出納期 251001 と一致した。
     ただし **ダクト納期しか無い経路（同 496行）だけは8桁のまま**入る
     （この実データには該当が無い）。画面では6桁も8桁も読めるようにしてある。
     ＊これは現行の作りがそうなっているということで、直すかどうかは別の判断。

   ■ 連携ファイルは**ＰＣへ渡したときの写し**（実測で確かめた）
     点検/chk_sakuzu.py で、連携の13項目を元（マスタ・受注・原価）から
     引き直して3,171行すべてと突き合わせた。
       ・**受注を指示日のあとで直していない行は、13項目すべてぴたり一致**（食い違い0）。
         作業略名称・仕様名・数量・立会検査日・外面・**設計工数**も 0。
       ・違ったのは 製品名24／営業担当者名18／受注金額48／完成品納期5／先出納期1 の
         計66行だけで、**その全部が「受注（鑑・明細）の更新日 ≧ 指示日」**＝
         渡したあとで受注を直したもの。例外は0件。
     ∴ 読み方は合っていて、差は写しの時期のぶんだけ。

   ■ 作図指示状況照会ファイルの対象（SAKUZ1CF.COB 196-203行）
     作図指示ファイルのうち **削除区分が空** かつ **製品区分が 01・02・03**
     （配電盤・制御盤・分電盤）だけ。さらに受注ファイルの削除フラグが空のもの。
     製番＋作業コード＋製品区分＋指示番号でまとめ、受注金額を足し込む。
     実測：この条件でまとめ直すと **288組**で、ファイルの行数も **288行**。
     ファイルにあって条件に合わない組は 0件だった。

   ■ 作図指示ＮＯ（指示書1枚）の中で**指示日が割れることはある**（実測38枚）。
     同じ番号でまとめて出す単位であって、同じ日に閉じる決まりではない。
     いちばん大きい指示書は187行。
"""
from . import db as cimdb
from . import repo
from . import schema_gen as sg

# 設計工数をどの費目から取るか（SAKZU1CF.COB 466-481行）
KOSU_MOTO = [(('1112', '1113', '1122', '1123'), 'IUSEKO_1', '社内打合図工数'),
             (('1212', '1213', '1222', '1223'), 'IYSEKO_1', '社内承認図工数'),
             (('1402', '1403'), 'ISSEKO_1', '社内製作図工数')]

# 連携ファイルで見せる項目（列名, 見出し）
RENKEI = [('SHIJIB', '指示日'), ('SHIJIN', '指示番号'), ('SAGCOD', '作業コード'),
          ('SAGMEI', '作業略名称'), ('KENMEI', '件名'), ('SEIMEI', '製品名'),
          ('SIMEI1', '仕様名１'), ('SIMEI2', '仕様名２'), ('NAISU1', '内容数１'),
          ('SETKOS', '設計工数'), ('SURYOU', '数量'), ('KINGAK', '受注金額'),
          ('BUSYOC', '部所'), ('TANCOD', '担当'), ('ETANME', '営業担当者名'),
          ('SYUZBI', '出図要求日'), ('SAKIDS', '先出納期'),
          ('KENSAB', '立会検査日'), ('KANSEI', '完成品納期'),
          ('GAIMEN', '外面'), ('NAIMEN', '内面'), ('TOBIRA', '扉裏'),
          ('SONOTA', 'その他')]
HIDUKE = {'SHIJIB', 'SYUZBI', 'SAKIDS', 'KENSAB', 'KANSEI'}
KANE = {'KINGAK'}


def _su(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def hi(v):
    n = _su(v)
    if n < 10000101 or n > 99991231:
        return '' if n == 0 else str(n)
    return '%04d/%02d/%02d' % (n // 10000, n // 100 % 100, n % 100)


def hi6(v):
    """連携ファイルの先出納期。6桁（ＹＹＭＭＤＤ）も8桁も読む。

       6桁のときは世紀を補う。00〜79＝20xx、80〜99＝19xx（受注の年に合わせた
       区切り。実データは 25〜27 しか無いので、どちらに寄せても結果は同じ）。
    """
    n = _su(v)
    if n == 0:
        return ''
    if n >= 10000101:
        return hi(n)
    if 101 <= n <= 999999:
        y = n // 10000
        y += 2000 if y < 80 else 1900
        return '%04d/%02d/%02d（元は6桁 %06d）' % (y, n // 100 % 100, n % 100, n)
    return str(n)


def _mo(v):
    """漢字の項目は全角空白を落として返す。"""
    return (v or '').replace('\u3000', '').strip() if isinstance(v, str) else v


def _sagyo(con):
    """作業コード→（作業名称, 略式名称）。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS nm, %s AS ry FROM %s'
                     % (Q('WORKCD'), Q('WNEI'), Q('RYAKU'), Q('CSAGMP'))):
        x = dict(r)
        d[(x['cd'] or '').strip()] = (_mo(x['nm']), _mo(x['ry']))
    return d


def _seihin(con):
    """製品区分→名称。"""
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS cd, %s AS nm FROM %s'
                     % (Q('SEIKBN'), Q('SEINAM'), Q('CSHKMP'))):
        x = dict(r)
        d[(x['cd'] or '').strip()] = _mo(x['nm'])
    return d


def _kenmei(con):
    Q = cimdb.Q
    d = {}
    for r in cimdb.q(con, 'SELECT %s AS s, %s AS k FROM %s'
                     % (Q('SEIBAN'), Q('KENMEI'), Q('AJUGFP'))):
        x = dict(r)
        d[(x['s'] or '').strip()] = _mo(x['k'])
    return d


def _gyo(x, sag, sei, ken):
    """作図指示ファイルの1行を画面の形にする。"""
    sb = (x.get('SEIBAN') or '').strip()
    w = (x.get('WORKCD') or '').strip()
    kb = (x.get('SEIKBN') or '').strip()
    return {
        'sakusno': (x.get('SAKSNO') or '').strip(),
        'seiban': sb, 'seiban_h': repo.sb(sb),
        'kenmei': ken.get(sb, ''),
        'komoku': _su(x.get('KOMOKU')),
        'workcd': w, 'work_na': sag.get(w, ('', ''))[0],
        'work_ry': sag.get(w, ('', ''))[1],
        'seikbn': kb, 'seikbn_na': sei.get(kb, ''),
        'sijdat': hi(x.get('SIJDAT')), 'dzydat': hi(x.get('DZYDAT')),
        'keshita': bool((x.get('DELKBN') or '').strip()),
        'szsyok': (x.get('SZSYOK') or '').strip(),
        'fhakof': (x.get('FHAKOF') or '').strip(),
        'mhakof': (x.get('MHAKOF') or '').strip(),
        'shakof': (x.get('SHAKOF') or '').strip(),
    }


# ── 一覧 ─────────────────────────────────────
def ichiran(workcd='', seikbn='', q='', keshita='', narabi='shiji', kagiri=80):
    """作図指示ファイルの一覧。

       keshita … ''＝消していない行だけ（既定）／'dake'＝消した行だけ／'all'＝全部
    """
    Q = cimdb.Q
    con = cimdb.connect()
    try:
        sag, sei, ken = _sagyo(con), _seihin(con), _kenmei(con)
        joken, hiki = [], []
        if workcd:
            joken.append('%s = ?' % Q('WORKCD'))
            hiki.append(workcd)
        if seikbn:
            joken.append('%s = ?' % Q('SEIKBN'))
            hiki.append(seikbn)
        if q:
            joken.append('(RTRIM(%s) LIKE ? OR RTRIM(%s) LIKE ?)'
                         % (Q('SEIBAN'), Q('SAKSNO')))
            hiki += ['%' + repo.key(q) + '%', '%' + q.strip() + '%']
        if keshita == 'dake':
            joken.append("RTRIM(%s) <> ''" % Q('DELKBN'))
        elif keshita != 'all':
            joken.append("RTRIM(%s) = ''" % Q('DELKBN'))
        where = (' WHERE ' + ' AND '.join(joken)) if joken else ''
        zen = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s%s'
                                % (Q('CZSJFP'), where), hiki) or {}).get('n'))
        mai = _su(dict(cimdb.q1(con, 'SELECT COUNT(DISTINCT %s) AS n FROM %s%s'
                                % (Q('SAKSNO'), Q('CZSJFP'), where),
                                hiki) or {}).get('n'))
        narabi_sql = {
            'shiji': '%s DESC, %s, %s, %s' % (Q('SIJDAT'), Q('SAKSNO'),
                                              Q('SEIBAN'), Q('KOMOKU')),
            'sakusno': '%s DESC, %s, %s' % (Q('SAKSNO'), Q('SEIBAN'),
                                            Q('KOMOKU')),
            'seiban': '%s, %s, %s' % (Q('SEIBAN'), Q('KOMOKU'), Q('WORKCD')),
        }.get(narabi, Q('SIJDAT'))
        sql = cimdb.kagiri_sql('SELECT * FROM %s%s ORDER BY %s'
                               % (Q('CZSJFP'), where, narabi_sql), kagiri)
        gyo = [_gyo(dict(r), sag, sei, ken) for r in cimdb.q(con, sql, hiki)]

        # うちわけ（絞り込みの外・ファイルぜんたい）
        work = []
        for r in cimdb.q(con, 'SELECT %s AS cd, COUNT(*) AS n FROM %s'
                         ' GROUP BY %s ORDER BY n DESC'
                         % (Q('WORKCD'), Q('CZSJFP'), Q('WORKCD'))):
            x = dict(r)
            cd = (x['cd'] or '').strip()
            work.append({'cd': cd, 'na': sag.get(cd, ('', ''))[0],
                         'ry': sag.get(cd, ('', ''))[1], 'n': _su(x['n'])})
        hin = []
        for r in cimdb.q(con, 'SELECT %s AS cd, COUNT(*) AS n FROM %s'
                         ' GROUP BY %s ORDER BY cd'
                         % (Q('SEIKBN'), Q('CZSJFP'), Q('SEIKBN'))):
            x = dict(r)
            cd = (x['cd'] or '').strip()
            hin.append({'cd': cd, 'na': sei.get(cd, ''), 'n': _su(x['n'])})
        kazu = {}
        for na, j in (('zen', ''), ('ikiteru', "RTRIM(%s) = ''" % Q('DELKBN')),
                      ('keshita', "RTRIM(%s) <> ''" % Q('DELKBN'))):
            kazu[na] = _su(dict(cimdb.q1(
                con, 'SELECT COUNT(*) AS n FROM %s%s'
                % (Q('CZSJFP'), (' WHERE ' + j) if j else '')) or {}).get('n'))
        kikan = dict(cimdb.q1(con, 'SELECT MIN(%s) AS a, MAX(%s) AS b FROM %s'
                              ' WHERE %s > 0'
                              % (Q('SIJDAT'), Q('SIJDAT'), Q('CZSJFP'),
                                 Q('SIJDAT'))) or {})
        return {'gyo': gyo, 'zen': zen, 'mai': mai, 'work': work, 'hin': hin,
                'kazu': kazu, 'kara': hi(kikan.get('a')),
                'made': hi(kikan.get('b')), 'keshita': keshita}
    finally:
        con.close()


# ── 指示書1枚 ───────────────────────────────────
def shijisho(sakusno):
    """作図指示ＮＯ（＝指示書1枚）にぶら下がる行をまとめて出す。"""
    Q = cimdb.Q
    no = (sakusno or '').strip()
    con = cimdb.connect()
    try:
        sag, sei, ken = _sagyo(con), _seihin(con), _kenmei(con)
        gyo = [_gyo(dict(r), sag, sei, ken) for r in cimdb.q(
            con, 'SELECT * FROM %s WHERE RTRIM(%s) = ? ORDER BY %s, %s, %s'
            % (Q('CZSJFP'), Q('SAKSNO'), Q('SEIBAN'), Q('KOMOKU'),
               Q('WORKCD')), (no,))]
        if not gyo:
            return None
        hi_ = sorted(set(g['sijdat'] for g in gyo if g['sijdat']))
        return {'sakusno': no, 'gyo': gyo,
                'seiban': sorted(set(g['seiban_h'] for g in gyo)),
                'work': sorted(set((g['workcd'], g['work_na']) for g in gyo)),
                'sijdat': hi_,
                'keshita': sum(1 for g in gyo if g['keshita'])}
    finally:
        con.close()


# ── 1製番 ─────────────────────────────────────
def _renkei_gyo(x, sag):
    out = []
    for c, mi in RENKEI:
        v = x.get(c)
        if c == 'SAKIDS':
            v = hi6(v)
        elif c in HIDUKE:
            v = hi(v)
        elif c in KANE:
            v = '{:,}'.format(_su(v))
        elif c == 'SETKOS':
            v = ('%.1f' % float(v or 0)) if v is not None else ''
        else:
            v = _mo(v) if isinstance(v, str) else v
        out.append((mi, '' if v is None else v))
    return out


def hitotsu(seiban):
    """1製番の作図指示（指示の本体＋ＰＣ連携の中身）。"""
    Q = cimdb.Q
    key = repo.key(seiban)
    con = cimdb.connect()
    try:
        sag, sei, ken = _sagyo(con), _seihin(con), _kenmei(con)
        gyo = [_gyo(dict(r), sag, sei, ken) for r in cimdb.q(
            con, 'SELECT * FROM %s WHERE RTRIM(%s) = ? ORDER BY %s, %s, %s'
            % (Q('CZSJFP'), Q('SEIBAN'), Q('SIJDAT'), Q('KOMOKU'),
               Q('WORKCD')), (key,))]
        ren = []
        for r in cimdb.q(con, 'SELECT * FROM %s WHERE RTRIM(%s) = ?'
                         ' ORDER BY %s, %s'
                         % (Q('SAKZPCSF'), Q('SEIBAN'), Q('KOMOKU'),
                            Q('SAGCOD')), (key,)):
            x = dict(r)
            ren.append({'komoku': _su(x.get('KOMOKU')),
                        'sagcod': (x.get('SAGCOD') or '').strip(),
                        'kou': _renkei_gyo(x, sag)})
        jyo = []
        for r in cimdb.q(con, 'SELECT * FROM %s WHERE RTRIM(%s) = ?'
                         ' ORDER BY %s, %s'
                         % (Q('SAKUZUYF'), Q('SEIBAN'), Q('WORKCD'),
                            Q('SHIJIN')), (key,)):
            x = dict(r)
            w = (x.get('WORKCD') or '').strip()
            kb = (x.get('SEIKBN') or '').strip()
            jyo.append({'workcd': w, 'work_na': sag.get(w, ('', ''))[0],
                        'seikbn': kb, 'seikbn_na': sei.get(kb, ''),
                        'shijin': (x.get('SHIJIN') or '').strip(),
                        'shijib': hi(x.get('SHIJIB')),
                        'kannok': hi(x.get('KANNOK')),
                        'kingak': _su(x.get('KINGAK'))})
        if not (gyo or ren or jyo):
            return None
        return {'seiban': key, 'seiban_h': repo.sb(key),
                'kenmei': ken.get(key, ''), 'gyo': gyo, 'ren': ren,
                'jyo': jyo}
    finally:
        con.close()


def aru(seiban):
    """この製番に作図指示があるか（ほかの画面からの行き来用）。"""
    Q = cimdb.Q
    key = repo.key(seiban)
    con = cimdb.connect()
    try:
        for hyo in ('CZSJFP', 'SAKZPCSF'):
            r = dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                              ' WHERE RTRIM(%s) = ?'
                              % (Q(hyo), Q('SEIBAN')), (key,)) or {})
            if _su(r.get('n')):
                return True
        return False
    finally:
        con.close()
