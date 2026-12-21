# -*- coding: utf-8 -*-
"""組立ユニットの進み具合 ＝ ユニット管理ファイル（ＣＵＮＩＦＰ 181,051件）。

茂泉様ご指示（2026-12-21）「設計・製造の画面も作って下さい」「先に進めて下さい」

■ 盤は「ユニット」に分けて作られる
  製番＋項目＋ユニットコードで1行。ユニットコードの名前は
  **名称マスタの区分41**（10 Ｂｏｘ／12 Ｈ・Ｓ－Ｂｏｘ／20 チャンネルベース／
  30 ダクト／40 扉／51 化粧皿／60 中身／62 本体／99 購入品…）。
  1行の中に **同じ形の枠が12組**（指示区分・指示職場・作業完了予定日・
  実績区分・実績職場・作業完了実績日）並んでいる。

■ ★12の枠が何なのかは定義体に書いていない → 2つの現行プログラムで裏を取った
  定義体の項目名は12組とも「指示区分」「指示職場」…で同じ。どの枠が何の作業かは
  **プログラムを読まないと分からない**ので、推測せず次の2つで確かめた。

  (1) **運用条件ファイル（ＡＪＫＮＭＰ）の ＪＣＤ13〜ＪＣＤ20**
      `D20010PO.COB` が枠1〜8をこの順に読む（`EVALUATE IX2 … JCD13…JCD20`）。
      実データの値は 2000 鈑金／2001 鈑金変更／2300 塗装／2301 塗装変更／
      2100 亜鉛溶射／2101 亜鉛溶射変更／2400 組立／2401 組立変更。
      **この対応は画面を開くたびに運用条件ファイルから読み直す**ので古くならない。
  (2) **`D2011XPO.COB` が枠を画面の欄へ移すところ**
      枠1/2→ＢＡＮＳＪ・ＢＮＪＳＫ（鈑金）、枠3/4→ＴＳＯＳＪ・ＴＳＪＳＫ（塗装）、
      枠7/8→ＫＵＭＳＪ・ＫＭＪＳＫ（組立）、枠9/10→ＳＹＪＳＫ（出荷）。
      (1) と食い違いなし。枠9/10（出荷）は運用条件ファイルに無いので、
      ここだけはプログラムの欄名が根拠。
  枠11・12は**どのプログラムも使っていない**（全 .COB を検索して参照ゼロ）。
  データも空なので「使われていない」と画面に書く。

■ 数え方（ＣＪＩＳＦＰ の画面と合わせる）
  取消区分はユニット管理ファイルには無く、作業実績ファイルの項目
  （作業コード 0000 の行）に付く。そこで**取消になった項目のユニット
  （313件）は外す**。売上が立っている製番のものも分けて出す。

■ 言い切らないこと
  ・亜鉛溶射の枠は 181,051件のうち指示 2,709件しかない。全部のユニットが
    同じ段を通るわけではないので、「どこまで来たか」は
    **済んだ段のいちばん先**で判定する（通っていない段は飛ばす）。
  ・未出荷が遅れなのか、実績の入力が済んでいないだけなのかは分からない。
"""
from . import db as cimdb
from . import repo
from . import sekkei

Q = cimdb.Q

# 枠の組（表示名, 枠番号…）。枠9/10 は運用条件ファイルに無い＝プログラムの欄名が根拠
DAN = [('鈑金', (1, 2), 'JCD13'),
       ('塗装', (3, 4), 'JCD15'),
       ('亜鉛溶射', (5, 6), 'JCD17'),
       ('組立', (7, 8), 'JCD19'),
       ('出荷', (9, 10), None)]
TSUKAWANAI = (11, 12)

# 「どこまで来たか」は進んだ段から順に見る（通っていない段は飛ばす）
_SUSUMI = [('出荷まで済んだ', (9, 10)),
           ('組立まで（出荷まだ）', (7, 8)),
           ('塗装・亜鉛溶射まで（組立まだ）', (3, 4, 5, 6)),
           ('鈑金まで（塗装まだ）', (1, 2))]

_TORI = ("SELECT %s AS SEIBAN, %s AS KOMOKU FROM CJISFP"
         " WHERE %s = '0000' AND %s = '1'"
         % (Q('SEIBAN'), Q('KOMOKU'), Q('WORKCD'), Q('KUBUN')))
_JOIN = ('FROM CUNIFP u LEFT JOIN AJUGFP a ON a.%s = u.%s'
         ' LEFT JOIN (%s) tk ON tk.SEIBAN = u.%s AND tk.KOMOKU = u.%s'
         % (Q('SEIBAN'), Q('SEIBAN'), _TORI, Q('SEIBAN'), Q('KOMOKU')))
_IKI = 'tk.SEIBAN IS NULL'
_URI_NASHI = '(a.%s IS NULL OR a.%s = 0)' % (Q('URIKIN'), Q('URIKIN'))
_URI_ARI = 'a.%s > 0' % Q('URIKIN')


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else {}


def _aru(waku, retsu='WKANBI', p='u.'):
    """その段のどれかに日が入っている。"""
    return '(%s)' % ' OR '.join('%s%s > 0' % (p, Q('%s_%d' % (retsu, n)))
                                for n in waku)


def _ken(con, where):
    return int((_q1(con, 'SELECT COUNT(*) AS KEN %s WHERE %s'
                    % (_JOIN, where))).get('KEN') or 0)


def unit_mei(con):
    """ユニットコード → 名前（名称マスタ 区分41）。"""
    na = {}
    for x in _q(con, "SELECT %s AS C, %s AS N FROM ANAMMP WHERE %s = '41'"
                % (Q('NAMCD'), Q('SESIKI'), Q('NAMKBN'))):
        na[(x['C'] or '').strip()] = (x['N'] or '').replace('\u3000',
                                                            '').strip()
    return na


def _dan_hyo(con):
    """枠と作業の対応。運用条件ファイルから読み直すので古くならない。"""
    sagyo = sekkei.sagyo_mei(con)
    jo = _q1(con, 'SELECT %s FROM AJKNMP'
             % ', '.join(Q('JCD%d' % i) for i in range(13, 21)))
    out = []
    for nm, waku, key in DAN:
        cds = []
        if key:
            n0 = int(key[3:])
            for i, _w in enumerate(waku):
                k = 'JCD%d' % (n0 + i)
                cd = (jo.get(k) or '').strip()
                cds.append({'waku': _w, 'key': k, 'cd': cd,
                            'nm': sagyo.get(cd, {}).get('nm', '')})
        else:
            for _w in waku:
                cds.append({'waku': _w, 'key': '', 'cd': '', 'nm': ''})
        out.append({'nm': nm, 'waku': waku, 'cds': cds,
                    'konkyo': ('運用条件ファイル %s・%s'
                               % (key, 'JCD%d' % (int(key[3:]) + 1))
                               if key else 'D2011XPO.COB の欄名（ＳＹＪＳＫ）')})
    return out


def susumi(kagiri=60):
    con = cimdb.connect()
    try:
        d = {'dan': _dan_hyo(con), 'tsukawanai': TSUKAWANAI,
             'kagiri': kagiri}
        syu = _aru((9, 10))
        d['kazu'] = {
            'zen': _ken(con, '1 = 1'),
            'tori': _ken(con, 'tk.SEIBAN IS NOT NULL'),
            'iki': _ken(con, _IKI),
            'shukka': _ken(con, '%s AND %s' % (_IKI, syu)),
            'mada': _ken(con, '%s AND NOT %s' % (_IKI, syu)),
            'mada_uriari': _ken(con, '%s AND NOT %s AND %s'
                                % (_IKI, syu, _URI_ARI)),
            'nokori': _ken(con, '%s AND NOT %s AND %s'
                           % (_IKI, syu, _URI_NASHI)),
        }
        # ── 段ごと（生きている項目ぜんぶ）
        d['dan_kazu'] = []
        for x in d['dan']:
            si, ji = _aru(x['waku'], 'WYOTEI'), _aru(x['waku'])
            d['dan_kazu'].append({
                'nm': x['nm'], 'waku': x['waku'],
                'shiji': _ken(con, '%s AND %s' % (_IKI, si)),
                'jisseki': _ken(con, '%s AND %s' % (_IKI, ji)),
                'nokori': _ken(con, '%s AND %s AND NOT %s' % (_IKI, si, ji))})
        # ── どこまで来たか（まだ売上が立っていない製番・未出荷）
        moto = '%s AND NOT %s AND %s' % (_IKI, syu, _URI_NASHI)
        d['made'] = []
        mazu = []
        for nm, waku in _SUSUMI[1:]:        # 出荷済はここには入らない
            jo = ' AND '.join(['NOT ' + _aru(w) for _n, w in
                               [(n2, w2) for n2, w2 in _SUSUMI[1:]
                                if w2 != waku and _SUSUMI[1:].index((n2, w2))
                                < _SUSUMI[1:].index((nm, waku))]]
                              + [_aru(waku)])
            d['made'].append({'nm': nm,
                              'ken': _ken(con, '%s AND %s' % (moto, jo))})
            mazu.append('NOT ' + _aru(waku))
        d['made'].append({'nm': 'まだ何も済んでいない',
                          'ken': _ken(con, '%s AND %s'
                                      % (moto, ' AND '.join(mazu)))})
        d['made_kei'] = sum(x['ken'] for x in d['made'])
        # ── ユニットの種類ごと
        na = unit_mei(con)
        shu = _q(con, 'SELECT u.%s AS CD, COUNT(*) AS KEN,'
                 ' SUM(CASE WHEN %s THEN 1 ELSE 0 END) AS SYU %s WHERE %s'
                 ' GROUP BY u.%s ORDER BY COUNT(*) DESC'
                 % (Q('UNITCD'), syu, _JOIN, _IKI, Q('UNITCD')))
        for r in shu:
            cd = (r['CD'] or '').strip()
            r['cd'] = cd
            r['nm'] = na.get(cd, '')
            r['ken'] = int(r['KEN'] or 0)
            r['syu'] = int(r['SYU'] or 0)
            r['mada'] = r['ken'] - r['syu']
        d['shurui'] = shu
        # ── 未出荷を製番ごとに（ユニット納期の古い順）
        d['seiban'] = _q(con, cimdb.kagiri_sql(
            'SELECT u.%s AS SEIBAN, COUNT(*) AS KEN, MIN(NULLIF(u.%s, 0))'
            ' AS NOUKI, MAX(a.%s) AS KENMEI,'
            ' SUM(CASE WHEN %s THEN 1 ELSE 0 END) AS KUMI %s WHERE %s'
            ' GROUP BY u.%s ORDER BY MIN(NULLIF(u.%s, 0)), u.%s'
            % (Q('SEIBAN'), Q('UNOUKI'), Q('KENMEI'), _aru((7, 8)), _JOIN,
               moto, Q('SEIBAN'), Q('UNOUKI'), Q('SEIBAN')), kagiri))
        for r in d['seiban']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
            r['kenmei'] = (r.get('KENMEI') or '').strip()
            r['nouki'] = repo.dt(r.get('NOUKI'))
            r['ken'] = int(r['KEN'] or 0)
            r['kumi'] = int(r['KUMI'] or 0)
        return d
    finally:
        con.close()


def hitotsu(seiban, kagiri=200):
    """製番1つぶんのユニット。段ごとの予定日と実績日を並べる。"""
    s = repo.key(seiban)
    if not s:
        return None
    con = cimdb.connect()
    try:
        na = unit_mei(con)
        atama = _q1(con, 'SELECT %s AS KENMEI FROM AJUGFP WHERE %s = ?'
                    % (Q('KENMEI'), Q('SEIBAN')), (s,))
        hashira = [{'nm': nm, 'waku': waku} for nm, waku, _k in DAN]
        erabi = [Q('KOMOKU'), Q('UNITCD'), Q('UNOUKI')]
        for h in hashira:
            for w in h['waku']:
                erabi += [Q('WYOTEI_%d' % w), Q('WKANBI_%d' % w)]
        gyo = _q(con, cimdb.kagiri_sql(
            'SELECT %s FROM CUNIFP WHERE %s = ? ORDER BY %s, %s'
            % (', '.join(erabi), Q('SEIBAN'), Q('KOMOKU'), Q('UNITCD')),
            kagiri), (s,))
        if not gyo:
            return None
        for r in gyo:
            cd = (r.get('UNITCD') or '').strip()
            r['unit'] = cd
            r['unit_nm'] = na.get(cd, '')
            r['nouki'] = repo.dt(r.get('UNOUKI'))
            r['dan'] = []
            for h in hashira:
                # 枠は「作業」と「変更作業」の2つ。遅いほうの日を出し、
                # 変更の枠に日が入っていれば「変」を付ける。
                yo = [r.get('WYOTEI_%d' % w) or 0 for w in h['waku']]
                ka = [r.get('WKANBI_%d' % w) or 0 for w in h['waku']]
                r['dan'].append({
                    'yotei': repo.dt(max(yo)) if max(yo) else '',
                    'jisseki': repo.dt(max(ka)) if max(ka) else '',
                    'sumi': max(ka) > 0,
                    'henko': (yo[1] > 0 or ka[1] > 0)})
        kazu = int((_q1(con, 'SELECT COUNT(*) AS KEN FROM CUNIFP WHERE %s = ?'
                        % Q('SEIBAN'), (s,))).get('KEN') or 0)
        return {'seiban': s, 'seiban_h': repo.sb(s),
                'kenmei': (atama.get('KENMEI') or '').strip(),
                'hashira': hashira, 'gyo': gyo, 'kazu': kazu,
                'kagiri': kagiri, 'dan': _dan_hyo(con)}
    finally:
        con.close()
