# -*- coding: utf-8 -*-
"""繰返しの無い画面の定義を、.SMD の **k6 の並び**で起こす。

     （呼び手が「k6 の順に並べた項目名」を渡す）

■ gen_gamen.py / gen_gamen_kurikaesi.py との違い（2026-12-13）
  ・`gen_gamen.py`            … .SMD の項目と ＣＯＢＯＬ の「制御項目初期化」の
                                 並びを**順番どおり1対1**で当てる。鑑はこれで合う。
  ・`gen_gamen_kurikaesi.py`  … 明細行が**同じ刻みで繰り返す**一覧画面むけ。
  ・ここ                      … 繰返しは無いが、ＣＯＢＯＬ の初期化段落の並びが
                                 画面の並びと**違う**もの（Ａ１００９０Ｄ１ は
                                 添字つきの表が横に並ぶので、初期化段落は
                                 「見出し→メッセージ→表」の順で画面と合わない）。

  位置は `k6`（レコード内位置）。`ichi`（項目表の並び）ではない。
  **数が1つでも食い違ったら、その場で止める**（当てずっぽうで作らない）。
"""
import sys, pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import smd_parse


def kumi(michi):
    """.SMD → (画面名, レコード長, [入出力項目を k6 順に])"""
    na, ko, naga = smd_parse.yomu(michi)
    io = [x for x in ko
          if x.get('gyo') is not None and x.get('ichi')
          and (x.get('naga2') or 0) > 0
          and str(x['nm'])[:1] in ('R', 'W', ']')]
    return na, naga, sorted(io, key=lambda z: z['k6'])


def dasu(michi, namae, saki):
    na, naga, io = kumi(michi)
    if len(io) != len(namae):
        raise SystemExit('項目数が合いません（画面 %d ／ 渡された名前 %d）'
                         % (len(io), len(namae)))
    out = ['# -*- coding: utf-8 -*-',
           '"""画面 %s の定義。bin/gen_gamen_k6.py が自動生成。**手で直さない。**' % na,
           '',
           '   位置・桁・長さ … %s（現物）' % pathlib.Path(michi).name,
           '   項目名         … ＣＯＢＯＬ の画面エリア（Ｄ画面）の並びを',
           '                     .SMD の k6 の順に並べ直したもの',
           '   ※ ＸＭＤＬＩＢ のコピー原文は未入手。入手したら突き合わせること。',
           '',
           '   KOUMOKU の1件 = (画面名, 項目名, 行, 桁, 表示長, データ長, 位置, 型, 群)',
           '"""', '',
           "GAMEN = %r" % na, 'NAGASA = %d' % naga, '',
           'KOUMOKU = [']
    for x, nm in zip(io, namae):
        out.append("    (%-8r, %-20r, %2d, %2d, %3d, %3d, %5d, %r, %d),"
                   % (x['nm'], nm, x['gyo'], x['keta'], x.get('naga') or 0,
                      x.get('naga2') or 0, x['k6'], 'X', 1))
    out += [']', '', 'HENSYUU = {}', '']
    pathlib.Path(saki).write_text('\n'.join(out), encoding='utf-8')
    print('  %s … %d項目（レコード長 %d）' % (saki, len(io), naga))


if __name__ == '__main__':
    print(__doc__)
