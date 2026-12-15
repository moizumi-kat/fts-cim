# -*- coding: utf-8 -*-
"""取り込んだ文字の中に「変な字」が残っていないかを、**全表**で数える。

     python3 -I bin/chk_hen_moji.py <SFL.zip> [先頭何バイト読むか]

■ なぜ（2026-12-14・茂泉様ご指摘）
  半角カナが崩れていた（'ｱﾗ-ﾑ' → 'aÝ-w'）。直したあと、
  **ほかに崩れている字が無いか**を、推測ではなく実データで洗う。

■ 何を「変な字」とみなすか
  ① 制御文字（Ｕ＋００００〜００１Ｆ・００７Ｆ〜００９Ｆ）
     … 文字として出ないもの。崩れの典型。
  ② ラテン１の文字（Ｕ＋００Ａ０〜００ＦＦ。Ý ´ ¸ ® þ など）
     … 日本語のデータに出るはずがない。半角カナ崩れの指紋。
  ③ 〓 … 富士通の外字で、ＥＵＣ－ＪＰ に無いもの（崩れではなく「未対応」）
  ④ Ｕ＋ＦＦＦＤ … 読めずに置き換えられた字

  数えるのは**読んだ結果の文字**なので、取り込み後のデータと同じ。
  判定は列ごとにまとめ、**例を1つ添える**（直す手がかりにするため）。
"""
import sys, pathlib, zipfile, tempfile, re, collections, unicodedata

ここ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ここ))
sys.path.insert(0, str(ここ.parent / 'proto'))
import sfl                                                   # noqa: E402
from cim.schema_gen import TABLES                            # noqa: E402


def shurui(c):
    o = ord(c)
    if o < 0x20 or 0x7F <= o <= 0x9F:
        return '制御文字'
    if 0xA0 <= o <= 0xFF:
        return 'ラテン１'
    if c == '〓':
        return '外字（〓）'
    if c == '�':
        return '読めず'
    return None


def hyo_na(stem):
    s = stem.upper()
    if s in TABLES:
        return s
    m = re.match(r'^(.*?)\d+$', s)
    return m.group(1) if m and m.group(1) in TABLES else None


def main():
    z = zipfile.ZipFile(sys.argv[1])
    yomu = int(sys.argv[2]) if len(sys.argv) > 2 else 4 << 20
    kari = pathlib.Path(tempfile.mkdtemp(prefix='hen_'))
    kazu = collections.Counter()          # (表.列, 種類) → 件数
    rei = {}
    hyo_kazu = 0
    try:
        for nm in sorted(z.namelist()):
            if not nm.upper().endswith('.SFL'):
                continue
            t = hyo_na(pathlib.Path(nm).stem)
            if t is None:
                continue
            p = kari / pathlib.Path(nm).name
            try:
                with z.open(nm) as fi, open(p, 'wb') as fo:
                    fo.write(fi.read(yomu))
                # ★取り込みと**同じ条件**で数える（2026-12-15）。
                #   シフト符号の列（対象外＝空）を渡し忘れると、
                #   データベースには入っていない制御文字を数えてしまう。
                dd = sfl.dan(tuple(TABLES[t]['cols']), sfl.shift_hiku(str(p)))
                kahen = sfl.kahen_hiku(str(p))
                b = p.read_bytes()
                j = sfl.kaiseki(b)
                if not j['ichi']:
                    continue
                hyo_kazu += 1
                for pos in j['ichi']:
                    rec = b[pos:pos + j['naga']]
                    d = sfl._hitotsu_dan(rec, dd, kahen)
                    if d is None:
                        continue
                    for na_, v in d.items():
                        if not isinstance(v, str):
                            continue
                        for c in v:
                            s = shurui(c)
                            if not s:
                                continue
                            k = ('%s.%s' % (t, na_), s)
                            kazu[k] += 1
                            rei.setdefault(k, (c, v.rstrip()[:46]))
            except Exception:
                pass
            finally:
                if p.exists():
                    p.unlink()
    finally:
        try:
            kari.rmdir()
        except OSError:
            pass

    matome = collections.Counter()
    for (k, s), n in kazu.items():
        matome[s] += n
    print('■ 調べた表 %d本（各ファイルの先頭 %d バイト）' % (hyo_kazu, yomu))
    print('■ 種類ごとの合計')
    for s, n in matome.most_common():
        print('   %-10s %8d字' % (s, n))
    print()
    erabu = sys.argv[3] if len(sys.argv) > 3 else ''
    print('■ 列ごと（多い順・上位60%s）'
          % ('／種類＝%s だけ' % erabu if erabu else ''))
    print('%-24s %-10s %8s  %s' % ('表.列', '種類', '件数', '例'))
    for (k, s), n in [x for x in kazu.most_common()
                      if not erabu or x[0][1] == erabu][:60]:
        c, v = rei[(k, s)]
        na = unicodedata.name(c, 'U+%04X' % ord(c))
        print('%-24s %-10s %8d  %r  ← %r' % (k, s, n, na, v))
    return 0


if __name__ == '__main__':
    sys.exit(main())
