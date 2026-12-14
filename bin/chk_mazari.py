# -*- coding: utf-8 -*-
"""混在項目の読み方を直したら、**どの表のどの列が変わるか**を実データで数える。

     python3 -I bin/chk_mazari.py <SFL.zip> [先頭何バイト読むか]

■ なぜ（2026-12-14）
  混在項目（日本語と英数字が混ざる項目）を**見出し用の読み方**で解いていた。
  半角カナの表が当たらず、外字が3文字に開いて桁が変わる。
  直す前と後で値を突き合わせ、**影響する列と件数**を押さえてから入れ直す。
"""
import sys, pathlib, zipfile, tempfile, re, collections

ここ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ここ))
sys.path.insert(0, str(ここ.parent / 'proto'))
import sfl                                                   # noqa: E402
import teigitai_moji as tm                                   # noqa: E402
from cim.schema_gen import TABLES                            # noqa: E402

SO, SI = 0x28, 0x29


def furui(b):
    """直す前の読み方（見出し用の _mazari を使っていた）。"""
    if SO in b and SI in b and b.index(SO) < b.rindex(SI):
        return tm._mazari(b)
    return tm.ebcdic_data(b)


def atarasii(b):
    """直した後の読み方。**`sfl._moji` と同じ条件**で振り分ける。

       ここを `mazari_data()` の呼びっぱなしにすると、0x28 が1つだけ入った
       （＝混在ではない）項目まで数えてしまう（2026-12-14 実測で誤検出）。
    """
    if SO in b and SI in b and b.index(SO) < b.rindex(SI):
        return tm.mazari_data(b)
    return tm.ebcdic_data(b)


def hyo_na(stem):
    s = stem.upper()
    if s in TABLES:
        return s
    m = re.match(r'^(.*?)\d+$', s)
    return m.group(1) if m and m.group(1) in TABLES else None


def main():
    z = zipfile.ZipFile(sys.argv[1])
    yomu = int(sys.argv[2]) if len(sys.argv) > 2 else 4 << 20
    kari = pathlib.Path(tempfile.mkdtemp(prefix='maza_'))
    chigau = collections.Counter()
    mita_hyo = set()
    rei = {}
    nagasa_chigai = collections.Counter()      # 桁が変わったもの（外字）
    kana = collections.Counter()               # 半角カナの長音と棒
    try:
        for nm in sorted(z.namelist()):
            if not nm.upper().endswith('.SFL'):
                continue
            t = hyo_na(pathlib.Path(nm).stem)
            if t is None or t in mita_hyo:
                continue
            mita_hyo.add(t)
            p = kari / pathlib.Path(nm).name
            try:
                with z.open(nm) as fi, open(p, 'wb') as fo:
                    fo.write(fi.read(yomu))
                b = p.read_bytes()
                j = sfl.kaiseki(b)
                if not j['ichi']:
                    continue
                dd = sfl.dan(tuple(TABLES[t]['cols']))
                kahen = sfl.kahen_hiku(str(p))
                for pos in j['ichi']:
                    rec = b[pos:pos + j['naga']]
                    if len(rec) < j['naga']:
                        continue
                    for na_, shu, a, b2, n, _s, _k in dd:
                        if shu != 'A':
                            continue
                        fld = rec[a:b2]
                        if SO not in fld or SI not in fld:
                            continue
                        if na_ in kahen:
                            fld = sfl._kahen_atai(fld)
                        f, g = furui(fld), atarasii(fld)
                        for c in fld:
                            if c in (0x58, 0x60):
                                kana[c] += 1
                        if f != g:
                            chigau['%s.%s' % (t, na_)] += 1
                            rei.setdefault('%s.%s' % (t, na_), (f, g))
                            if len(f) != len(g):
                                nagasa_chigai['%s.%s' % (t, na_)] += 1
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

    print('■ 読み方を直すと値が変わる列 … %d列' % len(chigau))
    print('%-22s %8s %8s  %s' % ('表.列', '件数', '桁も変化', '例（前 → 後）'))
    for k, n in chigau.most_common():
        f, g = rei[k]
        print('%-22s %8d %8d  %r → %r'
              % (k, n, nagasa_chigai.get(k, 0), f.rstrip(), g.rstrip()))
    print()
    print('半角カナの長音 0x58（ｰ）… %d回 ／ ハイフン 0x60（-）… %d回'
          % (kana[0x58], kana[0x60]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
