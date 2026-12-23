# -*- coding: utf-8 -*-
"""A10090PO（科目調整）。工程11-1 の子6本のうちの1本。

   現行 A10090PO.COB（1,879行）を写したもの。段落名・判定の順番は現行のまま。
   行番号を註に残してあるので、迷ったら現物の同じ行を見ること。

   ■ 全体の形（434行〜）
       PERFORM INIT-RTN
       PERFORM MAIN-RTN UNTIL SW-END = "END"
       EXIT PROGRAM

   ■ 画面とファイル
       画面     A10090D1（36項目・3,840バイト）
                … gamen_a10090d1.py（bin/gen_gamen_k6.py が生成）
       ファイル 作業 AWKGFP（鑑）・AWKKFP（項目）・AWKMFP（明細）
                マスタ ABUHMP（部品）・AKAKMP（掛率）・ASIYMP（仕様）
                       ATYUMP（中分類）・ABANMP（鈑金塗装価格）・ASUNMP（寸法）

   ■ この画面がしていること＝**原価の科目ばらし**
     項目1つぶんの明細（部品・ダクト）を読み直して、原価を9つの科目に分ける。

         主材費     部品の金額６ × 製品掛率 × 項目掛率（10円単位に丸め）
         補材費     部品マスタの補材費 × 各掛率 × 数量（10円単位）
         鈑金塗装費 （鈑金＋塗装＋亜鉛）の平米単価 × 面積 × 平米掛率（100円単位）
         組立費     （部品組立工数 ＋ ダクト組立工数）× 工数掛率 × 組立単価
         検査費     製造間接費 × 検査部門係数
         設計費     （設計工数 ＋ ダクト設計工数）× 工数掛率 × 設計単価 × 部門係数
         工場経費   製造間接費 × 工場部門係数
         運賃       製造費 × 運賃販管係数 × 運賃係数
         販管費     製造費 × 運賃販管係数 × 販売管理費係数 × 仕様掛率

     製造費 ＝ 主材費＋補材費＋鈑金塗装費＋組立費＋検査費＋設計費＋工場経費。

   ■ 丸め方（現行のとおり）
     COMPUTE ... ROUNDED は四捨五入、ROUNDED 無しは受け取る項目の桁で切り捨て。
     ＷＫ の金額は S9(015) COMP ＝**整数**、工数は S9(004)V9(001) ＝小数1桁。
     「/10 して四捨五入 → ×10」が10円単位、「/100 → ×100」が100円単位。

   ■ 明細の読み方（AWKMFL1-NEXTREAD-RTN）
     同じ（見積ナンバー・項番）の中だけ。**明細区分が1でない行・削除フラグの
     行は飛ばす**。ここは項目明細画面（A10070PO）の積み上げとは条件が違う。

   ■ いまどこまで出来ているか（2026-12-23）
       表示（INIT-RTN・FILE-READ-RTN・COMPUTE-RTN）に加えて
       **入力も写した**：MAIN-RTN／GROUP1（ＥＮＴＥＲ・ＰＦ５）／
       GROUP2（ＥＮＴＥＲ・ＰＦ５）／FILE-UPDATE-RTN／項目ファイル再計算／
       CTLSET-RTN。点検は `点検/chk_a10090po.py`（実データ・必ず ROLLBACK）。

   ■ 写していて気づいたこと（現行のとおりにしてある）
     ・ＰＦ５の戻り先（1033-1061行）は3本の IF が**続けて**書いてあり、
       3本目「項目処理区分 NOT = "8"」に **"7" を外す条件が無い**。
       そのため 93.05.08 に足された「"7" なら GRPD01」は、
       すぐ下の3本目で上書きされる。直さずそのまま写した。
     ・見積単価６（1258-1273行）は、もとは9科目すべてを足していたが、
       いまはコメントで潰され**4科目＋出力フラグが1の科目**になっている。
     ・AWKKFL1-NEXTREAD-RTN（1499行）は、読んだ直後に同じレコードを
       REWRITE している（中身は変えない）。写しても結果は変わらない。
"""
import datetime
from decimal import Decimal

from . import vld
from . import arith
from . import gamen_a10090d1 as 画面定義


class 未実装(Exception):
    """まだ写していない段落。**黙って素通りさせない**ための印。"""

    def __init__(self, danraku, gyo):
        super().__init__('%s（現行 %d行）' % (danraku, gyo))
        self.danraku, self.gyo = danraku, gyo


class 現物なし(Exception):
    """現行が ABEND-RTN へ行く場合（マスタに無い）。推測で埋めない。"""


class ExitProgram(Exception):
    """COBOL の EXIT PROGRAM。親（A10010PO）へ戻る。"""


def _su(v):
    if v is None:
        return Decimal(0)
    if isinstance(v, Decimal):
        return v
    s = str(v).strip()
    if not s:
        return Decimal(0)
    try:
        return Decimal(s)
    except Exception:                                   # noqa: BLE001
        return Decimal(0)


# 科目名称の初期値（現物 ＷＫ科目名称・262行）
SYOKI_NA = ('主材費　　', '補材費　　', '鈑金塗装費', '組立費　　', '検査費　　',
            '設計費　　', '工場経費　', '運賃　　　', '販管費　　')
KARA_NA = '　　　　　'          # NC"　　　　　"（全角空白5つ）

# ＴＢＬメッセージ（現物 346-382行）／ＴＢＬエラー（385-421行）。
# どちらも N(035) の表で、使っているのは 1〜3 だけ（残りは全角空白）。
MSG = ['', '確認して下さい。',
       'ＥＮＴＥＲ：次項目　ＰＦ５：前項目',
       'ＰＦ５：前項目']
ERR = ['', '無効なキーが押されました！',
       '入力項目に誤りがあります。',
       '科目出力フラグに誤りがあります。']


class A10090PO:
    """科目調整。"""

    def __init__(self, con=None, sousa=None, db=None, kyou=None):
        self.con, self.db, self.sousa = con, db, sousa
        self._kyou = kyou
        self.画面 = vld.Gamen(画面定義, sousa)
        self.SW_END = ''
        self.SW_CTL = ''                 # "G1"／"G2"／"G0"（現物 290行）
        self.キーＩＤ = ''
        self.取引 = ''
        self.DSP_FUNC = ''
        self.DSP_GROUP = ''
        self.WK_FLAG = [0] * 5           # ＷＫフラグ（344行）＝入ってきた科目出力Ｆ
        self.WK_KAMKIN = []
        # ＷＫ計算エリア（現物 304行〜）。金額は整数、工数は小数1桁。
        self.WK_SYUZAI = Decimal(0)      # 主材費
        self.WK_HOZAI = Decimal(0)       # 補材費
        self.WK_BANTO = Decimal(0)       # 鈑金塗装費
        self.WK_KUMI = Decimal(0)        # 組立費
        self.WK_KENSA = Decimal(0)       # 検査費
        self.WK_SEKEI = Decimal(0)       # 設計費
        self.WK_KOJO = Decimal(0)        # 工場経費
        self.WK_UNTIN = Decimal(0)       # 運賃
        self.WK_HANKAN = Decimal(0)      # 販管費
        self.WK_SEIZO = Decimal(0)       # 製造費
        self.WK_KANSETSU = Decimal(0)    # 製造間接費
        self.WK_KUMIKO = Decimal(0)      # 組立工数（小数1桁）
        self.WK_SEKEKO = Decimal(0)      # 設計工数（小数1桁）
        self.WK_SEIHIN = Decimal(0)      # 製品掛率
        self.SI1 = [Decimal(0)] * 10     # 仕様掛率１（添字1〜9）
        self.SI2 = [Decimal(1)] * 10     # 仕様掛率２（既定 1.00）
        self.中分 = {}
        self.鈑金 = {}
        self.寸法 = {}
        self.掛率 = {}

    # ── 画面の出し入れ ──────────────────────────────
    def gs(self, na, v):
        self.画面.ireru(na, v)

    def g(self, na):
        return self.画面.atai(na)

    def _hiku(self, sql, hiki=()):
        return self.db.q(self.con, sql, hiki)

    def _hiku1(self, sql, hiki=()):
        r = self._hiku(sql, hiki)
        return dict(r[0]) if r else None

    # ================================================================
    #  処理開始（434行）
    # ================================================================
    def 実行(self, link):
        self.link = link
        try:
            self.INIT_RTN()
            while self.SW_END != 'END':
                self.MAIN_RTN()
        except ExitProgram:
            pass
        return link

    # ================================================================
    #  INIT-RTN（457行）
    # ================================================================
    def INIT_RTN(self):
        self.見積ナンバー = str(getattr(self.link, '見積ナンバー', '') or '').strip()
        self.項番 = int(_su(getattr(self.link, '項番', 0)))
        self.項目処理区分 = str(getattr(self.link, '項目処理区分', '') or '').strip()

        self.FILE_READ_RTN()                       # 473行
        self.COMPUTE_RTN()                         # 477行

        self.SW_CTL = 'G1'                         # （482行）
        self.CTLSET_RTN()                          # （484行）

        g, k = self.ワ鑑, self.ワ項
        self.gs('見積ＮＯ', self.見積ナンバー)      # 486行
        self.gs('変更回数', g.get('UPDCNT'))
        self.gs('項番', self.項番)
        self.gs('件名', g.get('KENME1'))
        self.gs('品名', k.get('MITSEM_1'))

        # 科目金額（495行）。項目処理区分 "8" のときは項目ファイルの値をそのまま。
        if self.項目処理区分 == '8':
            ichi = [k.get('SYUZIK_1'), k.get('HOZAIK_1'),
                    k.get('BANTOK_1'), k.get('KUMI___1')]
            ni = [k.get('KENSA__1'), k.get('SEKEI__1'), k.get('KOJOKE_1'),
                  k.get('UNTIN__1'), k.get('HANKAN_1')]
        else:
            ichi = [self.WK_SYUZAI, self.WK_HOZAI, self.WK_BANTO, self.WK_KUMI]
            ni = [self.WK_KENSA, self.WK_SEKEI, self.WK_KOJO,
                  self.WK_UNTIN, self.WK_HANKAN]
        for i, v in enumerate(ichi, start=1):
            self.gs('科目金額１(%d)' % i, v)
        for i, v in enumerate(ni, start=1):
            self.gs('科目金額２(%d)' % i, v)

        # 科目名称（516行）。鑑が全角空白なら初期値。
        for ix in range(1, 10):
            na = str(g.get('KAMNAM_%d' % ix) or '')
            na = SYOKI_NA[ix - 1] if na.strip() == '' or na == KARA_NA else na
            if ix <= 4:
                self.gs('科目名称１(%d)' % ix, na)
            else:
                self.gs('科目名称２(%d)' % (ix - 4), na)

        # 前回入力値マイナス（538行）
        hiku = (k.get('KENSA__1'), k.get('SEKEI__1'), k.get('KOJOKE_1'),
                k.get('UNTIN__1'), k.get('HANKAN_1'))
        self.WK_KAMKIN = []
        for i in range(1, 6):
            v = _su(g.get('KAMKIN_%d' % i)) - _su(hiku[i - 1])
            self.gs('科目金額３(%d)' % i, v)
            self.WK_KAMKIN.append(v)
            f = _su(g.get('SUTFLG_%d' % i))
            self.gs('科目出力Ｆ(%d)' % i, f)
            self.WK_FLAG[i - 1] = int(f)       # ＷＫフラグ（554行）

        self.gs('ファンクション', MSG[2])       # （557行）

    # ================================================================
    #  FILE-READ-RTN（565行）
    # ================================================================
    def FILE_READ_RTN(self):
        Q = self.db.Q

        # ワークファイル（鑑）（569行）
        self.ワ鑑 = self._hiku1('SELECT * FROM %s WHERE %s = ?'
                                % (Q('AWKGFP'), Q('MITUNO')),
                                (self.見積ナンバー,)) or {}
        # ワークファイル（項目）（577行）
        self.ワ項 = self._hiku1('SELECT * FROM %s WHERE %s = ? AND %s = ?'
                                % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB')),
                                (self.見積ナンバー, self.項番)) or {}

        # 製品掛率（585行）。受け取る項目は 9(1)V9(2) ＝小数2桁で切り捨て。
        seikbn = str(self.ワ項.get('SEIKBN_1') or '').strip()
        n = {'01': 1, '02': 2, '03': 3}.get(seikbn, 4)
        self.WK_SEIHIN = arith.trunc(_su(self.ワ鑑.get('KAKRIT_%d' % n)), 2)

        # 仕様マスタ１（599行）。無ければ現行は ABEND。
        s1 = self._siyou(self.ワ鑑.get('SIYOU1'))
        if s1 is None:
            raise 現物なし('仕様マスタに 仕様１=%r がありません（現行は異常終了）'
                           % (self.ワ鑑.get('SIYOU1'),))
        for i in range(1, 10):
            self.SI1[i] = _su(s1.get('SIRITU_%d' % i))
        # 仕様マスタ２（615行）。既定 1.00、見つかったときだけ入れ替える。
        s2 = self._siyou(self.ワ鑑.get('SIYOU2'))
        if s2:
            for i in range(1, 10):
                self.SI2[i] = _su(s2.get('SIRITU_%d' % i))

        # 掛率マスタ（635行）
        self.掛率 = self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                                % (Q('AKAKMP'), Q('YOBKEY')), ('1',)) or {}

        # ワークファイル（明細）（641行）
        self._meisai_tsumiage()

        # 凾体（寸法マスタ３）（757行）
        tyu = str(self.ワ項.get('TYUBCD_1') or '')
        if tyu.strip() != '':
            self.中分 = self._tyubun(tyu) or self.中分
            dai = tyu[:1]
            men = _su(self.ワ項.get('HAKOME_1'))
            self.寸法 = self._sunpou(dai, men)
            if self.寸法 is None:
                raise 現物なし('寸法マスタに 大分類=%r 六面体面積>=%s がありません'
                               '（現行は異常終了）' % (dai, men))

    def _siyou(self, cd):
        cd = str(cd or '').strip()
        if not cd:
            return None
        Q = self.db.Q
        return self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                           % (Q('ASIYMP'), Q('SIYOCD')), (cd,))

    def _tyubun(self, cd):
        cd = str(cd or '').strip()
        if not cd:
            return None
        Q = self.db.Q
        return self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                           % (Q('ATYUMP'), Q('TYUBCD')), (cd,))

    def _sunpou(self, dai, men):
        """START ... KEY >= 大分類コード・六面体面積 ＋ READ NEXT（現物 770行）。"""
        Q = self.db.Q
        sql = ('SELECT * FROM %s WHERE (RTRIM(%s) > ?) OR (RTRIM(%s) = ? AND %s >= ?)'
               ' ORDER BY %s, %s'
               % (Q('ASUNMP'), Q('DAIBCD'), Q('DAIBCD'), Q('ROKMEN'),
                  Q('DAIBCD'), Q('ROKMEN')))
        sql = self.db.kagiri_sql(sql, 1)
        r = self._hiku(sql, (dai, dai, men))
        return dict(r[0]) if r else None

    def _banknin(self):
        """鈑金塗装価格マスタ（大分類コード＝ZERO・現物 698行）。"""
        if not self.鈑金:
            Q = self.db.Q
            self.鈑金 = self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                                    % (Q('ABANMP'), Q('DAIBCD')), ('0',)) or {}
        return self.鈑金

    def _meisai_tsumiage(self):
        """明細を1件ずつ読んで積み上げる（現物 641-755行）。

           読むのは**明細区分＝1・削除フラグでない行**だけ
           （AWKMFL1-NEXTREAD-RTN の判定をそのまま）。
        """
        Q = self.db.Q
        retsu = ('GYOBAN', 'DELFLG', 'MESKBN_1', 'PARTCD_1', 'SURYO__1',
                 'KINGA6_1', 'DTYBCD_1', 'DUKTME_1', 'KUKOSU', 'SEKOSU')
        gyo = self._hiku(
            'SELECT %s FROM %s WHERE %s = ? AND %s = ? AND %s >= 0 ORDER BY %s'
            % (', '.join(Q(x) for x in retsu), Q('AWKMFP'), Q('MITUNO'),
               Q('MITKOB'), Q('GYOBAN'), Q('GYOBAN')),
            (self.見積ナンバー, self.項番))
        komrit = _su(self.ワ項.get('KOMRIT_1'))
        for r in gyo:
            d = dict(r)
            if str(d.get('DELFLG') or '').strip() == '1':
                continue
            if int(_su(d.get('MESKBN_1'))) != 1:
                continue
            pc = str(d.get('PARTCD_1') or '')
            atama = pc[:2]
            suryo = _su(d.get('SURYO__1'))

            # 一般部品（ダクト・コメント以外）（665行）
            if pc.strip() != '' and atama != '90' and atama != '95':
                w = arith.rounded(_su(d.get('KINGA6_1')) * self.WK_SEIHIN
                                  * komrit / 10, 0)
                self.WK_SYUZAI += w * 10
                b = self._buhin(pc)
                if b is not None:
                    w = arith.rounded(_su(b.get('HOZAI')) * self.WK_SEIHIN
                                      * komrit * self.SI1[1] * self.SI2[1], 0)
                    self.WK_HOZAI = arith.trunc(self.WK_HOZAI + w * suryo, 0)

            # ダクト（693行）
            if atama == '90':
                ban = self._banknin()
                self.中分 = self._tyubun(d.get('DTYBCD_1')) or self.中分
                men = _su(d.get('DUKTME_1')) / 1000000
                tyu = self.中分
                moto = (_su(ban.get('BKAMOK_6')) * men
                        * _su(tyu.get('HMORIT_1')) * self.SI1[2] * self.SI2[2]
                        + _su(ban.get('TKAMOK_6')) * men
                        * _su(tyu.get('HMORIT_2')) * self.SI1[3] * self.SI2[3]
                        + _su(ban.get('AKAMOK_6')) * men
                        * _su(tyu.get('HMORIT_3')) * self.SI1[4] * self.SI2[4])
                self.WK_BANTO = arith.trunc(
                    self.WK_BANTO + moto * self.WK_SEIHIN * komrit * suryo, 0)
                self.WK_KUMIKO = arith.trunc(
                    self.WK_KUMIKO + _su(d.get('KUKOSU')) * suryo, 1)
                self.WK_SEKEKO = arith.trunc(
                    self.WK_SEKEKO + _su(d.get('SEKOSU')) * suryo, 1)

    def _buhin(self, cd):
        Q = self.db.Q
        return self._hiku1('SELECT %s, %s FROM %s WHERE RTRIM(%s) = ?'
                           % (Q('PARTCD'), Q('HOZAI'), Q('ABUHMP'), Q('PARTCD')),
                           (str(cd or '').strip(),))

    # ================================================================
    #  COMPUTE-RTN（795行）
    # ================================================================
    def COMPUTE_RTN(self):
        k, tyu, ban, sun = self.ワ項, self.中分, self.鈑金, self.寸法
        kake = self.掛率
        komrit = _su(k.get('KOMRIT_1'))
        hako = str(k.get('TYUBCD_1') or '').strip() != ''

        # 補材費（799行）10円単位
        self.WK_HOZAI = arith.rounded(self.WK_HOZAI / 10, 0) * 10

        # 鈑金塗装費（803行）凾体のぶんを足してから100円単位
        if hako:
            ban = self._banknin()
            men = _su(k.get('HAKOME_1')) / 1000000
            moto = (_su(ban.get('BKAMOK_6')) * men
                    * _su(tyu.get('HMORIT_1')) * self.SI1[2] * self.SI2[2]
                    + _su(ban.get('TKAMOK_6')) * men
                    * _su(tyu.get('HMORIT_2')) * self.SI1[3] * self.SI2[3]
                    + _su(ban.get('AKAMOK_6')) * men
                    * _su(tyu.get('HMORIT_3')) * self.SI1[4] * self.SI2[4])
            self.WK_BANTO = arith.trunc(
                self.WK_BANTO + moto * self.WK_SEIHIN * komrit, 0)
        self.WK_BANTO = arith.rounded(self.WK_BANTO / 100, 0) * 100

        # 組立費（829行）
        if hako:
            self.WK_KUMIKO = arith.trunc(
                self.WK_KUMIKO + _su((sun or {}).get('KUKOSU')), 1)
        self.WK_KUMI = arith.trunc(
            (_su(k.get('KUMIKO_1')) * _su(tyu.get('KOSRIT_1'))
             * self.SI1[5] * self.SI2[5]
             + self.WK_KUMIKO * _su(tyu.get('KOSRIT_3'))
             * self.SI1[7] * self.SI2[7])
            * _su(kake.get('KUMI')) * self.WK_SEIHIN * komrit, 0)
        self.WK_KUMI = arith.rounded(self.WK_KUMI / 100, 0) * 100

        # 製造間接費（853行）
        self.WK_KANSETSU = arith.trunc(
            (_su(k.get('KUMIKO_1')) + self.WK_KUMIKO)
            * _su(kake.get('KANSET')), 0)

        # 検査費（859行）
        self.WK_KENSA = arith.trunc(self.WK_KANSETSU * _su(kake.get('KENSAK')), 0)
        self.WK_KENSA = arith.rounded(self.WK_KENSA / 100, 0) * 100

        # 設計費（868行）
        if hako:
            self.WK_SEKEKO = arith.trunc(
                self.WK_SEKEKO + _su((sun or {}).get('SEKOSU')), 1)
        self.WK_SEKEI = arith.trunc(
            (_su(k.get('SEKEKO_1')) * _su(tyu.get('KOSRIT_2'))
             * self.SI1[6] * self.SI2[6]
             + self.WK_SEKEKO * _su(tyu.get('KOSRIT_3'))
             * self.SI1[6] * self.SI2[6])
            * _su(kake.get('SEKEI')) * _su(kake.get('SKBMNK'))
            * self.WK_SEIHIN * komrit, 0)
        self.WK_SEKEI = arith.rounded(self.WK_SEKEI / 100, 0) * 100

        # 工場経費（888行）
        self.WK_KOJO = arith.trunc(self.WK_KANSETSU * _su(kake.get('KOJOK')), 0)
        self.WK_KOJO = arith.rounded(self.WK_KOJO / 100, 0) * 100

        # 製造費（896行）
        self.WK_SEIZO = (self.WK_SYUZAI + self.WK_HOZAI + self.WK_BANTO
                         + self.WK_KUMI + self.WK_KENSA + self.WK_SEKEI
                         + self.WK_KOJO)

        # 運賃（906行）
        self.WK_UNTIN = arith.trunc(
            self.WK_SEIZO * _su(kake.get('UNHANK')) * _su(kake.get('UNTINK')), 0)
        self.WK_UNTIN = arith.rounded(self.WK_UNTIN / 100, 0) * 100

        # 販管費（915行）
        self.WK_HANKAN = arith.trunc(
            self.WK_SEIZO * _su(kake.get('UNHANK')) * _su(kake.get('HANKKK'))
            * self.SI1[9] * self.SI2[9], 0)
        self.WK_HANKAN = arith.rounded(self.WK_HANKAN / 100, 0) * 100

    # ================================================================
    #  MAIN-RTN（932行）
    # ================================================================
    def MAIN_RTN(self):
        if self.SW_CTL == 'G1':
            self.GROUP1_RTN()
        elif self.SW_CTL == 'G2':
            self.GROUP2_RTN()
        elif self.SW_CTL == 'G0':
            self.SW_END = 'END'
            # トランザクションの締め（944-955行）。
            # ＰＦ５で抜けたときは XMROTCNL（取消）、それ以外は XMROTEND（確定）。
            # こちらは呼び出し側（mitsumori.py）が ROLLBACK／COMMIT を決めるので、
            # どちらだったかを**この本の属性**に残すだけにする
            # （ＬＩＮＫＡＧＥ には取引の欄が無い＝A10CPYPO の実物どおり）。
            self.取引 = 'CANCEL' if self.キーＩＤ == 'F005' else 'END'

    # ================================================================
    #  第１項目群処理（965行）
    # ================================================================
    def GROUP1_RTN(self):
        self.画面.kaku('GRPALL')                   # DSP-WRITE-RTN（967行）
        self.DSP_GROUP = 'G1'                      # （969行）
        self.画面.yomu('G1')                       # DSP-READ-RTN（971行）
        f = getattr(self.画面.sousa, 'func', '') or ''
        self.DSP_FUNC = f
        if f == 'E000':
            self.GROUP1_E000_RTN()
        elif f == 'F005':
            self.GROUP1_F005_RTN()
        else:
            self.gs('メッセージ', ERR[1])          # （979行）

    # ── 第１項目群 ＥＮＴＥＲ（988行）────────────────
    def GROUP1_E000_RTN(self):
        self.CTLSET_RTN()                          # （990行）

        # 科目出力フラグは 0 か 1 だけ（994-1003行）
        for ix in range(1, 6):
            v = _su(self.g('科目出力Ｆ(%d)' % ix))
            if v not in (0, 1):
                self.画面.zoku('科目出力Ｆ(%d)' % ix, 'EDIT-COLOR', 'R')
                self.gs('メッセージ', ERR[3])
                return

        # 科目金額３ ＝ ＷＫ科目金額 ＋ 科目金額２（1005-1009行）
        for ix in range(1, 6):
            self.gs('科目金額３(%d)' % ix,
                    self.WK_KAMKIN[ix - 1] + _su(self.g('科目金額２(%d)' % ix)))

        self.SW_CTL = 'G2'                         # （1011行）
        self.gs('メッセージ', MSG[1])              # （1013行）
        self.gs('ファンクション', MSG[3])          # （1014行）

    # ── 第１項目群 ＰＦ５（1022行）──────────────────
    def GROUP1_F005_RTN(self):
        """前の画面へ戻る。戻り先は項目処理区分と製品区分で決まる。"""
        self.SW_CTL = 'G0'                         # （1024行）
        self.キーＩＤ = 'F005'                     # （1029行）
        self.link.詰める('キーＩＤ', 'F005')
        self.link.詰める('リターンコード', '')
        self.link.詰める('画面情報', 'A10090D1')

        k = self.ワ項
        if self.項目処理区分 == '8':               # （1033行）
            saki = 'GRPB01'
        elif self.項目処理区分 == '7':             # （1039行・93.05.08 追加）
            saki = 'GRPD01'
        else:
            saki = 'GRPC02'
        if self.項目処理区分 != '8':               # （1043行）
            if str(k.get('SEIKBN_1') or '').strip() in ('01', '02', '03'):
                if _su(k.get('NOMESU')) > 0:     # ワ項－通常部品明細数
                    saki = 'GRPD01'
                    self.link.詰める('リターンコード', 0)
                else:
                    saki = 'GRPC02'
            else:
                saki = 'GRPC02'
        self.link.詰める('戻り画面', saki)

    # ================================================================
    #  第２項目群処理（1063行）
    # ================================================================
    def GROUP2_RTN(self):
        self.画面.kaku('GRPALL')                   # （1065行）
        self.DSP_GROUP = 'G2'
        self.画面.yomu('G2')                       # （1069行）
        f = getattr(self.画面.sousa, 'func', '') or ''
        self.DSP_FUNC = f
        if f == 'E000':
            self.GROUP2_E000_RTN()
        elif f == 'F005':
            self.GROUP2_F005_RTN()
        else:
            self.gs('メッセージ', ERR[1])          # （1077行）
        self.gs('ダミー', '')                      # （1081行）

    # ── 第２項目群 ＥＮＴＥＲ（1088行）──────────────
    def GROUP2_E000_RTN(self):
        self.CTLSET_RTN()                          # （1090行）
        self.FILE_UPDATE_RTN()                     # （1094行）

        # 科目出力フラグが1つでも変わったら、項目ぜんぶを計算し直す
        # （1097-1103行・93.04.21 追加）
        ima = [_su(self.g('科目出力Ｆ(%d)' % i)) for i in range(1, 6)]
        if any(int(a) != int(b) for a, b in zip(ima, self.WK_FLAG)):
            self.項目ファイル再計算()

        self.SW_CTL = 'G0'                         # （1106行）
        if self.項目処理区分 in ('8', '7'):        # （1111行）
            self.link.詰める('戻り画面', 'GRPB01')
        else:
            self.link.詰める('戻り画面', 'GRPC04')
        self.キーＩＤ = 'E000'
        self.link.詰める('キーＩＤ', 'E000')
        self.link.詰める('リターンコード', '')
        self.link.詰める('画面情報', 'A10090D1')

    # ── 第２項目群 ＰＦ５（1186行）──────────────────
    def GROUP2_F005_RTN(self):
        for ix in range(1, 6):                     # （1188-1191行）
            self.gs('科目金額３(%d)' % ix, self.WK_KAMKIN[ix - 1])
        self.SW_CTL = 'G1'                         # （1193行）
        self.gs('ファンクション', MSG[2])          # （1195行）
        self.gs('メッセージ', '')                  # （1196行）

    # ================================================================
    #  項目ファイル再計算（1126行）
    # ================================================================
    def 項目ファイル再計算(self):
        """科目出力フラグを変えたら、**その見積の全項目**を計算し直す。

           見積単価６ ＝ 主材費Ｋ＋補材費Ｋ＋鈑金塗装費Ｋ＋組立費
                        ＋（出力フラグが1の科目だけを足した額）
           項目見積金額６ ＝ 見積単価６ × 数量
           対象は 削除フラグが空 で 項目区分(1) が "1" か "2" の行だけ。
        """
        Q = self.db.Q
        g = self._hiku1('SELECT * FROM %s WHERE %s = ?'
                        % (Q('AWKGFP'), Q('MITUNO')),
                        (self.見積ナンバー,)) or {}
        flg = [_su(g.get('SUTFLG_%d' % i)) for i in range(1, 6)]
        hi, ji = self._nichiji()
        tan = self._tanmatsu()

        gyo = self._hiku(
            'SELECT * FROM %s WHERE %s = ? AND %s < 999999 ORDER BY %s'
            % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB'), Q('MITKOB')),
            (self.見積ナンバー,))
        for r in gyo:
            k = dict(r)
            if str(k.get('DELFLG') or '').strip() != '':
                continue
            if str(k.get('KOMKBN_1') or '').strip() not in ('1', '2'):
                continue
            # 出力フラグが1の科目だけ足す（1139-1156行）
            moto = (k.get('KENSA__1'), k.get('SEKEI__1'), k.get('KOJOKE_1'),
                    k.get('UNTIN__1'), k.get('HANKAN_1'))
            kensa_hanbai = sum(_su(moto[i]) for i in range(5) if flg[i] == 1)
            tanka = (_su(k.get('SYUZIK_1')) + _su(k.get('HOZAIK_1'))
                     + _su(k.get('BANTOK_1')) + _su(k.get('KUMI___1'))
                     + kensa_hanbai)                            # （1158行）
            kin = tanka * _su(k.get('SURYO__1'))                # （1166行）
            self.db.ex(
                self.con,
                'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?, %s = ?'
                ' WHERE %s = ? AND %s = ?'
                % (Q('AWKKFP'), Q('MITAN6_1'), Q('KMKIN6_1'),
                   Q('UPDDAY'), Q('UPDTIM'), Q('WSID'),
                   Q('MITUNO'), Q('MITKOB')),
                (tanka, kin, hi, ji, tan,
                 self.見積ナンバー, _su(k.get('MITKOB'))))

    # ================================================================
    #  ファイル更新処理（1204行）
    # ================================================================
    def _tanmatsu(self):
        """ＬＩＮＫＡＧＥ の端末ＩＤ。

           Linkage は項目名を NFKC で詰めて属性にする（'端末ＩＤ'→'端末ID'）ので、
           同じ直し方で引く。素の '端末ＩＤ' では取れない。
        """
        from .a10010po import Linkage
        return str(getattr(self.link, Linkage._na('端末ＩＤ'), '') or '').strip()

    def _nichiji(self):
        """ＷＫ日付・ＷＫ時間（1213-1224行）。日付は8桁へ直す。"""
        t = self._kyou or datetime.datetime.now()
        return (t.year * 10000 + t.month * 100 + t.day,
                t.hour * 10000 + t.minute * 100 + t.second)

    def FILE_UPDATE_RTN(self):
        Q = self.db.Q
        hi, ji = self._nichiji()
        tan = self._tanmatsu()

        # ワークファイル（鑑）更新（1228-1254行）
        na = [self.g('科目名称１(%d)' % i) for i in range(1, 5)]
        na += [self.g('科目名称２(%d)' % i) for i in range(1, 6)]
        flg = [_su(self.g('科目出力Ｆ(%d)' % i)) for i in range(1, 6)]
        kin = [_su(self.g('科目金額３(%d)' % i)) for i in range(1, 6)]
        retsu, atai = [], []
        for i, v in enumerate(na, start=1):
            retsu.append('%s = ?' % Q('KAMNAM_%d' % i)); atai.append(v)
        for i in range(1, 6):
            retsu.append('%s = ?' % Q('SUTFLG_%d' % i)); atai.append(flg[i - 1])
            retsu.append('%s = ?' % Q('KAMKIN_%d' % i)); atai.append(kin[i - 1])
        retsu += ['%s = ?' % Q('UPDDAY'), '%s = ?' % Q('UPDTIM'),
                  '%s = ?' % Q('WSID')]
        atai += [hi, ji, tan]
        self.db.ex(self.con, 'UPDATE %s SET %s WHERE %s = ?'
                   % (Q('AWKGFP'), ', '.join(retsu), Q('MITUNO')),
                   tuple(atai) + (self.見積ナンバー,))

        # ワークファイル（項目）更新（1258-1296行）
        #   見積単価６ ＝ 主材費＋補材費＋鈑金塗装費＋組立費
        #                 ＋（出力フラグが1の科目金額２だけ）
        #   ＊もとは9科目すべてを足していたが、現行はコメントで潰して
        #     4科目＋フラグ付きに変えてある（1264-1273行）。そのまま写す。
        ichi = [_su(self.g('科目金額１(%d)' % i)) for i in range(1, 5)]
        ni = [_su(self.g('科目金額２(%d)' % i)) for i in range(1, 6)]
        tanka = sum(ichi) + sum(ni[i] for i in range(5) if flg[i] == 1)
        self.db.ex(
            self.con,
            'UPDATE %s SET %s = ?, %s = ?, %s = ?, %s = ?, %s = ?,'
            ' %s = ?, %s = ?, %s = ?, %s = ?, %s = ?,'
            ' %s = ?, %s = ?, %s = ? WHERE %s = ? AND %s = ?'
            % (Q('AWKKFP'), Q('MITAN6_1'),
               Q('SYUZIK_1'), Q('HOZAIK_1'), Q('BANTOK_1'), Q('KUMI___1'),
               Q('KENSA__1'), Q('SEKEI__1'), Q('KOJOKE_1'), Q('UNTIN__1'),
               Q('HANKAN_1'),
               Q('UPDDAY'), Q('UPDTIM'), Q('WSID'),
               Q('MITUNO'), Q('MITKOB')),
            (tanka, ichi[0], ichi[1], ichi[2], ichi[3],
             ni[0], ni[1], ni[2], ni[3], ni[4],
             hi, ji, tan, self.見積ナンバー, self.項番))

    # ================================================================
    #  制御項目設定（1761行）
    # ================================================================
    def CTLSET_RTN(self):
        """画面の属性（MODE／OPTION／COLOR／STATUS／CURSOR）を初期値へ戻す。

           現物は項目を1つずつ並べて戻しているが、並んでいるのは
           **この画面の項目すべて**なので、まとめて初期化と同じ。
           初期値も現物と同じ（OPTION="M" COLOR="M" 他は空白）。
        """
        self.画面.seigyo_shokika()
