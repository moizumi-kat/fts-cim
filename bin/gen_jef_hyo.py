# -*- coding: utf-8 -*-
"""富士通の変換表（ＦＭＢ１ＪＥＦＭ．ＴＸＴ）から、ＪＥＦ→文字の表を起こす。

     python3 -I bin/gen_jef_hyo.py <FMB1JEFM.TXT> <出力.py>

■ 根拠（村上様 2026-12-15 ご提供「ＪＥＦコード変換手順書」）
  1. 変換表にあるコードは表に従う
  2. それ以外の ＪＩＳ 範囲（X'A1A1'〜X'FEFE'）は **ＪＥＦ − X'8080' を
     ＪＩＳ コードとし、Ｓｈｉｆｔ＿ＪＩＳ（ＣＰ９３２）経由で変換**
  3. どちらでも変換できないもののうち次は代替文字
         76B0 ↓ ／ 76B1 ↑ ／ 76B3 → ／ 76F1 in（半角2文字）／ 79D4 Φ
  4. それ以外は 〓
  ・行頭 `;;` はコメント。行頭 `;` 1つの行（テンプレート上コメントの
    特殊文字）も**変換に使う**。有効行を優先。
  ・同じ ＪＥＦ コードが複数行にあるときは**先に書かれた対応**を使う。
  ・**全角は全角のまま**。ＥＵＣ－ＪＰ 経由だと − 〜 ‖ ¢ £ ¬ が
    半角寄りの記号（Ｕ＋２２１２ 等）になるので ＣＰ９３２ 経由にする。
    （こちらが実データで見つけて `CP932_NI` で直していたのと同じ話）
"""
import sys, pathlib, re

# 手順書 3. の代替文字
DAIYO = {'76B0': '↓', '76B1': '↑', '76B3': '→', '76F1': 'in', '79D4': 'Φ'}


def jis_to_sjis(hi, lo):
    """ＪＩＳ（区点由来の2バイト）→ Ｓｈｉｆｔ＿ＪＩＳ の2バイト。

    ■ 下位の足し方を間違えやすい（2026-12-15 実測で発覚）
      区が**偶数**のときは **+0x7E**。はじめ +0x7D と書いて、
      偶数の区だけ1つ手前の字になっていた。
          70EC:3C57 → 遮 のはずが 車（ＪＩＳ 3C56）
          47C9:444D → 塚 のはずが 通
      奇数の区（葛・溝・№・Ⅰ・㈱…）は当たっていたので、**半分だけ合う**
      という分かりにくい壊れ方をしていた。文脈から付けた見当
      （遮断器・大塚製薬・北茨城市…）と食い違ったので気づけた。
      **「全部合う」まで確かめる。半分合っているのは合っていない。**
    """
    if hi & 1:
        lo += 0x1F
        if lo >= 0x7F:
            lo += 1
    else:
        lo += 0x7E
    hi = (hi - 0x21) >> 1
    hi += 0x81 if hi < 0x1F else 0xC1
    return bytes((hi, lo))


def yomu(michi):
    """ＦＭＢ１ＪＥＦＭ．ＴＸＴ → {ＪＥＦ4桁: 文字}。先に書かれたものを採る。"""
    t = pathlib.Path(michi).read_bytes().decode('cp932', 'replace')
    out, yomenai = {}, []
    for gyo in t.splitlines():
        if gyo.startswith(';;'):
            continue                       # ただの註
        hon = gyo.split(';', 2)
        # `;` 1つの行は「コメントになっている特殊文字」。中身は2つめの欄
        naka = hon[1] if (gyo.startswith(';') and len(hon) > 1) else hon[0]
        for jef, jis in re.findall(r'\b([0-9A-Fa-f]{4}):([0-9A-Fa-f]{4})\b', naka):
            jef = jef.upper()
            if jef in out:
                continue                   # 先に書かれたものを使う
            b = jis_to_sjis(int(jis[:2], 16), int(jis[2:], 16))
            try:
                out[jef] = b.decode('cp932')
            except Exception:              # noqa: BLE001
                yomenai.append((jef, jis))
    return out, yomenai


def main():
    hyo, yomenai = yomu(sys.argv[1])
    for k, v in DAIYO.items():
        hyo.setdefault(k, v)               # 表にあればそちらが優先
    saki = sys.argv[2]
    de = ['# -*- coding: utf-8 -*-',
          '"""ＪＥＦ の拡張文字 → 文字。bin/gen_jef_hyo.py が自動生成。**手で直さない。**',
          '',
          '   もと … 富士通「ＦＭＢ１ＪＥＦＭ．ＴＸＴ」（村上様 2026-12-15 ご提供）',
          '   ＋ 手順書 3. の代替文字 5件（↓ ↑ → in Φ）',
          '"""', '', 'JEF_HYO = {']
    for k in sorted(hyo):
        de.append('    %r: %r,' % (k, hyo[k]))
    de += ['}', '']
    pathlib.Path(saki).write_text('\n'.join(de), encoding='utf-8')
    print('%s … %d件（読めなかった %d件）' % (saki, len(hyo), len(yomenai)))
    print()
    print('■ こちらが文脈から見当をつけていたものと突き合わせ')
    mikon = {'70EC': '遮', '47C9': '塚', '4EF9': '扉', '61B4': '茨', '61B5': '葛',
             '70C6': '樋', '68D9': '那', '57C6': '？', '76FA': '№',
             '78D5': '㈱?', '78CF': '㈲?', '79D4': 'φ',
             '77DE': 'Ⅰ?', '77DF': 'Ⅱ?', '77E0': 'Ⅲ?', '47CA': '填?',
             '76F1': '″?', '7FE3': '】?', '7FE4': '】?', '50FC': '？',
             '5FFD': '？', '6EA4': '？', '77CA': '？', '76B0': '？', '76B1': '？'}
    for k in sorted(mikon):
        ima = hyo.get(k, '〓')
        shirushi = '○' if mikon[k].rstrip('?') == ima else ('―' if '？' in mikon[k] else '×')
        print('   %s %s  こちらの見当 %-4s → 変換表 %r' % (k, shirushi, mikon[k], ima))
    if yomenai:
        print()
        print('読めなかった ＪＩＳ コード %d件（先頭10件）: %s'
              % (len(yomenai), yomenai[:10]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
