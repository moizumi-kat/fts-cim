# -*- coding: utf-8 -*-
"""変換したプログラムを動かす土台。

   bin/cob2py が出す Python は、ここにある Pgm を継ぐ。
   COBOL の「記憶域」「索引ファイル」「画面」「呼び出し」の受け皿。
"""
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
import datetime
import re
import pathlib

from .kioku import Ryoiki, Komoku
from . import fairu as F

SPACE = '\x00SPACE'            # MOVE SPACE の印（型を見て空白かゼロに変わる）
TAKAI = '\x00HIGH'
HIKUI = '\x00LOW'
SEIJOU, OWARI, NASHI, JYUUFUKU = '00', '10', '23', '22'
NAIFAIRU = '35'          # OPEN したがファイルが無い

# 日本語の名前で書く集団項目（表には列として無い）。cob2py/data.py の
# _GUN_JA と同じ中身。RECORD KEY に集団項目を書くことがあるので
# （`RECORD KEY １０－年度区分 １０－組織コード`）、鍵は列へ開く。
_GUN_JA_KAGI = {
    '組織コード': ('BSYOCD', 'TANCD'),      # 部所コード(2)＋係コード(2)
}

_FDEF = None


def _fdef_gun(hyo, db=None):
    """その表の**集団項目** {名前: [子の列名]} を定義体から返す（2026-11-26）。

       英名（YMD）と見出しの日本語名（年月日）の両方を鍵にして返す。
       もとは `bin/gen_fdef_rec.py` が .SMB 1,061本から起こした
       `cim/fdef_rec.json`。無ければ空で動く（決め打ちの表だけになる）。
    """
    global _FDEF
    if _FDEF is None:
        import json
        _FDEF = {}
        for m in (pathlib.Path(__file__).resolve().parent.parent
                  / 'fdef_rec.json',):
            try:
                _FDEF = json.loads(m.read_text(encoding='utf-8'))
            except Exception:
                _FDEF = {}
    na = [hyo]
    try:
        na += list(db.TABLES[hyo].get('ronri') or [])
    except Exception:
        pass
    out = {}
    for x in na:
        for g in ((_FDEF.get(x) or {}).get('gun') or []):
            out.setdefault(g['na'], g['ko'])
            if g.get('ja'):
                out.setdefault(g['ja'], g['ko'])
    return out


def D(v):
    return Decimal(str(v))


def ZENBU(v):
    """ALL "x" … 入れ先の桁ぶん繰り返す。長さは入れるときに決まる。"""
    return '\x00ALL' + str(v)


def WARU(a, b):
    a, b = D(a), D(b)
    return Decimal(0) if b == 0 else a / b


def SUUJIKA(v):
    s = str(v).strip()
    return bool(s) and s.lstrip('-').replace('.', '', 1).isdigit()


def EIJIKA(v):
    s = str(v).replace(' ', '')
    return s.isalpha()


class Kazu(Decimal):
    """数字項目の値。**文字リテラルとも比べられる**ようにしたもの。

       ■ なぜ要るか（2026-11-26 実測）
         原文は数字項目を文字リテラルと比べることがある。
             03  END-FLG  PIC 9(01).
             PERFORM UNTIL RED-FLG = "OK" OR END-FLG = "1"
         ＣＯＢＯＬ はこれを数として比べて真になるが、Python では
         `Decimal('1') == '1'` が偽。そのため終わりの印を立てても
         ループが抜けず、**ＳＱＬを1本も出さずに回り続けていた**
         （B10200PP。20秒で 1,899,469回 READ していた）。
       ■ どう比べるか
         相手が文字なら、**数として読めれば数で**、読めなければ
         文字どうしで比べる。`Moji`（文字項目）が数と比べられるのと対。
    """

    def _soroeru(self, h):
        if not isinstance(h, str):
            return None, None
        # ★印（SPACE）は「数なら 0」（2026-12-25）
        #   `MOVE SPACES TO 9(n)` を `S()` は 0 にしている（627行）。
        #   比べるときもそろえないと `IF 数 = SPACES` がいつも偽になる。
        if h == SPACE:
            return Decimal(self), Decimal(0)
        s = h.strip()
        try:
            return Decimal(self), Decimal(s or 0)
        except Exception:
            return str(self), s

    def __eq__(self, h):
        a, b = self._soroeru(h)
        if a is not None:
            return a == b
        return Decimal.__eq__(self, h)

    def __ne__(self, h):
        r = self.__eq__(h)
        return r if r is NotImplemented else (not r)

    def __lt__(self, h):
        a, b = self._soroeru(h)
        return a < b if a is not None else Decimal.__lt__(self, h)

    def __le__(self, h):
        a, b = self._soroeru(h)
        return a <= b if a is not None else Decimal.__le__(self, h)

    def __gt__(self, h):
        a, b = self._soroeru(h)
        return a > b if a is not None else Decimal.__gt__(self, h)

    def __ge__(self, h):
        a, b = self._soroeru(h)
        return a >= b if a is not None else Decimal.__ge__(self, h)

    def __hash__(self):
        return Decimal.__hash__(self)


# ＳＱＬite の値の変換は**型がぴったり一致したものだけ**使われる。
# `Decimal` 用の登録（cim/db.py）は派生クラスには効かないので、
# ここで `Kazu` も同じやり方で登録する。でないとＳＱＬの引数に渡した
# ところで ProgrammingError になる（2026-11-26 実測）。
try:
    import sqlite3 as _sqlite3
    _sqlite3.register_adapter(Kazu, str)
except Exception:
    pass


class Moji(str):
    """英数の項目の値。数と比べられたら**数として**比べる。

       ■ なぜ要るか（2026-11-21 実測）
         COBOL は `IF 集団項目 < 3` のように、文字の項目と数を比べる。
         Python では str と Decimal は比べられず落ちる。
         現行と同じ答えにするため、相手が数なら数にそろえて比べる。
         （出てくるコードを読みやすく保ちたいので、比較関数を挟まず
           値の側で引き受ける。）
    """
    __slots__ = ()

    def _kazu(self):
        t = self.strip()
        try:
            return Decimal(t or '0')
        except Exception:
            return None

    def _soroeru(self, hoka):
        if isinstance(hoka, (Decimal, int, float)):
            a = self._kazu()
            if a is not None:
                return a, Decimal(str(hoka))
        return None, None

    def _shirushi(self, hoka):
        """相手が**印**（SPACE／LOW-VALUE／HIGH-VALUE／ALL〜）なら、
           自分と同じ長さの「埋めた文字」にそろえる。

           ■ これが無くて `IF X = SPACES` が**いつも偽**だった（2026-12-25 実測）
             印は先頭が \x00 の合図の文字列（15-17行）で、値そのものでは
             ない。`MOVE SPACES TO X` は `S()` が印をほどいて空白を入れるが、
             **比べるときはほどいていなかった**ので
                 Moji('        ') == SPACE
                   → '        ' と '\x00SPACE' を比べる → 偽
             となり、逆に `NOT = SPACES` は**いつも真**になっていた。
             `= SPACES` を比べている原文は **863本中400本**、
             `= LOW-VALUE` は 102本。影響は広い。

             見つかった経緯：ＳＥＩＢＡＮ１Ｓ（工程13 見積番号・製番照会）で
             製番を打っても「該当の製番がありません」になる。画面には
             打った値が正しく出ているのに検索されない。追うと
                 IF 画面－見積番号 NOT = SPACES AND 製番１ NOT = SPACES …
                      「検索指定に誤りがあります」
             の枝へ入っていた（見積番号は空白なのに NOT = SPACES が真）。

           ■ ＨＩＧＨ－ＶＡＬＵＥ の注意
             記憶域の 0xFF を cp932 で読むと \uf8f3（私用領域）になる。
             生のバイトでは比べられないので、その文字で埋めてそろえる。
        """
        if not isinstance(hoka, str) or hoka[:1] != '\x00':
            return None
        n = len(self)
        if n == 0:
            # 長さ0の値は、どの印とも「等しい」ことになってしまう
            #   （空白とも ＬＯＷ－ＶＡＬＵＥ とも等しい＝矛盾）。
            #   ほどかずに従来どおり比べる（安全側）。
            return None
        if hoka == SPACE:
            return ' ' * n
        if hoka == HIKUI:
            return '\x00' * n
        if hoka == TAKAI:
            return '\uf8f3' * n
        if hoka.startswith('\x00ALL'):
            moji = hoka[4:] or ' '
            return (moji * (n // len(moji) + 1))[:n]
        return None

    def _uzume(self, hoka):
        """文字どうしは**短いほうの右を空白で埋めて**から比べる。

           ■ ＣＯＢＯＬ の決まり（2026-11-25 実測で判明）
             `IF SEL-FLG = "ON"` は、SEL-FLG が X(003) なら
             `"ON "` と `"ON "` を比べるので**真**。
             そのまま比べていたため `'ON ' != 'ON'` となり、
             `PERFORM … UNTIL SEL-FLG = "ON"` が終わらなかった
             （A30120PP ほか。10秒で打ち切られていた）。
           ■ 値そのものは桁を詰めたまま持つ
             末尾の空白を落とすと、画面やファイルへ書くときに桁が変わる。
             **比べるときだけ**そろえる。
        """
        if not isinstance(hoka, str):
            return None, None
        a, b = str(self), str(hoka)
        n = max(len(a), len(b))
        return a.ljust(n), b.ljust(n)

    def __lt__(self, h):
        shi = self._shirushi(h)
        if shi is not None:
            h = shi
        a, b = self._soroeru(h)
        if a is not None:
            return a < b
        a, b = self._uzume(h)
        if a is not None:
            return a < b
        return str.__lt__(self, h)

    def __le__(self, h):
        shi = self._shirushi(h)
        if shi is not None:
            h = shi
        a, b = self._soroeru(h)
        if a is not None:
            return a <= b
        a, b = self._uzume(h)
        if a is not None:
            return a <= b
        return str.__le__(self, h)

    def __gt__(self, h):
        shi = self._shirushi(h)
        if shi is not None:
            h = shi
        a, b = self._soroeru(h)
        if a is not None:
            return a > b
        a, b = self._uzume(h)
        if a is not None:
            return a > b
        return str.__gt__(self, h)

    def __ge__(self, h):
        shi = self._shirushi(h)
        if shi is not None:
            h = shi
        a, b = self._soroeru(h)
        if a is not None:
            return a >= b
        a, b = self._uzume(h)
        if a is not None:
            return a >= b
        return str.__ge__(self, h)

    def __eq__(self, h):
        shi = self._shirushi(h)
        if shi is not None:
            h = shi
        a, b = self._soroeru(h)
        if a is not None:
            return a == b
        a, b = self._uzume(h)
        if a is not None:
            return a == b
        return str.__eq__(self, h)

    def __ne__(self, h):
        return not self.__eq__(h)

    def __hash__(self):
        return str.__hash__(self)

    # 計算に使われたら数として扱う（COBOL は集団項目を数として足せる）
    def _n(self):
        a = self._kazu()
        if a is None:
            raise TypeError('数として読めません: %r' % str(self)[:20])
        return a

    def __add__(self, h):
        return self._n() + Decimal(str(h)) if not isinstance(h, str) \
            else str.__add__(self, h)

    def __radd__(self, h):
        return Decimal(str(h)) + self._n()

    def __sub__(self, h):
        return self._n() - Decimal(str(h))

    def __rsub__(self, h):
        return Decimal(str(h)) - self._n()

    def __mul__(self, h):
        return self._n() * Decimal(str(h)) if not isinstance(h, int) \
            else str.__mul__(self, h)

    def __rmul__(self, h):
        return Decimal(str(h)) * self._n() if not isinstance(h, int) \
            else str.__mul__(self, h)

    def __truediv__(self, h):
        return WARU(self._n(), h)

    def __rtruediv__(self, h):
        return WARU(h, self._n())

    def __int__(self):
        return int(self._n())


class _Tobu(Exception):
    """GO TO。飛び先の段落名を持つ。"""
    def __init__(self, saki):
        super().__init__(saki); self.saki = saki


class GamenDeta(Exception):
    """画面がきまった回数だけ書かれたので、わざと止めた（異常ではない）。

       試作画面で「最初の1枚を見る」ために使う。`gamen_tome` を立てた
       ときだけ飛ぶ。既定は立てないので、本来の動きは変わらない。
    """


class Yameta(Exception):
    """外から「もうやめて」と言われたので抜ける（2026-12-19）。

       試作画面の時間切れで使う。Python のスレッドは外から止められないので、
       `pgm.yamete = True` を立てて、本人に抜けてもらう。
    """


class ExitProgram(Exception):
    pass


class StopRun(Exception):
    pass


class Mikansei(Exception):
    """まだ写せていない文。**黙って通さない**ための印。"""
    def __init__(self, kotoba, gyo):
        super().__init__('%s（原文 %d行）' % (kotoba, gyo))


class Pgm:
    NA = ''
    UKETORI = []
    FAIRU = {}
    FD_REC = {}
    KIOKU = []
    DANRAKU = []

    def __init__(self, con=None, db=None, sousa=None, kyou=None):
        self.con, self.db, self.sousa = con, db, sousa
        self._kyou = kyou
        self.ryoiki = {}
        self.hyo = {}                    # 名前 → (領域, 項目)
        for na, naga, ko, shoki in self.KIOKU:
            h = {}
            for t in ko:
                (kna, ichi, knaga, kata, keta, shou, fugo, comp, occ) = t[:9]
                dan = t[9] if len(t) > 9 else ()
                h[kna] = Komoku(kna, ichi, knaga, kata, keta, shou, fugo,
                                comp, occ, dan)
            r = Ryoiki(naga, h)
            r.hyo.setdefault(na, Komoku(na, 0, naga, None, naga))
            self.ryoiki[na] = r
            for kna in list(h) + [na]:
                self.hyo.setdefault(kna, (r, r.hyo[kna]))
            for x in shoki:
                kna, v = x[0], x[1]
                try:
                    if len(x) >= 5 and kna == 'FILLER':
                        # 名前の無い項目は**位置で**置く（名前だと重なる）
                        self._shoki_ichi(r, x[2], x[3], x[4], v)
                    else:
                        self.S(kna, self._teisu(v))
                except Exception:
                    pass
        # COBOL の特殊レジスタ（宣言しないで使える欄）
        #   PROGRAM-STATUS … 異常終了コード。現行は ABEND-RTN で使う
        #   RETURN-CODE    … 呼んだ先へ返す値
        toku = Ryoiki(8, {'PROGRAM-STATUS': Komoku('PROGRAM-STATUS', 0, 4, '9', 4),
                          'RETURN-CODE': Komoku('RETURN-CODE', 4, 4, '9', 4)})
        self.ryoiki['＊特殊'] = toku
        for na in ('PROGRAM-STATUS', 'RETURN-CODE'):
            self.hyo.setdefault(na, (toku, toku.hyo[na]))
        self.f = {}
        self.f_jotai = {}
        # ファイル → [(原文の鍵の名前, [(列名, 長さ), …])]
        self.f_kagi_bu = {}
        # OPEN したのに表をつなげられなかったファイル（後で人に見せる）
        self.hyo_nai = set()
        # 索引でないファイル（VLD のメッセージ列・画面・帳票）へ書いたもの。
        # 表が無いので、ここに貯めて後ろの処理へ渡す。
        self.kaita = {}
        # 非蓄積型論理宛先（VLD）・作業ファイルの待ち行列。
        # 書いたものを同じ走りの中で読み返せるようにする。
        self.machi = {}
        if con is not None and db is not None:
            for na, d in self.FAIRU.items():
                sakuin = d.get('kumi') == 'INDEXED' and d.get('kagi')
                hyo = self._hyomei(d.get('ronri'))
                if not sakuin:
                    # ■ 順ファイルもつなぐ（2026-11-24）
                    #   `SELECT FJKNML1 ASSIGN TO DA-VS-FJKNMP` のように
                    #   ORGANIZATION も RECORD KEY も書かない**順ファイル**が
                    #   あり、これを一切つないでいなかったので READ が
                    #   「表が無い」で止まっていた（94本）。
                    #   物理名は ASSIGN 句に書いてあるので、**その表が
                    #   実在するときだけ**つなぐ。実在しないものは帳票・
                    #   画面・メッセージ列なので、従来どおり self.kaita へ。
                    try:
                        if not hyo or hyo not in db.TABLES:
                            continue
                    except Exception:
                        continue
                kagi, bu = [], []
                for k in (d.get('kagi') or []):
                    hira = self._kagi_hiraku(
                        self._kagi_retsu(k, hyo, db), hyo, db)
                    kagi += [x[0] for x in hira]
                    bu.append((k, hira))
                self.f_kagi_bu[na] = bu
                try:
                    self.f[na] = F.Fairu(con, hyo, kagi, d['ronri'], db=db)
                except Exception:
                    pass
                self.f_jotai[na] = SEIJOU

    @staticmethod
    def _shoki_ichi(r, ichi, naga, kata, v):
        """位置を指定して初期値を置く（名前の無い ＦＩＬＬＥＲ 用）。

           帳票の見出しはここで入る。文字は ＣＰ９３２ にして左詰め、
           数字は右詰めの0埋め。桁からはみ出す分は切る（ＣＯＢＯＬ と同じ）。
        """
        if ichi is None or not naga:
            return
        if isinstance(v, str) and len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
            v = v[1:-1]
        s = str(v)
        if s.upper() in ('SPACE', 'SPACES'):
            b = b' ' * naga
        elif s.upper() in ('ZERO', 'ZEROS', 'ZEROES'):
            b = b'0' * naga
        elif kata == '9':
            b = str(s).strip().encode('cp932', 'replace')[:naga].rjust(naga, b'0')
        else:
            b = s.encode('cp932', 'replace')[:naga].ljust(naga, b' ')
        if ichi + naga <= len(r.b):
            r.b[ichi:ichi + naga] = b

    # ── 名前から表を引く ─────────────────────────
    @staticmethod
    def _hyomei(ronri):
        """論理ファイル名 → 物理表名。AJBGFL1→AJBGFP／ASOSML1→ASOSMP。

           **まず表定義の `ronri`（論理名の一覧）で引く**（2026-11-24）。
           名前の形から作る当てものでは YAMAHL1→YAMAHSF が当たらない。
        """
        if not ronri:
            return ''
        h = Pgm._ronri_hyo()
        if ronri in h:
            return h[ronri]
        ate = None
        if len(ronri) >= 3 and ronri[-3] in 'FML' and ronri[-2:].isdigit():
            ate = ronri[:-3] + ('FP' if ronri[-3] == 'F' else 'MP')
        elif re.search(r'[FM]L\d$', ronri):
            # ■ Ｌのうしろの数字は1とは限らない（2026-12-19 実測）
            #   `FL1` `ML1` `ML3` だけを当てていたので `CWSGRFL2`
            #   `AEJKFL2` が引けず「START …（表が無い）」で止まっていた。
            #   論理ファイル名376個のうち、この形で新たに引けるのは
            #   この2つだけ（ほかは定義体の `ronri` で引けている）。
            ate = ronri[:-3] + ('FP' if ronri[-3] == 'F' else 'MP')
        # ■ **実在する表を優先する**（2026-11-27 実測）
        #   名前の形から当てる書き方（WSGRFL1 → WSGRFP）は、当てた先が
        #   表に無いことがある。そのとき**論理名そのものが表にある**なら
        #   そちらが正しい（WSGRFL1 は定義体をいただいて表にした作業
        #   ファイル）。当てた名前を優先していたため「表が無い」で
        #   止まっていた（WSCK01CF）。
        try:
            from ..schema_gen import TABLES
        except Exception:
            TABLES = {}
        if ate and ate in TABLES:
            return ate
        if ronri in TABLES:
            return ronri
        return ate or ronri

    _RONRI_HYO = None

    @classmethod
    def _ronri_hyo(cls):
        """論理ファイル名 → 物理表名（表定義の `ronri` から逆引き）。"""
        if cls._RONRI_HYO is None:
            cls._RONRI_HYO = {}
            try:
                from ..schema_gen import TABLES
            except Exception:
                return cls._RONRI_HYO
            for t, v in TABLES.items():
                for r in (v.get('ronri') or []):
                    cls._RONRI_HYO.setdefault(r, t)
        return cls._RONRI_HYO

    def ima_moji(self):
        """FUNCTION CURRENT-DATE。21文字 `YYYYMMDDhhmmssss+hhmm`。

           COBOL の決まりでは 8桁の日付＋6桁の時刻＋100分の1秒2桁＋
           時差（符号＋4桁）。再現性のため、kyou（試験用の日時）があればそれを使う。
        """
        t = self._kyou or __import__('datetime').datetime.now()
        return Moji('%04d%02d%02d%02d%02d%02d%02d+0900'
                    % (t.year, t.month, t.day, t.hour, t.minute, t.second,
                       t.microsecond // 10000))

    def _teisu(self, v):
        if v in ('ZERO', 'ZEROS', 'ZEROES'):
            return 0
        if v in ('SPACE', 'SPACES'):
            return SPACE
        if v in ('HIGH-VALUE', 'HIGH-VALUES'):
            return TAKAI
        if v in ('LOW-VALUE', 'LOW-VALUES'):
            return HIKUI
        return v

    # ── 値の出し入れ ────────────────────────────
    def _hiku(self, na, oya=None):
        if oya:
            # 画面の制御部は「EDIT-STATUS OF 件名カナ」という名前で持っている
            # （項目ごとに5バイトの制御部がある）。
            t = self.hyo.get('%s OF %s' % (na, oya))
            if t is not None:
                return t
            if oya in self.ryoiki:
                r = self.ryoiki[oya]
                if na in r.hyo:
                    return r, r.hyo[na]
            else:
                # ■ `項目 OF ファイル名` の修飾（2026-11-30 実測）
                #   ＣＯＢＯＬ は **ＦＤ（ファイル）の名前**でも修飾できる。
                #       MOVE  SEIMEI OF D20120S1  TO  DT-SEIMEI
                #   ところが記憶域の名前は 01 レコード名（ＤＦ２０１ＦＤ）
                #   なので `oya` が見つからず、**下の `self.hyo.get(na)` で
                #   別の領域の同じ名前の項目**に当たっていた。
                #   ＝ 黙って違う値を読む。帳票の明細が全行同じ中身で
                #   出ていた原因（生産実績明細表 D20135PP）。
                #   レコード全体に付けてある**別名項目**（kumitate の
                #   `_rec_betsumei` が必ず足す）から、正しい領域を引く。
                t2 = self.hyo.get(oya)
                if t2 is not None and na in t2[0].hyo:
                    return t2[0], t2[0].hyo[na]
        t = self.hyo.get(na)
        if t is None:
            t = self._seigyo_sagasu(na, oya)
        if t is None:
            t = self._rec_sagasu(na)
        if t is None:
            raise Mikansei('知らない項目 %s' % na, 0)
        return t

    def _seigyo_sagasu(self, na, oya):
        """`EDIT-COLOR OF 処理区分` の修飾が**項目名の一部**のときに探す。

           ■ なぜ要るか（2026-11-27 実測）
             原文は `MOVE "R" TO EDIT-COLOR OF 処理区分` と書くが、
             画面定義体のその項目の名前は **明細処理区分**（A10060D1 の
             R001）。原文は後ろの一部だけで修飾している。
             そのままでは引けず「知らない項目 EDIT-COLOR」で止まり、
             ＣＬ経由で20回 止まっていた。
           ■ 安全側（方針1-3）
             **制御部を持つ項目**（＝画面の項目）だけを対象に、
             名前が `oya` で終わるものを探す。**ちょうど1つ**のときだけ
             結びつけ、複数あれば結びつけない（取り違えると別の項目の
             色を変えることになる）。
        """
        if not oya or not str(na).startswith('EDIT-'):
            return None
        sue = ' OF ' + str(oya)
        atari = [k for k in self.hyo
                 if k.startswith(str(na) + ' OF ') and k.endswith(oya)]
        if len(atari) == 1:
            return self.hyo[atari[0]]
        return None

    def _rec_sagasu(self, na):
        """`接頭辞－…レコード` を、そのファイルの 01 レコードとみなす。

           ■ なぜ要るか（2026-11-25 実測）
             `INITIALIZE １０－生産実績レコードＬ１` のように、原文は
             コピー原文（XFDLIB）に書かれた**01 レコードの名前**で
             レコードまるごと動かす。コピー原文が手元に無いので、
             この綴りだけは定義体からも表定義からも起こせない。
           ■ 安全側にするための縛り
             ・**レコードを指す綴り**に限る（レコード／REC／FD で終わる）
             ・その接頭辞の 01 が**ちょうど1つ**のときだけ
             当てはまらなければ、従来どおり「知らない項目」で止める。
        """
        if not re.search(r'(レコード.{0,3}|REC|FD)$', na):
            return None
        for sep in ('-', '\uff0d'):
            if sep not in na:
                continue
            moto = na.split(sep, 1)[0]
            atari = [k for k in self.ryoiki
                     if k.split('-', 1)[0] == moto
                     or k.split('\uff0d', 1)[0] == moto]
            if len(atari) == 1:
                r = self.ryoiki[atari[0]]
                k = r.hyo.get(atari[0])
                if k is not None:
                    return r, k
            return None
        return None

    def V(self, na, kai=0, oya=None, kiri=None):
        r, k = self._hiku(na, oya)
        if k.kata is None:                     # 集団項目は生のまま
            v = Moji(r.nama(k, kai).decode('cp932', 'replace'))
        else:
            # 表の見出しは項目自身の名前（EDIT-STATUS OF 件名カナ など）
            v = r.toru(k.na, kai) if k.na in r.hyo else r.nama(k, kai)
            if isinstance(v, str):
                v = Moji(v)
            elif isinstance(v, Decimal) and not isinstance(v, Kazu):
                v = Kazu(v)          # 文字リテラルとも比べられるように
        if kiri is not None:
            s = v if isinstance(v, str) else str(v)
            a = int(kiri[0]) - 1
            n = None if kiri[1] is None else int(kiri[1])
            b = s.encode('cp932', 'replace')
            b = b[a:a + n] if n is not None else b[a:]
            return Moji(b.decode('cp932', 'replace'))
        return v

    def S(self, na, v, kai=0, oya=None, kiri=None, marume=False):
        r, k = self._hiku(na, oya)
        # ■ 印（SPACE／HIGH／LOW／ALL）は**先頭が \x00 の文字列**だけ（15-17行）。
        #   数や bytes と比べても必ず外れるので、文字列のときだけ見る。
        #   S は1本の帳票で565万回呼ばれるので、この3回の比較が効く
        #   （2026-12-23 実測。答えは変わらない＝外れる比較を省くだけ）。
        if isinstance(v, str) and v[:1] == '\x00':
            if v.startswith('\x00ALL'):
                moji = v[4:] or ' '
                v = (moji * (k.naga // max(1, len(moji.encode('cp932'))) + 1))
            elif v == SPACE:
                v = 0 if k.kata == '9' else ' ' * k.naga
            elif v == TAKAI:
                v = b'\xff' * k.naga
            elif v == HIKUI:
                v = b'\x00' * k.naga
        if marume and k.kata == '9' and not isinstance(v, (str, bytes)):
            q = Decimal(1).scaleb(-k.shou)
            v = D(v).quantize(q, rounding=ROUND_HALF_UP)
        if kiri is not None:
            moto = self.V(na, kai, oya)
            b = (moto if isinstance(moto, str) else str(moto)).encode('cp932', 'replace')
            a = int(kiri[0]) - 1
            n = k.naga - a if kiri[1] is None else int(kiri[1])
            atarashii = (str(v) if not isinstance(v, bytes) else v.decode('cp932', 'replace'))
            ab = atarashii.encode('cp932', 'replace')[:n].ljust(n, b' ')
            b = (b.ljust(k.naga, b' ')[:a] + ab + b.ljust(k.naga, b' ')[a + n:])
            r.nama_ireru(k, b, kai)
            return
        if k.kata is None:
            b = v if isinstance(v, bytes) else str(v).encode('cp932', 'replace')
            r.nama_ireru(k, b, kai)
            return
        r.ireru_k(k, v, kai)          # 名前で引き直さない（kioku.ireru_k）

    def J(self, na):
        """88レベル（条件名）。いまは写していないので止める。"""
        raise Mikansei('条件名 %s（88レベル）' % na, 0)

    def hamaru(self, na, v, oya=None):
        """その項目に値が収まるか（桁あふれしないか）。

           COBOL の `ON SIZE ERROR` は、計算結果が入れ先の桁に収まらないときだけ
           走る。収まるかどうかは**整数部の桁数**で決まる（小数は丸められる）。
        """
        _r, k = self._hiku(na, oya)
        if not k.keta:
            return True
        seisu = k.keta - (k.shou or 0)
        try:
            return abs(D(v)) < (D(10) ** seisu)
        except Exception:
            return True

    def hatsu(self, na, kai=None, oya=None):
        """INITIALIZE。英数は空白・数はゼロに戻す。

           kai を付けると**その回だけ**戻す（`INITIALIZE W020-NOTBL(2)` の形。
           表ぜんぶを戻してしまうと他の回を壊すので、回を指定する）。
           oya は修飾（`INITIALIZE AJKN-REC OF AJKNML1`）の OF のうしろ。
        """
        r, k = self._hiku(na, oya)
        if kai is None:
            hajime, naga = k.ichi, k.naga
        else:
            kk = kai if isinstance(kai, tuple) else (kai,)
            hajime = r._ichi(k, kk[0] if len(kk) == 1 else kk)
            naga = k.naga
        for kna, c in r.hyo.items():
            if c.ichi < hajime or c.ichi + c.naga > hajime + naga:
                continue
            if c.kata == '9':
                r.ireru(kna, 0)
            elif c.kata in ('X', 'N'):
                r.nama_ireru(c, b' ' * c.naga)

    def 未変換(self, kotoba, gyo):
        raise Mikansei(kotoba, gyo)

    def utsusu_corr(self, moto, saki):
        a = self.ryoiki.get(moto); b = self.ryoiki.get(saki)
        if not a or not b:
            raise Mikansei('MOVE CORRESPONDING %s %s' % (moto, saki), 0)
        for na in a.hyo:
            if na in b.hyo and a.hyo[na].kata:
                self.S(na, a.toru(na), oya=saki)

    # ── 段落・節を回す ──────────────────────────
    def _jun(self, setsu=None):
        for sna, dan in self.DANRAKU:
            if setsu is None or sna == setsu:
                for dna, me in dan:
                    yield sna, dna, me

    def _setsu(self, na):
        dan = [(dna, me) for sna, dna, me in self._jun(na)]
        i = 0
        while i < len(dan):
            # ■ 「もうやめて」の合図を見る（2026-12-19）
            #   試作画面は**別スレッド**でプログラムを動かし、時間切れなら
            #   待つのをやめる。ところがスレッドそのものは止まらないので、
            #   入力待ちで回り続けるものが**サーバに溜まり続ける**。
            #   ＳＱＬｉｔｅ の錠を持ったままになるので、あとから開いた
            #   別の工程まで「database is locked」や時間切れになっていた
            #   （405工程を続けて開くと、後ろのほうほど時間切れが増える
            #     ＝実測。1本ずつ開くと1〜2秒で終わるものが混じっていた）。
            #   Python のスレッドは外から止められないので、**ここで自分で
            #   見て抜ける**。段落の呼び出しごとに1回だけの比較なので
            #   速さへの影響は無い。
            if getattr(self, 'yamete', False):
                raise Yameta()
            dna, me = dan[i]
            if me is None:
                i += 1; continue
            try:
                getattr(self, me)()
            except _Tobu as e:
                saki = [k for k, (d2, _m) in enumerate(
                    [(d, m) for d, m in dan]) if d2 == e.saki]
                if saki:
                    i = saki[0]; continue
                # ■ 節の外への GO TO（2026-11-25）
                #   COBOL は節をまたいで GO TO でき、飛び先から**そのまま
                #   順に**続く。節の中しか探していなかったので6本が
                #   抜けていた。
                mina = [d for _s, d, _m in self._jun()]
                if e.saki in mina:
                    return self._zentai(mina.index(e.saki))
                # ■ 飛び先が**節の名前**のこともある（2026-11-26 実測）
                #   `AURIFL1-NEXTREAD-RTN SECTION.` の中から
                #   `GO TO AURIFL1-NEXTREAD-RTN`（自分の節の先頭へ戻る）と
                #   書く形。段落名だけ探していたので外へ抜けていた
                #   （B10222PP）。
                if e.saki == na:
                    i = 0; continue
                k = self._setsu_saki(e.saki)
                if k is not None:
                    return self._zentai(k)
                raise
            i += 1

    def _zentai(self, k):
        """節をまたいだ GO TO の飛び先から、原文の終わりまで順に動かす。"""
        zen = list(self._jun())
        na = [d for _s, d, _m in zen]
        i = k
        while i < len(zen):
            me = zen[i][2]
            if me is None:
                i += 1; continue
            try:
                getattr(self, me)()
            except _Tobu as e:
                if e.saki in na:
                    i = na.index(e.saki); continue
                k = self._setsu_saki(e.saki)
                if k is not None:
                    i = k; continue
                raise
            i += 1

    def _setsu_saki(self, saki):
        """飛び先が**節の名前**なら、その節の最初の段落の位置を返す。"""
        for k, (sna, _d, _m) in enumerate(self._jun()):
            if sna == saki:
                return k
        return None

    def _thru(self, kara, made):
        """PERFORM 〜 THRU 〜。

           ■ 飛び先は段落とは限らない（2026-11-25 実測）
             `PERFORM KOMK-RTN THRU KOMK-EXT` の KOMK-RTN は**節**で、
             KOMK-EXT はその節の中の段落。段落名だけで探していたため
             8本が「段落が無い」で止まっていた（コピー原文の不足ではない）。
             節の名前なら、その節の**最初の段落**を始まりに、
             **最後の段落**を終わりに読み替える。
        """
        zen = list(self._jun())
        na = [d for _s, d, _m in zen]
        setsu_a = {}
        setsu_b = {}
        for k, (sna, _d, _m) in enumerate(zen):
            setsu_a.setdefault(sna, k)
            setsu_b[sna] = k

        def _saki(x, owari=False):
            if x in na:
                return na.index(x)
            if x in setsu_a:
                return setsu_b[x] if owari else setsu_a[x]
            return None

        a, b = _saki(kara), _saki(made, True)
        if a is None or b is None:
            raise Mikansei('PERFORM %s THRU %s' % (kara, made), 0)
        i = a
        while i <= b:
            me = zen[i][2]
            if me is None:
                i += 1; continue
            try:
                getattr(self, me)()
            except _Tobu as e:
                if e.saki in na:
                    i = na.index(e.saki); continue
                raise
            i += 1

    # ── ファイル ────────────────────────────
    def hiraku(self, f, mode='I-O'):
        """OPEN。**FILE STATUS の項目へ状態を書く**（2026-11-24）。

           書き忘れていたため、原文の
             `IF AJBG-STSCD NOT = '00' … OPEN ERR … ABEND`
           が空文字と '00' を比べて必ず異常になり、**532本が ABEND**
           していた。OPEN は実際には成功している（`hiraku` は常に正常）。

           索引ファイルなのに表をつなげていない（表が無い）ときだけ
           '35'（ファイル無し）を返す。黙って成功にすると、無い表を
           読んだのか空の表を読んだのか分からなくなる。"""
        d = self.FAIRU.get(f, {})
        if d.get('kumi') == 'INDEXED' and d.get('kagi') and f not in self.f:
            st = NAIFAIRU
            self.hyo_nai.add(f)
        else:
            st = SEIJOU
        self.f_jotai[f] = st
        self._jotai_kaku(f, st)
        return st

    def tojiru(self, f):
        self.f_jotai[f] = SEIJOU
        self._jotai_kaku(f, SEIJOU)
        return SEIJOU

    def jotai(self, f):
        return self.f_jotai.get(f, SEIJOU)

    def _fname(self, na):
        """名前をファイル名に直す。

           COBOL は READ にはファイル名、WRITE／REWRITE には**レコード名**を
           書く（WRITE ACHK-ACHKFD）。レコード名は接頭辞（ACHK-）を持つので、
           その接頭辞のファイルへつなぐ。"""
        if na in self.FAIRU:
            return na
        if na in self.FD_REC:
            return self.FD_REC[na]
        # 区切りは ASCII の `-` と**全角ハイフン U+FF0D** のどちらもある。
        # 全角を見ていなかったので `WRITE 新営業－営業日報照会マスタ` の
        # 書き先が引けなかった（13本・2026-11-25）。
        # ここへ来るのは WRITE／READ／START など**レコードまるごと**の
        # 操作だけなので、接頭辞でファイルを決めてよい。
        for sep in ('-', '\uff0d'):
            if sep not in na:
                continue
            s = na.split(sep, 1)[0] + sep
            for f, d in self.FAIRU.items():
                for k in d.get('kagi', []):
                    if k.startswith(s):
                        return f
            break
        # 01 レコード名が FD と同じ綴りのこともある
        for f, d in self.FAIRU.items():
            if (d.get('ronri') or '').upper().startswith(na.upper()[:4]):
                return f
        # ■ 接頭辞の 01 がちょうど1つなら、そのファイルとみなす（2026-11-26）
        #   原文は `WRITE １３－部所出力順レコード` と**コピー原文に書かれた
        #   日本語の 01 名**で書く。コピー原文は手元に無く、定義体にも
        #   見出しが入っていないので、この綴りはどこからも起こせない
        #   （B30005PB・NOUJU09S）。
        #   _rec_sagasu（項目を引くとき）と同じ縛りで安全側にする。
        #     ・**レコードを指す綴り**に限る（レコード／REC／FD で終わる）
        #     ・その接頭辞の 01 が**ちょうど1つ**のときだけ
        if re.search(r'(レコード.{0,3}|REC|FD)$', na):
            for sep in ('-', '\uff0d'):
                if sep not in na:
                    continue
                moto = na.split(sep, 1)[0]
                atari = [k for k in self.ryoiki
                         if k.split('-', 1)[0] == moto
                         or k.split('\uff0d', 1)[0] == moto]
                if len(atari) == 1 and atari[0] in self.FD_REC:
                    return self.FD_REC[atari[0]]
                break
        return na

    @staticmethod
    def _kagi_hiraku(c, hyo, db):
        """鍵が集団項目なら、中の列へ開く（2026-11-24）。

           `RECORD KEY １０－年度区分 １０－組織コード` のように**集団項目**を
           鍵に書くことがある。組織コードは表に列が無い（部所コード＋係コード）
           ので、そのまま使うと `no such column: 組織コード` になった（15本）。
        """
        try:
            kata = {x[0]: x[1] for x in db.TABLES[hyo]['cols']}
        except Exception:
            return [(c, None)]
        if c in kata:
            return [(c, None)]
        # 決め打ちの表 → 無ければ**定義体の集団項目**（2026-11-26）
        bu = _GUN_JA_KAGI.get(c) or _fdef_gun(hyo, db).get(c)
        if not bu or not all(b in kata for b in bu):
            return [(c, None)]
        # 値を切り分けるので、**長さが一意に決まる列だけ**開く。
        #   文字  char(n)/nchar(n) … n 文字
        #   数字  numeric(d,0)     … d 桁（小数があるものは開かない）
        # ＣＣＡＬＭＬ１ の `RECORD KEY IS YMD`（年4＋月2＋日2）がこれ。
        # 数字は str で切ったあと int に戻す（列が数のままなので、
        # 文字で渡すと SQL が別物として扱い、黙って0件になる）。
        naga = []
        for b in bu:
            k2 = str(kata[b])
            mm = re.match(r'n?char\((\d+)\)', k2)
            if mm:
                naga.append((b, int(mm.group(1)), False))
                continue
            mm = re.match(r'(?:numeric|decimal)\((\d+),\s*0\)', k2)
            if mm:
                naga.append((b, int(mm.group(1)), True))
                continue
            return [(c, None)]         # 開かない（ここで止まって人が見る）
        return naga

    @staticmethod
    def _kagi_retsu(na, hyo, db):
        """RECORD KEY の項目名 → 表の列名（2026-11-24）。

           接頭辞を外す。区切りは ASCII の `-` と**全角ハイフン U+FF0D** の
           どちらもある（接頭辞が日本語だと全角）。
           外した名前が列に無ければ、**日本語の項目名から英名を引く**
             `ワ鑑－見積ナンバー` → `見積ナンバー` → `MITUNO`
           （表定義の cols は (列名, 型, 日本語項目名, PIC)）。

           ■ 後ろが連番のことがある（2026-12-19 実測）
             `RECORD KEY IS TORICD-1` のように、**項目名のうしろに連番**を
             付けた書き方がある（同じ名前が何度も出るのを避けるため）。
             前を落とす決まりだけだと `TORICD-1` → `1` になり
             `no such column: 1` で止まっていた（5工程）。
             うしろが数字だけのときは**そちらを落として**前を使う。
             `１０－組織コード` のような集団項目は、うしろが数字ではないので
             これまでどおり（`_kagi_hiraku` が中の列へ開く）。
        """
        import re as _re
        aru2 = set()
        try:
            aru2 = {c[0] for c in db.TABLES[hyo]['cols']}
        except Exception:
            pass
        m = _re.match(r'^(.+)[-\uff0d][0-9\uff10-\uff19]+$', na)
        if m and m.group(1) in aru2:
            return m.group(1)
        mo = na
        for sep in ('-', '\uff0d'):
            if sep in mo:
                mo = mo.split(sep, 1)[-1]
                break
        try:
            cols = db.TABLES[hyo]['cols']
        except Exception:
            return mo
        aru = {c[0] for c in cols}
        if mo in aru:
            return mo
        for c in cols:
            if len(c) > 2 and (c[2] or '').strip() == mo:
                return c[0]
        return mo

    def _kagi(self, f):
        """READ／START に渡す鍵の値。

           集団項目を鍵に書いた形（`RECORD KEY １０－組織コード`）では
           列が2つに開かれているので、**値も長さで切り分ける**。
           切り分けないと zip で片方が落ち、WHERE が1列ぶん緩くなって
           別のレコードを読む（黙って間違うので必ず切る）。
        """
        bu = self.f_kagi_bu.get(f)
        if not bu:
            d = self.FAIRU.get(f, {})
            return [self.V(k) for k in d.get('kagi', [])]
        atai = []
        for na, hira in bu:
            v = self.V(na)
            if len(hira) == 1:
                atai.append(v)
                continue
            keta = sum(x[1] for x in hira)
            if isinstance(v, str):
                mo = v
            else:
                # 数をまとめて入れた集団項目（`MOVE WK-DATE TO YMD`）は
                # **桁いっぱいまで0で埋めて**から切る。20261126 → 2026/11/26
                mo = str(v).split('.')[0].rjust(keta, '0')
            i = 0
            for x in hira:
                n = x[1]
                kire = mo[i:i+n]
                if len(x) > 2 and x[2]:
                    try:
                        kire = int(kire or 0)
                    except ValueError:
                        pass
                atai.append(kire)
                i += n
        return atai

    def f_yomu(self, f, *soe):
        f = self._fname(f)
        fa = self.f.get(f)
        if fa is None:
            st = self._machi_yomu(f)
            if st is not None:
                # ■ ＦＩＬＥ ＳＴＡＴＵＳ を書いてから返す（2026-11-26 実測）
                #   表を持たないファイル（ＶＬＤ・作業ファイル）の READ は
                #   ここで返っていたが、**状態を書いていなかった**ので
                #   原文の `EVALUATE U10-STATUS` がどちらにも当たらず、
                #   `PERFORM UNTIL … END-FLG = "1"` が終わらなかった
                #   （B10200PP。ＳＱＬを1本も出さずに回り続けていた）。
                #   `hiraku`／`tojiru` で同じ抜けを直したのと同じ形。
                self.f_jotai[f] = st
                self._jotai_kaku(f, st)
                return st
            raise Mikansei('READ %s（表が無い）' % f, 0)
        # ■ ACCESS MODE IS SEQUENTIAL の索引ファイルも順読み（2026-11-25）
        #   `READ 営業日報マスタ AT END …` は順読みで、終わりなら "10"。
        #   乱読みにしていたため「該当なし(23)」が返り、AT END が働かず
        #   `GO TO 主処理０１０` で回り続けていた（9本が時間切れ）。
        mode = (self.FAIRU.get(f) or {}).get('mode')
        if 'NEXT' in soe or fa.jun or mode == 'SEQUENTIAL':
            st = fa.tsugi()
        else:
            st = fa.yomu(*self._kagi(f))
        self.f_jotai[f] = st
        if st == SEIJOU:
            self._rec_ireru(f, fa)
        self._jotai_kaku(f, st)
        return st

    def _machi_yomu(self, f):
        """表を持たないファイル（VLD・作業ファイル）の READ。

           ■ なぜ要るか（2026-11-24 実測）
             `FD 更新ＶＬＤ１. COPY A1VLD001.`（ASP の「非蓄積型論理宛先」）
             のように、**表ではなくプログラム間の受け渡し**に使うファイルが
             ある。READ を「表が無い」で止めていたため59本が止まっていた。
           ■ どうするか
             同じ走りの中で WRITE されたものを順に返す。
             空なら COBOL の決まりどおり AT END（"10"）。
             **索引ファイルなのに表が無い場合は、ここへ来ない**（本当の
             取りこぼしなので、従来どおり止めて人に見せる）。
        """
        d = self.FAIRU.get(f)
        if d is None or d.get('kumi') == 'INDEXED':
            return None
        nami = self.machi.get(f) or []
        if not nami:
            # ★画面の入力待ちは、そう言って止める（2026-12-25）
            #   いちど書いたファイル（＝画面）をもう一度読むのに待ち行列が
            #   空なのは、現行なら**人が打つのを待っている**ところ。
            #   試作では打つ人がいないので ＡＴ ＥＮＤ を返していたが、
            #   原文がそれを「もう一度出し直す」と受け取って同じところを
            #   回り、**60秒の打ち切り**になる工程があった
            #   （`IF X = SPACES` を直した 2026-12-25 に 24工程中4本で発生。
            #     直す前はこの枝へ入らなかったので表に出ていなかった）。
            #   打ち切りを待つより「入力待ちです」と出すほうが早くて正しい。
            #   `gamen_machi_tome` は `/ugokasu/`（試しに動かす）だけで立てる。
            #   ＣＬ・帳票の通し実行では従来どおり ＡＴ ＥＮＤ を返す。
            if getattr(self, 'gamen_machi_tome', False):
                # 書いたファイル（＝画面）なら、その場で入力待ちとして止める。
                #   まだ1枚も書いていない場合も、**空読みが続いたら**止める
                #   （A10010PO → A10040PO の GRPA01-START は
                #     「画面入力Ｒ → 鍵が無い → 出し直し」を1枚も書かずに
                #     回るため、枚数では止まらない）。
                self._kara_yomi = getattr(self, '_kara_yomi', 0) + 1
                if self.kaita.get(f) or self._kara_yomi >= 20:
                    raise GamenDeta()
            self.f_jotai[f] = OWARI
            self._jotai_kaku(f, OWARI)
            return OWARI
        moto, nama = nami.pop(0)
        ire = getattr(self, 'gamen_ire', None)
        r = self.ryoiki.get(moto)
        if r is not None and nama:
            n = min(len(r.b), len(nama))
            r.b[:n] = nama[:n]
        if ire:
            # ★画面へ打った値を**名前で**入れる（2026-12-25）
            #   ■ `r is not None` を条件にしてはいけない（2026-12-31 実測）
            #     入れるのは `self.S(名前, 値)` なので、読み返すレコードの
            #     置き場（`ryoiki[moto]`）が引けるかどうかとは関係がない。
            #     ところが `if ire and r is not None:` と書いていたため、
            #     置き場が引けない画面では**値を入れず・鍵も立てず・
            #     止める合図も立てない**まま素通りし、
            #         画面を出す → 読む（空のまま）→ 「未入力です」→ 出し直す
            #     を**延々と回って打ち切り**になっていた。
            #     Ｄ２００１０ＰＯ（工程62 作業指示入力）で 15秒に 27,774周。
            #     茂泉様のご指摘「演算は複雑でもループも多くない」のとおり、
            #     プログラムではなく**こちら側の不具合**だった。
            #     打ち切りになっていた7工程は、ここが効いていなかった分。
            #   現行は「画面を出す → 人が打つ → 読む」。試作では打つ人が
            #   いないので、書いたものがそのまま読み返され、**いつも空の
            #   初期画面**しか見られなかった。
            #   位置（定義体の ichi）でバイトを置き換えてはいけない。
            #   変換したレコードは `cob2py.data.gamen_ko` が
            #   「制御部5バイト＋データ」を詰めて並べ直すので、定義体の
            #   位置とは別物で、**別の項目に入る**（実測）。
            for yobi, atai in (ire.get('ire') or []):
                for nm in yobi:
                    try:
                        self.S(nm, atai)
                        break
                    except Exception:
                        continue
            # 打たなかった入力欄は**空白**にする。現行の端末は触っていない欄を
            #   ＬＯＷ－ＶＡＬＵＥ で返し、プログラムが
            #       IF 〜 = LOW-VALUE  MOVE SPACES TO 〜
            #   と直してから判定する。その比較が試作では当たらないため、
            #   ここで同じ形に揃える（意味は変えていない）。
            for yobi in (ire.get('kara') or []):
                for nm in yobi:
                    try:
                        self.S(nm, SPACE)
                        break
                    except Exception:
                        continue
            # ■ **何回か続けて答える**（2026-12-31 実測）
            #   以前は1回だけ入れて、次の画面で止めていた。ところが
            #   現行の照会画面は**２回以上ＥＮＴＥＲを押して進む**ものが
            #   ある。工程123 項目指定実行予算額照会 は
            #       製番を入れる → ＥＮＴＥＲ（件名・営業が出る）
            #       → 項目の範囲を入れる → ＥＮＴＥＲ（ここで原価を集計）
            #   で、1回しか答えないと「検索項目を入力して下さい」のまま
            #   原価の欄が空だった。
            #   そこで**同じ条件で `gamen_kai` 回まで答える**。
            #   回り続けるものも回数で必ず止まる（既定3回）。
            self.gamen_kai = getattr(self, 'gamen_kai', 3) - 1
            if self.gamen_kai <= 0:
                self.gamen_ire = None   # これで打ち止め
            # 押された鍵（SELECTED FUNCTION IS G-ATT）を「実行」にする。
            #   現行は読んだあと `IF G-ATT = ENTR` で分かれる作りが160本。
            #   空のままだと**いつも出し直しの道**へ行き、値が使われない。
            att = getattr(self, 'gamen_att', None)
            if att:
                try:
                    self.S(att[0], att[1])
                except Exception:
                    pass
            # 値が読まれたので、**次に画面が書かれたところで止める**。
            #   枚数で止めると、読む前に何枚書くかがプログラムごとに違う
            #   （ＳＥＩＢＡＮ１Ｓ は2枚書いてから ＲＥＡＤ する）ので、
            #   2枚目で止めると**読む前に止まって**値が使われない。
            if self.gamen_ire is None:
                self.gamen_tome = sum(len(v) for v in self.kaita.values()) + 1
        self.f_jotai[f] = SEIJOU
        self._jotai_kaku(f, SEIJOU)
        return SEIJOU

    def f_hajime(self, f, *soe):
        f = self._fname(f)
        fa = self.f.get(f)
        if fa is None:
            d = self.FAIRU.get(f)
            if d is not None and d.get('kumi') != 'INDEXED':
                self.f_jotai[f] = SEIJOU
                self._jotai_kaku(f, SEIJOU)
                return SEIJOU
            raise Mikansei('START %s（表が無い）' % f, 0)
        ijou = any(s in ('>=', '>') for s in soe) or not soe
        st = fa.hajime(*self._kagi(f), ijou=ijou)
        self.f_jotai[f] = st
        self._jotai_kaku(f, st)
        return st

    def _from_utsusu(self, rec_na, from_na):
        """ＷＲＩＴＥ レコード ＦＲＯＭ 領域 の **ＦＲＯＭ** を写す。

           ■ 写せていなかった（2026-11-30 実測）
             現行の帳票は
                 WRITE  D20130P1  FROM  DT-010  AFTER  2.
             のように、**組み立てた行（ＤＴ－０１０）をレコードへ写してから**
             書く。ところが f_kaku は書き先のレコード（Ｄ２０１３０Ｐ１）の
             中身をそのまま出していたため、**印刷した行が全部空**だった。
             生産実績明細表で 800,560 行すべてが空白で出て気づいた。
             ＷＲＩＴＥ … ＦＲＯＭ は ＣＯＢＯＬ では
                 MOVE 領域 TO レコード ＋ ＷＲＩＴＥ レコード
             と同じ。集団項目の ＭＯＶＥ なので**左詰めのバイト写し・
             余りは空白**。ここでもそのとおりにする。
             原文 44本・363箇所が該当（帳票が中心）。
        """
        r = self.ryoiki.get(rec_na)
        a = self.ryoiki.get(from_na)
        if r is None or a is None or r is a:
            return
        n = min(len(r.b), len(a.b))
        r.b[:n] = a.b[:n]
        if len(r.b) > n:
            r.b[n:] = b' ' * (len(r.b) - n)

    def f_kaku(self, f, *soe, **kw):
        moto = f
        if soe and isinstance(soe[0], str):
            self._from_utsusu(moto, soe[0])
        f = self._fname(f)
        fa = self.f.get(f)
        if fa is None:
            d = self.FAIRU.get(f) or self.FAIRU.get(moto)
            if d is not None and d.get('kumi') != 'INDEXED':
                # メッセージ列・帳票など。中身を取っておく
                r = self.ryoiki.get(moto)
                nama = bytes(r.b) if r is not None else b''
                self.kaita.setdefault(f, []).append(nama)
                # 読み返せるように、待ち行列にも積む（下の f_yomu 参照）
                self.machi.setdefault(f, []).append((moto, nama))
                self.f_jotai[f] = SEIJOU
                self._jotai_kaku(f, SEIJOU)
                tome = getattr(self, 'gamen_tome', 0)
                if tome and sum(len(v) for v in self.kaita.values()) >= tome:
                    raise GamenDeta()
                return SEIJOU
            raise Mikansei('WRITE %s（表が無い）' % f, 0)
        st = fa.kaku(self._rec_toru(f))
        self.f_jotai[f] = st
        self._jotai_kaku(f, st)
        return st

    def f_kakinaosu(self, f, *soe):
        f = self._fname(f)
        fa = self.f.get(f)
        if fa is None:
            raise Mikansei('REWRITE %s（表が無い）' % f, 0)
        st = fa.kakinaosu(self._rec_toru(f))
        self.f_jotai[f] = st
        self._jotai_kaku(f, st)
        return st

    def f_kesu(self, f, *soe):
        f = self._fname(f)
        fa = self.f.get(f)
        if fa is None:
            raise Mikansei('DELETE %s（表が無い）' % f, 0)
        st = fa.kesu(*self._kagi(f))
        self.f_jotai[f] = st
        self._jotai_kaku(f, st)
        return st

    def _jotai_kaku(self, f, st):
        na = self.FAIRU.get(f, {}).get('jotai')
        if na and na in self.hyo:
            self.S(na, st)

    def _settou(self, f):
        """そのファイルの項目につく接頭辞（AJBG- や 新営業－ など）。

           区切りは ASCII の `-` と**全角ハイフン U+FF0D** のどちらもある。
           全角を見ていなかったので、日本語の接頭辞のファイルでは
           読んだレコードを項目へ配れず、書くときは列が0個の
           INSERT になって `near ")": syntax error` が出た（2026-11-25）。
        """
        d = self.FAIRU.get(f, {})
        for k in d.get('kagi', []):
            for sep in ('-', '\uff0d'):
                if sep in k:
                    # 記憶域には**英名＋ASCIIの `-`** で入っている
                    # （JOINING 新営業 → 新営業-SYOCD）。原文の鍵は
                    # 全角ハイフンで書かれるので、ここで ASCII に直す。
                    return k.split(sep, 1)[0] + '-'
        return None

    def _hyo_settou(self, s):
        """接頭辞 s で始まる、型のある項目を返す。**一度作って覚える**。

           ■ なぜ覚えるか（2026-12-22 実測）
             レコードを1件読むたびに `self.hyo` を頭から走査していた。
             ＴＥＭＯＰＲＡＳ（工程24）では項目が約4,500、読むレコードが
             82,285件なので `startswith` が **3億7千万回**呼ばれ、
             これだけで帳票1本が50秒かかっていた。
             `self.hyo` は `__init__` で作ったきり**変わらない**ので、
             接頭辞ごとに一度だけ絞って覚えておけばよい。
             並びは辞書の順のままなので、**結果は1件も変わらない**。
        """
        oboe = getattr(self, '_hyo_settou_oboe', None)
        if oboe is None:
            oboe = self._hyo_settou_oboe = {}
        v = oboe.get(s)
        if v is None:
            v = oboe[s] = [(na, r, k, na[len(s):])
                           for na, (r, k) in self.hyo.items()
                           if k.kata and na.startswith(s)]
        return v

    def _rec_ireru(self, f, fa):
        """読んだレコードを、COBOL の項目へ移す。

           繰返し項目は表では BASE_1 BASE_2 … と横に展開されているので、
           回ごとに入れ直す（入れ忘れると見積総額が 0 のままになった）。"""
        s = self._settou(f)
        if not s:
            # ■ 接頭辞の無いファイルは**何も写していなかった**（2026-11-30 実測）
            #   `FD D20120S1. COPY D20120S1 OF XFDLIB.`（JOINING なし）だと
            #   項目に接頭辞が付かないので、ここで戻ってしまい
            #   **読んだ中身が記憶域に入らなかった**。
            #   ＲＥＡＤ は成功（状態00）するのに項目は空白のまま＝
            #   帳票の明細が全行同じ中身で出ていた原因（Ｄ２０１３５ＰＰ）。
            #   書き込み側は `_rec_toru_01` で既に直してあったが、
            #   **読み取り側が残っていた**。同じやり方で写す。
            #   索引ファイルも同じように写す。一度「順ファイルだけ」に
            #   絞ったが、それは誤りだった。そのとき抽出が 34,939件→0件
            #   になったのは、**ＣＬからの日付がまだ届いていなかった**ため
            #   （届いていない＝範囲が 000000〜999999 のときは、中身が
            #     空のほうが「全部通る」ので件数が多く見えていただけ）。
            #   日付が届くようにしたうえで、本来のとおり全ファイルを写す。
            self._rec_ireru_01(f, fa)
            return
        # ■ ここは**いちばん回る所**（2026-12-23 実測）
        #   職場別組立実績一覧表（工程77）では 1件読むたびに44項目を入れ直し、
        #   S が565万回呼ばれていた。S は MOVE 全般の受け口なので
        #   印（SPACE／HIGH／LOW／ALL）・丸め・部分参照（kiri）も見るが、
        #   **ここへ来る値はファイルから読んだ中身だけ**で、そのどれにも
        #   当たらない。しかも _hyo_settou が (r, k) を既に持っているので、
        #   S を通さず記憶域へ直接入れられる（S の最後の1行と同じ）。
        #   印の形をした文字列が万一入っていたら S に任せる＝結果は変わらない。
        #   ★さらに、**割り当てを1回だけ決めて覚える**（2026-12-31）
        #     接頭辞を調べ直し、繰返しの列名（`BASE_1` `BASE__1`）を組み直す
        #     のは**レコードが変わっても同じ**。工程317 山積データの作成
        #     （ＴＥＮＳＯ１ＣＦ）を測ると、20秒のうち **13.0秒がここ**
        #     （46,535件ぶん）だった。形は覚えて、値だけ入れる。
        #     入れるのも `ireru_k`（名前で引き直さない）にする。
        tebiki = self._ireru_tebiki2.get(f) \
            if hasattr(self, '_ireru_tebiki2') else None
        if tebiki is None:
            tebiki = []
            for na, r, k, retsu in self._hyo_settou(s):
                if k.occurs:
                    for i in range(k.occurs):
                        c = self._retsu_na(retsu, i + 1, fa.rec)
                        if c:
                            tebiki.append((na, r, k, c, i))
                elif retsu in fa.rec:
                    tebiki.append((na, r, k, retsu, 0))
            if not hasattr(self, '_ireru_tebiki2'):
                self._ireru_tebiki2 = {}
            self._ireru_tebiki2[f] = tebiki
        rec = fa.rec
        for na, r, k, c, i in tebiki:
            try:
                v = rec[c]
                if isinstance(v, str) and v[:1] == '\x00':
                    self.S(na, v, kai=i)      # 印（SPACE 等）は S に任せる
                else:
                    r.ireru_k(k, v, i)
            except Exception:
                pass

    def _rec_ireru_01(self, f, fa):
        """接頭辞の無いファイルの読み取りを、**その 01 レコードへ**写す。

           `_rec_toru_01`（書き込み側）と同じ見つけ方をする。
           01 レコードにはファイル名の別名が入っているので、それで
           レコードを特定し、**型のある項目で、列に同じ名前があるもの**
           だけを入れる。接頭辞つきの項目名（`１３-SOSICD`）は
           接頭辞を外した形でも試す。
        """
        if fa is None:
            return
        # ■ 割り当てを**1回だけ**決めて覚える（2026-12-31 実測で直した）
        #   ここは「読んだ1件を項目へ配る」ところで、**レコードごとに
        #   毎回** 記憶域を総なめし、項目名を `-`／全角ハイフンで切り直し、
        #   繰返しの列名を組み直していた。**どれもレコードが変わっても
        #   同じ**（形の話であって値の話ではない）。
        #   工程90 未工程一覧表（ＫＵＭＩＫＦ４Ｏ）を測ると、20秒のうち
        #   **14.5秒がここ**（受注項目を 29,168件 読んだぶん）だった。
        #   形は1回決めて覚え、2件目からは覚えた並びに値を入れるだけにする。
        tebiki = self._ireru_tebiki.get(f) if hasattr(self, '_ireru_tebiki') \
            else None
        if tebiki is None:
            tebiki = []
            for rna, r in self.ryoiki.items():
                if f not in r.hyo:
                    continue
                for na, k in r.hyo.items():
                    if not k.kata:
                        continue
                    kouho = [na]
                    for sep in ('-', '\uff0d'):
                        if sep in na:
                            kouho.append(na.split(sep, 1)[1])
                            break
                    for retsu in kouho:
                        if k.occurs:
                            for i in range(k.occurs):
                                c = self._retsu_na(retsu, i + 1, fa.rec)
                                if c:
                                    tebiki.append((na, rna, c, i))
                        elif retsu in fa.rec:
                            tebiki.append((na, rna, retsu, None))
                            break
                break                      # 最初に見つかった記憶域だけ
            if not hasattr(self, '_ireru_tebiki'):
                self._ireru_tebiki = {}
            self._ireru_tebiki[f] = tebiki
        rec = fa.rec
        for na, rna, c, kai in tebiki:
            try:
                if kai is None:
                    self.S(na, rec[c], oya=rna)
                else:
                    self.S(na, rec[c], kai=kai, oya=rna)
            except Exception:
                pass
        return

    @staticmethod
    def _retsu_na(moto, n, rec):
        """繰返しの n 回目にあたる列名。英名を _ で6文字に詰めて _n。"""
        for c in ('%s_%d' % (moto, n), '%s_%d' % (moto.ljust(6, '_'), n)):
            if c in rec:
                return c
        return None

    def _rec_toru_01(self, f):
        """接頭辞の無いファイルの書き先を、**その 01 レコードから**集める。

           ■ なぜ要るか（2026-11-26 実測）
             `FD C10020S1. COPY C10020S1 OF XFDLIB.`（JOINING なし）だと
             項目に接頭辞が付かないので、接頭辞で集める従来のやり方では
             **1列も集まらず** `INSERT INTO C10020S1 () VALUES ()` になり
             「near ")": syntax error」で止まっていた（C10020PB）。
             以前は表が無く別の道を通っていたので表に出なかった。
           ■ どう集めるか
             01 レコードには**ファイル名の別名**が入っている（kumitate の
             `_rec_betsumei` が必ず足す）。それでレコードを特定し、
             その中の**型のある項目で、かつその表の列にあるもの**だけ採る。
             値は `oya=` でレコード名を指定して引く。同じ名前の列
             （SEIBAN など）が他のファイルにもあるので、指定しないと
             別のレコードの値を書いてしまう。
        """
        fa = self.f.get(f)
        aru = None
        if fa is not None and getattr(fa, 'db', None) is not None:
            try:
                aru = {c[0] for c in fa.db.TABLES[fa.hyo]['cols']}
            except Exception:
                aru = None
        for rna, r in self.ryoiki.items():
            if f not in r.hyo:
                continue
            d = {}
            for na, k in r.hyo.items():
                if not k.kata:
                    continue
                # 項目名には接頭辞が付いていることがある（`１３-SOSICD`）。
                # 列名はそのままなので、**接頭辞を外した形も試す**。
                kouho = [na]
                for sep in ('-', '\uff0d'):
                    if sep in na:
                        kouho.append(na.split(sep, 1)[1])
                        break
                for retsu in kouho:
                    if k.occurs:
                        tsuketa = False
                        for i in range(k.occurs):
                            for nm in ('%s_%d' % (retsu.ljust(6, '_')
                                                  if len(retsu) < 6 else retsu,
                                                  i + 1),
                                       '%s_%d' % (retsu, i + 1)):
                                if aru is None or nm in aru:
                                    d[nm] = self.V(na, kai=i, oya=rna)
                                    tsuketa = True
                        if tsuketa:
                            break
                    elif aru is None or retsu in aru:
                        d[retsu] = self.V(na, oya=rna)
                        break
            d.pop('STSCD', None)
            if d:
                return d
        return {}

    def _rec_toru(self, f):
        """レコードの項目を {列名: 値} にする。

           接頭辞（JOINING … AS PREFIX）が同じ項目を集めるが、**その表の列に
           あるものだけ**を採る（2026-11-24）。接頭辞は作業領域の項目にも
           付いていることがあり（`W020-STACD` は AWKKFP の列ではなく
           FILE STATUS の項目）、混ぜると INSERT が落ちる。
        """
        s = self._settou(f)
        d = {}
        if not s:
            # 接頭辞（JOINING）の無いファイルは、**その 01 レコードから**集める。
            return self._rec_toru_01(f)
        fa = self.f.get(f)
        aru = None
        if fa is not None and getattr(fa, 'db', None) is not None:
            try:
                aru = {c[0] for c in fa.db.TABLES[fa.hyo]['cols']}
            except Exception:
                aru = None
        for na, r, k, retsu in self._hyo_settou(s):
            if k.occurs:
                for i in range(k.occurs):
                    for nm in ('%s_%d' % (retsu.ljust(6, '_')
                                          if len(retsu) < 6 else retsu, i + 1),
                               '%s_%d' % (retsu, i + 1)):
                        if aru is None or nm in aru:
                            d[nm] = self.V(na, kai=i)
            elif aru is None or retsu in aru:
                d[retsu] = self.V(na)
        d.pop('STSCD', None)
        return d

    # ── そのほか ────────────────────────────
    def hyouji(self, mono, saki='DSP'):
        print('[%s] %s' % (saki, ' '.join(str(x) for x in mono)))

    def uketoru(self, moto):
        k = self._kyou or datetime.datetime.now()
        if moto == 'DATE':
            return '%02d%02d%02d' % (k.year % 100, k.month, k.day)
        if moto == 'TIME':
            return '%02d%02d%02d' % (k.hour, k.minute, k.second)
        if moto == 'DAY':
            return '%02d%03d' % (k.year % 100, k.timetuple().tm_yday)
        return ''

    # ASP が用意している呼び出し。中身は運用側の仕組みなので、
    # ここでは「呼ばれたことを覚える」だけにする（結果に影響しない）。
    ASP = {
        'XMROTSTR': 'トランザクション開始',
        'XMROTEND': 'トランザクション終了',
        'XMROTCNL': 'トランザクション取消',
        'XMSNDMSG': 'メッセージ送信',
        'XMRCVMSG': 'メッセージ受信',
    }

    # 呼んだ先のプログラム（原文を写したもの）の覚え
    _YONDA_CLS = {}
    _FUKASA = 0

    _PGMID = None

    @staticmethod
    def _pgmid_hiku(na):
        """ＰＲＯＧＲＡＭ-ＩＤ → 原文のファイル。無ければ None。

           857本を1回だけ走査して索引を作る（2回目からは覚えている）。
        """
        if Pgm._PGMID is None:
            import os, pathlib as _p, re as _re
            Pgm._PGMID = {}
            ne = _p.Path(__file__).resolve().parent.parent.parent.parent
            moto = None
            if os.environ.get('FTSCIM_SRC'):
                moto = _p.Path(os.environ['FTSCIM_SRC'])
            for m in (moto, ne / 'cim' / 'utf8', ne.parent / 'cim' / 'utf8'):
                if m and m.exists():
                    moto = m
                    break
            if moto and moto.exists():
                for x in sorted(moto.glob('*.COB')):
                    try:
                        s = x.read_text(encoding='utf-8', errors='replace')
                    except Exception:
                        continue
                    mm = _re.search(r'PROGRAM-ID[.\s]+([A-Z0-9#@$-]+)', s, _re.I)
                    if mm:
                        Pgm._PGMID.setdefault(mm.group(1).upper(), x)
        return Pgm._PGMID.get(str(na).strip().upper())

    @staticmethod
    def _yobu_kumu(na):
        """CALL の相手の原文を写して、クラスを返す。無ければ None。

           原文は FTSCIM_SRC（既定は cim/utf8）から探す。
           一度写したら覚えておく（同じプログラムを何度も写さない）。
        """
        if na in Pgm._YONDA_CLS:
            return Pgm._YONDA_CLS[na]
        import os, pathlib as _p, types as _t
        moto = _p.Path(os.environ.get('FTSCIM_SRC', '')) if os.environ.get(
            'FTSCIM_SRC') else None
        kouho = []
        if moto:
            kouho.append(moto / ('%s.COB' % na))
        ne = _p.Path(__file__).resolve().parent.parent.parent.parent
        kouho += [ne / 'cim' / 'utf8' / ('%s.COB' % na),
                  ne.parent / 'cim' / 'utf8' / ('%s.COB' % na)]
        f = next((x for x in kouho if x.exists()), None)
        if f is None:
            # ■ ファイル名と ＰＲＯＧＲＡＭ-ＩＤ が違う（2026-11-27 実測）
            #   `BANKIN1S.COB` の中身は `PROGRAM-ID. BANKIN1O.`。
            #   ＣＬ も ＣＯＢＯＬ も **ＰＲＯＧＲＡＭ-ＩＤ** で呼ぶので、
            #   ファイル名で探すと見つからない。857本中**192本**が該当。
            #   ＡＳＰ の決まり（原文の名前と呼び名が別）。
            f = Pgm._pgmid_hiku(na)
        if f is None:
            Pgm._YONDA_CLS[na] = None
            return None
        try:
            # 写し取りの道具（cob2py）の置き場を、呼ぶ側に頼らず自分で通す
            #   ★見つかった**最初の1つだけ**を通す（2026-12-20）
            #     `sys.path.insert(0, …)` を続けると**あとから入れたほうが
            #     先に来る**ので、1つ上に古い写しがあるとそちらが使われる。
            #     jikkou.py では直したのに、ここ（ＣＬ から呼ぶ道）に
            #     同じ誤りが残っていて、**ＣＬ経由だけ古い変換器**で
            #     動いていた（帳票の見出しの直しが効かなかった）。
            import sys as _sys
            for _b in (ne / 'bin', ne.parent / 'bin',
                       ne / 'fts-cim-repo' / 'bin',
                       ne.parent / 'fts-cim-repo' / 'bin'):
                if _b.exists() and (_b / 'cob2py').exists():
                    if str(_b) not in _sys.path:
                        _sys.path.insert(0, str(_b))
                    break
            from cob2py import kumitate
            honbun, _d = kumitate.kumu(str(f))
            m = _t.ModuleType(na)
            exec(compile(honbun, na, 'exec'), m.__dict__)
            cls = next(v for k, v in m.__dict__.items()
                       if isinstance(v, type)
                       and getattr(v, 'KIOKU', None) is not None and k != 'Pgm')
        except Exception:
            cls = None
        Pgm._YONDA_CLS[na] = cls
        return cls

    def _iriguchi_yobu(self):
        """原文の先頭の節（段落だけなら本文の節）を動かす。"""
        from cob2py.tetsuzuki import na_py
        for sna, dan in self.DANRAKU:
            if sna.startswith('__'):
                for dna, dme in dan:
                    if not dna.startswith('__') and dme:
                        return self._setsu(sna)
                continue
            me = na_py(sna)
            if hasattr(self, me):
                return getattr(self, me)()
        return None

    def _hiki_utsusu(self, saki, hiki, uke):
        """引数を**生バイトのまま**写す（COBOL は参照渡し）。"""
        for a, b in zip(hiki, uke):
            try:
                r1, k1 = self._hiku(a)
                r2, k2 = saki._hiku(b)
            except Exception:
                continue
            n = min(k1.naga, k2.naga)
            r2.b[k2.ichi:k2.ichi + n] = r1.b[k1.ichi:k1.ichi + n]

    # ── ＥＸＴＥＲＮＡＬ のファイルを、呼ぶ側と分け合う ──────────
    #   ＥＸＴＥＲＮＡＬ は「呼ぶ側と呼ばれる側で**同じファイルを共有する**」
    #   書き方（原文47本・うち5本は画面ファイル）。試作では親子それぞれが
    #   自分の控えを持つので、**子が書いた画面が親に残らない**。
    #   工程1 見積登録（Ａ１００１０ＰＯ）は子が画面を書くため、親から見ると
    #   「1枚も書いていない」ことになり、止める合図が立たずに
    #   47,730回 回って打ち切りになっていた（2026-12-31 実測）。
    _GAMEN_INKO = ('gamen_tome', 'gamen_ire', 'gamen_att',
                   'gamen_machi_tome', 'gamen_kai')

    def _external_na(self, ko):
        """子のファイルのうち、ＥＸＴＥＲＮＡＬ と書いてあるものの名前。"""
        return [fn for fn, d in (getattr(ko, 'FAIRU', {}) or {}).items()
                if isinstance(d, dict) and d.get('external')]

    def _external_wakeru(self, ko):
        """呼ぶ前に、共有するものを子へ渡す。"""
        for fn in self._external_na(ko):
            # **同じ list を持たせる**ので、子が append すると親にも残る
            ko.kaita[fn] = self.kaita.setdefault(fn, [])
            ko.machi[fn] = self.machi.setdefault(fn, [])
            if self.f.get(fn) is not None:
                ko.f[fn] = self.f[fn]
        # 試作の合図（何枚で止める・打った値・押された鍵）も渡す
        for a in self._GAMEN_INKO:
            if hasattr(self, a):
                setattr(ko, a, getattr(self, a))

    def _external_modosu(self, ko):
        """戻ってきたら、子で変わった合図を引き取る。"""
        for a in self._GAMEN_INKO:
            if hasattr(ko, a):
                setattr(self, a, getattr(ko, a))

    def yobu(self, na, hiki):
        na = str(na).strip().upper()
        if na in self.ASP:
            self.yonda = getattr(self, 'yonda', [])
            self.yonda.append(na)
            return
        hoka = getattr(self, 'HOKA', None)
        if hoka and na in hoka:
            return hoka[na](self, hiki)
        # ■ 原文のあるプログラムは、その場で動かす（2026-11-25）
        #   COBOL の CALL 〜 USING は**参照渡し**なので、呼ぶ前に引数を
        #   相手の受取項目へ生バイトで写し、終わったら書き戻す。
        if Pgm._FUKASA >= 8:
            raise Mikansei('CALL %s（呼び出しが深すぎます）' % na, 0)
        cls = Pgm._yobu_kumu(na)
        if cls is None:
            raise Mikansei('CALL %s' % na, 0)
        ko = cls(con=self.con, db=self.db, sousa=self.sousa, kyou=self._kyou)
        self._external_wakeru(ko)
        uke = list(getattr(ko, 'UKETORI', []) or [])
        self._hiki_utsusu(ko, hiki, uke)
        Pgm._FUKASA += 1
        try:
            ko._iriguchi_yobu()
        except (ExitProgram, StopRun):
            pass
        finally:
            Pgm._FUKASA -= 1
        ko._hiki_utsusu(self, uke, hiki)      # 戻す
        self._external_modosu(ko)
        return
