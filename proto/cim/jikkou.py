# -*- coding: utf-8 -*-
"""変換した COBOL を**実際に動かして、画面定義どおりに見せる**。

茂泉様のご指示（2026-11-20）
  「計算・動き・データベース構造・画面が確認できるプロトタイプ」
  「とりあえず全部動かし、現データを元に検証をしてもらいます」

■ 何をしているか
  1. 原文（.COB）を毎回 Python へ写して（`kumitate.kumu`）、その場で動かす。
     あらかじめ .py を書き出さないのは、**原文が正本**だとはっきりさせるため。
  2. 画面への WRITE は表が無いので `Pgm.kaita` に生のバイトで溜まる。
     それを**画面定義体（teigitai.json）の位置・桁**で切り分けて出す。
  3. 書き込みは既定で **ROLLBACK**（確かめるだけで現データを汚さない）。
     「書き込む」を選んだときだけ COMMIT する。

■ 止まったら隠さない
  止まった場所と理由をそのまま返す。黙って空の画面を出すと、
  動いていないことに気づけない（方針1-3「迷ったら安全側」）。
"""
import os, re, pathlib, types, threading, traceback, json

from . import db as cimdb
from .cobol import vld
from .cobol.hashiru import GamenDeta, Yameta, StopRun, ExitProgram

_KOKO = pathlib.Path(__file__).resolve().parent

# ■ ＢＩＮ（cob2py）の置き場を通す（2026-12-14）
#   変換器 `cob2py` は `bin/` にある。`sakuin.py` は通していたが、
#   **画面（web）からの「実データで動かす」は通していなかった**ため、
#   村上様の環境で
#       ModuleNotFoundError: No module named 'cob2py'
#   で止まっていた。こちらでは作業場の都合でたまたま通っていて気づけなかった。
#   ★ 見つかった**最初の1つだけ**を通す（2026-12-19）
#     以前は候補を順に `sys.path.insert(0, …)` していたので、**あとから
#     入れたほうが先に来る**。1つ上の `bin` に古い写しが残っていると、
#     正本の `bin` ではなく**そちらが使われる**。
#     実際この作業場で、12-04 の写し（OPEN のモード・コピー原文の置き場の
#     直しが入っていない）が 12-15 の正本を押しのけていた。
#     画面の測り直しで気づいた＝黙って古いほうで動いていた。
import sys as _sys
for _b in (_KOKO.parent.parent / 'bin',                 # 01_ソフト/bin（お渡しの形）
           _KOKO.parent.parent.parent / 'bin',          # 念のため1つ上も
           _KOKO.parent.parent / 'fts-cim-repo' / 'bin'):
    if _b.exists() and (_b / 'cob2py').exists():
        if str(_b) not in _sys.path:
            _sys.path.insert(0, str(_b))
        break

# ■ ＣＯＢＯＬ原文の置き場。環境変数 FTSCIM_SRC で変えられる。
#   お渡しの形では `01_ソフト/cim/utf8`。見つからなければ候補を順に見る。
def _moto_sagasu():
    e = os.environ.get('FTSCIM_SRC')
    if e:
        return pathlib.Path(e)
    for c in (_KOKO.parent.parent / 'cim' / 'utf8',     # 01_ソフト/cim/utf8
              _KOKO.parent.parent.parent / 'cim' / 'utf8'):
        if c.exists():
            return c
    return _KOKO.parent.parent / 'cim' / 'utf8'


_MOTO = _moto_sagasu()
_TEIGI = None
_IRE = {}            # 写したものの覚え（同じプログラムを何度も写さない）


def teigitai():
    global _TEIGI
    if _TEIGI is None:
        p = _KOKO / 'teigitai.json'
        _TEIGI = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    return _TEIGI


class Tometa(Exception):
    """画面が出たので、わざと止めた（異常ではない）。"""


class Sousa(vld.Kioku):
    """画面の操作役。

       現行は「画面を出す → 入力を待つ → 処理する」の繰返しで、入力を
       待たずに返すと**同じところを回り続ける**。そこで
       **画面が kai 回 書かれたところで止める**。止めた時点の画面が、
       利用者が最初に見る画面そのものになる。
       時間切れで打ち切ると、動いたままのスレッドが残って重くなるので、
       数えて止めるほうが確実。
    """

    def __init__(self, ire=None, kai=1, iri=None):
        super().__init__()
        self.ire = dict(ire or {})
        self.kai = kai
        self.iri = dict(iri or {})      # 項目名 → {ichi, naga}（入力欄の位置）

    def kaku(self, rec, group):
        st = super().kaku(rec, group)
        if self.kai and len(self.kaita) >= self.kai:
            raise Tometa()
        return st

    def yomu(self, group, mode):
        """画面入力Ｒ。**入れる値があるときだけ**レコードを返す。

           ■ なぜ「書かれた画面を写して直す」のか（2026-12-25）
             読みで返すレコードは、項目ごとに**制御部5バイト**
             （EDIT-STATUS ほか）が前に付いた形でなければならない
             （`vld.Gamen.rec_ireru`）。空のバイト列を作って渡すと
             制御部が壊れ、プログラムが別の道へ行ってしまう。
             そこで**直前に画面へ書かれたレコードを写し**、
             入力欄のデータ部だけを打った値で置き換える。

           ■ 詰め方（ここは当て）
             定義体は「数か英数か」を持っていない（`_gamen_kata` は原文の
             「第ｎ項目群消去Ｒ」から当てている）。ここでは
               ・打った値が数字だけ → **右詰め・０埋め**
               ・それ以外           → **左詰め・空白埋め**
             とする。画面にもその旨を出して、当てであることを隠さない。
        """
        if not self.ire or not self.kaita:
            return None, vld.NYURYOKU
        b = bytearray(self.kaita[-1][1])
        for na, v in self.ire.items():
            k = self.iri.get(na)
            if not k:
                continue
            a, n = k['ichi'], k['naga']
            if a < 0 or n <= 0 or a + n > len(b):
                continue
            t = (v or '').strip()
            try:
                d = t.encode('cp932', 'replace')
            except Exception:
                continue
            d = (d.rjust(n, b'0') if t.isdigit() else d.ljust(n, b' '))[:n]
            b[a:a + n] = d
        self.ire = {}                   # 入れるのは1回だけ（回り続けないように）
        return bytes(b), vld.NYURYOKU


_BETSUNA = None


def _betsuna():
    """呼び名と原文の名前が違うものの対応表（工程表の callinfo から作る）。

       例：工程「見積複写（鑑）」が呼ぶ MITU010O の原文は MITU010S.COB。
       末尾の O（オンライン）と S（ソース）の付け替えが社内の慣わしらしく、
       146本がこの形。呼び名で探すだけだと「原文がありません」になる。
    """
    global _BETSUNA
    if _BETSUNA is None:
        _BETSUNA = {}
        try:
            import json
            mi = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'koutei405.json'
            for x in json.loads(mi.read_text(encoding='utf-8')):
                for ci in x.get('callinfo') or []:
                    s = ci.get('src') or ''
                    if s and s != ci.get('n'):
                        _BETSUNA[ci['n']] = s
        except Exception:
            pass
    return _BETSUNA


def _moto_fairu(na):
    """原文のファイルを決める。呼び名で無ければ別名でも探す。"""
    f = _MOTO / ('%s.COB' % na)
    if f.exists():
        return f
    betsu = _betsuna().get(na)
    if betsu:
        g = _MOTO / ('%s.COB' % betsu)
        if g.exists():
            return g
    return f                      # 無いときは呼び名のほうを名乗る


def koutei_pgm(p):
    """その工程が動かせるプログラムの並び。

       ■ 起動ＣＬ の欄に**ＣＯＢＯＬ の名前**が入っている工程がある
         （2026-12-19 実測・16工程）。
             357 販売管理費係数メンテナス  起動欄 GENMAS1S.COB
         `calls` が空なので「呼出先なし」として動かしていなかったが、
         原文は 16本とも手元にある。工程表がそう言っているので推測ではない。
    """
    ra = list(p.get('calls') or [])
    if ra:
        return ra
    c = (p.get('cl') or '').strip()
    if c.upper().endswith('.COB') and genbun_aru(c[:-4]):
        return [c[:-4]]
    return ra


def genbun_aru(na):
    """**動かせるＣＯＢＯＬ の原文（.COB）**があるか。

       ＣＬ だけの名前は False。ここを動かす側が使うので、
       ＣＯＢＯＬ に限る（写して動かすのは .COB だけ）。
       「原文が手元にあるか」を聞きたいときは `genbun_nanika_aru` を使う。
    """
    return na in _IRE or _moto_fairu(na).exists()


def cl_fairu(na):
    """その名前の ＣＬ の原文を返す（無ければ None）。"""
    n = (na or '').strip()
    if not n:
        return None
    if n.upper().endswith('.CL'):
        n = n[:-3]
    f = _MOTO / ('%s.CL' % n)
    return f if f.exists() else None


def genbun_nanika_aru(na):
    """**原文が手元にあるか**（ＣＯＢＯＬ でも ＣＬ でも）。

       ■ ★ここを ＣＯＢＯＬ だけで見ていたのが誤報告の元（2026-12-22）
         村上様へ「原文が無い」とお願いした80本のうち **50本は手元にあり、
         50本とも拡張子が .CL** だった。`genbun_aru` が「.COB だけ」
         という作りだったので、ＣＬ は原文として数えていなかった。
         「無い」と言う前の判定は、**ＣＯＢＯＬ とＣＬ の両方**で見る。
    """
    return genbun_aru(na) or cl_fairu(na) is not None


# ＣＬ が「何を実行するか」を書く命令。ＣＯＢＯＬ の CALL だけではない。
#   ■ ★これも誤報告の元（2026-12-22）
#     「工程表に呼び出し先の記載がありません」とした23工程は、
#     起動ＣＬ に ＳＴＲＤＰＳＤ（ＤＰＳ実行体）・ＳＡＶＦＩＬＥ（退避）・
#     ＳＴＲＦＡＸＷ（ＦＡＸ送信）などがちゃんと書いてあった。
#     読み取りが ＣＡＬＬ しか見ていなかっただけ。
_CL_MEIREI = (
    ('STRDPSD', 'ＤＰＳの実行体を起動'),
    ('CALL', 'ＣＯＢＯＬ を呼ぶ'),
    ('STRPGM', 'プログラムを起動'),
    ('CALLCL', 'ＣＬ を呼ぶ'),
    ('STRCL', 'ＣＬ を起動'),
    ('SAVFILE', 'ファイルを退避'),
    ('RSTFILE', 'ファイルを復元'),
    ('CLRFILE', 'ファイルをクリア'),
    ('SETPF', 'ファイルを写す'),
    ('SORTD', '並べ替え'),
    ('STRFAXW', 'ＦＡＸ送信'),
    ('STRFAXLK', 'ＦＡＸ送信'),
    ('RLSSPLF', '印刷の解放'),
    ('DACTLF', '論理ファイルを外す'),
    ('ACTLF', '論理ファイルを付ける'),
    ('NPROMPT', '人に尋ねる'),
    ('RNMTMBR', 'メンバの名前替え'),
)
_CL_SKIP = {'VAR', 'PARA', 'SNDMSG', 'RETURN', 'WHEN', 'ELSE', 'CASE',
            'INIT', 'END', 'PGM', 'GOTO', 'IF', 'THEN'}


def cl_naniwo(cl):
    """起動ＣＬ が**何を実行するか**を読み取る。[(命令, 説明, 相手), …]

       ＳＴＥＰ１ 以降（本体）だけを見る。ＣＨＥＣＫ（異常時）は除く。
    """
    f = cl_fairu(cl)
    if f is None:
        return []
    try:
        s = f.read_text(encoding='utf-8', errors='replace')
    except Exception:
        return []
    hon = s.split('STEP1:', 1)[-1] if 'STEP1:' in s else s
    hon = hon.split('CHECK:', 1)[0]
    shiru = {a: b for a, b in _CL_MEIREI}
    out, mita = [], set()
    for gyo in hon.splitlines():
        m = re.match(r'^\s{2,}([A-Z][A-Z0-9]{2,})\b(.*)$', gyo)
        if not m:
            continue
        mei, ato = m.group(1), m.group(2).strip()
        if mei in _CL_SKIP or mei not in shiru:
            continue
        aite = ato.split(',')[0].strip()
        for sakidori in ('OBJ-', 'PGM-', 'CL-', 'FILE-'):
            if aite.upper().startswith(sakidori):
                aite = aite[len(sakidori):]
                break
        key = (mei, aite)
        if key in mita:
            continue
        mita.add(key)
        out.append({'mei': mei, 'setsumei': shiru[mei], 'aite': aite})
    return out


def _cls(na):
    """原文を写して、プログラムの組（クラス）を取り出す。"""
    if na in _IRE:
        return _IRE[na]
    from cob2py import kumitate
    f = _moto_fairu(na)
    if not f.exists():
        raise FileNotFoundError(
            'ＣＯＢＯＬ の原文（%s）がありません。探した場所は %s です。'
            'この画面は原文をその場で写して動かすので、原文が要ります。'
            '原文のフォルダを別の場所に置いた場合は、環境変数 FTSCIM_SRC に'
            'そのフォルダを指定してください。' % (f.name, f.parent))
    honbun, _d = kumitate.kumu(str(f))
    m = types.ModuleType(na)
    exec(compile(honbun, na, 'exec'), m.__dict__)
    cls = next(v for k, v in m.__dict__.items()
               if isinstance(v, type)
               and getattr(v, 'KIOKU', None) is not None and k != 'Pgm')
    _IRE[na] = cls
    return cls


def _iriguchi(cls):
    """入口を決める。**原文の先頭の節**（COBOL はそこから動く）。

       段落だけのプログラムは、本文の節として丸ごと回す。
    """
    from cob2py.tetsuzuki import na_py
    for sna, dan in cls.DANRAKU:
        if sna.startswith('__'):
            for dna, dme in dan:
                if dna.startswith('__') or not dme:
                    continue
                return sna, None          # 本文の節として回す
            continue
        return None, na_py(sna)
    return None, None


def gamen_mei(na):
    """そのプログラムが使う画面定義体の名前（原文の COPY 〜 OF XMDLIB）。"""
    import re
    f = _moto_fairu(na)
    if not f.exists():
        return []
    t = f.read_text(encoding='utf-8', errors='replace')
    hon = '\n'.join(ln[1:67] for ln in t.splitlines()
                    if ln and ln[0] not in '*/Dd')
    g = teigitai()
    return [x.upper() for x in
            re.findall(r'COPY\s+([A-Z0-9]+)\s+OF\s+XMDLIB', hon, re.I)
            if x.upper() in g]


def gamen_mochi(na):
    """そのプログラムが**画面定義体**を持っているか（帳票定義体は除く）。

       ■ なぜ要るか（2026-12-19 実測）
         工程が呼ぶプログラムの1本目は**バッチ**のことが多い。
         社内の綴りで役目が分かれている：
             …ＣＧ／…ＣＳ／…ＰＯ／…ＫＯ／…Ｏ  画面（入力・照会）
             …ＣＦ／…ＣＫ／…ＣＰ／…ＰＢ／…ＰＰ  ファイル作成・帳票・バッチ
         1本目を既定にしていたので、
             工程155 資材発注価格確認照会 → FSIZIBCF（ファイル作成）
         を動かしていて、画面を持つ FSIZIBCS が動かなかった。
         綴りの決めうちはせず、**画面定義体を ＣＯＰＹ しているか**で決める
         （綴りの例外に引っかからない）。28工程で既定が変わる。
    """
    g = teigitai()
    mochi = [x for x in gamen_mei(na) if (g.get(x) or {}).get('kind') == 'gamen']
    if mochi:
        return mochi
    # ■ 定義体が無くても、画面レコードの形がＣＯＢＯＬ側にあることがある
    #   （2026-12-25）。ＦＺＳＬＩＢ のコピー原文（SYMED001 等）や
    #   原文の中の 01 集団項目（SYMED003・SYHMED01・EGNIPSY1 等）。
    #   これを見ていなかったので、画面ファイルを持ち・動き・ＤＳＰＦへ
    #   書いているのに**画面が真っ暗**な工程が6つ残っていた
    #   （224・313・314・315・316・323）。詳しくは `gamen_cob.py`。
    from . import gamen_cob
    return gamen_cob.gamen_mei(na)


def _kiri(b, k):
    """レコードのバイト列から、項目1つを切り出して文字にする。

    ■ **1 を引いてはいけない**（2026-12-13 実測）
      画面レコードを組むのは `vld.Gamen.rec()` で、そこは
          b[k.ichi : k.ichi + k.naga2]
      と**0から数える位置**で書いている。ここで `ichi - 1` としていたため
      1バイト手前から切り出し、**値が1文字ずつ欠けていた**。

          担当者ＣＤ   -1あり ' 290'      -1なし '2905'
          見積なんば   -1あり ' 9296071'  -1なし '92960713'
          施主名      -1あり ' その他一?'  -1なし 'その他一般'

      日本語は半分に割れて置き換え文字になるので、**見た目では
      気づきにくい**（頭の空白は表示で消える）。見積登録の鑑を
      実データで出して、はじめて分かった。
      定義体（.SMD）側の `ichi` と `gamen_a10040d1.KOUMOKU` の位置は
      同じ数え方であることも突き合わせて確かめた。
    """
    a = k['ichi']
    n = k.get('naga2') or k.get('naga') or 0
    # ★動かしたプログラムのレコードは、**定義体の位置では並んでいない**
    #   （2026-12-25 実測）。`seisei` があればそちらを使う。
    if k.get('seisei'):
        a, n = k['seisei']
    if a < 0 or n <= 0 or a + n > len(b):
        return ''
    return b[a:a+n].decode('cp932', 'replace')


def gamen_iri(na):
    """そのプログラムの画面の**入力欄**（人が打てる項目）。

       ■ 何に使うか（2026-12-25）
         `/ugokasu/` は条件を入れずにプログラム1本を動かすので、
         出るのは**空の初期画面**だけだった。入力欄に値を入れて
         もう一度読ませれば、**実データの入った画面**が見られる。
         現場検証では「項目の並び」より「数字が合うか」を先に見たい
         （茂泉様 2026-11-26）ので、ここが効く。

       ■ どれが入力欄か
         定義体が持っている別（`iri`。「次の表」の先頭バイト
         0x10＝入力／0x12＝出力）を使う。項目名の頭文字で当てない
         （2026-12-18 の反省）。

       戻り：{項目コード: {nm, cob, ichi, naga, gyo, keta}}
    """
    g = teigitai()
    out = {}
    for mei in gamen_mei(na):
        t = g.get(mei) or {}
        if t.get('kind') != 'gamen':
            continue                     # 帳票定義体に入力欄は無い
        for k in t.get('ko') or []:
            if not k.get('iri') or not k.get('ichi'):
                continue
            nm = k.get('nm')
            if not nm or nm in out:
                continue
            # ■ 原文での呼び名の候補（2026-12-25）
            #   入れるのは**名前で**（`_ire_na` の註を参照）。接頭辞は
            #   `COPY 〜 OF XMDLIB JOINING 画面 AS PREFIX` から取る。
            co = k.get('cob') or ''
            pre = _joining(na, mei)
            yobi = []
            for q in ([pre] if pre else []) + ['']:
                for x in (co, nm):
                    if x and (q + x) not in yobi:
                        yobi.append(q + x)
            out[nm] = {'nm': nm, 'cob': co,
                       'ichi': k['ichi'],
                       'naga': k.get('naga2') or k.get('naga') or 0,
                       'gyo': k.get('gyo'), 'keta': k.get('keta'),
                       'gamen': mei, 'yobi': yobi}
    return out


def _joining(na, mei):
    """`COPY <定義体> OF XMDLIB JOINING 画面 AS PREFIX.` の接頭辞。

       区切りは、接頭辞が日本語なら全角ハイフン U+FF0D、英数なら `-`
       （`cob2py.kumitate.gamen_ireru` と同じ決まり）。
    """
    f = _moto_fairu(na)
    if not f.exists():
        return ''
    hon = _hon_bun(f.read_text(encoding='utf-8', errors='replace'))
    m = re.search(r'COPY\s+%s\s+OF\s+XMDLIB((?:[^.]|\n)*)' % re.escape(mei),
                  hon, re.I)
    if not m:
        return ''
    mj = re.search(r'JOINING\s+(\S+)', m.group(1) or '', re.I)
    if not mj:
        return ''
    q = mj.group(1).rstrip('.')
    return q + ('-' if q.isascii() else '\uff0d')


def seisei_ichi(pp, na, mei):
    """**動かしたプログラムのレコード**での、画面項目の位置と長さ。

       ■ なぜ要るか（2026-12-25 実測・ＳＥＩＢＡＮ１Ｓ）
         画面の値は定義体（.SMD）の位置で切り出していたが、動かした
         プログラムのレコードは `cob2py.data.gamen_ko` が組んだもので、
         **項目ごとの制御部が 5バイト**（EDIT-STATUS ほか5つ）。
         いっぽう定義体の位置は**制御部 3バイト**で並んでいる。
         そのため項目1つごとに **2バイトずつ ずれて**いき、
         画面の値が少しずつ前へ食い込んでいた。

             項目        定義体  動かしたもの
             操作指示       3  →   5
             製番１        36  →  40
             製番２        40  →  46
             見積番号       48  →  56

         どちらが正しいかではなく**出どころが違う**。見せているのは
         動かしたレコードなので、そちらの位置で切る。

       戻り：{定義体の項目コード: (位置, 長さ)}
    """
    out = {}
    if pp is None:
        return out
    iri = gamen_iri(na)
    g = teigitai().get(mei) or {}
    for k in g.get('ko') or []:
        nm = k.get('nm')
        if not nm or not k.get('ichi'):
            continue
        co = k.get('cob') or ''
        pre = _joining(na, mei)
        yobi = (iri.get(nm) or {}).get('yobi') or [
            x for x in (pre + co if pre and co else '', pre + nm if pre else '',
                        co, nm) if x]
        for x in yobi:
            try:
                _r, kk = pp._hiku(x, None)
            except Exception:
                continue
            out[nm] = (kk.ichi, kk.naga)
            break
    return out


def gamen_hyo(teigi, rec=None, seisei=None):
    """画面定義体（＋書かれたレコード）→ 行ごとの枠の並び。

       枠 = {gyo, keta, naga, moji, ko(項目名), iri(入力欄か)}
       見出し（定義体に焼き付けてある字）は moji をそのまま出す。
       データ項目は、レコードがあればその値、無ければ空。
    """
    gyo = {}
    # 一覧画面の繰返し行は、定義体に名前が入っていない（2行目以降は通し番号）。
    # 同じ桁の**すぐ上の行**の名前を「推定」として添える。印を付けて出すので、
    # 当てずっぽうを正しい名前のように見せることはしない。
    ue = {}
    for k in sorted((x for x in teigi['ko'] if x.get('gyo') is not None
                     and x['ichi']), key=lambda x: (x['gyo'], x['keta'])):
        if k.get('cob'):
            ue[k['keta']] = (k['cob'], k['gyo'])
    for k in teigi['ko']:
        if k.get('gyo') is None:
            continue
        if seisei and k.get('nm') in seisei:
            k = dict(k, seisei=seisei[k['nm']])
        suitei = False
        if k['ichi']:
            moji = _kiri(rec, k) if rec else ''
            ko = k.get('cob')
            if not ko:
                mo = ue.get(k['keta'])
                if mo and mo[1] < k['gyo']:
                    ko = '%s(%d)' % (mo[0], k['gyo'] - mo[1] + 1)
                    suitei = True
                else:
                    ko = k['nm']
            # ★人が打てる項目か（2026-12-18・茂泉様ご指摘から）
            #   以前は**項目名の頭文字**（R/A/]）で当てていた。
            #   それでは「依頼先コード R071（打つ）」と
            #   「依頼先名 W002（出るだけ）」の別が付かず、
            #   ほぼ全項目が打てるように見えていた。
            #   定義体が持っている別（teigitai.json の iri。
            #   「次の表」の先頭バイト 0x10＝入力／0x12＝出力）を使う。
            iri = bool(k.get('iri'))
        else:
            moji = k.get('midashi') or ''
            ko, iri = None, False
        if not moji.strip() and ko is None:
            continue
        gyo.setdefault(k['gyo'], []).append(
            {'gyo': k['gyo'], 'keta': k['keta'], 'naga': k.get('naga') or 0,
             'moji': moji, 'ko': ko, 'iri': iri, 'suitei': suitei,
             # 罫線 … 2＝枠で囲む／1＝下線／0＝線なし（定義体のとおり）
             'keisen': k.get('keisen') or 0})
    gyo_ra = [{'gyo': g, 'waku': _keisen_tsunagu(sorted(gyo[g],
                                                 key=lambda x: x['keta']))}
              for g in sorted(gyo)]
    # ★表（マス目）を見つけて、外枠と通しの縦線を引く（2026-12-18）
    #   表になった中の項目は、項目ごとの下線・縦線を消す（二重に引かない）。
    hyo = _hyo_sagasu(gyo_ra)
    naka = set()
    for h in hyo:
        for g in range(h['ue'], h['shita'] + 1):
            naka.add(g)
    for ln in gyo_ra:
        if ln['gyo'] in naka:
            for w in ln['waku']:
                if w['keisen'] == 1:
                    w['keisen'] = 0
                    w['hidari'] = w['migi'] = False
        ln['hyo'] = hyo
    return gyo_ra


def _keisen_tsunagu(waku):
    """縦線は**表の中だけ**に立てる（ここでは立てない）。

    ■ なぜ（2026-12-18・茂泉様ご指摘「罫線というよりは表ですよね」）
      はじめ「隣り合う下線項目の境目に縦線」としたが、表でない所
      （鑑の見積総額・見積率、項目画面の掛率の行）にまで縦線が立ち、
      枠のように見えてしまった。ハードコピーではどれも**下線だけ**。
      縦線は `_hyo_sagasu` が見つけた**表の中だけ**に引く（安全側）。
    """
    for w in waku:
        w['hidari'] = False
        w['migi'] = False
    return waku


def _hyo_sagasu(gyo_ra):
    """**表**（マス目）を見つけて、引く線を返す。

    ■ なぜ（2026-12-18・茂泉様ご指摘「罫線というよりは表ですよね」）
      現行の明細画面は、項目ごとの下線ではなく**表**になっている。
      外枠が通しで、縦線も上から下まで通る。

    ■ 見つけ方（定義体から。推測なし）
      1. 下線（keisen==1）の項目の**並び（桁と長さ）が同じ行**が
         **2行以上続いた**ところを、表の中身とする。
         繰返し行（一覧の明細）は定義体でも同じ並びになるので、
         これで取り違えようがない。
         ＊はじめ「下線が3本以上ある行」で探したところ、項目画面
           A10060D1 の**掛率の行まで表に入れてしまった**（並びが違うのに
           本数だけ合っていた）。並びで見るのが正しい。
      2. そのすぐ上の行が、**同じ左端・同じ右端**で下線を2本以上
         持っていれば、**見出しの行**として表に含める。
      3. 列の境目は**中身の行の並び**で決める。長さ0の項目は落とし、
         **中身が空白の項目は左どなりの列に足す**（詰め物なので）。

      実測（A10070D1）：中身の行の並びから
          行番[7-11] 明区[13-16] ｾｯﾄｺｰﾄﾞ[18-24] 部品コード[26-33]
          部品名[35-64] 数量[66-69]
      → 縦線は 6・12・17・25・34・65・69桁。**実機の写真と同じ位置**。

    戻り値 … [{'ue','shita','hidari','migi','tate':[桁…],'yoko':[行…]}]
    """
    shita = {}
    for ln in gyo_ra:
        k = [w for w in ln['waku'] if w['keisen'] == 1]
        if k:
            shita[ln['gyo']] = sorted(k, key=lambda x: x['keta'])

    def narabi(g):
        return tuple((w['keta'], w.get('naga') or 0) for w in shita.get(g, ()))

    out = []
    gyo_zen = sorted(shita)
    i = 0
    while i < len(gyo_zen):
        g = gyo_zen[i]
        if len(shita[g]) < 2:
            i += 1
            continue
        j = i
        while (j + 1 < len(gyo_zen) and gyo_zen[j + 1] == gyo_zen[j] + 1
               and narabi(gyo_zen[j + 1]) == narabi(g)):
            j += 1
        if j > i:                                  # 同じ並びが2行以上
            h = _hyo_hitotsu(gyo_zen[i:j + 1], shita)
            if h:
                out.append(h)
        i = j + 1
    return out


def _hyo_hitotsu(gyo_ra, shita):
    naka = shita[gyo_ra[0]]
    # 1項目＝1列。詰め物（名前も中身も無い空白の欄）は、そもそもこの
    # 並びに入っていない（`gamen_hyo` が落としている）ので、まとめる必要は無い。
    #   ＊はじめ「中身が空白なら左どなりへ足す」としたところ、**値が空の
    #     ときに全部が1列にまとまって表が消えた**。中身で決めてはいけない。
    hashira = [[w['keta'], w['keta'] + (w.get('naga') or 0) - 1]
               for w in naka if (w.get('naga') or 0) > 0]
    if len(hashira) < 2:
        return None
    hidari = hashira[0][0] - 1
    migi = hashira[-1][1]
    ue = gyo_ra[0]
    # すぐ上の行が**同じ左端・同じ右端**なら、見出しの行として取り込む
    atama = shita.get(ue - 1)
    if atama and len(atama) >= 2:
        a_hidari = atama[0]['keta'] - 1
        a_migi = max(w['keta'] + (w.get('naga') or 0) - 1 for w in atama)
        if abs(a_hidari - hidari) <= 1 and abs(a_migi - migi) <= 1:
            ue = ue - 1
    return {'ue': ue, 'shita': gyo_ra[-1],
            'hidari': hidari, 'migi': migi,
            'tate': sorted(set([hidari] + [a - 1 for a, _b in hashira[1:]]
                               + [migi])),
            'yoko': list(range(ue, gyo_ra[-1] + 2))}


def gamen_att(na):
    """押された鍵の置き場と、「実行（ＥＮＴＥＲ）」の値（2026-12-25）。

         SELECT 画面ファイル ASSIGN TO 01-GS-DSPF
                             SELECTED FUNCTION IS G-ATT
         01 G-SEIGYO.
            03 ATT-INF.
               05 ENTR PIC X(04) VALUE "E000".

       現行は読んだあと `IF G-ATT = ENTR` で分かれる。空のままだと
       いつも「出し直し」の道へ行って、打った値が使われない。
       **原文に書いてある値**を使う（決めうちしない）。無ければ "E000"。
    """
    f = _moto_fairu(na)
    if not f.exists():
        return None
    hon = _hon_bun(f.read_text(encoding='utf-8', errors='replace'))
    m = re.search(r'SELECTED\s+FUNCTION\s+IS\s+([A-Z0-9#@$\-]+)', hon, re.I)
    if not m:
        return None
    ko = m.group(1).rstrip('.')
    v = re.search(r'\bENTR\s+PIC\s+X\(0*4\)\s+VALUE\s+"([^"]{1,8})"', hon, re.I)
    return (ko, (v.group(1) if v else 'E000'))


def _hon_bun(t):
    """注記・デバッグ行を落とした本文。"""
    return '\n'.join(ln[1:67] for ln in t.splitlines()
                      if ln and ln[0] not in '*/Dd')


def _ire_na(ire, iri):
    """打った値 → 画面へ入れるもの（2026-12-25）。

       戻り：{'ire': [(呼び名の候補, 値)], 'kara': [打たなかった入力欄]}

       ■ 打たなかった入力欄も**空白にする**（これが要る）
         現行の端末は、人が触らなかった欄を ＬＯＷ－ＶＡＬＵＥ で返し、
         プログラムが
             IF 画面－見積番号 = LOW-VALUE  MOVE SPACES TO 画面－見積番号
         と空白へ直してから判定する。試作では**この LOW-VALUE の比較が
         当たらない**ため直らず、「見積番号も製番も入っている」＝
         「検索指定に誤りがあります」の枝へ行っていた
         （ＳＥＩＢＡＮ１Ｓ で実測。画面には打った値が正しく出るのに
           検索されないので分かりにくい）。
         そこで**打たなかった入力欄は、こちらで空白にして渡す**。
         プログラムがやるはずの直しと同じ形なので、意味は変えていない。

       ■ **位置ではなく名前で入れる**（直した理由）
         変換したレコードは**定義体の `ichi` では並んでいない**。
         `cob2py.data.gamen_ko` が「制御部5バイト＋データ」を項目ごとに
         **詰めて並べ直す**ためで、定義体の位置でバイトを置き換えると
         **別の項目に入る**。ＳＥＩＢＡＮ１Ｓ で、画面には打った値が
         見えているのにプログラムは「何も打たれていない」と判断し
         （３つともＳＰＡＣＥＳ の枝）、ここで気づいた。
    """
    out, kara = [], []
    for na, k in (iri or {}).items():
        if not k.get('yobi'):
            continue
        t = ((ire or {}).get(na) or '').strip()
        if t:
            out.append((k['yobi'], t))
        else:
            kara.append(k['yobi'])
    return {'ire': out, 'kara': kara}


def _naze_owaranai(na):
    """終わらないときの、いちばんありそうな理由（2026-12-31）。"""
    u = uketori(na)
    if u:
        return ('このプログラムは呼ぶ側（ＣＬ）から '
                + '・'.join(u[:3])
                + ' を受け取る作りです。区分が空だとどの枝にも入らず'
                '終わらないので、下の「帳票を出す／処理の記録」から'
                'ＣＬ の手順で動かしてください。')
    if gamen_mochi(na):
        return ('画面の入力待ちかもしれません。'
                '上の「画面に条件を入れて動かす」から条件を入れてみてください。')
    # 画面を持たない（＝帳票・処理）のに終わらないのは、たいてい件数。
    #   打ち切りを延ばせば最後まで動くものが多い（2026-12-31 実測：
    #   ＴＥＮＳＯ１ＣＦ 26秒／ＫＵＭＫＡＮ１Ｏ 63秒／Ｆ１０４２０ＰＢ 63秒）。
    return ('件数が多いだけのことが多く、打ち切りを延ばせば最後まで'
            '動きます。中身は下の「帳票を出す／処理の記録」から'
            '条件を入れてご覧ください。')


def uketori(na):
    """そのプログラムが**呼ぶ側から受け取る項目**（ＵＳＩＮＧ）の名前。

       ■ なぜ要るか（2026-12-31 実測・工程64 作業指示書出力）
         Ｄ２００５２ＰＢ は
             PROCEDURE DIVISION USING LINK-HAKKBN
         で**指示書発行区分**を受け取り、本体は

             PERFORM DATA-SEL-RTN UNTIL CSJI2-END = "END" OR CSJI4-END = "END"
               IF LINK-HAKKBN = 1 … （通常発行の位置決め・END を立てる）
               IF LINK-HAKKBN = 2 … （再発行の位置決め・END を立てる）

         という作り。**区分が空だとどちらにも入らず END が立たない**ので、
         何も起きないまま回り続ける。20秒で 1,963,143周（実測）。
         ＣＬ（ＣＤ２Ｚ００５４．ＣＬ）は
             CALL PGM-D20052PB.@LIBL,PARA-(?HAKKBN,?SDPNOF,?SDPNOT,…)
         と渡しているので、**ＣＬ から動かせば通る**。
         こういう原文は **71本**ある。打ち切ったときに、そう書いて
         「帳票を出す」へご案内する。
    """
    try:
        return list(getattr(_cls(na), 'UKETORI', []) or [])
    except Exception:
        return []


def ugokasu(na, ire=None, byou=25, kakikomu=False, kai=None):
    """プログラム1本を動かして、画面と止まった場所を返す。

       ■ 時間切れの見張りと、つなぎ先の置き場所
         目覚まし（SIGALRM）は**本スレッドでしか使えない**。Flask は
         要求ごとに別スレッドで動かすので、そこでは使えない
         （`signal only works in main thread`・2026-11-24）。
         そこで、動かす役を**いつも別スレッド**にして `join(秒)` で待つ。
         SQLite のつなぎは**作ったスレッドでしか使えない**ので、
         つなぐのも閉じるのも、その別スレッドの中でやる。
    """
    kekka = {'pgm': na, 'tomatta': None, 'ato': None, 'gamen': [], 'gamen_cob': [], 'kaita': {}}
    try:
        cls = _cls(na)
    except Exception as e:
        kekka['tomatta'] = '写せません: %s: %s' % (type(e).__name__, e)
        return kekka
    setsu, me = _iriguchi(cls)
    hako = {}

    def _honbun():
        con = cimdb.connect()
        hako['con'] = con          # 時間切れのとき、外から閉じて止めるため
        try:
            # 取引の開始。ＳＱＬ Ｓｖ では不要なので db に任せる。
            try:
                cimdb.tr_hajime(con)
            except Exception:
                pass
            # ★入れる値があるときは、画面2枚目まで動かす（2026-12-25）
            #   1枚目＝空の初期画面 → 読み（打った値）→ 2枚目＝実データ入り。
            # ★値を入れるときは**枚数で止めない**（2026-12-25）
            #   読む前に何枚書くかはプログラムごとに違う。値が読まれた
            #   ところで `_machi_yomu` が `gamen_tome` を立て直す。
            k2 = kai or (0 if ire else 1)
            p = cls(con=con, db=cimdb, kyou=None,
                    sousa=Sousa(ire, kai=(k2 or 9), iri=gamen_iri(na)))
            p.gamen_tome = k2         # 画面がこの枚数書かれたら止める
            # 画面の入力待ちで回り続けないように（`_machi_yomu` の註を参照）
            p.gamen_machi_tome = True
            if ire:
                # 変換したプログラムは `vld`（Sousa）を通らず、Pgm の
                #   ファイル層（`_machi_yomu`）で画面を読み返す。
                #   そちらにも同じ値を渡す。
                p.gamen_ire = _ire_na(ire, gamen_iri(na))
                p.gamen_att = gamen_att(na)
            hako['p'] = p
            if setsu:
                p._setsu(setsu)
            elif me and hasattr(p, me):
                getattr(p, me)()
            else:
                hako['tomatta'] = '入口が決まりません'
        except (Tometa, GamenDeta):
            hako['dekita'] = '画面が出たところまで動かしました'
        except (StopRun, ExitProgram) as e:
            # ■ ＳＴＯＰ ＲＵＮ／ＥＸＩＴ ＰＲＯＧＲＡＭ は**正常終了**
            #   （2026-12-25 実測）。ここで拾っていなかったので、下の
            #   `except BaseException` に落ち、最後まで動いた工程まで
            #   赤い「止まりました：StopRun:」＋Python の控えを出していた。
            #   12-19 の測定では **104工程** がこれで、現場には
            #   「動いていない」ように見えていた（＝いちばん多い見かけの不具合）。
            #   ＣＯＢＯＬ の `STOP RUN` はプログラムの終わりの書き方であって、
            #   異常ではない。
            hako['dekita'] = ('最後まで動きました（%s）'
                              % ('STOP RUN' if isinstance(e, StopRun)
                                 else 'EXIT PROGRAM'))
        except Yameta:
            hako['tomatta'] = ('%d秒で終わらないので、やめました。%s'
                               % (byou, _naze_owaranai(na)))
        except BaseException as e:            # noqa: BLE001
            # メッセージは切らない（原因は後ろに書いてあることが多い。
            #   2026-12-09 に取り込み側で実害が出た）
            hako['tomatta'] = '%s: %s' % (type(e).__name__, e)
            hako['ato'] = traceback.format_exc()[-1500:]
        finally:
            try:
                con.commit() if kakikomu else con.rollback()
            except Exception:
                pass
            con.close()

    th = threading.Thread(target=_honbun, daemon=True)
    th.start()
    th.join(byou)
    if th.is_alive():
        # ■ **やめてもらう**（2026-12-19）
        #   Python のスレッドは外から止められない。合図だけ立てて、
        #   プログラム側（hashiru._setsu）に自分で抜けてもらう。
        #   これをしていなかったので、入力待ちで回り続けるスレッドが
        #   サーバに溜まり、ＳＱＬｉｔｅ の錠を持ったままになっていた。
        #   405工程を続けて開くと**後ろのほうほど時間切れが増える**
        #   （1本ずつ開けば1〜2秒で終わるものまで時間切れになっていた）。
        p0 = hako.get('p')
        if p0 is not None:
            p0.yamete = True
        th.join(3)                       # 抜けるのを少しだけ待つ
        if th.is_alive():
            # ■ **つなぎを閉じて、むりやり止める**（2026-12-25 実測）
            #   `yamete` は段落の呼び出しごとに見るので、段落1つの中で
            #   回り続けるもの（生成した `while` の中）には効かない。
            #   そのままだと daemon スレッドが **ＣＰＵを 100% 使い続け**、
            #   あとから開いた工程まで遅くなる（サーバの %CPU を実測）。
            #   405工程の測定が 58本目から**まったく進まなくなった**のが
            #   これ。つなぎを閉じれば、次にＳＱＬを出したところで
            #   例外になって抜ける。
            try:
                hako['con'].close()
            except Exception:
                pass
            th.join(2)
        if th.is_alive():
            # ■ **それでも止まらないものは、例外を投げ込んで止める**
            #   （2026-12-25 実測）
            #   ＳＱＬを出さずにＣＰＵだけ回しているものは、つなぎを
            #   閉じても抜けない。実際に 405工程の測定が **58本目から
            #   まったく進まなくなり**、サーバは %CPU 98・スレッド3 だった。
            #   きれいな状態で測り直すと、止まって見えた `/caset/59` は
            #   **5.1秒**で返る＝遅いのではなく、暴走スレッドに
            #   ＣＰＵ（ＧＩＬ）を取られていただけ。
            #   Python が用意している唯一の手が `PyThreadState_SetAsyncExc`。
            #   乱暴だが、試作の「試しに動かす」は**後に何も残さない**ことが
            #   先（書き込みはどのみち ROLLBACK）。
            try:
                import ctypes
                ctypes.pythonapi.PyThreadState_SetAsyncExc(
                    ctypes.c_ulong(th.ident), ctypes.py_object(Yameta))
                th.join(2)
            except Exception:
                pass
        kekka['tomatta'] = ('%d秒で終わりませんでした。%s'
                            % (byou, _naze_owaranai(na)))
        # ★**ここで返さない**（2026-12-25）
        #   以前は時間切れのときだけ、下の「画面に書かれたものを切り分ける」
        #   を通らずに返していた。そのため**途中まで書けていた画面や帳票を
        #   捨てて**いた。時間切れでも、書けたところまでは見せるほうがよい。
        #   （`IF X = SPACES` を直したら、条件なしで奥まで進む工程が増えて
        #     時間切れも増えた。そのとき画面まで消えるのは具合が悪い。）
    kekka['tomatta'] = hako.get('tomatta')
    kekka['ato'] = hako.get('ato')
    kekka['dekita'] = hako.get('dekita')

    # 画面に書かれたものを、定義体の位置で切り分ける
    g = teigitai()
    pp = hako.get('p')
    kaita = getattr(pp, 'kaita', {}) or {}
    so = getattr(pp, 'sousa', None)
    if not kaita and getattr(so, 'kaita', None):
        # 画面出力Ｒ（vld 経由）で書かれたぶん
        kaita = {'画面': [r for _g, r in so.kaita]}
    rec = None
    for _f, nami in kaita.items():
        if nami:
            rec = nami[-1]
    for mei in gamen_mei(na):
        t = g.get(mei) or {}
        if not t.get('ko'):
            continue
        # ★帳票定義体（kind='chohyo'）も、そのまま出す（2026-12-25 で取り違えた）
        #   `gamen_mei` は XMDLIB の定義体を画面・帳票の区別なく返す。
        #   12-25 に「画面だけ」に絞ったところ、**帳票定義体を見せていた
        #   36工程の紙の形が出なくなった**（工程17・18・21・105 ほか・実測）。
        #   帳票の定義体は「出る紙の形」そのものなので、見せる値打ちがある。
        #   どちらなのかは `kind` で札を付けて区別する。
        kekka['gamen'].append(
            {'na': mei,
             'gyo': gamen_hyo(t, rec, seisei_ichi(pp, na, mei)),
             'kind': t.get('kind') or 'gamen'})
    if not kekka['gamen']:
        # 定義体が無い画面は、行・桁が取れないので**項目の一覧**で出す
        #   （推測で桁を置いて、それらしく見せることはしない）。
        from . import gamen_cob
        kekka['gamen_cob'] = gamen_cob.hyo(na, rec)
    # 0件のものは出さない（ＥＸＴＥＲＮＡＬ の共有で、書いていない
    #   ファイルまで名前だけ並ぶため。2026-12-31）
    kekka['kaita'] = {k: len(v) for k, v in kaita.items() if v}
    return kekka
