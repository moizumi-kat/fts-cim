# -*- coding: utf-8 -*-
"""ＪＥＦ変換表を入れたら、**どの表のどの列が変わるか**を実データで数える。

     python3 -I bin/chk_jef_hyo.py <SFL.zip> [先頭何バイト読むか]

■ なぜ（2026-12-15）
  これまで2バイト文字を EUC-JP 経由で読み、外字は見当のついた1件だけ
  手当てしていた。村上様から現物の変換表（FMB1JEFM.TXT）と手順書が来たので
  表どおりに直した。**入れ直す前に、影響する列・件数・桁の変化**を押さえる。
  （桁が変わると固定長の後ろが切れる＝11-24 に実際にやった失敗）
"""
import sys, pathlib, zipfile, tempfile, re, collections

ここ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ここ))
sys.path.insert(0, str(ここ.parent / 'proto'))
import sfl                                                   # noqa: E402
import teigitai_moji as tm                                   # noqa: E402
from cim.schema_gen import TABLES                            # noqa: E402

SO, SI = 0x28, 0x29
ATARASHII = tm.ni_moji
FURUI_GAIJI = {'76fa': '№'}
FURUI_NI = {'−': '－', '〜': '～', '‖': '∥',
            '¢': '￠', '£': '￡', '¬': '￢'}


def FURUI(pr):
    """直す前の読み方（EUC-JP 経由）。"""
    if pr == b'\x40\x40':
        return '　'
    try:
        c = pr.decode('euc_jp')
    except Exception:
        return FURUI_GAIJI.get(pr.hex(), '〓')
    return FURUI_NI.get(c, c)


def yomu(fld, shu, furui_ka):
    tm.ni_moji = FURUI if furui_ka else ATARASHII
    try:
        if shu == 'J':
            return tm.nibyte_data(fld)
        if SO in fld and SI in fld and fld.index(SO) < fld.rindex(SI):
            return tm.mazari_data(fld)
        return tm.ebcdic_data(fld)
    finally:
        tm.ni_moji = ATARASHII


def hyo_na(stem):
    s = stem.upper()
    if s in TABLES:
        return s
    m = re.match(r'^(.*?)\d+$', s)
    return m.group(1) if m and m.group(1) in TABLES else None


def main():
    z = zipfile.ZipFile(sys.argv[1])
    kagiri = int(sys.argv[2]) if len(sys.argv) > 2 else 4 << 20
    kari = pathlib.Path(tempfile.mkdtemp(prefix='jefh_'))
    chigau, nagasa, rei = collections.Counter(), collections.Counter(), {}
    moji_kazu = collections.Counter()          # どの字が増えたか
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
                dd = sfl.dan(tuple(TABLES[t]['cols']))
                kahen = sfl.kahen_hiku(str(p))
                for pos in j['ichi']:
                    rec = b[pos:pos + j['naga']]
                    if len(rec) < j['naga']:
                        continue
                    for na_, shu, a, b2, n, _s, _k in dd:
                        if shu not in ('A', 'J'):
                            continue
                        fld = rec[a:b2]
                        if shu == 'A' and (SO not in fld or SI not in fld):
                            continue
                        if na_ in kahen:
                            fld = sfl._kahen_atai(fld)
                        f = yomu(fld, shu, True)
                        g = yomu(fld, shu, False)
                        if f == g:
                            continue
                        k = '%s.%s' % (t, na_)
                        chigau[k] += 1
                        rei.setdefault(k, (f, g))
                        if len(f) != len(g):
                            nagasa[k] += 1
                        for x, y in zip(f, g):
                            if x != y:
                                moji_kazu['%s→%s' % (x, y)] += 1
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

    print('■ 変換表を入れると値が変わる列 … %d列' % len(chigau))
    print('%-24s %8s %8s  %s' % ('表.列', '件数', '桁も変化', '例（前 → 後）'))
    for k, n in chigau.most_common(40):
        f, g = rei[k]
        print('%-24s %8d %8d  %r → %r'
              % (k, n, nagasa.get(k, 0), f.rstrip()[:34], g.rstrip()[:34]))
    print()
    print('■ 桁が変わった列 … %d列（0 なら固定長の後ろは崩れない）' % len(nagasa))
    print('■ 変わった字の内訳（多い順 30）')
    for k, n in moji_kazu.most_common(30):
        print('   %-10s %7d' % (k, n))
    return 0


if __name__ == '__main__':
    sys.exit(main())
