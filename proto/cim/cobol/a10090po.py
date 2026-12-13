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

   ■ いまどこまで出来ているか
       **表示まで**（INIT-RTN・FILE-READ-RTN・COMPUTE-RTN）。
       入力（GROUP1／GROUP2 の確定・ファイル更新）はこれから。
       出来ていない段落は 未実装 を投げる（黙って素通りさせない）。
"""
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


class A10090PO:
    """科目調整。"""

    def __init__(self, con=None, sousa=None, db=None, kyou=None):
        self.con, self.db, self.sousa = con, db, sousa
        self._kyou = kyou
        self.画面 = vld.Gamen(画面定義, sousa)
        self.SW_END = ''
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
            self.gs('科目出力Ｆ(%d)' % i, g.get('SUTFLG_%d' % i))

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
        self.画面.kaku('GRPALL')
        self.画面.yomu('G1')
        raise 未実装('GROUP1-RTN／GROUP2-RTN（科目の確定とファイル更新）', 965)
