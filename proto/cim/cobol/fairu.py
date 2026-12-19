# -*- coding: utf-8 -*-
"""COBOL の索引ファイル（ORGANIZATION INDEXED）のふるまいを、表の上で写す。

  ■ 現行の書き方（A10040PO.COB の FILE-CONTROL で実測）
      SELECT 鑑ファイル ASSIGN TO DA-01-VI-AJBGFL1
             ORGANIZATION IS INDEXED
             RECORD KEY   IS AJBG-MITUNO
             ACCESS MODE  IS DYNAMIC
             FILE STATUS  IS AJBG-STSCD
    ＝ **索引（キー）は FILE-CONTROL に書いてある。** XFDLIB は要らない。

  ■ 名前の対応（実測）
      COBOL の項目名   AWKG-MITUNO
                       ───┬── ─┬───
                          │     └ 表の列名 MITUNO
                          └ そのファイルの接頭辞
      論理ファイル AWKGFL1 → 物理ファイル AWKGFP（＝表）

  ■ FILE STATUS（現行が見ている値）
      "00" 正常 ／ "10" もう無い（AT END）／ "22" 同じキーが既にある（WRITE）
      "23" 見つからない（READ・REWRITE・DELETE）
    現行は "00" 以外をほぼ ABEND にしている（AWKGFL1-READ-START 等）。
    ここでは値を返すだけにし、どう扱うかは呼ぶ側（各プログラム）に任せる。
"""
import re


SEIJOU    = '00'
OWARI     = '10'
JYUUFUKU  = '22'
NASHI     = '23'


def _moji_kagi(hyo, kagi):
    """キーのうち、文字の列はどれか。

       ■ なぜ要るか（2026-11-12 実測）
         db._val は読み取った文字の**末尾の半角空白を落とす**。
         SQL Server は char/nchar を桁いっぱいまで空白で埋めて返すが
         SQLite は埋めないので、両方をそろえるためにそうしている。
         ところが COBOL のキーは**固定長**で、発番キーなら "610A  " のように
         空白を含む。読んだときに "610A" になってしまうと、そのまま
         REWRITE／DELETE すると WHERE が外れて「見つからない（23）」になる。
         （実際にそうなった。発番の連番更新が 23 で落ちた。）
       ■ どうするか
         文字のキーは **両側の末尾空白を無いものとして比べる**。
         （RTRIM は SQLite にも SQL Server にもある）
    """
    try:
        from .. import schema_gen
        t = schema_gen.TABLES.get(hyo)
        if not t:
            return set()
        kata = {c[0]: c[1] for c in t['cols']}
        return {k for k in kagi
                if str(kata.get(k, '')).startswith(('char', 'nchar'))}
    except Exception:
        return set()


def _kagi_keta(hyo, kagi):
    """キーの文字列の列の**桁**を返す（char(06) なら 6）。

       ＲＴＲＩＭ をやめて索引を使うために要る。_moji_kagi と対。
    """
    try:
        from .. import schema_gen
        t = schema_gen.TABLES.get(hyo)
        if not t:
            return {}
        out = {}
        for c in t['cols']:
            if c[0] in kagi:
                m = re.match(r'n?char\((\d+)\)', str(c[1] or ''), re.I)
                if m:
                    out[c[0]] = int(m.group(1))
        return out
    except KeyError:
        # 表の定義に無い列。ここだけは起こりうるので空で返す。
        return {}


class Fairu:
    """索引ファイル1つ。ACCESS MODE DYNAMIC（乱＋順）。"""

    def __init__(self, con, hyo, kagi, ronri=None, db=None):
        """con … つなぎ先／hyo … 表名／kagi … キーの列（並び順のまま）"""
        self.con = con
        self.hyo = hyo
        self.kagi = list(kagi)
        # ■ 順ファイル（SELECT 〜 ASSIGN TO DA-VS-…／RECORD KEY なし）
        #   キーが無いので、**行番号（rowid）を並び順の鍵**にする。
        #   これを入れるまで順ファイルは一切つながっておらず、
        #   READ が「表が無い」で止まっていた（94本・2026-11-24）。
        self.jun = not self.kagi
        if self.jun:
            self.kagi = ['_gyo']
        self.ronri = ronri or hyo
        self.db = db
        # ■ 何件さわったかを数える（2026-12-19）
        #   画面を持たない処理（バッチ）は「最後まで動きました」としか
        #   出ず、**何をしたのかが分からない**。表ごとに読み／書き／直し／
        #   消しの件数を数えて、処理の中身を見せられるようにする。
        #   書き込みは ＲＯＬＬＢＡＣＫ するので現データは変わらない。
        self.kazu = {'読': 0, '書': 0, '直': 0, '消': 0}
        self._kaa = None
        self._kaa_cols = None
        self.moji = _moji_kagi(hyo, self.kagi)    # 文字のキー
        self.keta = _kagi_keta(hyo, self.kagi)    # その桁（空白詰めに使う）
        self.rec = {}                 # いま読んでいるレコード
        self.status = SEIJOU
        self._ichi = None             # 順読みの位置（キーの値）
        self._owari = False

    # ── 組み立て ────────────────────────────────
    def _Q(self, n):
        return 'rowid' if n == '_gyo' else '[%s]' % n

    def _sel(self):
        """SELECT に並べる列。順ファイルは rowid も取る。"""
        return 'rowid AS [_gyo], *' if self.jun else '*'

    def _hidari(self, k):
        """比較の左辺。**列をそのまま**使う（索引が効くようにするため）。

           ■ ＲＴＲＩＭ をやめた理由（2026-11-29 実測）
             以前は `RTRIM(列) = ?` と書いていた。読み取り側
             （db._val）が末尾の半角空白を落とすので、そのままの値で
             比べると固定長のキーに当たらないからだった。
             ところがこれでは**索引がまったく使えない**。
                 RTRIM(SEIBAN) = ?  →  SCAN AGEKFP（全105,838件を走査）
             1件取るのに 10〜18 ミリ秒かかり、生産実績明細表
             （Ｄ２０１２０ＰＢ）は作業実績 817,223件を読むため
             **2時間半たっても終わらなかった**。
           ■ 代わりにすること
             **右辺の値を桁いっぱいまで空白で埋める**（_migi）。
             実データで確かめたところ、文字の列は全件が桁ぴったりに
             空白詰めされている（ＣＪＩＳＦＰ 817,223件・ＡＪＵＫＦＰ
             82,285件ほか、桁の違う行は0件）。ＣＯＢＯＬ のレコードも
             固定長なので、書くときも同じ形になる。
                 SEIBAN = ?（'610A  '）→ SEARCH … USING INDEX
        """
        return self._Q(k)

    def _migi(self, k, v):
        """比較の右辺の値。文字のキーは**桁いっぱいまで空白で埋める**。"""
        if k in self.moji and isinstance(v, str):
            n = self.keta.get(k)
            if n:
                # **足りない分を空白で埋めるだけ。長い値は切らない。**
                #   切り詰めると、桁より長い値が**別の行に当たってしまう**
                #   （黙って違う答えを出す）。長いままなら、桁ぴったりの
                #   行とは一致しない＝ＲＴＲＩＭ だったころと同じふるまい。
                return v.ljust(n) if len(v) < n else v
            return v.rstrip(' ')
        return v

    def _gyochi(self):
        """**行の値の比較**（`(a,b) > (?,?)`）を使えるか。

           ■ なぜ使いたいか（2026-11-26 実測）
             辞書順の「より大きい」を OR で書くと、ＳＱＬite は索引を
             範囲検索に使えず**毎回そのつど全表走査**になる。
                 OR で書く  → SCAN AJBKFP USING INDEX IX_AJBKFP_1
                 行の値     → SEARCH AJBKFP USING INDEX …((MITUNO,MITKOB)>(?,?))
             ＲＥＡＤ ＮＥＸＴ は1件ごとにこの比較をするので、
             順に読むだけで**件数の2乗**の時間がかかっていた
             （B10200PP・B16100PB・B16300PB が180秒でも終わらない）。
           ■ ＳＱＬ Ｓｅｒｖｅｒ では使えない
             行の値の比較は標準だがＳＱＬ Ｓｅｒｖｅｒ が対応していないので、
             そちらは従来の OR のままにする（意味は同じ）。
        """
        try:
            from .. import config
            if getattr(config, 'DRIVER', '') == 'mssql':
                return False
        except Exception:
            pass
        return len(self.kagi) > 1

    def _where(self, hikaku='='):
        """キーの比較。複数キーは辞書順で比べる。"""
        if hikaku == '=':
            return ' AND '.join('%s = ?' % self._hidari(k) for k in self.kagi)
        if self._gyochi():
            return '(%s) %s (%s)' % (
                ', '.join(self._hidari(k) for k in self.kagi),
                hikaku, ', '.join('?' for _ in self.kagi))
        if len(self.kagi) == 1:
            # 1列なら OR に分ける必要がない（素のまま索引が使える）
            return '%s %s ?' % (self._hidari(self.kagi[0]), hikaku)
        # START / READ NEXT 用。(a,b,c) > (?,?,?) を素のSQLで書く。
        #
        #   辞書順の「より大きい」は
        #     (a > A) OR (a = A AND b > B) OR (a = A AND b = B AND c > C)
        #   で、**途中のキーは必ず「＝」と「＞」に分ける。**
        #   最初の項を (a >= A) と書くと、a が同じ行を**全部**拾ってしまい、
        #   START KEY >= (B0000001, 2) が (B0000001, 1) に止まる（実際にやった）。
        #   「以上」は、これに「全部＝」を足したもの。
        joken = []
        for i in range(len(self.kagi)):
            mae = ' AND '.join('%s = ?' % self._hidari(k) for k in self.kagi[:i])
            ato = '%s > ?' % self._hidari(self.kagi[i])
            joken.append('(%s)' % (' AND '.join(filter(None, [mae, ato]))))
        if hikaku == '>=':
            joken.append('(%s)' % ' AND '.join('%s = ?' % self._hidari(k)
                                               for k in self.kagi))
        return ' OR '.join(joken)

    def _junjo(self):
        return ', '.join(self._Q(k) for k in self.kagi)

    def _hikisu(self, atai, hikaku):
        """_where が組んだ順に値を並べる。"""
        v = [self._migi(k, a) for k, a in zip(self.kagi, atai)]
        if hikaku == '=':
            return v
        if self._gyochi() or len(self.kagi) == 1:
            return v                         # 行の値／1列は、そのまま1組
        a = []
        for i in range(len(self.kagi)):
            a += list(v[:i]) + [v[i]]
        if hikaku == '>=':
            a += list(v)                     # 「全部＝」の分
        return a

    # ── 入出力 ──────────────────────────────────
    def yomu(self, *kagi_atai):
        """READ（乱）。キーを指定して1件読む。"""
        self.kazu['読'] += 1
        self._kaa_tojiru()
        if not kagi_atai:
            kagi_atai = tuple(self.rec.get(k) for k in self.kagi)
        sql = ('SELECT %s FROM %s WHERE %s'
               % (self._sel(), self._Q(self.hyo), self._where()))
        r = self.db.q1(self.con, sql, tuple(self._hikisu(kagi_atai, '=')))
        if r is None:
            self.status = NASHI
        else:
            self.rec = dict(r)
            self._ichi = tuple(self.rec[k] for k in self.kagi)
            self._owari = False
            self.status = SEIJOU
        return self.status

    def hajime(self, *kagi_atai, ijou=True):
        """START。順読みの開始位置を決める（KEY >= / KEY >）。

           ■ 鍵の値が渡されないこともある（2026-11-26 実測）
             ＲＥＣＯＲＤ ＫＥＹ を書いていないファイル（順ファイル）に
             ＳＴＡＲＴ を書いている原文がある（SEISANAS）。
             このときは**先頭から**にする。値が無いのに比較を組もうとして
             `list index out of range` で落ちていた。
        """
        self.kazu['読'] += 1
        self._kaa_tojiru()
        hikaku = '>=' if ijou else '>'
        if not kagi_atai:
            sql = ('SELECT %s FROM %s ORDER BY %s'
                   % (self._sel(), self._Q(self.hyo), self._junjo()))
            r = self.db.q1(self.con, sql, ())
        else:
            sql = ('SELECT %s FROM %s WHERE %s ORDER BY %s'
                   % (self._sel(), self._Q(self.hyo), self._where(hikaku),
                      self._junjo()))
            r = self.db.q1(self.con, sql,
                           tuple(self._hikisu(kagi_atai, hikaku)))
        if r is None:
            self.status = NASHI
            self._owari = True
        else:
            # START は位置を決めるだけ。レコードは読まない（現行どおり）
            self._ichi = tuple(r[k] for k in self.kagi)
            self._owari = False
            self.status = SEIJOU
            # ■ 次の ＲＥＡＤ ＮＥＸＴ は**この位置から**（2026-11-30 実測）
            #   以前は「位置のレコードを1件返し、その次からカーソルを
            #   `キー > 位置` で開く」形にしていた。キーが重なる
            #   （同じ作業コード・同じ生産計上日が何件もある）ファイルでは
            #   **残りを全部飛ばしてしまう**。
            #   生産実績明細表は作業コード2400・生産計上日20260908 が
            #   15件あるのに **1件しか拾えなかった**（紙は15行）。
            #   カーソルを `>=` で開いて、1件目からそこで取る。
            #
            #   ■ 速さの代償（2026-12-02 実測）
            #     1件目をメモリから返さず問い合わせるので、ＳＴＡＲＴ が
            #     多いものは**約11%遅くなる**（ＣＬ SEIJTCL1：旧52.5〜53.3秒
            #     → 新58.0〜58.9秒。3回測って再現）。
            #     答えが間違っているより遅い方を採った（方針1-3）。
            #     ＣＬ全588本では、旧より**通る本数が増えている**ので
            #     全体としては得。
            #     詰めるなら：ＳＴＡＲＴ の時点で前向きカーソルを開いて
            #     1件目を覗き、ＲＥＡＤ ＮＥＸＴ でそれを使い回せば
            #     問い合わせ1回に戻せる。共有部分の作り替えになるので、
            #     やるなら検算①②・858本・ＣＬ・再現検証を通してから。
            self._tsugi_wa_ima = False
            self._hajime_kara = True
        return self.status

    def _kaa_tojiru(self):
        """開いているカーソルを捨てる。位置が動いたとき・書いたときに呼ぶ。"""
        self._hajime_kara = False
        k = getattr(self, '_kaa', None)
        if k is not None:
            try:
                k.close()
            except Exception:
                pass
        self._kaa = None
        self._kaa_cols = None

    def _tsugi_kaa(self):
        """前へ読み進める。**カーソルを開いたままにして1件ずつ取る**。

           ■ なぜ要るか（2026-11-26 実測）
             1件ごとに `WHERE キー > 前の位置 ORDER BY キー` を投げ直して
             いた。文字のキーは末尾空白を落として比べるため左辺が
             `RTRIM(列)` になり、ＳＱＬite は索引を範囲検索に使えず
             **毎回索引を頭から走る**（EXPLAIN が SCAN）。
             順に読むだけで件数の2乗の時間がかかり、ＡＪＢＫＦＰ
             753,364件を通しで読むと数時間になる計算だった
             （B10200PP・B16100PB・B16300PB が180秒でも終わらない）。
           ■ どうしたか
             同じ並びを返すＳＱＬを**1回だけ**投げ、カーソルを持ったまま
             `fetchone()` で1件ずつ取る。返す中身は前と同じ。
             位置が動く操作（ＳＴＡＲＴ・乱読み）と書き込みでは
             カーソルを捨てて開き直すので、読む順番も結果も変わらない。
        """
        if getattr(self, '_kaa', None) is None:
            if self._ichi is None:
                sql = ('SELECT %s FROM %s ORDER BY %s'
                       % (self._sel(), self._Q(self.hyo), self._junjo()))
                hiki = ()
            else:
                # ＳＴＡＲＴ の直後だけ `>=`（その位置のレコードから読む）。
                # 以降は同じカーソルから続けて取るので、キーが重なって
                # いても1件ずつ返る。
                hikaku = '>=' if getattr(self, '_hajime_kara', False) else '>'
                sql = ('SELECT %s FROM %s WHERE %s ORDER BY %s'
                       % (self._sel(), self._Q(self.hyo),
                          self._where(hikaku), self._junjo()))
                hiki = tuple(self._hikisu(self._ichi, hikaku))
                self._hajime_kara = False
            self._kaa = self.db.ex(self.con, sql, hiki)
            self._kaa_cols = [d[0] for d in self._kaa.description]
        r = self._kaa.fetchone()
        if r is None:
            return None
        return dict(zip(self._kaa_cols, [self.db._val(v) for v in r]))

    def tsugi(self):
        """READ NEXT（順）。もう無ければ "10"（AT END）。"""
        self.kazu['読'] += 1
        if self._owari:
            self.status = OWARI
            return self.status
        if getattr(self, '_tsugi_wa_ima', False):
            # START の直後は、その位置のレコードが1件目になる
            self._tsugi_wa_ima = False
            sql = ('SELECT %s FROM %s WHERE %s ORDER BY %s'
                   % (self._sel(), self._Q(self.hyo), self._where(),
                      self._junjo()))
            r = self.db.q1(self.con, sql, tuple(self._hikisu(self._ichi, '=')))
        else:
            r = self._tsugi_kaa()
        if r is None:
            self._owari = True
            self.status = OWARI
        else:
            self.rec = dict(r)
            self._ichi = tuple(self.rec[k] for k in self.kagi)
            self.status = SEIJOU
        return self.status

    def kaku(self, rec=None):
        """WRITE。同じキーが既にあれば "22"。"""
        self.kazu['書'] += 1
        self._kaa_tojiru()
        if rec is not None:
            self.rec = dict(rec)
        if self.jun:
            # 順ファイルは「後ろに足す」だけ。キーが無いので重複も見ない。
            hashira = [h for h in self.rec if h != '_gyo']
        else:
            kagi_atai = tuple(self.rec.get(k) for k in self.kagi)
            sql = ('SELECT %s FROM %s WHERE %s'
                   % (self._sel(), self._Q(self.hyo), self._where()))
            if self.db.q1(self.con, sql,
                          tuple(self._hikisu(kagi_atai, '='))) is not None:
                self.status = JYUUFUKU
                return self.status
            hashira = list(self.rec.keys())
        sql = ('INSERT INTO %s (%s) VALUES (%s)'
               % (self._Q(self.hyo), ', '.join(self._Q(h) for h in hashira),
                  ', '.join('?' * len(hashira))))
        self.db.ex(self.con, sql, tuple(self.rec[h] for h in hashira))
        self.status = SEIJOU
        return self.status

    def kakinaosu(self, rec=None):
        """REWRITE。無ければ "23"。"""
        self.kazu['直'] += 1
        self._kaa_tojiru()
        if rec is not None:
            self.rec = dict(rec)
        kagi_atai = tuple(self.rec.get(k) for k in self.kagi)
        hashira = [h for h in self.rec if h not in self.kagi]
        sql = ('UPDATE %s SET %s WHERE %s'
               % (self._Q(self.hyo), ', '.join('%s = ?' % self._Q(h) for h in hashira),
                  self._where()))
        cur = self.db.ex(self.con, sql,
                         tuple(self.rec[h] for h in hashira)
                         + tuple(self._hikisu(kagi_atai, '=')))
        self.status = SEIJOU if cur.rowcount else NASHI
        return self.status

    def kesu(self, *kagi_atai):
        """DELETE。無ければ "23"。"""
        self.kazu['消'] += 1
        self._kaa_tojiru()
        if not kagi_atai:
            kagi_atai = tuple(self.rec.get(k) for k in self.kagi)
        sql = 'DELETE FROM %s WHERE %s' % (self._Q(self.hyo), self._where())
        cur = self.db.ex(self.con, sql, tuple(self._hikisu(kagi_atai, '=')))
        self.status = SEIJOU if cur.rowcount else NASHI
        return self.status

    # ── レコードの項目 ──────────────────────────
    def __getitem__(self, na):
        return self.rec.get(na)

    def __setitem__(self, na, v):
        self.rec[na] = v

    def __repr__(self):
        return '<%s(%s) %s=%s>' % (self.ronri, self.hyo, ','.join(self.kagi),
                                   tuple(self.rec.get(k) for k in self.kagi))
