# -*- coding: utf-8 -*-
"""シフト符号（X'28'／X'29'）そのものを持つ列を、**実データで**洗い出す。

     python3 -I bin/chk_shift_retsu.py <SFL.zip>

■ なぜ名前で引かないか（2026-12-15 の反省）
  村上様が名指しされた `KFKNSBK.SHIFT1／SHIFT2` を手がかりに、見出しが
  「シフトコード」「全角Ｓ／全角Ｅ」の列だけ対象外にしたところ、
  **同じ中身なのに見出しの書き方が違う列が大量に漏れた**。
      ＳＯ０１／ＳＩ０１（CMIYAFP.HEN1/HEN2）
      件名シフト開始／件名シフト終了（GKUMIKSF.KENFG1/KENFG2）
      漢字開始１／漢字終了１（SAKZPCSF.FLAG1/FLAG2）
  名前の揺れを数えきれない以上、**中身で決める**のが安全（方針1-1）。
  判定は「その列の値が**1件残らず** X'28' か X'29'」のときだけ。
  1件でも違う値があれば、それは本物のデータなので対象外にしない。
"""
import sys, pathlib, zipfile, tempfile, re, collections

ここ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ここ))
sys.path.insert(0, str(ここ.parent / 'proto'))
import sfl                                                   # noqa: E402
from cim.schema_gen import TABLES                            # noqa: E402

SO, SI = 0x28, 0x29


def hyo_na(stem):
    s = stem.upper()
    if s in TABLES:
        return s
    m = re.match(r'^(.*?)\d+$', s)
    return m.group(1) if m and m.group(1) in TABLES else None


def main():
    z = zipfile.ZipFile(sys.argv[1])
    kagiri = int(sys.argv[2]) if len(sys.argv) > 2 else 4 << 20
    kari = pathlib.Path(tempfile.mkdtemp(prefix='shft_'))
    zenbu = collections.Counter()      # 列ごとの件数
    shift = collections.Counter()      # そのうち 0x28/0x29 だけだった件数
    midashi = {}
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
                    fo.write(fi.read(kagiri))
                b = p.read_bytes()
                j = sfl.kaiseki(b)
                if not j['ichi']:
                    continue
                cols = TABLES[t]['cols']
                dd = sfl.dan(tuple(cols))
                ja = {c[0]: c[2] for c in cols}
                for pos in j['ichi']:
                    rec = b[pos:pos + j['naga']]
                    if len(rec) < j['naga']:
                        continue
                    for na_, shu, a, b2, n, _s, _k in dd:
                        if shu not in ('A', 'J', 'S') or n > 2:
                            continue
                        k = '%s.%s' % (t, na_)
                        fld = rec[a:b2]
                        zenbu[k] += 1
                        midashi[k] = ja.get(na_, '')
                        if all(x in (SO, SI) for x in fld):
                            shift[k] += 1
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

    deta = [(k, zenbu[k]) for k in zenbu if zenbu[k] and shift[k] == zenbu[k]]
    deta.sort(key=lambda x: (-x[1], x[0]))
    print('■ 値が1件残らず X\'28\'／X\'29\' だった列 … %d列' % len(deta))
    print('%-26s %10s  %s' % ('表.列', '件数', '見出し'))
    for k, n in deta:
        print('%-26s %10d  %s' % (k, n, midashi[k]))
    hyo = collections.Counter(k.split('.')[0] for k, _ in deta)
    print()
    print('■ 表ごと … %d表' % len(hyo))
    for k, n in hyo.most_common():
        print('   %-12s %d列' % (k, n))
    return 0


if __name__ == '__main__':
    sys.exit(main())
