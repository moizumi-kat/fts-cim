# -*- coding: utf-8 -*-
"""画面の**中身**（実データが出るか）を全数で測る。

    FTSCIM_DRIVER=sqlite python3 -I uratori.py [出力先.json]

■ 何をするか（茂泉様ご指示 2026-12-30「中身の裏取りも進めて下さい」）
  画面の枠は 97% 出るが、**実データまで確かめたのは 54工程（23%）**だけだった。
  残りは「条件を入れずに動かした空の初期画面」しか見ていない。
  そこで、実データから拾った鍵（製番・見積№・部所・取引先・日付）を
  条件として入れ、**出る／出ない**を1工程ずつ測る。

■ 鍵は実データから拾う（決めうちしない）
  製番 512043 は、営業項目・原価項目・受注鑑・受注項目・工程実績・出図
  ジャーナルの **6表すべてに居る**ので、これを軸にする。
  そこから見積№・物件№・部所・係・依頼先・発行日を引いた。

■ 数え方
  同じ工程を**条件なし／条件ありの2回**動かし、
  「**出るだけの項目（iri=False）に値が入っている数**」を比べる。
  増えていれば、打った条件でデータが引けたということ。
  見出し（定義体に焼き付けた字）は数えない。

■ 入れない欄
  確認・処理区分・選択・操作表示・ダミーリードは**空のまま**にする。
  更新を起こしかねないので（書き込みは ROLLBACK するが、
  読むだけの裏取りに更新を混ぜない）。
"""
import sys, io, json, time, pathlib, contextlib, collections

sys.path.insert(0, '.')
from cim import jokyo, jikkou                                    # noqa: E402

SAKI = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'uratori.json')

# ── 実データから拾った鍵（2026-12-30 実測）──────────────
KAGI = {
    'seiban':  '512043',
    'seiban1': '5',
    'seiban2': '12043',
    'mituno':  '51230182',
    'bkenno':  '51230137',
    'bsyo':    '12',
    'kakari':  '42',
    'torihiki': '12365',
    'hi8':     '20250611',
    'hi6':     '250611',
    'hajime8': '20250101', 'hajime6': '250101',
    'owari8':  '20251231', 'owari6':  '251231',
    'komoku':  '1',
    'nen':     '25',
    'tsuki':   '06',
    # 2026-12-30 の1回目の測定で「辞書に無くて入れられなかった」分を足した
    'nen4':    '2025',
    'shire':   '06551',    # FSIRFP（製番512043）の仕入先コード
    'tanto4':  '1204',     # 組織マスタ 部所12＋担当04（佐藤 政則）
    'tanto2':  '04',
    # 2026-12-30 の2回目の測定で足した分
    'work':    '1120',     # 工程実績 CJISFP（製番512043）の作業コード
    'shokuba': '6200',     # 同　実績職場コード
    # 部品マスタ FBHNMP に実在する組（品名＋メーカ＋型式）。
    #   メンテ画面は「この3つで1件を引く」作りなので、ばらばらの値では
    #   引けない。1回目は品名だけ実在値（ELB）を入れていて空振りだった。
    'hinmei':  'MCB',
    'maker':   'F',
    'kata':    'EA32',
}

# 入れない欄（更新を起こしかねないもの・画面の飾り）
IRENAI = ('確認', '選択', '操作表示', 'ダミーリード', '操作指示',
          '次画面', '前画面', 'システム日付')

# ■ 処理区分は**入れない**（2026-12-30 実測の結論）
#   「処理区分が空だと先へ進まない」画面が12本あったので 1 を入れて
#   測り直したが、**値が出る工程は 137 で1本も変わらなかった**
#   （新しく出た0・出なくなった0・打ち切りも同数）。
#   区分 1 の意味はプログラムごとに違う（新規／発行／取消…）ので、
#   効き目が無いのに当てずっぽうで入れるのはやめる（方針1-3 安全側）。
SYORI = None


def _atai(cob, naga):
    """入力欄の名前 → 入れる値。入れないなら None。"""
    if not cob:
        return None
    for x in IRENAI:
        if cob.startswith(x):
            return None
    k = KAGI
    if cob == '製番１':
        return k['seiban1']
    if cob == '製番２':
        return k['seiban2']
    if '製番' in cob:
        return k['seiban'] if naga >= 6 else None
    if '物件' in cob and ('番' in cob or 'Ｎ' in cob):
        return k['bkenno']
    if '見積' in cob and ('番号' in cob or '№' in cob or 'ナンバー' in cob
                          or 'Ｎ' in cob):
        return k['mituno']
    if '部所' in cob:
        return k['bsyo'] if naga <= 3 else None
    if cob.startswith('係'):
        return k['kakari'] if naga <= 3 else None
    if ('依頼先' in cob or '取引先' in cob or '受注先' in cob) and 'コード' in cob:
        return k['torihiki']
    if '発行日' in cob or '日付' in cob or '計上日' in cob or '納期' in cob:
        if '先頭' in cob or '開始' in cob or 'から' in cob:
            return k['hajime8'] if naga >= 8 else k['hajime6']
        if '最終' in cob or '終了' in cob or 'まで' in cob:
            return k['owari8'] if naga >= 8 else k['owari6']
        return k['hi8'] if naga >= 8 else (k['hi6'] if naga >= 6 else None)
    if cob == '処理区分':
        return SYORI          # いまは None（上の註を参照）
    if cob in ('項目', '項番', '受注項目', '明細項番', '項目番号'):
        return k['komoku']
    # ■ 「指定開始１〜／指定終了１〜」のような**範囲指定**（2026-12-31）
    #   工程123 項目指定実行予算額照会 は、製番を入れただけでは
    #   「検索項目を入力して下さい」で止まる。範囲を入れて初めて
    #   原価を集計する。**それらしい入力**として 1本目に 001〜999
    #   （＝全項目）を入れる。2本目以降は空のまま。
    if cob.startswith('指定開始') or cob.startswith('開始項目'):
        return '001' if cob.endswith(('１', '1')) else None
    if cob.startswith('指定終了') or cob.startswith('終了項目'):
        return '999' if cob.endswith(('１', '1')) else None
    # 年月日を分けて打たせる画面（開始年・開始月・開始日／終了〜）
    if cob in ('年', '開始年', '終了年'):
        return k['nen4'] if naga >= 4 else k['nen']
    if cob in ('月', '開始月', '終了月'):
        return k['tsuki'] if cob != '開始月' else '01'
    if cob in ('日', '開始日'):
        return '01'
    if cob == '終了日':
        return '31'
    if 'メーカ' in cob:
        return k['maker']
    if '作業コード' in cob:
        return k['work']
    if '職場' in cob and 'コード' in cob:
        return k['shokuba']
    if cob in ('型式', '正式型式', '参照型式'):
        return k['kata']
    if '仕入先' in cob and 'コード' in cob:
        return k['shire']
    if cob == '品名':
        return k['hinmei']
    if '担当' in cob and 'コード' in cob:
        return k['tanto4'] if naga >= 4 else k['tanto2']
    # 製番を何本も打たせる画面（製番１１＝1本目の上1桁／製番１２＝下5桁）
    if cob in ('製番１１', '製番１'):
        return k['seiban1']
    if cob in ('製番１２', '製番２'):
        return k['seiban2']
    return None


def _kazoeru(r, uchi=()):
    """「**こちらが打っていない**項目に値が入っている数」を数える。

       ■ 1回目・2回目は「出るだけの項目（iri=False）」だけ数えていた
         （2026-12-30 に直した）。ところが照会画面は、**打てる欄に
         答えを返す**ことがある。工程12 同一物件見積照会 は、見積№を
         打つと物件№と件名を返すが、その2つも打てる欄なので
         **数えると 0**になり、「出ていない」と誤って数えていた。
         こちらが打った欄だけを除いて数えるのが正しい。
    """
    n = 0
    for g in r.get('gamen') or []:
        for ln in g['gyo']:
            for w in ln['waku']:
                if w.get('ko') and w['ko'] not in uchi \
                        and (w.get('moji') or '').strip('\x00\u3000 '):
                    n += 1
    for g in r.get('gamen_cob') or []:
        for w in g['gyo']:
            if w.get('nm') not in uchi \
                    and (w.get('atai') or '').strip('\x00\u3000 '):
                n += 1
    return n


def _ugokasu(pg, ire):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return jikkou.ugokasu(pg, ire=ire or None, byou=25)


def main():
    gyo, _ = jokyo.ichiran()
    out = []
    for i, x in enumerate(gyo, 1):
        p = x['p']
        yo = jikkou.koutei_pgm(p)
        pg = (next((c for c in yo if jikkou.genbun_aru(c)
                    and jikkou.gamen_mochi(c)), None)
              or next((c for c in yo if jikkou.genbun_aru(c)), None))
        if not pg:
            continue
        iri = jikkou.gamen_iri(pg)
        if not iri:
            continue
        ire, uchi = {}, set()
        for nm, k in iri.items():
            v = _atai(k.get('cob'), k.get('naga') or 0)
            if v:
                ire[nm] = v
                uchi.add(k.get('cob') or nm)
                uchi.add(nm)
        t = time.time()
        try:
            r0 = _ugokasu(pg, None)
            n0 = _kazoeru(r0, uchi)
        except BaseException as e:                      # noqa: BLE001
            r0, n0 = {'tomatta': '%s' % e}, -1
        try:
            r1 = _ugokasu(pg, ire)
            n1 = _kazoeru(r1, uchi)
        except BaseException as e:                      # noqa: BLE001
            r1, n1 = {'tomatta': '%s' % e}, -1
        rec = {'no': p['no'], 'nm': p['nm'], 'kind': p['kind'], 'pgm': pg,
               'iri': len(iri), 'ire': len(ire),
               'nashi': n0, 'ari': n1,
               'tomatta': (r1.get('tomatta') or '')[:60],
               'byou': round(time.time() - t, 1)}
        out.append(rec)
        print('%3d/%3d 工程%-4d %-9s 入力%2d→%2d  値 %3d→%3d %s %s'
              % (i, len(gyo), p['no'], pg, len(iri), len(ire), n0, n1,
                 '★ふえた' if n1 > n0 else ('＝' if n1 == n0 else 'へった'),
                 rec['tomatta'][:24]), flush=True)
        SAKI.write_text(json.dumps(out, ensure_ascii=False, indent=1),
                        encoding='utf-8')
    fu = sum(1 for z in out if z['ari'] > z['nashi'])
    print('\n■ まとめ  測った %d工程 ／ 値がふえた %d工程 （%.0f%%）'
          % (len(out), fu, 100 * fu / max(1, len(out))))


main()
