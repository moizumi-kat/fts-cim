# -*- coding: utf-8 -*-
"""索引（インデックス）を張る。

    python sakuin.py            # 張る
    python sakuin.py --miru     # 何を張るかだけ見る
    python sakuin.py --kakidasu # キーの一覧を sakuin.json に書き出す（開発用）

■ キーの一覧は **sakuin.json から読む**（2026-12-02）
  以前はキーを**毎回ＣＯＢＯＬ原文から集め直す**作りだった。原文
  （`../cim/utf8`）は**お渡しする zip にもリポジトリにも入っていない**
  ため、現地では**黙って「0本の索引を張りました」**になり、
  読み取りが全表走査のまま＝実用にならなかった（zip から取り出した
  素の状態で実測）。
  そこで、原文がある開発側で `--kakidasu` して `sakuin.json` に
  固めて持ち回る。原文があればそちらからも集められる（後方互換）。
  キーは現行の FILE-CONTROL そのもので、増減しない性質のもの。

■ なぜ要るか（2026-11-24 実測）
  現行は索引ファイル（ORGANIZATION INDEXED）なので、COBOL の READ は
  キーで1件を引く。索引が無いと**毎回の READ が全表走査**になり、
  鑑の検算（12,955件）が25分かかった。AJBMFP は 880万件あるので、
  索引が無いと実用にならない。

■ キーはどこから取るか
  **プログラムの FILE-CONTROL**（RECORD KEY／ALTERNATE RECORD KEY）。
  README 2.43 のとおり、索引は原文に書いてある。849本を変換して
  FAIRU（表名・キー）を集め、表ごとにまとめて張る。
  項目名から列名への引き当ては、実行時と同じ `Pgm._kagi_retsu` を使う。
"""
import sys, os, pathlib, types, collections

ここ = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ここ))
# ＢＩＮ の置き場。正本をそのまま取り出したときは proto と同じ階層に
# `bin` があり、こちらの作業場では `fts-cim-repo/bin` にある。両方見る。
for _b in (ここ.parent / 'bin', ここ.parent / 'fts-cim-repo' / 'bin'):
    if _b.exists():
        sys.path.insert(0, str(_b))
try:
    sys.stdout.reconfigure(errors='replace', line_buffering=True)
except Exception:
    pass
from cim import db as cimdb
from cim.db import connect, Q, index_bun
from cim.schema_gen import TABLES
from cim.cobol.hashiru import Pgm
from cob2py import kumitate

MOTO = ここ.parent / 'cim' / 'utf8'
HYOJI = ここ / 'sakuin.json'          # 書き出しておいたキーの一覧


def yomu():
    """書き出しておいたキーの一覧を読む。無ければ None。"""
    if not HYOJI.is_file():
        return None
    import json
    nama = json.loads(HYOJI.read_text(encoding='utf-8'))
    out = collections.defaultdict(set)
    for hyo, kumi in nama.items():
        if hyo not in TABLES:
            continue
        aru = {c[0] for c in TABLES[hyo]['cols']}
        for retsu in kumi:
            t = tuple(c for c in retsu if c in aru)
            if t:
                out[hyo].add(t)
    return out or None


def atsumeru(genbun_dake=False):
    """{表名: {(列…)}} を集める。既定は書き出した一覧から。"""
    if not genbun_dake:
        a = yomu()
        if a is not None:
            return a
    out = collections.defaultdict(set)
    if not MOTO.is_dir():
        return out
    for f in sorted(MOTO.glob('*.COB')):
        try:
            honbun, _d = kumitate.kumu(str(f))
            m = types.ModuleType(f.stem)
            exec(compile(honbun, f.stem, 'exec'), m.__dict__)
            cls = next(v for k, v in m.__dict__.items()
                       if isinstance(v, type)
                       and getattr(v, 'KIOKU', None) is not None and k != 'Pgm')
        except Exception:
            continue
        for _na, d in (cls.FAIRU or {}).items():
            if d.get('kumi') != 'INDEXED':
                continue
            hyo = Pgm._hyomei(d.get('ronri') or '')
            if hyo not in TABLES:
                continue
            aru = {c[0] for c in TABLES[hyo]['cols']}
            for kagi in [d.get('kagi') or []] + list(d.get('sub') or []):
                retsu = tuple(Pgm._kagi_retsu(k, hyo, cimdb) for k in kagi)
                retsu = tuple(x for x in retsu if x in aru)
                if retsu:
                    out[hyo].add(retsu)
    return out


def kakidasu():
    """ＣＯＢＯＬ原文から集めて sakuin.json に書き出す（開発側だけ）。"""
    import json
    if not MOTO.is_dir():
        print('★ＣＯＢＯＬ原文（%s）がありません。書き出せません。' % MOTO)
        return 1
    kagi = atsumeru(genbun_dake=True)
    nama = {hyo: sorted(list(r) for r in sorted(kagi[hyo]))
            for hyo in sorted(kagi)}
    HYOJI.write_text(
        json.dumps(nama, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
        encoding='utf-8')
    print('%s に書き出しました（%d表・キーの組 %d通り）'
          % (HYOJI.name, len(nama), sum(len(v) for v in nama.values())))
    return 0


def main():
    if '--kakidasu' in sys.argv:
        return kakidasu()
    miru = '--miru' in sys.argv
    kagi = atsumeru()
    kumi = sum(len(v) for v in kagi.values())
    print('■ 索引を張る表 %d本（キーの組 %d通り）' % (len(kagi), kumi))
    # ★0本は「何もしなかった」ので、黙って終わらせない。
    #   以前これで現地が全表走査のまま動いていた（上の注記）。
    if kumi == 0:
        print()
        print('★索引を1本も張れませんでした。このままでは読み取りが')
        print('  全表走査になり、実用になりません。')
        print('  %s が見つからないか、中身が空です。' % HYOJI)
        print('  このファイルはお渡ししたものに同梱されています。')
        print('  proto フォルダに置いてから、もう一度実行してください。')
        return 1
    con = connect()
    n = 0
    for hyo in sorted(kagi):
        for i, retsu in enumerate(sorted(kagi[hyo]), 1):
            na = 'IX_%s_%d' % (hyo, i)
            # 書き方はＳＱＬ ＳｅｒｖｅｒとＳＱＬｉｔｅで違う。db.py に任せる。
            bun = index_bun(na, hyo, ', '.join(Q(c) for c in retsu))
            if miru:
                print('   ' + bun)
                continue
            try:
                con.execute(bun)
                n += 1
            except Exception as e:
                print('   %-14s だめ: %s' % (na, str(e)[:60]))
        if not miru:
            con.commit()
    if not miru:
        con.commit()
        print('   %d本の索引を張りました' % n)
    con.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
