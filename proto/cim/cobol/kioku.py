# -*- coding: utf-8 -*-
"""COBOL の記憶域（01 のレコード）を、そのとおりに持つ。

  ■ なぜバイトで持つか
    REDEFINES（同じ場所を別の名前で見る）と、集団項目への MOVE を
    現行どおりにするには、項目を「バイトの並びの上の位置と長さ」として
    持つしかない。桁あふれの切れかたまで合わせるため。
      例 A10040PO の PGM-STATUS 9(004) を PGM-STS X(004) が REDEFINES する。
         数として入れて文字として取り出す、という使われ方をしている。

  ■ 文字の入れかた（COBOL の MOVE）
      英数（X）… 左詰め・右は空白で埋める・はみ出したら右を切る
      全角（N）… 同じ。ただし1文字2バイト
      数  （9）… 右詰め・左は0で埋める・はみ出したら左を切る
    小数は**小数点を持たない**。桁で表す（9(3)V9(1) の 12.3 は "0123"）。

  ■ 数の入りかた
      表示形（既定）… ゾーン10進。1桁1バイト
      COMP-3         … パック10進 (桁+2)÷2 バイト。最後の半バイトが符号
      COMP           … 2進。桁で 2/4/8 バイト
"""
from decimal import Decimal

KUUHAKU = 0x20


class Komoku:
    """記憶域の中の1項目。位置と長さと型だけを持ち、値は領域（Ryoiki）側にある。"""

    __slots__ = ('na', 'ichi', 'naga', 'kata', 'keta', 'shou', 'fugo',
                 'comp', 'occurs', 'ko', 'dan')

    def __init__(self, na, ichi, naga, kata=None, keta=0, shou=0,
                 fugo=False, comp=None, occurs=0, dan=()):
        self.na, self.ichi, self.naga = na, ichi, naga
        self.kata, self.keta, self.shou = kata, keta, shou
        self.fugo, self.comp, self.occurs = fugo, comp, occurs
        # 繰返しの刻み（外側から順）。多次元の表 X (i, j) のため。
        self.dan = list(dan) or ([naga] if occurs else [])
        self.ko = []


class Ryoiki:
    """01 のレコード1つ。バイトの並びと、その上の項目表を持つ。"""

    def __init__(self, naga, hyo):
        self.b = bytearray(b' ' * naga)
        self.hyo = hyo                      # {名前: Komoku}

    # ── 生のバイト ──────────────────────────────
    def _ichi(self, k, kai):
        """繰返しの回（整数 または 多次元の組）から、バイトの位置を出す。"""
        if not kai:
            return k.ichi
        if isinstance(kai, (tuple, list)):
            i = k.ichi
            for n, d in zip(kai, k.dan or [k.naga]):
                i += int(n) * d
            return i
        return k.ichi + (k.dan[-1] if k.dan else k.naga) * int(kai)

    def _hamiru(self, k, i):
        """領域からはみ出していないか見る（2026-11-25）。

           添字が範囲の外だと `self.b[i:i+naga] = v` が**バイト列を
           そこまで伸ばして**しまい、何ギガにもなって固まる
           （実際に EGCODE で固まり、点検が止まった）。
           COBOL なら添字誤り。黙って伸ばさず、はっきり止める。
        """
        if i < 0 or i + k.naga > len(self.b):
            raise IndexError(
                '添字が領域の外です（項目 %s・位置 %d・長さ %d・領域 %d）'
                % (k.na, i, k.naga, len(self.b)))

    def nama(self, k, kai=0):
        i = self._ichi(k, kai)
        self._hamiru(k, i)
        return bytes(self.b[i:i + k.naga])

    def nama_ireru(self, k, v, kai=0):
        i = self._ichi(k, kai)
        self._hamiru(k, i)
        # ★桁がぴったりなら、詰め直さない（2026-12-31）
        #   `(v + b' ' * k.naga)[:k.naga]` は**毎回2つバイト列を作る**。
        #   読んだレコードを項目へ配るところで1件あたり数十回呼ばれ、
        #   工程90 では 280万回。長さが合っているときは何もしなくてよい。
        if len(v) != k.naga:
            v = (v + b' ' * k.naga)[:k.naga]
        self.b[i:i + k.naga] = v

    # ── 値として ────────────────────────────────
    def toru(self, na, kai=0):
        k = self.hyo[na]
        b = self.nama(k, kai)
        if k.kata == '9':
            return self._kazu(k, b)
        return b.decode('cp932', 'replace')

    def ireru(self, na, v, kai=0):
        return self.ireru_k(self.hyo[na], v, kai)

    def ireru_k(self, k, v, kai=0):
        """項目を**名前で引き直さずに**入れる（2026-12-31）。

           `Pgm.S` は `_hiku` で項目を引いたあと `ireru(k.na, …)` と
           **名前でもう一度引いて**いた。読んだレコードを配るところで
           1件あたり数十回呼ばれるので、この二度引きが効く。
        """
        if k.kata == '9':
            self.nama_ireru(k, self._kazu_byte(k, v), kai)
        elif v is None:
            self.nama_ireru(k, b'', kai)
        elif isinstance(v, (bytes, bytearray)):
            self.nama_ireru(k, bytes(v), kai)
        else:
            self.nama_ireru(k, str(v).encode('cp932', 'replace'), kai)

    # ── 数の出し入れ ────────────────────────────
    def _kazu(self, k, b):
        kagi = (k.keta, k.shou, k.comp, k.fugo, bytes(b))
        d = Ryoiki._KZ_OBOE.get(kagi)
        if d is not None:
            return d
        d = self._kazu_tsukuru(k, b)
        if len(Ryoiki._KZ_OBOE) >= Ryoiki._OBOE_KAGIRI:
            Ryoiki._KZ_OBOE.clear()
        Ryoiki._KZ_OBOE[kagi] = d
        return d

    def _kazu_tsukuru(self, k, b):
        if k.comp == '3':
            ke = []
            for c in b:
                ke.append(c >> 4); ke.append(c & 0x0F)
            fu = ke.pop()
            s = ''.join(str(x if x < 10 else 0) for x in ke)
            mainasu = (fu == 0x0D)
        elif k.comp == '4':
            n = int.from_bytes(b, 'big', signed=k.fugo)
            s = str(abs(n)); mainasu = n < 0
        else:
            s = ''.join(chr(c) if 0x30 <= c <= 0x39 else '0' for c in b)
            mainasu = False
        if not s:
            s = '0'
        d = Decimal(s)
        if k.shou:
            d = d.scaleb(-k.shou)
        return -d if mainasu else d

    # ■ 数とバイトの行き来は**同じ答えを何百万回も作り直していた**（2026-12-23 実測）
    #   職場別組立実績一覧表（工程77）を測ると、74秒のうち
    #     _kazu_byte  396万回 … 9.6秒
    #     _kazu       185万回 … 2.9秒
    #   で、レコードを1件読むたびに全項目を入れ直すのでこうなる。
    #   どちらも **項目の形（桁・小数・COMP・符号）と値だけで答えが決まる**
    #   純粋な変換なので、覚えておけば2度目からは引くだけで済む。
    #   ＊答えは1ビットも変わらない（同じ入力に同じ出力を返すだけ）。
    #   ＊際限なく増えないよう、たまると捨てて作り直す。
    _KB_OBOE = {}
    _KZ_OBOE = {}
    #   ＊上限の決め方（2026-12-23 実測）
    #     300,000 にして帳票を24本続けて動かしたらメモリを使い切って落ちた。
    #     150,000 なら、いちばん重い帳票（工程77・2年分）を動かしても
    #     プロセス全体で 198MB（覚えは 148,081／34,192件）で収まり、
    #     速さも 300,000 のときとほとんど変わらなかった。
    _OBOE_KAGIRI = 150000

    def _kazu_byte(self, k, v):
        kagi = (k.keta, k.shou, k.comp, k.fugo, type(v).__name__, str(v))
        b = Ryoiki._KB_OBOE.get(kagi)
        if b is not None:
            return b
        b = self._kazu_byte_tsukuru(k, v)
        if len(Ryoiki._KB_OBOE) >= Ryoiki._OBOE_KAGIRI:
            Ryoiki._KB_OBOE.clear()
        Ryoiki._KB_OBOE[kagi] = b
        return b

    def _kazu_byte_tsukuru(self, k, v):
        if v is None:
            v = 0
        if isinstance(v, (bytes, bytearray)):
            v = v.decode('cp932', 'replace')
        if isinstance(v, str):
            s = ''.join(c for c in v if c.isdigit() or c in '.-') or '0'
            v = Decimal(s)
        d = Decimal(v)
        mainasu = d < 0
        d = abs(d)
        if k.shou:
            d = d.scaleb(k.shou)
        s = str(int(d))                      # はみ出す小数は切り捨て（COBOLと同じ）
        s = s[-k.keta:].rjust(k.keta, '0')   # 左があふれたら切る
        if k.comp == '3':
            n = (k.keta + 2) // 2
            ke = list(s)
            if len(ke) % 2 == 0:
                ke.insert(0, '0')
            fu = 'D' if (mainasu and k.fugo) else 'C' if k.fugo else 'F'
            return bytes.fromhex(''.join(ke) + fu)
        if k.comp == '4':
            n = 2 if k.keta <= 4 else (4 if k.keta <= 9 else 8)
            return (-int(s) if mainasu else int(s)).to_bytes(n, 'big', signed=k.fugo)
        return s.encode('ascii')
