# -*- coding: utf-8 -*-
"""帳票を出して、紙（村上様からいただいた出力結果）と比べられる形にする。

     python3 -I 点検/chouhyou.py CD2Z0125 --hiki SJKDAY=260908,SJSDAY=260908
     python3 -I 点検/chouhyou.py CD2Z0221 --byou 300 --hiki SJKDAY=260908

  ＣＬ の `PGM (SJKDAY-?SJKDAY, SJSDAY-?SJSDAY)` に合わせて、
  **名前で**渡す（村上様の「帳票出力条件.txt」の値をそのまま入れる）。

  ■ なぜこれが要るのか
    帳票の中身（見出し・桁・編集）は**ＣＯＢＯＬの中に書かれている**
    （ＨＤ－０１０…ＤＴ－０２０ の FILLER に「※※　生産実績明細表　※※」
      「製品区分」「製番」などがそのまま入っている）。
    写したプログラムは印刷ファイル（ＸＵ０４ＬＰ）へ1行ずつ書くので、
    その**書いた中身をそのまま取り出せば**紙と1項目ずつ比べられる。
    これが「計算の検証」を15本から広げる一番の近道（ＣＬＡＵＤＥ.md 1-1）。

  ■ 取り出し方
    Pgm.f_kaku は、表の無いファイル（＝帳票・メッセージ）へ書いたとき
    中身を self.kaita[ファイル名] に貯める（hashiru.py）。
    ここではそこを横から見て、**どのプログラムが何行目に何を書いたか**
    を順に集める。表は必ずロールバックするのでデータは変わらない。
"""
import sys, pathlib, signal, datetime

ここ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ここ))
# ＢＩＮ の置き場。正本をそのまま取り出したときは proto と同じ階層に
# `bin` があり、こちらの作業場では `fts-cim-repo/bin` にある。両方見る。
for _b in (ここ.parent / 'bin', ここ.parent / 'fts-cim-repo' / 'bin'):
    if _b.exists():
        sys.path.insert(0, str(_b))
sys.path.insert(0, str(ここ / '点検'))
try:
    sys.stdout.reconfigure(errors='replace', line_buffering=True)
except Exception:
    pass

BYOU = 120
if '--byou' in sys.argv:
    BYOU = int(sys.argv[sys.argv.index('--byou') + 1])
SAKI = ''
if '--saki' in sys.argv:
    SAKI = sys.argv[sys.argv.index('--saki') + 1]
HIKI = ''
if '--hiki' in sys.argv:
    HIKI = sys.argv[sys.argv.index('--hiki') + 1]
NA = [x for x in sys.argv[1:]
      if not x.startswith('-') and x not in (str(BYOU), SAKI, HIKI)]
sys.argv = [sys.argv[0]]

from cim import db as cimdb
from cim.cobol import cl as clmod
from cim.cobol.hashiru import Pgm
from zenbu_ugokasu import Sousa, Jikan

ATSUMETA = []          # [(プログラム名, ファイル名, レコード名, 中身bytes)]


def _hook():
    """Pgm.f_kaku を横から見て、帳票へ書いた中身を集める。"""
    moto = Pgm.f_kaku

    def kaku(self, f, *soe, **kw):
        na = self._fname(f)
        mae = len(self.kaita.get(na, []) or [])
        try:
            return moto(self, f, *soe, **kw)
        finally:
            # **finally で拾う。** 画面打ち切り（GamenDeta）のように
            # 中で例外が上がると、return の後ろでは拾えない（実測）。
            ato = self.kaita.get(na) or []
            if len(ato) > mae:
                ATSUMETA.append((getattr(self, 'NA', '?'), na,
                                 soe[0] if soe else '', ato[-1]))
    Pgm.f_kaku = kaku


def _moji(b):
    """印刷した1行を、人が読める文字にする。

       中身は写したプログラムが組み立てたもの＝ＣＰ９３２ の並び。
       読めないバイトは「.」にして、桁がずれないようにする。
    """
    try:
        return b.decode('cp932', errors='replace')
    except Exception:
        return ''.join(chr(c) if 32 <= c < 127 else '.' for c in b)


def main():
    if not NA:
        print('ＣＬ名を指定してください（例 CD2Z0125）')
        return
    con = cimdb.connect()
    con.execute('BEGIN')
    _hook()
    # ■ 画面打ち切りを外す（gamen_tome=0）
    #   ＣＬの実行器は既定で「画面が1枚出たら止める」（gamen_tome=1）。
    #   帳票も**表の無いファイルへの書き込み**なので同じ扱いになり、
    #   印刷の1行目で止まっていた（＝印刷0行の原因・2026-11-30 実測）。
    #   帳票を出すときは最後まで印刷させる。
    j = clmod.Jikkou(con=con, db=cimdb, sousa=Sousa(), gamen_tome=0,
                     kyou=datetime.datetime(2026, 9, 9, 9, 0))

    def tome(s, fr):
        raise Jikan()
    signal.signal(signal.SIGALRM, tome)
    signal.alarm(BYOU)
    kekka = '通った'
    try:
        hiki = {}
        for x in HIKI.split(','):
            if '=' in x:
                k, v = x.split('=', 1)
                hiki[k.strip().upper()] = v.strip()
        j.hashiru(NA[0], hiki or [])
    except Jikan:
        kekka = '%d秒で終わらない' % BYOU
    except BaseException as e:
        kekka = '%s: %s' % (type(e).__name__, str(e)[:60])
    finally:
        signal.alarm(0)
        try:
            con.rollback()
        except Exception:
            pass

    print('■ %s … %s' % (NA[0], kekka))
    print('   印刷した行 %d 行' % len(ATSUMETA))
    pgm = {}
    for p, f, r, b in ATSUMETA:
        pgm.setdefault(p, 0)
        pgm[p] += 1
    for p, n in pgm.items():
        print('     %-10s %5d行' % (p, n))
    saki = SAKI or ('/tmp/%s_chouhyou.txt' % NA[0])
    with open(saki, 'w', encoding='utf-8') as f:
        for p, fa, r, b in ATSUMETA:
            f.write('%-10s %-10s %-10s %s\n' % (p, fa, r, _moji(b).rstrip()))
    print('   → %s' % saki)
    # ＣＬ自身の記録（どの命令で何が起きたか）。印刷が0行のとき原因を見るため。
    for c, g, m in (getattr(j, 'log', None) or [])[-40:]:
        print('     [CL] %-10s %5s %s' % (c, g, str(m)[:90]))


main()
