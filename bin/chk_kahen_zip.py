# -*- coding: utf-8 -*-
"""ＳＦＬ．ｚｉｐ の全表を見て、**ほかに可変長の文字項目が無いか**を調べる。

     python3 -I bin/chk_kahen_zip.py <SFL.zip> [先頭何バイト読むか]

■ なぜ（2026-12-13）
  部品名称などの「先頭2バイト＝後続の有効バイト数」を外し忘れていた
  （README 2.4169）。外す対象は `sfl.KAHEN` に 5表ぶんだけ書いてある。
  **ほかにも同じ形の列が無いか**を、実データで確かめる。

  `bin/chk_kahencho.py` は .SMB（定義体）と展開済みの .SFL が要るが、
  手元には zip しか無いので、こちらは
    ・列の位置を `cim.schema_gen.TABLES` ＋ `sfl.dan()` から出す
    ・zip から**先頭の数ＭＢだけ**取り出して見る（判定は20件もあれば足りる）
  の2点で軽くしてある。判定の条件は chk_kahencho.py と同じ。

■ 判定（これを満たすものだけ可変長とみなす）
    ① 先頭2バイトを big-endian で読んだ n が 0 ≦ n ≦ 桁数−2
    ② 位置 2+n から後ろは全部詰め物（0x40／0x20／0x00）
    ③ 中身のある件が20件以上（でないと「空の列」まで可変長に見える）
"""
import sys, pathlib, zipfile, tempfile, re

ここ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ここ))
sys.path.insert(0, str(ここ.parent / 'proto'))
import sfl                                                   # noqa: E402
from cim.schema_gen import TABLES                            # noqa: E402

TSUME = (0x40, 0x20, 0x00)
SITA = 20


def shiraberu(b, ichi, naga, o, keta):
    ok = ng = nakami = 0
    for p in ichi:
        fld = b[p:p + naga][o:o + keta]
        if len(fld) < keta:
            continue
        n = int.from_bytes(fld[:2], 'big')
        if n <= keta - 2 and all(c in TSUME for c in fld[2 + n:]):
            ok += 1
            if n > 0 and fld[2] not in TSUME:
                nakami += 1
        else:
            ng += 1
    return ok, ng, nakami


def hyo_na(stem):
    s = stem.upper()
    if s in TABLES:
        return s
    m = re.match(r'^(.*?)\d+$', s)
    return m.group(1) if m and m.group(1) in TABLES else None


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    z = zipfile.ZipFile(sys.argv[1])
    yomu_byte = int(sys.argv[2]) if len(sys.argv) > 2 else 8 << 20
    kari = pathlib.Path(tempfile.mkdtemp(prefix='kahen_'))
    kahen, futsu, miban, yomenai = [], 0, 0, []
    mita = set()
    try:
        for nm in sorted(z.namelist()):
            if not nm.upper().endswith('.SFL'):
                continue
            t = hyo_na(pathlib.Path(nm).stem)
            if t is None or t in mita:
                continue
            mita.add(t)
            p = kari / pathlib.Path(nm).name
            try:
                with z.open(nm) as fi, open(p, 'wb') as fo:
                    fo.write(fi.read(yomu_byte))
                b = p.read_bytes()
                j = sfl.kaiseki(b)
                if not j['ichi']:
                    miban += 1
                    continue
                dd = sfl.dan(tuple(TABLES[t]['cols']))
                sude = sfl.KAHEN.get(t, frozenset())
                for na_, shu, a, _b2, n, _shou, _keta in dd:
                    if shu != 'A' or n < 4:
                        continue
                    ok, ng, nakami = shiraberu(b, j['ichi'], j['naga'], a, n)
                    if ok + ng < SITA:
                        continue
                    if ng == 0 and nakami >= SITA:
                        kahen.append((t, na_, n, ok, nakami,
                                      '済' if na_ in sude else '★未'))
                    else:
                        futsu += 1
            except Exception as e:                           # noqa: BLE001
                yomenai.append((t, '%s: %s' % (type(e).__name__, e)))
            finally:
                if p.exists():
                    p.unlink()
    finally:
        try:
            kari.rmdir()
        except OSError:
            pass

    print('■ 可変長（先頭2バイト＝長さ）と実データで判定できた列 … %d件'
          % len(kahen))
    print('%-10s %-10s %4s %7s %7s  %s'
          % ('表', '列', '桁', '件数', '中身あり', 'KAHEN'))
    for x in sorted(kahen):
        print('%-10s %-10s %4d %7d %7d  %s' % x)
    mada = [x for x in kahen if x[5] == '★未']
    print()
    print('ふつうの文字項目と判定 %d件 ／ 中身の無いファイル %d本'
          % (futsu, miban))
    if yomenai:
        print('読めなかったファイル %d本' % len(yomenai))
        for t, e in yomenai[:10]:
            print('   %-10s %s' % (t, e))
    print()
    if mada:
        print('★ KAHEN に入っていない可変長の列が %d件あります' % len(mada))
        for x in mada:
            print('   %s.%s' % (x[0], x[1]))
        return 1
    print('KAHEN に入っていない可変長の列はありません。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
