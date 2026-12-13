# -*- coding: utf-8 -*-
"""A10060PO（項目処理）。工程11-1 の子6本のうちの1本。

   現行 A10060PO.COB（2,848行）を写したもの。段落名・判定の順番は現行のまま。
   行番号を註に残してあるので、迷ったら現物の同じ行を見ること。

   ■ 全体の形（主処理 SECTION・337行）
       PERFORM 初期処理
       PERFORM 画面制御処理 UNTIL END-FLG = "ON"
       PERFORM 終了処理
       EXIT PROGRAM

   ■ 画面とファイル
       画面     A10060D1（ヘッダ8＋明細9×15行＋入力8＝151項目・8,960バイト）
                … gamen_a10060d1.py（bin/gen_gamen_kurikaesi.py が生成）
       ファイル 作業ファイル AWKGFP（鑑）・AWKKFP（項目）／名称マスタ ANAMMP

   ■ **作業ファイルを読む**（2026-12-13 に分かったこと）
     この画面は本ファイル（AJBGFP／AJBKFP）ではなく、**作業ファイル**
     AWKGFL1／AWKKFL1 を読む。作業ファイルは、鑑がチェックＦへ要求を書き、
     背景のジョブ（CA1Z0030.CL → A10030PB）が本ファイルから写して作る。
     実データでは作業ファイルは0件なので、**写さないと画面は空**になる。
     `mitsumori.yomikomi()` がその写しを受け持つ（列は本ファイルと
     204／333／59 すべて同じ名前であることを確かめてある）。

   ■ いまどこまで出来ているか
       **表示まで**（初期処理・画面項目設定処理）。
       入力（第１項目群処理・第１５項目群処理の追加／修正／削除／移動／
       挿入／複写）はこれから。出来ていない段落は 未実装 を投げる
       （黙って素通りさせない）。
"""
import datetime

from . import vld
from . import gamen_a10060d1 as 画面定義


class 未実装(Exception):
    """まだ写していない段落。**黙って素通りさせない**ための印。"""

    def __init__(self, danraku, gyo):
        super().__init__('%s（現行 %d行）' % (danraku, gyo))
        self.danraku, self.gyo = danraku, gyo


class ExitProgram(Exception):
    """COBOL の EXIT PROGRAM。親（A10010PO）へ戻る。"""


class A10060PO:
    """項目処理。"""

    GYOSU = 15                    # 画面に出る明細の行数（現行 IDX2 > 15）

    def __init__(self, con=None, sousa=None, db=None, kyou=None):
        self.con, self.db, self.sousa = con, db, sousa
        self._kyou = kyou
        self.画面 = vld.Gamen(画面定義, sousa)
        self.END_FLG = ''
        self.IDX9 = 1
        self.WK_KAKKBN = '1'

    # ── 画面の出し入れ ──────────────────────────────
    def g(self, na):
        return self.画面.atai(na)

    def gs(self, na, v):
        self.画面.ireru(na, v)

    def _hiku(self, sql, hiki=()):
        return self.db.q(self.con, sql, hiki)

    def _hiku1(self, sql, hiki=()):
        r = self._hiku(sql, hiki)
        return dict(r[0]) if r else None

    # ================================================================
    #  主処理（337行）
    # ================================================================
    def 実行(self, link):
        self.link = link
        try:
            self.初期処理()
            while self.END_FLG != 'ON':
                self.画面制御処理()
            self.終了処理()
        except ExitProgram:
            pass
        return link

    # ================================================================
    #  初期処理（349行）
    # ================================================================
    def 初期処理(self):
        kyou = self._kyou or datetime.datetime.now()
        # ACCEPT DATE-AREA FROM DATE（352行）＝ YYMMDD
        self.gs('システム日付',
                '%02d%02d%02d' % (kyou.year % 100, kyou.month, kyou.day))
        self.画面.seigyo_shokika()                 # 制御項目初期化処理（365行）

        mituno = str(getattr(self.link, '見積ナンバー', '') or '').strip()
        self.見積ナンバー = mituno

        # MOVE 見積ナンバー TO W010-MITUNO / PERFORM AWKGFL1-RND-READ（372行）
        Q = self.db.Q
        g = self._hiku1('SELECT * FROM %s WHERE %s = ?' % (Q('AWKGFP'), Q('MITUNO')),
                        (mituno,))
        if not g:
            # 作業ファイルに無い＝読込み（背景ジョブ）がまだ。空のまま出す。
            self.W010 = {}
            self.WK_KAKKBN = '1'
        else:
            self.W010 = g
            self.WK_KAKKBN = str(g.get('KAKKBN') or '1').strip() or '1'
            self.gs('見積番号', g.get('MITUNO'))
            self.gs('変更回数', g.get('UPDCNT'))
            self.gs('件名', g.get('KENME1'))
            # MOVE W010-KAKRIT(1〜4) TO 配電盤／制御盤／分電盤／その他（380行）
            for i, na in enumerate(('配電盤', '制御盤', '分電盤', 'その他'), start=1):
                self.gs(na, g.get('KAKRIT_%d' % i))

        # 位置項番 − 1 から順読み（386-400行）
        ichi = int(getattr(self.link, '位置項番', 0) or 0) - 1
        if ichi <= 0:
            ichi = 0
        self.SAVE_MITKOB = ichi
        self.画面項目設定処理()

    # ================================================================
    #  画面項目設定処理（現行の同名 SECTION）
    # ================================================================
    def 画面項目設定処理(self):
        """作業ファイルの項目を、画面の15行へ並べる。"""
        Q = self.db.Q
        retsu = ('MITKOB', 'DELFLG', 'KOMKBN_1', 'SEIKBN_1', 'MITSEM_1',
                 'SEIMEI_1', 'SURYO__1', 'KOMRIT_1', 'TANICD_1',
                 'KMKIN1_1', 'KMKIN2_1', 'KMKIN3_1',
                 'KMKIN4_1', 'KMKIN5_1', 'KMKIN6_1')
        sql = ('SELECT %s FROM %s WHERE %s = ? AND %s > ? ORDER BY %s'
               % (', '.join(Q(x) for x in retsu), Q('AWKKFP'), Q('MITUNO'),
                  Q('MITKOB'), Q('MITKOB')))
        sql = self.db.kagiri_sql(sql, self.GYOSU)
        gyo = self._hiku(sql, (self.見積ナンバー, self.SAVE_MITKOB))

        idx2 = 1
        for r in gyo:
            d = dict(r)
            if int(d.get('MITKOB') or 0) == 999999:     # 999999 で終わり
                break
            self.gs('項番表示(%d)' % idx2, d.get('MITKOB'))
            self.gs('項目区分(%d)' % idx2, d.get('KOMKBN_1'))
            self.gs('製品区分(%d)' % idx2, d.get('SEIKBN_1'))
            self.gs('見積書用品名(%d)' % idx2, d.get('MITSEM_1'))
            self.gs('品名(%d)' % idx2, d.get('SEIMEI_1'))
            self.gs('数量(%d)' % idx2, d.get('SURYO__1'))
            self.gs('掛率(%d)' % idx2, d.get('KOMRIT_1'))
            # 単位は名称マスタ（区分"01"）から略称を引く
            self.gs('単位(%d)' % idx2, self._tani(d.get('TANICD_1')))
            # 金額は価格区分（W010-KAKKBN）でどの金額を出すか決まる
            self.gs('金額(%d)' % idx2,
                    d.get('KMKIN%s_1' % (self.WK_KAKKBN if self.WK_KAKKBN
                                         in '123456' else '1')))
            # 削除フラグが立っていたら赤（現行は EDIT-COLOR に "R"）
            if str(d.get('DELFLG') or '').strip() == '1':
                for na in ('項番表示', '項目区分', '製品区分', '見積書用品名',
                           '品名', '数量', '単位', '掛率', '金額'):
                    self.画面.zoku('%s(%d)' % (na, idx2), 'EDIT-COLOR', 'R')
            idx2 += 1
            if idx2 > self.GYOSU:
                break
        self.IDX9 = 1 if idx2 < self.GYOSU + 1 else 2
        self.saigo_mitkob = (dict(gyo[-1]).get('MITKOB') if gyo else
                             self.SAVE_MITKOB)

    def _tani(self, cd):
        """名称マスタ（ANAMMP・区分"01"）から略称を引く。無ければ空白。"""
        cd = str(cd or '').strip()
        if not cd:
            return ''
        Q = self.db.Q
        # 名称コードは X(06)。ＳＱＬｉｔｅ は char を空白で埋めないので
        # RTRIM でそろえる（詳しくは a10070po._namae の註）。
        r = self._hiku1('SELECT * FROM %s WHERE %s = ? AND RTRIM(%s) = ?'
                        % (Q('ANAMMP'), Q('NAMKBN'), Q('NAMCD')), ('01', cd))
        if not r:
            return ''
        for k in ('RYAKU', 'NAMRYA', 'RYAKUM'):
            if k in r:
                return r[k]
        return ''

    # ================================================================
    #  画面制御処理（439行）
    # ================================================================
    def 画面制御処理(self):
        self.画面出力処理()
        self.画面入力処理()
        raise 未実装('入力項目チェック処理ほか（第１／第１５項目群）', 540)

    def 画面出力処理(self):
        """（490行）WRITE DSP-REC FROM A10060D1"""
        self.画面.kaku('GRPALL')

    def 画面入力処理(self):
        """（515行）READ 画面ファイル"""
        self.画面.yomu('GRPB01')

    def 終了処理(self):
        raise 未実装('終了処理', 453)
