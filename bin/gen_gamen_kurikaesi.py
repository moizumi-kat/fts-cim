# -*- coding: utf-8 -*-
"""繰返し行のある一覧画面の定義を、.SMD から Python として起こす。

     python3 bin/gen_gamen_kurikaesi.py <画面.SMD> <出力.py>

■ なぜ gen_gamen.py では起こせないか（2026-12-13 実測）
  `gen_gamen.py` は「.SMD の項目」と「COBOL の制御項目初期化Ｒ の並び」を
  **順番どおり1対1**で対応づける。鑑（Ａ１００４０Ｄ１）はそれで合うが、
  一覧画面は**並びが違う**ので合わない。

      .SMD の順   … ヘッダ → 明細行 → 入力欄
      COBOL の順  … ヘッダ → 入力欄 → 明細行

  Ａ１００６０Ｄ１ は「画面25／COBOL16」で止まっていた（COBOL 側の
  明細行は添字つき `見積書用品名(IDX1)` なので数が合わない）。

■ どう起こすか
  .SMD の項目を**行ごと**に見ると、明細行は**同じ桁・同じ長さが
  きれいに繰り返す**。先頭の行だけが名前つき（Ｗ０１１〜）で、
  2行目以降は通し番号（］０００１〜）になっている。
  そこで「先頭行の並びと同じ長さの並びが続く行」を繰返しとみなし、
  **1行ぶんの刻み（バイト）** を測って OCCURS として出す。

  名前は呼び手が渡す（COBOL の制御項目初期化Ｒ から取った並び）。
  **長さが1つでも食い違ったら、その場で止める**（当てずっぽうで
  それらしい定義を作らない）。
"""
import sys, pathlib, collections

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import smd_parse


def kumi(michi):
    """.SMD → (画面名, レコード長, ヘッダ, 明細1行, 刻み, 回数, 入力欄)"""
    na, ko, naga = smd_parse.yomu(michi)
    k = [x for x in ko if x.get('gyo') is not None and x.get('ichi')]
    gyo = collections.defaultdict(list)
    for x in k:
        gyo[x['gyo']].append(x)
    for g in gyo:
        gyo[g].sort(key=lambda z: z['keta'])

    def katachi(ra):
        """その行の「桁と長さ」の形。中身の名前は見ない。"""
        return tuple((z['keta'], z.get('naga2') or 0) for z in ra
                     if (z.get('naga2') or 0) > 0
                     and str(z['nm'])[:1] in ('R', 'W', ']'))

    # いちばん多く現れる「行の形」が明細行
    kazoe = collections.Counter(katachi(gyo[g]) for g in gyo)
    kata, kaisu = kazoe.most_common(1)[0]
    if kaisu < 3 or not kata:
        raise SystemExit('繰返しの行が見つかりません（%s）' % michi)
    meisai_gyo = sorted(g for g in gyo if katachi(gyo[g]) == kata)
    hajime = meisai_gyo[0]

    def atai(ra):
        # **入出力の項目だけ**（Ｒ＝入力／Ｗ＝出力／］＝繰返し2行目以降）。
        # 定義体に焼き付けた見出しの字も長さを持つので、名前で分ける。
        #
        # ■ 位置は `k6`（レコード内位置）。`ichi` ではない（2026-12-13）
        #   `ichi` は**項目表の並び**（16バイト刻み）で、レコードの位置とは
        #   別物。はじめ `ichi` を使って、明細行の値がずれた。
        #   `k6` は「前の項目の k6 ＋ データ長 ＋ 5（制御部）」で続く。
        return sorted([z for z in ra
                       if (z.get('naga2') or 0) > 0
                       and str(z['nm'])[:1] in ('R', 'W', ']')],
                      key=lambda z: z['k6'])

    sen = atai(gyo[hajime])
    tsugi = atai(gyo[meisai_gyo[1]])
    kizami = tsugi[0]['k6'] - sen[0]['k6']
    # 刻みが本当に一定か（1つでも違えば止める）
    for i, g in enumerate(meisai_gyo):
        ra = atai(gyo[g])
        if len(ra) != len(sen):
            raise SystemExit('繰返しの行 %d の項目数が違います' % g)
        for a, b in zip(sen, ra):
            if b['k6'] - a['k6'] != kizami * i or (b.get('naga2') or 0) != (a.get('naga2') or 0):
                raise SystemExit('繰返しの刻みが一定でありません（行 %d）' % g)

    atama = [z for g in sorted(gyo) if g < hajime for z in atai(gyo[g])]
    iri = [z for g in sorted(gyo) if g > meisai_gyo[-1] for z in atai(gyo[g])]
    atama.sort(key=lambda z: z['k6']); iri.sort(key=lambda z: z['k6'])
    return na, naga, atama, sen, kizami, len(meisai_gyo), iri


def dasu(michi, na_atama, na_meisai, na_iri, saki):
    na, naga, atama, sen, kizami, kaisu, iri = kumi(michi)
    for mei, ra, nara in (('ヘッダ', atama, na_atama), ('明細', sen, na_meisai),
                          ('入力', iri, na_iri)):
        if len(ra) != len(nara):
            raise SystemExit('%s の項目数が合いません（画面 %d／渡された名前 %d）'
                             % (mei, len(ra), len(nara)))
    out = ['# -*- coding: utf-8 -*-',
           '"""画面 %s の定義。bin/gen_gamen_kurikaesi.py が自動生成。**手で直さない。**' % na,
           '',
           '   位置・桁・長さ … %s（現物）' % pathlib.Path(michi).name,
           '   項目名         … ＣＯＢＯＬ の「制御項目初期化Ｒ」の並び',
           '   ※ ＸＭＤＬＩＢ のコピー原文は未入手。入手したら突き合わせること。',
           '',
           '   KOUMOKU の1件 = (画面名, 項目名, 行, 桁, 表示長, データ長, 位置, 型, 群)',
           '   明細行は %d 回の繰返し（1行 %d バイト）。項目名は「名前(n)」の形。' % (kaisu, kizami),
           '"""', '',
           "GAMEN = %r" % na, 'NAGASA = %d' % naga,
           'KURIKAESI = %d' % kaisu, 'KIZAMI = %d' % kizami, '',
           'KOUMOKU = [']
    def gyo1(x, nm, gun):
        return ("    (%-8r, %-22r, %2d, %2d, %3d, %3d, %5d, %r, %d),"
                % (x['nm'], nm, x['gyo'], x['keta'], x.get('naga') or 0,
                   x.get('naga2') or 0, x['k6'], 'X', gun))
    for x, nm in zip(atama, na_atama):
        out.append(gyo1(x, nm, 1))
    for i in range(kaisu):
        for x, nm in zip(sen, na_meisai):
            y = dict(x)
            y['k6'] = x['k6'] + kizami * i
            y['gyo'] = x['gyo'] + i
            y['nm'] = x['nm'] if i == 0 else '%s_%d' % (x['nm'], i + 1)
            out.append(gyo1(y, '%s(%d)' % (nm, i + 1), 2))
    for x, nm in zip(iri, na_iri):
        out.append(gyo1(x, nm, 3))
    out += [']', '', 'HENSYUU = {}', '']
    pathlib.Path(saki).write_text('\n'.join(out), encoding='utf-8')
    print('  %s … ヘッダ%d ／ 明細%d×%d回 ／ 入力%d ＝ %d項目'
          % (saki, len(atama), len(sen), kaisu, len(iri),
             len(atama) + len(sen) * kaisu + len(iri)))


if __name__ == '__main__':
    print(__doc__)
