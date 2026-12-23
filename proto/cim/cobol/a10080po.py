# -*- coding: utf-8 -*-
"""A10080PO（見積登録・凾体入力）。工程11-1 の子6本のうちの1本。

   現行 A10080PO.COB（2,232行）を写したもの。段落名・判定の順番は現行のまま。
   行番号を註に残してあるので、迷ったら現物の同じ行を見ること。

   ■ 全体の形（453行〜）
       INITIAL-BLOCK   初期処理・ワーク読込み・初期画面設定
       MAIN-BLOCK      画面を書く → SW-CTL で4つに分かれる
                         中分類(HEAD) → 寸法(BODY) → 確認(TAIL) → 更新(UPDATE)
       FINAL-BLOCK     （中身なし）

   ■ 画面とファイル
       画面     A10080D1（15項目）… gamen_a10080d1.py
       ファイル 作業 AWKGFP（鑑）・AWKKFP（項目）・AWKMFP（明細）
                マスタ ABANMP（鈑金塗装価格）・ABUHMP（部品）
                       ASUNMP（寸法。ＡＳＵＮＭＬ２＝正面面積順／
                               ＡＳＵＮＭＬ３＝六面体面積順の2つの見かた）
                       ATYUMP（凾体中分類）・ASIYMP（仕様）・AHOSMP（盤補正係数）

   ■ この画面がしていること＝**凾体（はこ）の値段を出す**
     中分類コードと寸法（Ｗ・Ｈ・Ｄ）を入れると、
       六面体面積 ＝ (Ｗ×Ｈ + Ｗ×Ｄ + Ｈ×Ｄ) × 2
     を出し、その面積に近い行を寸法マスタから拾って重量・工数を取り、
       凾体価格 ＝ 平米掛率 × 六面体面積 × 補正係数 × 平米単価 ÷ 1,000,000
                   × 仕様掛率１ × 仕様掛率２
     を価格区分1〜6のぶん計算する（GREAD2-DSET11-RTN・1130行）。

     製品区分が「01 配電盤」以外（＝制御盤・分電盤）のときは、
     **入れた寸法ぶんと標準ぶんの差額**を価格にする（GREAD2-DSET13-RTN・1182行）。
     標準ぶんは、部品の面積を集計して（CNT-BUHIN-RTN・705行）寸法マスタ２から
     引いた六面体面積を使う。工業会（価格区分2）だけは掛率の当て方が違う。

   ■ ＡＳＵＮＭの引き方（READ-ASUNM-1／2・1952行／2000行）
     「大分類コード＋面積」で **>= で START して次を読む**。
     見つかった行の大分類が違っていたら（＝その大分類の最後を越えた）、
     **逆順で <= にして読み直す**＝その大分類の中でいちばん大きい行を取る。
     つまり「面積以上でいちばん近い行、無ければその大分類の最大行」。

   ■ 補正係数（GREAD2-HOS-RTN・1380行）
     盤補正係数マスタを分類（中分類コードの左3桁）で引き、
     盤寸法(1〜30)を順に見て **寸法 >= 入れた巾** の最初の係数を使う。
     寸法がゼロになったらその1つ前の係数。30番まで来たらその係数。
     マスタが無い・1番目がゼロなら係数は 1。

   ■ いまどこまで出来ているか（2026-12-23）
     表示・入力・ファイル更新まで写した。
     点検は `点検/chk_a10080po.py`（実データ・必ず ROLLBACK）。
"""
import datetime
from decimal import Decimal

from . import vld
from . import arith
from . import gamen_a10080d1 as 画面定義

# SPECIAL-NAMES（38-46行）
中分類 = 'HEAD  '
寸法 = 'BODY  '
確認 = 'TAIL  '
更新 = 'UPDATE'
終了 = 9
定数 = Decimal(1000000)

# ＴＢＬメッセージ（363-371行）
TBL_MSG = ['', '入力項目に誤りがあります。', '該当データがありません。']


class 未実装(Exception):
    def __init__(self, danraku, gyo):
        super().__init__('%s（現物 %d行）' % (danraku, gyo))
        self.danraku, self.gyo = danraku, gyo


class 現物なし(Exception):
    """現行なら異常終了する（ＡＢＥＮＤ－ＲＴＮ）。"""


class ExitProgram(Exception):
    pass


def _su(v):
    """数として読む。空白・None は 0。"""
    if v is None:
        return Decimal(0)
    if isinstance(v, Decimal):
        return v
    if isinstance(v, (int, float)):
        return Decimal(str(v))
    s = str(v).strip()
    if s == '':
        return Decimal(0)
    try:
        return Decimal(s)
    except Exception:
        return Decimal(0)


def _mo(v):
    return '' if v is None else str(v).strip()


class A10080PO:
    """凾体入力。"""

    def __init__(self, con=None, sousa=None, db=None, kyou=None):
        self.con, self.db, self.sousa = con, db, sousa
        self._kyou = kyou
        self.画面 = vld.Gamen(画面定義, sousa)
        # SW-AREA（240-252行）
        self.SW_MAIN = 0
        self.SW_CTL = ''
        self.SW_ERR_NO = 0
        self.SW_FILE = {}
        # CNT-AREA（255-263行）
        self.CNT_MENSEKI = Decimal(0)
        self.CNT_KOSU1 = Decimal(0)
        self.CNT_KOSU2 = Decimal(0)
        self.CNT_HAKOTAI = [[Decimal(0)] * 5 for _ in range(7)]   # 1〜6 × 1〜4
        # WK-FILE-AREA（301-330行）
        self.WK_AWKGF_SIYOU1 = ''
        self.WK_AWKGF_SIYOU2 = ''
        self.WK_AWKGF_KBN = 6
        self.WK_AWKKF_SEIKBN = ''
        self.WK_AWKKF_HAKIN = [Decimal(0)] * 7       # 1〜6
        self.WK_ABANM_B = [Decimal(0)] * 7
        self.WK_ABANM_T = [Decimal(0)] * 7
        self.WK_ABANM_A = [Decimal(0)] * 7
        self.WK_ASUNM_WIDTH = Decimal(0)
        self.WK_ASUNM_HIGH = Decimal(0)
        self.WK_ASUNM_DETPH = Decimal(0)
        self.WK_ASUNM_ROKMEN = [Decimal(0)] * 4      # 1〜3
        self.WK_ASUNM_JYURYO = Decimal(0)
        self.WK_ATYUM_HMORIT = [Decimal(0)] * 4      # 1〜3
        self.WK_ASIYM_SIRITU = [Decimal(1)] * 3      # 1〜2
        self.WK_KIN_A = [Decimal(0)] * 7
        self.WK_KIN_B = [Decimal(0)] * 7
        self.WK_KIN_C = [Decimal(0)] * 7
        self.WK_KOG_A = [Decimal(0)] * 5             # 1〜4
        self.WK_KOG_B = [Decimal(0)] * 5
        self.WK_DBRUI = ''
        self.WK_NAIYOU = ''
        # WK-HOS-AREA（351-360行）
        self.WK_TYUBCD = ''
        self.WK_MKEISU = Decimal(1)
        self.WK_MKEISU1 = Decimal(1)
        self.WK_MKEISU2 = Decimal(1)
        self.WK_SUNPO = Decimal(0)
        self.WK_SUNPO1 = Decimal(0)
        # SAVE-SUNPOU-AREA（374-377行・2020.10.20 村上様追加）
        self.SV_SUNPOW = Decimal(0)
        self.SV_SUNPOH = Decimal(0)
        self.SV_SUNPOD = Decimal(0)
        self.WK_DSP_STATUS = '00'
        self.WK_SMED_FNC = ''
        self.ワ鑑 = {}
        self.ワ項 = {}
        self.ワ明 = {}
        self.Ｍ５ = {}
        self.Ｍ４ = {}
        self.Ｍ３ = {}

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
    #  処理開始
    # ================================================================
    def 実行(self, link):
        self.link = link
        try:
            self.INITIAL_BLOCK()
            while self.SW_MAIN != 終了:
                self.MAIN_BLOCK()
        except ExitProgram:
            pass
        return link

    # ================================================================
    #  INITIAL-BLOCK（453行）
    # ================================================================
    def INITIAL_BLOCK(self):
        from .a10010po import Linkage
        self.見積ナンバー = _mo(getattr(self.link, '見積ナンバー', ''))
        self.項番 = int(_su(getattr(self.link, '項番', 0)))
        self.行番 = int(_su(getattr(self.link, '行番', 0)))
        self.項目処理区分 = _mo(getattr(self.link, '項目処理区分', ''))
        self.項目明細処理区分 = _mo(getattr(self.link, '項目明細処理区分', ''))
        self.リターンコード = _mo(getattr(self.link, 'リターンコード', ''))
        self.端末ＩＤ = _mo(getattr(self.link, Linkage._na('端末ＩＤ'), ''))

        self.INIT_SYORI_RTN()                      # 455行
        self.INIT_AWKGF_RTN()                      # 456行
        self.INIT_AWKKF_RTN()                      # 457行
        if self.リターンコード == '1000':          # 458行
            self.INIT_AWKMF_RTN()
        self.INIT_ASIYM_RTN()                      # 460行
        if (_mo(self.ワ項.get('SEIKBN_1')) != '01'
                and self.リターンコード == '0000'):   # 461行
            self.CNT_BUHIN_RTN()
            self.WK_DBRUI = _mo(self.ワ項.get('SEIKBN_1'))[1:2]
            self.READ_ASUNM_2_RTN(self.WK_DBRUI, self.CNT_MENSEKI)
            self.WK_ASUNM_ROKMEN[1] = _su(self.Ｍ４.get('ROKMEN'))
        self.INIT_FIX_RTN()                        # 471行
        self.SW_CTL = 中分類                       # 476行

    # ── 初期処理（517行）────────────────────────────
    def INIT_SYORI_RTN(self):
        t = self._kyou or datetime.datetime.now()
        self.WK_SYS_DATE = '%02d%02d%02d' % (t.year % 100, t.month, t.day)
        self.WK_SYS_TIME = '%02d%02d%02d00' % (t.hour, t.minute, t.second)
        # 90年代は19xx、それ以外は20xx（525-531行）
        atama = '19' if int(self.WK_SYS_DATE[:2]) >= 90 else '20'
        self.WK_UPDT_DATE = atama + self.WK_SYS_DATE
        self.INIT_ATR_RTN()                        # 535行

    # ── ワーク鑑初期読込み（540行）────────────────────
    def INIT_AWKGF_RTN(self):
        Q = self.db.Q
        self.ワ鑑 = self._hiku1('SELECT * FROM %s WHERE %s = ?'
                                % (Q('AWKGFP'), Q('MITUNO')),
                                (self.見積ナンバー,)) or {}
        self.SW_FILE['AWKGF'] = 0 if self.ワ鑑 else 9
        if self.ワ鑑:
            kb = _mo(self.ワ鑑.get('KAKKBN')) or '6'
            self.WK_AWKGF_KBN = int(kb) if kb.isdigit() and kb != '0' else 6
            self.WK_AWKGF_SIYOU1 = _mo(self.ワ鑑.get('SIYOU1'))
            self.WK_AWKGF_SIYOU2 = _mo(self.ワ鑑.get('SIYOU2'))

    # ── ワーク項目初期読込み（557行）──────────────────
    def INIT_AWKKF_RTN(self):
        Q = self.db.Q
        self.ワ項 = self._hiku1('SELECT * FROM %s WHERE %s = ? AND %s = ?'
                                % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB')),
                                (self.見積ナンバー, self.項番)) or {}
        self.SW_FILE['AWKKF'] = 0 if self.ワ項 else 9
        if self.ワ項:
            self.WK_AWKKF_SEIKBN = _mo(self.ワ項.get('SEIKBN_1'))

    # ── ワーク明細初期読込み（572行）──────────────────
    def INIT_AWKMF_RTN(self):
        Q = self.db.Q
        self.ワ明 = self._hiku1(
            'SELECT * FROM %s WHERE %s = ? AND %s = ? AND %s = ?'
            % (Q('AWKMFP'), Q('MITUNO'), Q('MITKOB'), Q('GYOBAN')),
            (self.見積ナンバー, self.項番, self.行番)) or {}
        self.SW_FILE['AWKMF'] = 0 if self.ワ明 else 9

    # ── 仕様マスタ読込み（587行）──────────────────────
    def INIT_ASIYM_RTN(self):
        self.WK_ASIYM_SIRITU = [Decimal(1), Decimal(1), Decimal(1)]
        for i, cd in enumerate((self.WK_AWKGF_SIYOU1,
                                self.WK_AWKGF_SIYOU2), start=1):
            r = self.READ_ASIYM_RTN(cd)
            if r:
                self.WK_ASIYM_SIRITU[i] = _su(r.get('SIRITU_7'))

    # ── 初期画面設定処理（611行）──────────────────────
    def INIT_FIX_RTN(self):
        if self.リターンコード == '1000':
            self.gs('Ｄ見出し', '　ダクト類　')
        else:
            self.gs('Ｄ見出し', {'01': '配　電　盤', '02': '制　御　盤',
                               '03': '分　電　盤'}.get(
                                   self.WK_AWKKF_SEIKBN, ' ' * 10))
        self.gs('Ｄ件名', self.ワ鑑.get('KENME1'))
        self.gs('Ｄ品名', self.ワ項.get('MITSEM_1'))
        self.gs('Ｄ見積ナンバー', self.見積ナンバー)
        self.gs('Ｄ変更回数', self.ワ鑑.get('UPDCNT'))
        self.gs('Ｄ見積項番', self.項番)

        kak = _mo(self.ワ鑑.get('KAKKBN'))
        if (self.項目処理区分 == '7'
                or (self.項目処理区分 == '2' and self.リターンコード == '1000')
                or (self.項目明細処理区分 == '2'
                    and self.リターンコード == '1000')
                or _mo(self.ワ項.get('SEIKBN_1')) == '01'):
            if self.リターンコード == '1000':      # 629行・ダクト
                m = self.ワ明
                self.gs('Ｄ中分類コード', m.get('DTYBCD_1'))
                self.gs('Ｄ寸法Ｗ', m.get('DW_____1'))
                self.gs('Ｄ寸法Ｈ', m.get('DH_____1'))
                self.gs('Ｄ寸法Ｄ', m.get('DD_____1'))
                self.gs('Ｄ六面体面積', arith.trunc(_su(m.get('DUKTME_1')) / 100, 0))
                self.gs('Ｄ重量', m.get('JYURYO'))
                self.gs('Ｄ凾体価格', m.get('TANKA%s_1' % (kak if kak in '12345'
                                                        else '6')))
            else:                                   # 648行・凾体
                k = self.ワ項
                self.gs('Ｄ中分類コード', k.get('TYUBCD_1'))
                self.gs('Ｄ寸法Ｗ', k.get('BANKWE_1'))
                self.gs('Ｄ寸法Ｈ', k.get('BANKHE_1'))
                self.gs('Ｄ寸法Ｄ', k.get('BANKDE_1'))
                self.gs('Ｄ六面体面積', arith.trunc(_su(k.get('HAKOME_1')) / 100, 0))
                self.gs('Ｄ重量', k.get('HAKNKG'))
                self.gs('Ｄ凾体価格', k.get('HAKIN%s_1' % (kak if kak in '12345'
                                                          else '6')))
        else:
            if (_mo(self.ワ項.get('SEIKBN_1')) != '01'
                    and self.リターンコード == '0000'):   # 688行
                self.gs('Ｄ中分類コード', self.ワ項.get('TYUBCD_1'))
                self.gs('Ｄ寸法Ｗ', self.Ｍ４.get('WIDTH'))
                self.gs('Ｄ寸法Ｈ', self.Ｍ４.get('HIGH'))
                self.gs('Ｄ寸法Ｄ', self.Ｍ４.get('DEPTH'))
                self.gs('Ｄ六面体面積',
                        arith.trunc(_su(self.Ｍ４.get('ROKMEN')) / 100, 0))
                self.gs('Ｄ重量', arith.rounded(_su(self.Ｍ４.get('JYURYO')), 0))

    # ── 部品の面積計算（705行）────────────────────────
    def CNT_BUHIN_RTN(self):
        """明細の部品の面積（部品マスタ）×数量 を足し上げる。

           削除フラグが "1"、明細区分が "1" か "2" でない、
           部品コードの頭2桁が "90"／"95"（＝板金・認定料の類）は数えない。
        """
        Q = self.db.Q
        self.CNT_MENSEKI = Decimal(0)
        gyo = self._hiku(
            'SELECT * FROM %s WHERE %s = ? AND %s = ? ORDER BY %s'
            % (Q('AWKMFP'), Q('MITUNO'), Q('MITKOB'), Q('GYOBAN')),
            (self.見積ナンバー, self.項番))
        for r in gyo:
            m = dict(r)
            cd = _mo(m.get('PARTCD_1'))
            if not cd:
                continue
            if _mo(m.get('DELFLG')) == '1':
                continue
            if _mo(m.get('MESKBN_1')) not in ('1', '2'):
                continue
            if cd[:2] in ('90', '95'):
                continue
            b = self.READ_ABUHM_RTN(cd)
            if b:
                self.CNT_MENSEKI += _su(b.get('MENSEK')) * _su(m.get('SURYO__1'))

    # ================================================================
    #  MAIN-BLOCK（482行）
    # ================================================================
    def MAIN_BLOCK(self):
        self.WRITE_DSPF_RTN()                      # 484行
        if self.SW_CTL == 中分類:
            self.GREAD1_RTN()
            # 2020.10.20 村上様追加（492-496行）＝寸法をとっておく
            self.SV_SUNPOW = _su(self.g('Ｄ寸法Ｗ'))
            self.SV_SUNPOH = _su(self.g('Ｄ寸法Ｈ'))
            self.SV_SUNPOD = _su(self.g('Ｄ寸法Ｄ'))
        elif self.SW_CTL == 寸法:
            self.GREAD2_RTN()
        elif self.SW_CTL == 確認:
            self.GREAD3_RTN()
        elif self.SW_CTL == 更新:
            self.UPDT_FILE_RTN()

    # ── 中分類処理（753行）────────────────────────────
    def GREAD1_RTN(self):
        self.READ_DSPF_RTN('HEAD')
        if self.WK_SMED_FNC == 'F005':
            self.GREAD1_F005_RTN()
            self.取引 = 'CANCEL'                   # CALL "XMROTCNL"（764行）
        elif self.WK_SMED_FNC == 'E000':
            self.GREAD1_E000_RTN()

    def GREAD1_F005_RTN(self):
        """中分類でＰＦ５＝前の画面へ戻る（771行）。"""
        if self.リターンコード == '1000':
            saki = 'GRPC03'
        elif self.項目処理区分 == '7':
            saki = 'GRPB01'
        else:
            saki = 'GRPC02'
        self.link.詰める('戻り画面', saki)
        self.link.詰める('キーＩＤ', 'F005')
        self.link.詰める('画面情報', 'A10080D1')
        self.SW_MAIN = 終了

    def GREAD1_E000_RTN(self):
        """中分類でＥＮＴＥＲ（791行）。"""
        self.GREAD1_INIT_RTN()
        self.GREAD1_CHECK01_RTN()
        if self.SW_ERR_NO == 0:
            self.GREAD1_CHECK02_RTN()
        if self.SW_ERR_NO == 0:
            self.GREAD1_CHECK03_RTN()
        if self.SW_ERR_NO == 0:
            # 配電盤のときは中分類マスタの寸法を初期値に入れる（800行）
            if self.WK_AWKKF_SEIKBN == '01' and self.リターンコード == '0000':
                self.gs('Ｄ寸法Ｗ', self.Ｍ５.get('W'))
                self.gs('Ｄ寸法Ｈ', self.Ｍ５.get('H'))
                self.gs('Ｄ寸法Ｄ', self.Ｍ５.get('D'))
            self.gs('Ｄガイダンス', '')
            self.SW_CTL = 寸法
        else:
            self.画面.zoku('Ｄ中分類コード', 'EDIT-COLOR', 'R')
            self.gs('Ｄガイダンス', TBL_MSG[self.SW_ERR_NO])
        # 97.02.26 追加（815-816行）
        self.WK_TYUBCD = _mo(self.g('Ｄ中分類コード'))
        self.WK_SUNPO1 = _su(self.g('Ｄ寸法Ｗ'))

    def GREAD1_INIT_RTN(self):
        self.WK_ABANM_B = [Decimal(0)] * 7
        self.WK_ABANM_T = [Decimal(0)] * 7
        self.WK_ABANM_A = [Decimal(0)] * 7
        self.WK_ATYUM_HMORIT = [Decimal(0)] * 4
        self.SW_ERR_NO = 0
        self.gs('Ｄガイダンス', '')
        self.画面.zoku('Ｄ中分類コード', 'EDIT-OPTION', 'M')
        self.画面.zoku('Ｄ中分類コード', 'EDIT-COLOR', 'M')

    def GREAD1_CHECK01_RTN(self):
        """中分類コードが空なら誤り1（838行）。"""
        if _mo(self.g('Ｄ中分類コード')) == '':
            self.SW_ERR_NO = 1

    def GREAD1_CHECK02_RTN(self):
        """中分類マスタ確認（847行）。

           まず**頭1桁を製品区分で置き換えた**コードで引き（02→"4"・03→"5"）、
           無ければ誤り2。そのあと**打たれたコードそのもの**で引き直して
           標準見積平米掛率を取る（94.01.07 の直しで2段になっている）。
        """
        cd = _mo(self.g('Ｄ中分類コード'))
        kae = cd
        if self.WK_AWKKF_SEIKBN == '02':
            kae = '4' + cd[1:]
        elif self.WK_AWKKF_SEIKBN == '03':
            kae = '5' + cd[1:]
        if not self.READ_ATYUM_RTN(kae):
            self.SW_ERR_NO = 2
        r = self.READ_ATYUM_RTN(cd)
        if r:
            for i in (1, 2, 3):
                self.WK_ATYUM_HMORIT[i] = _su(r.get('HMORIT_%d' % i))
        else:
            self.SW_ERR_NO = 2

    def GREAD1_CHECK03_RTN(self):
        """鈑金価格マスタ確認（883行）。"""
        dai = '0' if self.リターンコード == '1000' else _mo(
            self.g('Ｄ中分類コード'))[:1]
        self.WK_DBRUI = dai
        r = self.READ_ABANM_RTN(dai)
        if r:
            for i in range(1, 7):
                self.WK_ABANM_B[i] = _su(r.get('BKAMOK_%d' % i))
                self.WK_ABANM_T[i] = _su(r.get('TKAMOK_%d' % i))
                self.WK_ABANM_A[i] = _su(r.get('AKAMOK_%d' % i))
        else:
            self.SW_ERR_NO = 2

    # ── 寸法処理（938行）──────────────────────────────
    def GREAD2_RTN(self):
        self.READ_DSPF_RTN('BODY', nikai=True)
        if self.WK_SMED_FNC == 'F005':
            self.GREAD2_F005_RTN()
        elif self.WK_SMED_FNC == 'E000':
            self.GREAD2_E000_RTN()

    def GREAD2_F005_RTN(self):
        """寸法でＰＦ５（962行・2020.10.20 村上様が直した版）。

           もとは無条件に中分類へ戻っていたが、**寸法が誤りのまま
           ＰＦキーを押すと異常終了する**不具合を直して、
           画面の状態が "04"（入力誤り）のときは寸法に留まるようにしてある。
        """
        if self.WK_DSP_STATUS == '04':
            for na in ('Ｄ寸法Ｗ', 'Ｄ寸法Ｈ', 'Ｄ寸法Ｄ'):
                self.画面.zoku(na, 'EDIT-COLOR', 'R')
            self.gs('Ｄガイダンス', TBL_MSG[1])
            self.SW_CTL = 寸法
        else:
            self.gs('Ｄ寸法Ｗ', self.SV_SUNPOW)
            self.gs('Ｄ寸法Ｈ', self.SV_SUNPOH)
            self.gs('Ｄ寸法Ｄ', self.SV_SUNPOD)
            for na in ('Ｄ寸法Ｗ', 'Ｄ寸法Ｈ', 'Ｄ寸法Ｄ'):
                self.画面.zoku(na, 'EDIT-COLOR', 'M')
                self.画面.zoku(na, 'EDIT-OPTION', 'M')
            self.gs('Ｄガイダンス', '')
            self.SW_CTL = 中分類

    def GREAD2_E000_RTN(self):
        """寸法でＥＮＴＥＲ（1011行）。"""
        self.GREAD2_INIT_RTN()
        if self.SW_ERR_NO == 0:
            self.GREAD2_CHECK02_RTN()
        if self.SW_ERR_NO == 0:
            # 補正係数（97.02.26 追加・1018-1038行）
            if self.WK_AWKKF_SEIKBN in ('02', '03'):
                if self.WK_SUNPO1 == 0:
                    self.WK_MKEISU1 = Decimal(1)
                else:
                    self.WK_MKEISU1 = self.GREAD2_HOS_RTN(
                        self.WK_TYUBCD[:3], self.WK_SUNPO1)
            if _su(self.g('Ｄ寸法Ｗ')) == 0:
                self.WK_MKEISU2 = Decimal(1)
            else:
                self.WK_MKEISU2 = self.GREAD2_HOS_RTN(
                    _mo(self.g('Ｄ中分類コード'))[:3], _su(self.g('Ｄ寸法Ｗ')))
            self.GREAD2_DSET10_RTN()
            self.GREAD2_DSET20_RTN()
            self.gs('Ｄガイダンス', '')
            self.SW_CTL = 確認
        else:
            for na in ('Ｄ寸法Ｗ', 'Ｄ寸法Ｈ', 'Ｄ寸法Ｄ'):
                self.画面.zoku(na, 'EDIT-COLOR', 'R')
            self.gs('Ｄガイダンス', TBL_MSG[self.SW_ERR_NO])

    def GREAD2_INIT_RTN(self):
        self.SW_ERR_NO = 0
        self.gs('Ｄガイダンス', '')
        for na in ('Ｄ寸法Ｗ', 'Ｄ寸法Ｈ', 'Ｄ寸法Ｄ'):
            self.画面.zoku(na, 'EDIT-OPTION', 'M')
            self.画面.zoku(na, 'EDIT-COLOR', 'M')

    def GREAD2_CHECK02_RTN(self):
        """寸法マスタ（六面体面積順）を引く（1077行）。"""
        dai = '0' if self.リターンコード == '1000' else _mo(
            self.g('Ｄ中分類コード'))[:1]
        w, h, d = (_su(self.g('Ｄ寸法Ｗ')), _su(self.g('Ｄ寸法Ｈ')),
                   _su(self.g('Ｄ寸法Ｄ')))
        rokmen = (w * h * 2) + (w * d * 2) + (h * d * 2)     # 1084行
        self.WK_DBRUI = dai
        r = self.READ_ASUNM_1_RTN(dai, rokmen)
        if r and ((self.リターンコード == '0000'
                   and _mo(self.g('Ｄ中分類コード'))[:1] == _mo(r.get('DAIBCD')))
                  or (self.リターンコード == '1000'
                      and '0' == _mo(r.get('DAIBCD')))):
            self.WK_ASUNM_ROKMEN[2] = _su(r.get('ROKMEN'))
            self.WK_ASUNM_JYURYO = _su(r.get('JYURYO'))
            self.CNT_KOSU1 = _su(r.get('KUKOSU'))
            self.CNT_KOSU2 = _su(r.get('SEKOSU'))
        else:
            self.SW_ERR_NO = 2

    def GREAD2_DSET10_RTN(self):
        """凾体価格の計算（1115行）。ダクトと配電盤は(1)、ほかは(3)。"""
        if self.リターンコード == '1000':
            self.GREAD2_DSET11_RTN()
        elif self.WK_AWKKF_SEIKBN == '01':
            self.GREAD2_DSET11_RTN()
        else:
            self.GREAD2_DSET13_RTN()

    def GREAD2_DSET11_RTN(self):
        """凾体価格の計算（１）（1130行）＝そのまま積み上げる。"""
        self.CNT_HAKOTAI = [[Decimal(0)] * 5 for _ in range(7)]
        men = self.WK_ASUNM_ROKMEN[2]
        for i in range(1, 7):
            self.CNT_HAKOTAI[i][1] = arith.rounded(
                (self.WK_ATYUM_HMORIT[1] * men * self.WK_MKEISU2
                 * self.WK_ABANM_B[i]) / 定数, 0)
            self.CNT_HAKOTAI[i][2] = arith.rounded(
                (self.WK_ATYUM_HMORIT[2] * men * self.WK_MKEISU2
                 * self.WK_ABANM_T[i]) / 定数, 0)
            self.CNT_HAKOTAI[i][3] = arith.rounded(
                (self.WK_ATYUM_HMORIT[3] * men * self.WK_MKEISU2
                 * self.WK_ABANM_A[i]) / 定数, 0)
            self.CNT_HAKOTAI[i][4] = (self.CNT_HAKOTAI[i][1]
                                      + self.CNT_HAKOTAI[i][2]
                                      + self.CNT_HAKOTAI[i][3])
            self.WK_AWKKF_HAKIN[i] = arith.rounded(
                self.CNT_HAKOTAI[i][4] * self.WK_ASIYM_SIRITU[1]
                * self.WK_ASIYM_SIRITU[2], 0)
        self.gs('Ｄ凾体価格', self.WK_AWKKF_HAKIN[self.WK_AWKGF_KBN])

    def GREAD2_DSET13_RTN(self):
        """凾体価格の計算（３）（1182行）＝**入れた寸法ぶんと標準ぶんの差**。

           価格区分2（工業会）だけは掛率の当て方が違い、
           差を取ってから中分類マスタの平米掛率を掛ける。
           価格区分3・6（ＳＢ・科目）は差を取らず入れた寸法ぶんをそのまま使う。
        """
        self.WK_KIN_A = [Decimal(0)] * 7
        self.WK_KIN_B = [Decimal(0)] * 7
        self.WK_KIN_C = [Decimal(0)] * 7
        self.WK_KOG_A = [Decimal(0)] * 5
        self.WK_KOG_B = [Decimal(0)] * 5
        self.CNT_HAKOTAI = [[Decimal(0)] * 5 for _ in range(7)]

        # ① 画面入力金額（1188-1256行）＝六面体面積(2)・補正係数2
        men = self.WK_ASUNM_ROKMEN[2]
        for i in range(1, 7):
            if i == 2:
                self.WK_KOG_A[1] = arith.rounded(
                    (men * self.WK_ABANM_B[i] * self.WK_MKEISU2) / 定数, 0)
                self.WK_KOG_A[2] = arith.rounded(
                    (men * self.WK_ABANM_T[i] * self.WK_MKEISU2) / 定数, 0)
                self.WK_KOG_A[3] = arith.rounded(
                    (men * self.WK_ABANM_A[i] * self.WK_MKEISU2) / 定数, 0)
                self.WK_KOG_A[4] = (self.WK_KOG_A[1] + self.WK_KOG_A[2]
                                    + self.WK_KOG_A[3])
            else:
                self.CNT_HAKOTAI[i][1] = arith.rounded(
                    (self.WK_ATYUM_HMORIT[1] * men * self.WK_MKEISU2
                     * self.WK_ABANM_B[i]) / 定数, 0)
                self.CNT_HAKOTAI[i][2] = arith.rounded(
                    (self.WK_ATYUM_HMORIT[2] * men * self.WK_MKEISU2
                     * self.WK_ABANM_T[i]) / 定数, 0)
                self.CNT_HAKOTAI[i][3] = arith.rounded(
                    (self.WK_ATYUM_HMORIT[3] * men * self.WK_MKEISU2
                     * self.WK_ABANM_A[i]) / 定数, 0)
                self.CNT_HAKOTAI[i][4] = (self.CNT_HAKOTAI[i][1]
                                          + self.CNT_HAKOTAI[i][2]
                                          + self.CNT_HAKOTAI[i][3])
                self.WK_KIN_A[i] = arith.rounded(
                    self.CNT_HAKOTAI[i][4] * self.WK_ASIYM_SIRITU[1]
                    * self.WK_ASIYM_SIRITU[2], 0)

        # ② 標準積上金額（1257-1322行）＝六面体面積(1)・補正係数1
        #    掛率と平米単価を**標準のもの**に入れ替えてから計算する。
        self.READ_ATYUM2_RTN()
        self.READ_ABANM2_RTN()
        men1 = self.WK_ASUNM_ROKMEN[1]
        for i in range(1, 7):
            if i == 2:
                self.WK_KOG_B[1] = arith.rounded(
                    (men1 * self.WK_ABANM_B[i] * self.WK_MKEISU1) / 定数, 0)
                self.WK_KOG_B[2] = arith.rounded(
                    (men1 * self.WK_ABANM_T[i] * self.WK_MKEISU1) / 定数, 0)
                self.WK_KOG_B[3] = arith.rounded(
                    (men1 * self.WK_ABANM_A[i] * self.WK_MKEISU1) / 定数, 0)
                self.WK_KOG_B[4] = (self.WK_KOG_B[1] + self.WK_KOG_B[2]
                                    + self.WK_KOG_B[3])
            else:
                self.CNT_HAKOTAI[i][1] = arith.rounded(
                    (self.WK_ATYUM_HMORIT[1] * men1 * self.WK_MKEISU1
                     * self.WK_ABANM_B[i]) / 定数, 0)
                self.CNT_HAKOTAI[i][2] = arith.rounded(
                    (self.WK_ATYUM_HMORIT[2] * men1 * self.WK_MKEISU1
                     * self.WK_ABANM_T[i]) / 定数, 0)
                self.CNT_HAKOTAI[i][3] = arith.rounded(
                    (self.WK_ATYUM_HMORIT[3] * men1 * self.WK_MKEISU1
                     * self.WK_ABANM_A[i]) / 定数, 0)
                # ★標準ぶんだけ (1)+(2) で、**亜鉛(3)を足していない**
                #   （1316-1319行。現行がそうなっているのでそのまま写す）
                self.CNT_HAKOTAI[i][4] = (self.CNT_HAKOTAI[i][1]
                                          + self.CNT_HAKOTAI[i][2])
                self.WK_KIN_B[i] = arith.rounded(
                    self.CNT_HAKOTAI[i][4] * self.WK_ASIYM_SIRITU[1]
                    * self.WK_ASIYM_SIRITU[2], 0)

        # ③ 差額（1324-1356行）
        for i in range(1, 7):
            if i in (3, 6):
                self.WK_AWKKF_HAKIN[i] = self.WK_KIN_A[i]
            elif i == 2:
                cd = _mo(self.g('Ｄ中分類コード'))
                kae = ('4' if self.WK_AWKKF_SEIKBN == '02' else '5') + cd[1:]
                m5 = self.READ_ATYUM3_RTN(kae) or {}
                self.WK_AWKKF_HAKIN[i] = arith.rounded(
                    ((self.WK_KOG_A[1] - self.WK_KOG_B[1])
                     * _su(m5.get('HMORIT_1'))
                     + (self.WK_KOG_A[2] - self.WK_KOG_B[2])
                     * _su(m5.get('HMORIT_2'))
                     + (self.WK_KOG_A[3] - self.WK_KOG_B[3])
                     * _su(m5.get('HMORIT_3'))), 0)
            else:
                self.WK_KIN_C[i] = self.WK_KIN_A[i] - self.WK_KIN_B[i]
                self.WK_AWKKF_HAKIN[i] = self.WK_KIN_C[i]
        self.gs('Ｄ凾体価格', self.WK_AWKKF_HAKIN[self.WK_AWKGF_KBN])

    def GREAD2_DSET20_RTN(self):
        """面積・重量を画面へ（1368行）。"""
        self.gs('Ｄ六面体面積', arith.rounded(self.WK_ASUNM_ROKMEN[2] / 100, 0))
        self.gs('Ｄ重量', arith.rounded(self.WK_ASUNM_JYURYO, 0))

    def GREAD2_HOS_RTN(self, bunrui, sunpo):
        """見積補正係数（1380行）。

           盤補正係数マスタを分類で引き、盤寸法(1〜30)を順に見て
           **寸法 >= 入れた巾**の最初の係数。寸法がゼロになったら1つ前。
           30番まで来たらその係数。マスタが無い・1番目がゼロなら 1。
        """
        Q = self.db.Q
        r = self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                        % (Q('AHOSMP'), Q('BUNRUI')), (bunrui,))
        if not r or _su(r.get('SUNPO__1')) == 0:
            return Decimal(1)
        for i in range(1, 31):
            s = _su(r.get('SUNPO__%d' % i))
            if s == 0:
                return _su(r.get('MKEISU_%d' % (i - 1))) if i > 1 else Decimal(1)
            if s >= sunpo:
                return _su(r.get('MKEISU_%d' % i))
            if i == 30:
                return _su(r.get('MKEISU_%d' % i))
        return Decimal(1)

    # ── 確認処理（1423行）────────────────────────────
    def GREAD3_RTN(self):
        self.READ_DSPF_RTN('TAIL')
        if self.WK_SMED_FNC == 'F005':
            self.SW_CTL = 寸法                     # （1441行）
        elif self.WK_SMED_FNC == 'E000':
            self.SW_CTL = 更新                     # （1448行）

    # ── 更新処理（1454行）────────────────────────────
    def UPDT_FILE_RTN(self):
        if self.リターンコード == '1000':
            self.UPDT_AWKMF_RTN()
        else:
            self.UPDT_AWKKF_2_RTN()
        self.取引 = 'END'                          # CALL "XMROTEND"（1468行）
        self.UPDT_LINK_RTN()
        self.SW_MAIN = 終了

    def UPDT_AWKMF_RTN(self):
        """ワーク明細更新（1479行）＝ダクト類。"""
        Q = self.db.Q
        m = self._hiku1(
            'SELECT * FROM %s WHERE %s = ? AND %s = ? AND %s = ?'
            % (Q('AWKMFP'), Q('MITUNO'), Q('MITKOB'), Q('GYOBAN')),
            (self.見積ナンバー, self.項番, self.行番))
        if not m:
            return
        su = _su(m.get('SURYO__1'))
        men = _su(self.g('Ｄ六面体面積')) * 100
        retsu, atai = [], []

        def ire(c, v):
            retsu.append('%s = ?' % Q(c))
            atai.append(v)

        ire('DTYBCD_1', _mo(self.g('Ｄ中分類コード')))
        ire('DW_____1', _su(self.g('Ｄ寸法Ｗ')))
        ire('DH_____1', _su(self.g('Ｄ寸法Ｈ')))
        ire('DD_____1', _su(self.g('Ｄ寸法Ｄ')))
        ire('DUKTME_1', men)
        for i in range(1, 7):
            ire('TANKA%d_1' % i, self.WK_AWKKF_HAKIN[i])
            ire('KINGA%d_1' % i, su * self.WK_AWKKF_HAKIN[i])
        ire('JYURYO', _su(self.g('Ｄ重量')))
        ire('KUKOSU', self.CNT_KOSU1)
        ire('SEKOSU', self.CNT_KOSU2)
        ire('UPDDAY', int(self.WK_UPDT_DATE))
        ire('UPDTIM', int(self.WK_SYS_TIME[:6]))
        ire('WSID', self.端末ＩＤ)
        self.db.ex(self.con,
                   'UPDATE %s SET %s WHERE %s = ? AND %s = ? AND %s = ?'
                   % (Q('AWKMFP'), ', '.join(retsu), Q('MITUNO'),
                      Q('MITKOB'), Q('GYOBAN')),
                   tuple(atai) + (self.見積ナンバー, self.項番, self.行番))

    def UPDT_AWKKF_2_RTN(self):
        """ワーク項目更新（1571行）＝凾体。"""
        Q = self.db.Q
        if not self.ワ項:
            return
        retsu, atai = [], []

        def ire(c, v):
            retsu.append('%s = ?' % Q(c))
            atai.append(v)

        ire('TYUBCD_1', _mo(self.g('Ｄ中分類コード')))
        ire('BANKWE_1', _su(self.g('Ｄ寸法Ｗ')))
        ire('BANKHE_1', _su(self.g('Ｄ寸法Ｈ')))
        ire('BANKDE_1', _su(self.g('Ｄ寸法Ｄ')))
        ire('NAISU1_1', self.WK_NAIYOU)
        for i in range(1, 7):
            ire('HAKIN%d_1' % i, self.WK_AWKKF_HAKIN[i])
        ire('HAKOME_1', self.WK_ASUNM_ROKMEN[2])
        ire('HAKNKG', self.WK_ASUNM_JYURYO)
        # 営団凾体組立工数 ＝ 組立工数 ＋ 0.9（1597行）
        ire('EHAKKO_1', self.CNT_KOSU1 + Decimal('0.9'))
        ire('UPDDAY', int(self.WK_UPDT_DATE))
        ire('UPDTIM', int(self.WK_SYS_TIME[:6]))
        ire('WSID', self.端末ＩＤ)
        self.db.ex(self.con, 'UPDATE %s SET %s WHERE %s = ? AND %s = ?'
                   % (Q('AWKKFP'), ', '.join(retsu), Q('MITUNO'),
                      Q('MITKOB')),
                   tuple(atai) + (self.見積ナンバー, self.項番))

    def UPDT_LINK_RTN(self):
        """リンケージエリア更新（1610行）＝戻り先を決める。"""
        kak = _mo(self.ワ鑑.get('KAKKBN'))
        if self.リターンコード == '1000':
            saki = 'GRPC03' if self.項目明細処理区分 == '1' else 'GRPC02'
        elif self.項目処理区分 == '7':
            saki = 'GRPE01' if kak == '6' else 'GRPB01'
        else:
            saki = 'GRPE01' if kak == '6' else 'GRPC04'
        self.link.詰める('戻り画面', saki)
        self.link.詰める('キーＩＤ', 'E000')
        self.link.詰める('画面情報', 'A10080D1')

    # ── アトリビュート設定（1641行）──────────────────
    def INIT_ATR_RTN(self):
        """画面の属性を初期値へ戻す。並んでいるのはこの画面の項目すべて。"""
        self.画面.seigyo_shokika()

    # ── 画面の読み書き（2146行〜）────────────────────
    def WRITE_DSPF_RTN(self):
        self.画面.kaku('GRPALL')

    def READ_DSPF_RTN(self, grp, nikai=False):
        """画面を読む（2146行／2165行）。

           寸法の群だけ READ-DSPF-RTN2 を使う（2020.10.20 村上様の直し。
           「寸法入力時、エラーのままＰＦキーを押すと異常終了する」不具合）。

           ■ ここだけ現行と同じに**できない**（2026-12-23）
             現行は画面処理（ＳＭＥＤ）が入力の形を見て DSP-STATUS に
             "04" を立てる。こちらの画面役（`vld` ＋ `_Sousa`）は
             **入力の形を見ていない**ので、立てられる誤りの状態が無い。
             `vld.NYURYOKU`（"04"）は「入力があった」という意味で、
             現行の "04"（入力に誤りがある）とは別物なので、
             それを誤り扱いにすると**ＰＦ５で中分類へ戻れなくなる**。
             そこで、こちらでは常に "00"（誤り無し）として扱う
             ＝ 村上様の直しの ELSE 側（寸法をとっておいて中分類へ戻る）に
             なる。形の誤りを画面役が見るようになったら、ここを直すこと。
        """
        self.画面.yomu(grp)
        self.WK_DSP_STATUS = '00'
        self.WK_SMED_FNC = getattr(self.画面.sousa, 'func', '') or ''

    # ── マスタの読み（1876行〜）──────────────────────
    def READ_ABANM_RTN(self, dai):
        Q = self.db.Q
        return self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                           % (Q('ABANMP'), Q('DAIBCD')), (dai,))

    def READ_ABANM2_RTN(self):
        """標準ぶんの鈑金マスタ（1898行）＝制御盤は "2"、ほかは "3"。"""
        dai = '2' if self.WK_AWKKF_SEIKBN == '02' else '3'
        r = self.READ_ABANM_RTN(dai)
        if r:
            for i in range(1, 7):
                self.WK_ABANM_B[i] = _su(r.get('BKAMOK_%d' % i))
                self.WK_ABANM_T[i] = _su(r.get('TKAMOK_%d' % i))
                self.WK_ABANM_A[i] = _su(r.get('AKAMOK_%d' % i))
        return r

    def READ_ABUHM_RTN(self, cd):
        Q = self.db.Q
        return self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                           % (Q('ABUHMP'), Q('PARTCD')), (cd,))

    def _asunm(self, dai, atai, retsu):
        """寸法マスタを「大分類＋面積」で引く（1952行／2000行の共通部分）。

           面積以上でいちばん近い行。その大分類に無ければ、
           **その大分類でいちばん大きい行**（現行は逆順で読み直している）。
        """
        Q = self.db.Q
        r = self._hiku1(
            'SELECT * FROM %s WHERE RTRIM(%s) = ? AND %s >= ?'
            ' ORDER BY %s LIMIT 1'
            % (Q('ASUNMP'), Q('DAIBCD'), Q(retsu), Q(retsu)),
            (dai, int(atai)))
        if r:
            return r
        return self._hiku1(
            'SELECT * FROM %s WHERE RTRIM(%s) = ? ORDER BY %s DESC LIMIT 1'
            % (Q('ASUNMP'), Q('DAIBCD'), Q(retsu)), (dai,))

    def READ_ASUNM_1_RTN(self, dai, rokmen):
        self.Ｍ３ = self._asunm(dai, rokmen, 'ROKMEN') or {}
        self.SW_FILE['ASUNM'] = 0 if self.Ｍ３ else 9
        return self.Ｍ３ or None

    def READ_ASUNM_2_RTN(self, dai, syomen):
        self.Ｍ４ = self._asunm(dai, syomen, 'SYOMEN') or {}
        self.SW_FILE['ASUNM'] = 0 if self.Ｍ４ else 9
        return self.Ｍ４ or None

    def READ_ATYUM_RTN(self, cd):
        Q = self.db.Q
        r = self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                        % (Q('ATYUMP'), Q('TYUBCD')), (cd,))
        if r:
            self.Ｍ５ = r
            self.WK_NAIYOU = _mo(r.get('NAIYOU'))
        return r

    def READ_ATYUM2_RTN(self):
        """標準ぶんの中分類（2071行）＝制御盤は "200000"、ほかは "300000"。"""
        cd = '200000' if self.WK_AWKKF_SEIKBN == '02' else '300000'
        r = self.READ_ATYUM_RTN(cd)
        if r:
            for i in (1, 2, 3):
                self.WK_ATYUM_HMORIT[i] = _su(r.get('HMORIT_%d' % i))
        return r

    def READ_ATYUM3_RTN(self, cd):
        Q = self.db.Q
        return self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                           % (Q('ATYUMP'), Q('TYUBCD')), (cd,))

    def READ_ASIYM_RTN(self, cd):
        Q = self.db.Q
        if not cd:
            return None
        return self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                           % (Q('ASIYMP'), Q('SIYOCD')), (cd,))
