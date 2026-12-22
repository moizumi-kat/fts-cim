# -*- coding: utf-8 -*-
"""客先変更請求 ＝ 受注のあとに起きた変更と、客先への請求。

茂泉様ご指示（2026-12-21）「はい、進めてくださいね」

■ 使う表
  ＫＹＡＫＵＴＦＰ 客先変更請求管理ファイル 1,439件。
  1行の中に**変更の明細が10組**（明細変更日・変更項目・変更内容・
  責任部所・対応部所・変更工数・変更費用）。

■ ★ 1行＝1製番ではない（2026-12-21 実測・作りかけを直した）
  はじめ「製番ごとに1行」と思って作ったが、実際の鍵は
  **製番＋管理番号１＋管理番号２＋枝番号**（この4つで重複ゼロ）。
      1,439行 ／ 製番は **580**。1製番に最大25行。
  管理番号１は年（25・26）らしく、1件の請求ごとに1行＝**請求の束**。
  ・製番で1行だけ読むと**残りを黙って落とす**ので、製番の画面では
    その製番の請求を**全部**出す。
  ・受注金額（ＪＹＵＫＩＮ）は**その請求の時点の受注額**で、行ごとに違う
    （例 製番3-21191 は 163,500,000〜114,510,000）。**足してはいけない**。
    製番の見出しには「いちばん新しい請求の時点」の額を出す。

■ ★★ 使っていない明細の枠に**前の値が残っている**（2026-12-21 実測）
  10組を素直に足すと 変更費用 364,854,034 になるが、これは**誤り**。
  明細変更日が入っていない枠にも工数・費用が残っている（明細10 では
  1,439行のうち 1,434行が「日付なしなのに値あり」）。
  **明細変更日が入っている枠だけ**を数えると 96,222,074。3.8倍ちがう。

  「日付のある枠だけが有効」で正しいことは、**別の欄で裏を取った**：
      変更回数（ＨＥＮＫＡＩ）＝ 日付のある明細の数
      1,437行で完全一致・食い違い 0
      （残り2行は変更回数が 16・12 で、明細の枠は10までしか無い。
        11回目から先はこのファイルに入らない＝下の数は少なめに出る）

■ ★ 「対応部所」は部所コードとして使われていない
  ＴＡＩＯＵ＿ｎ は実データでは **0 か その明細の番号 n** しか入っていない
  （それ以外の値 0 件）。部所コードの意味を持っていないので、
  **画面には出さない**。意味が分かれば足す。

■ 言い切らないこと
  このファイルは**客先に請求する変更**のファイルなので、責任部所は
  1,439件すべて「客先」（KYAHN1CF が NC"客先" を直に入れている作り）。
  社内の責任で起きた変更は**ここには入っていない**。社内側は「負担」で、
  変更ファイル FMESAISF（1,932件・中身のある枠3,863）に分かれて入っている。
  原文は FUNA01CF〜FUNA05CP、名称は ANAMMP の区分42・51・52。（2026-12-22 探し直し）
  「変更の全体像」ではなく「客先請求ぶん」とだけ書く。
"""
from . import db as cimdb
from . import repo

Q = cimdb.Q

KAZU = 10                       # 明細の枠の数


def _q(con, sql, hiki=()):
    return [dict(r) for r in cimdb.q(con, sql, hiki)]


def _q1(con, sql, hiki=()):
    r = _q(con, sql, hiki)
    return r[0] if r else {}


def _i(v):
    return int(v or 0)


def _f(v):
    return round(float(v or 0), 1)


def _hi(i):
    return Q('HASEBI_%d' % i)


def _wa(retsu, kata=int):
    """明細変更日が入っている枠だけを足す式。"""
    return ' + '.join('(CASE WHEN %s > 0 THEN %s ELSE 0 END)'
                      % (_hi(i), Q('%s_%d' % (retsu, i)))
                      for i in range(1, KAZU + 1))


_ARU = ' + '.join('(CASE WHEN %s > 0 THEN 1 ELSE 0 END)' % _hi(i)
                  for i in range(1, KAZU + 1))


def _wa_sum(shiki):
    """枠ごとの式を、行をまたいで足せる形にする。"""
    return 'SUM(%s)' % shiki


def ichiran(kagiri=50):
    con = cimdb.connect()
    try:
        d = {'kagiri': kagiri, 'kazu': KAZU}
        a = _q1(con, 'SELECT COUNT(*) AS KEN, COUNT(DISTINCT %s) AS SEIBAN,'
                ' SUM(%s) AS MEISAI, SUM(%s) AS HIYOU, SUM(%s) AS KOSU'
                ' FROM KYAKUTFP'
                % (Q('SEIBAN'), _ARU, _wa('HIYOUU'), _wa('KOUSUU')))
        d['kei'] = {'ken': _i(a.get('KEN')), 'seiban': _i(a.get('SEIBAN')),
                    'meisai': _i(a.get('MEISAI')),
                    'hiyou': _i(a.get('HIYOU')), 'kosu': _f(a.get('KOSU'))}
        # ★ 枠を素直に足すといくらになるか（誤りの大きさを画面に出す）
        nama = _q1(con, 'SELECT %s AS HIYOU, %s AS KOSU FROM KYAKUTFP'
                   % (' + '.join('SUM(%s)' % Q('HIYOUU_%d' % i)
                                 for i in range(1, KAZU + 1)),
                      ' + '.join('SUM(%s)' % Q('KOUSUU_%d' % i)
                                 for i in range(1, KAZU + 1))))
        d['nama'] = {'hiyou': _i(nama.get('HIYOU')),
                     'kosu': _f(nama.get('KOSU'))}
        # ★ 変更回数と突き合わせ（画面を開くたびに数え直す）
        aw = _q1(con, 'SELECT COUNT(*) AS KEN,'
                 ' SUM(CASE WHEN %s <= %d AND %s = (%s) THEN 1 ELSE 0 END)'
                 ' AS ONAJI,'
                 ' SUM(CASE WHEN %s > %d THEN 1 ELSE 0 END) AS KOERU,'
                 ' SUM(CASE WHEN %s <= %d AND %s <> (%s) THEN 1 ELSE 0 END)'
                 ' AS CHIGAU FROM KYAKUTFP'
                 % (Q('HENKAI'), KAZU, Q('HENKAI'), _ARU,
                    Q('HENKAI'), KAZU, Q('HENKAI'), KAZU, Q('HENKAI'), _ARU))
        d['awase'] = {'ken': _i(aw.get('KEN')), 'onaji': _i(aw.get('ONAJI')),
                      'koeru': _i(aw.get('KOERU')),
                      'chigau': _i(aw.get('CHIGAU'))}
        d['koeru_gyo'] = _q(con,
                            'SELECT %s AS SEIBAN, %s AS HENKAI FROM KYAKUTFP'
                            ' WHERE %s > %d ORDER BY %s DESC'
                            % (Q('SEIBAN'), Q('HENKAI'), Q('HENKAI'), KAZU,
                               Q('HENKAI')))
        for r in d['koeru_gyo']:
            r['seiban'] = (r.get('SEIBAN') or '').strip()
            r['seiban_h'] = repo.sb(r.get('SEIBAN'))
        # 変更回数ごとの分布
        d['kaisu'] = _q(con, 'SELECT %s AS K, COUNT(*) AS KEN FROM KYAKUTFP'
                        ' GROUP BY %s ORDER BY %s'
                        % (Q('HENKAI'), Q('HENKAI'), Q('HENKAI')))
        for r in d['kaisu']:
            r['k'] = _i(r['K'])
            r['ken'] = _i(r['KEN'])
        # 年ごと（明細1の日付の年で）
        d['nen'] = _q(con, 'SELECT %s AS Y, COUNT(*) AS KEN,'
                      ' COUNT(DISTINCT %s) AS SEIBAN, SUM(%s) AS HIYOU'
                      ' FROM KYAKUTFP WHERE %s > 0 GROUP BY %s ORDER BY %s'
                      % (_toshi(), Q('SEIBAN'), _wa('HIYOUU'), _hi(1),
                         _toshi(), _toshi()))
        for r in d['nen']:
            r['nen'] = _i(r['Y'])
            r['ken'] = _i(r['KEN'])
            r['seiban'] = _i(r['SEIBAN'])
            r['hiyou'] = _i(r['HIYOU'])
        # 製番ごと（変更費用の大きい順）。1製番に請求が何件もあるので
        # 製番でまとめる。受注金額は足さず、いちばん新しい請求の時点を出す。
        d['seiban'] = _q(con, cimdb.kagiri_sql(
            'SELECT k.%s AS SEIBAN, COUNT(*) AS SEIKYU,'
            ' SUM(k.%s) AS HENKAI, (%s) AS MEISAI, (%s) AS HIYOU,'
            ' (%s) AS KOSU, MAX(u.%s) AS KENMEI, MAX(k.%s) AS KANRN1'
            ' FROM KYAKUTFP k LEFT JOIN AJUGFP u ON u.%s = k.%s'
            ' GROUP BY k.%s ORDER BY (%s) DESC, k.%s'
            % (Q('SEIBAN'), Q('HENKAI'), _wa_sum(_ARU),
               _wa_sum(_wa('HIYOUU')), _wa_sum(_wa('KOUSUU')), Q('KENMEI'),
               Q('KANRN1'), Q('SEIBAN'), Q('SEIBAN'), Q('SEIBAN'),
               _wa_sum(_wa('HIYOUU')), Q('SEIBAN')), kagiri))
        for r in d['seiban']:
            _kazari(r)
            r['seikyu'] = _i(r.get('SEIKYU'))
        return d
    finally:
        con.close()


def _toshi():
    return 'CAST(%s / 10000 AS INT)' % _hi(1)


def _kazari(r):
    r['seiban'] = (r.get('SEIBAN') or '').strip()
    r['seiban_h'] = repo.sb(r.get('SEIBAN'))
    r['kenmei'] = (r.get('KENMEI') or '').strip()
    r['tantou'] = (r.get('STANTO') or '').replace('\u3000', '').strip()
    r['henkai'] = _i(r.get('HENKAI'))
    r['meisai'] = _i(r.get('MEISAI'))
    r['hiyou'] = _i(r.get('HIYOU'))
    r['kosu'] = _f(r.get('KOSU'))
    r['jyukin'] = _i(r.get('JYUKIN'))
    return r


def hitotsu(seiban):
    """製番1つぶん。**その製番の請求を全部**出す（1製番に何件もある）。"""
    s = repo.key(seiban)
    if not s:
        return None
    con = cimdb.connect()
    try:
        erabi = [Q('SEIBAN'), Q('KANRN1'), Q('KANRN2'), Q('EDABAN'),
                 Q('HENKAI'), Q('JYUKIN'), Q('STANTO')]
        for i in range(1, KAZU + 1):
            erabi += [Q('HASEBI_%d' % i), Q('HENKOU_%d' % i),
                      Q('HENNAI_%d' % i), Q('HENBU__%d' % i),
                      Q('KOUSUU_%d' % i), Q('HIYOUU_%d' % i)]
        rs = _q(con, 'SELECT %s, (%s) AS MEISAI, (%s) AS HIYOU, (%s) AS KOSU'
                ' FROM KYAKUTFP WHERE %s = ?'
                ' ORDER BY %s, %s, %s'
                % (', '.join(erabi), _ARU, _wa('HIYOUU'), _wa('KOUSUU'),
                   Q('SEIBAN'), Q('KANRN1'), Q('KANRN2'), Q('EDABAN')), (s,))
        if not rs:
            return None
        atama = _q1(con, 'SELECT %s AS KENMEI FROM AJUGFP WHERE %s = ?'
                   % (Q('KENMEI'), Q('SEIBAN')), (s,))
        seikyu = []
        for r in rs:
            _kazari(r)
            r['kanri'] = '%s-%s-%s' % (_i(r.get('KANRN1')),
                                       _i(r.get('KANRN2')),
                                       _i(r.get('EDABAN')))
            r['kirete'] = r['henkai'] > KAZU
            gyo = []
            for i in range(1, KAZU + 1):
                hi = _i(r.get('HASEBI_%d' % i))
                if not hi:
                    continue
                gyo.append({
                    'no': i, 'hi': repo.dt(hi),
                    'koumoku': (r.get('HENKOU_%d' % i) or '').strip(),
                    'naiyou': (r.get('HENNAI_%d' % i) or '').replace(
                        '\u3000', ' ').strip(),
                    'sekinin': (r.get('HENBU__%d' % i) or '').replace(
                        '\u3000', '').strip(),
                    'kosu': _f(r.get('KOUSUU_%d' % i)),
                    'hiyou': _i(r.get('HIYOUU_%d' % i))})
            r['gyo'] = gyo
            seikyu.append(r)
        # 受注金額は請求のたびに違うので足さない。いちばん新しい請求の額を出す。
        return {
            'seiban': s, 'seiban_h': repo.sb(s), 'kazu': KAZU,
            'kenmei': (atama.get('KENMEI') or '').strip(),
            'tantou': seikyu[-1]['tantou'],
            'seikyu': seikyu,
            'seikyu_kazu': len(seikyu),
            'henkai': sum(x['henkai'] for x in seikyu),
            'meisai': sum(len(x['gyo']) for x in seikyu),
            'hiyou': sum(x['hiyou'] for x in seikyu),
            'kosu': round(sum(x['kosu'] for x in seikyu), 1),
            'jyukin': seikyu[-1]['jyukin'],
            'kirete': any(x['kirete'] for x in seikyu),
        }
    finally:
        con.close()
