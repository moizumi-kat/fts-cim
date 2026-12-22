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

   ■ いまどこまで出来ているか（2026-12-22）
       表示（初期処理・画面項目設定処理）に加えて、**入力**も写した。
         第１項目群  … 処理区分の受付（1〜8）・前後項目（ＰＦ５／６）・スクロール
         第１５項目群 … 追加／修正／削除／移動／挿入／複写／函体修正／科目修正
         第２項目群  … 削除／移動／複写の実行（ワーク項目・明細・鑑の更新）
       ファイルの読み書きは鑑（a10040po）と同じ `fairu.Fairu` を使う。
       出来ていない段落は 未実装 を投げる（黙って素通りさせない）。
"""
import datetime
from decimal import Decimal

from . import vld
from . import fairu
from . import gamen_a10060d1 as 画面定義
from .fairu_a10060po import FAIRU


def _su(v):
    """数として読む（空白・None は 0）。a10040po と同じ。"""
    if v is None:
        return Decimal(0)
    if isinstance(v, Decimal):
        return v
    s = str(v).strip()
    if not s:
        return Decimal(0)
    try:
        return Decimal(s)
    except Exception:                                  # noqa: BLE001
        return Decimal(0)


class Abend(Exception):
    """異常終了処理（2821行）。"""

    def __init__(self, fl, mode, sts):
        super().__init__('A10060PO %s %s STATUS=%s' % (fl, mode, sts))


class 未実装(Exception):
    """まだ写していない段落。**黙って素通りさせない**ための印。"""

    def __init__(self, danraku, gyo):
        super().__init__('%s（現行 %d行）' % (danraku, gyo))
        self.danraku, self.gyo = danraku, gyo


class ExitProgram(Exception):
    """COBOL の EXIT PROGRAM。親（A10010PO）へ戻る。"""


class A10060PO:
    """項目処理。"""

    PGMID = 'A10060PO'
    GYOSU = 15                    # 画面に出る明細の行数（現行 IDX2 > 15）

    # 項目番号テーブル（NUMBER-AREA・213-220行）
    #   "100999900" "010999990" "001999999" ＝ 刻み／比較値の組
    ADD_NO = (100, 10, 1)

    # メッセージ（ERR-ITEM・252-291行）添字は現行の ERR-FLG と同じ1始まり
    ERR = {
        1: '無効なキーが押されました！',
        2: '指定できない項番です',
        3: 'コードが存在しません',
        4: '項目レコードが存在しません',
        5: '先頭ページです',
        6: '最終ページです',
        7: 'これ以上追加できません',
        8: '削除済みの項番です',
        9: '移動先の行数が足りません',
        10: '価格区分が科目でない為，実行できません',
        11: '指定できない項目です',
        12: '函体修正ができない項番です',
        13: '入力項目に誤りがあります',
    }
    # ＰＦキーの案内（PF-ITEM・294-308行）
    PFK = {
        1: 'ＰＦ５：前項目　ＰＦ６：次項目',
        2: 'ＰＦ５：前項目　ＰＦ６：次項目　↑：前頁　↓：次頁',
        3: 'ＰＦ５：前項目',
        4: 'ＰＦ５：前項目　↑：前頁　↓：次頁',
        5: '',
    }
    # 「EDIT-COLOR OF 処理区分」の 処理区分 は、画面では 明細処理区分
    #   （ＸＭＤＬＩＢ の集団項目名。制御項目初期化処理の並びで確認・2604行）
    ZOKU_MEI = {'処理区分': '明細処理区分'}

    def __init__(self, con=None, sousa=None, db=None, kyou=None):
        self.con, self.db, self.sousa = con, db, sousa
        self._kyou = kyou
        self.画面 = vld.Gamen(画面定義, sousa)
        self.END_FLG = ''
        self.IDX9 = 1
        self.WK_KAKKBN = '1'
        # 制御・作業域（FLG-AREA／SAVE-AREA／INDEX-AREA・132行〜）
        self.ERR_FLG = 0
        self.CHECK_FLG = ''
        self.SAVE_GROUP = 'GRPB01'
        self.SAVE_MODE = 'NE'
        self.DSP_FUNC = ''
        self.MOVE_CNT = 0
        self.NEW_KOUBAN = 0
        self.LST_KOUBAN = 0
        self.WK_CNT = 0
        self.IDX1 = 0
        self.端末ＩＤ = 'PY'
        # ファイル（FILE-CONTROL・33行〜／bin/gen_fairu.py が起こした表）
        self.ファイル = {}
        if con is not None and db is not None:
            for ronri, (_na, hyo, kagi, _sts) in FAIRU.items():
                self.ファイル[ronri] = fairu.Fairu(con, hyo, kagi, ronri, db=db)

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

        # 画面グループの設定（MOVE 行き画面 TO SAVE-GROUP・368行）
        self.SAVE_GROUP = (str(getattr(self.link, '行き画面', '') or '').strip()
                           or 'GRPB01')

        # 位置項番 − 1 から順読み（386-400行）
        #   START KEY > (位置項番−1) → SEQ-READ ＝ 項番 >= 位置項番 から並べる
        ichi = int(getattr(self.link, '位置項番', 0) or 0) - 1
        if ichi <= 0:
            ichi = 0
        self.SAVE_MITKOB = ichi
        self.画面項目設定処理(ichi + 1)

    # ================================================================
    #  画面項目設定処理（現行の同名 SECTION）
    # ================================================================
    def 画面項目設定処理(self, kara=None):
        """作業ファイルの項目を、画面の15行へ並べる。

           現行（2275行）は「いま読んでいるレコードから」15行。
           呼ぶ側が READ／START で位置を決めてから PERFORM するので、
           ここでは**並べ始める項番**（その項番を含む）を引数で受ける。
             初期処理  … 位置項番（START KEY > 位置項番−1 と同じ）
             更新のあと … 項番表示(1)（RND-READ で位置づけてから）
        """
        if kara is None:
            kara = int(self.SAVE_MITKOB or 0) + 1
        self.SAVE_MITKOB = int(kara) - 1
        self.画面.gun_shoukyo(2)            # MOVE LOW-VALUE TO 項目表示領域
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
        self.メッセージ設定処理()
        self.画面入力強調処理()
        self.画面出力処理()
        self.画面入力処理()
        self.画面.seigyo_shokika()              # 制御項目初期化処理（444行）
        self.入力項目チェック処理()

    def 終了処理(self):
        """（453行）CHECK-FLG を空にしてトランザクション終了。"""
        self.CHECK_FLG = ''

    # ── メッセージ設定処理（463行）──────────────────
    def メッセージ設定処理(self):
        self.gs('ＰＦキー', '')
        self.gs('メッセージ', '')
        n = {'GRPB01': 2, 'GRPB15': 4, 'GRPB02': 3}.get(self.SAVE_GROUP)
        if n:
            self.gs('ＰＦキー', self.PFK[n])
        if self.ERR_FLG == 0:
            self.SAVE_MODE = 'NE'
        else:
            self.SAVE_MODE = 'AL'
            self.gs('メッセージ', self.ERR.get(self.ERR_FLG, ''))
        self.ERR_FLG = 0

    # ── 画面入力強調処理（2786行）──────────────────
    def 画面入力強調処理(self):
        """入力できる群だけを明るく（現行は EDIT-STATUS を触る）。

           いまの画面オブジェクトは群ごとの入出力を持っているので、
           ここでは入力待ちの群を憶えるだけにしてある。
        """
        self.強調群 = self.SAVE_GROUP

    def 画面出力処理(self):
        """（490行）WRITE DSP-REC FROM A10060D1"""
        self.画面.kaku('GRPALL')

    def 画面入力処理(self):
        """（515行）READ 画面ファイル。入力待ちの群を読む。"""
        st = self.画面.yomu(self.SAVE_GROUP, self.SAVE_MODE)
        self.DSP_FUNC = getattr(self.画面.sousa, 'func', '') or ''
        return st

    # ── 入力項目チェック処理（540行）────────────────
    def 入力項目チェック処理(self):
        if self.SAVE_GROUP == 'GRPB01':
            self.第１項目群処理()
        elif self.SAVE_GROUP == 'GRPB15':
            self.第１５項目群処理()
        elif self.SAVE_GROUP == 'GRPB02':
            self.第２項目群処理()

    # ================================================================
    #  第１項目群処理（556行）＝ 処理区分を受け付ける
    # ================================================================
    def 第１項目群処理(self):
        self.SAVE_GROUP = 'GRPB01'
        self.link.詰める('行き画面', 'GRPB01')
        f = self.DSP_FUNC
        if f == 'E000':
            ku = self._su_g('明細処理区分')
            if ku == 1:
                self.第１５項目群処理_追加()
            elif ku in (2, 3, 4, 5, 6, 7):
                self.SAVE_GROUP = 'GRPB15'
            elif ku == 8:
                # 科目修正は価格区分が「科目」（"6"）のときだけ（577行）
                if str(self.W010.get('KAKKBN') or '').strip() == '6':
                    self.SAVE_GROUP = 'GRPB15'
                else:
                    self._err(13, '処理区分')
            else:
                self._err(3, '処理区分')
        elif f == 'F005':
            self._modoru('F005', 'GRPA03')
        elif f == 'F006':
            # W020-FLG（項目が1件も無い）のときは次へ行かせない（601行）
            if getattr(self, 'W020_FLG', '') == 'ON':
                self.ERR_FLG = 4
            else:
                self._modoru('F006', 'GRPA04')
        elif f in ('F091', 'F001', 'F092', 'F002'):
            self.スクロール処理()
        else:
            self.ERR_FLG = 1

    # ================================================================
    #  第１５項目群処理（625行）＝ 項番の指定を受け付ける
    # ================================================================
    def 第１５項目群処理(self):
        self.SAVE_GROUP = 'GRPB15'
        self.link.詰める('行き画面', 'GRPB15')
        f = self.DSP_FUNC
        if f == 'E000':
            self.第１５項目群処理_チェック()
        elif f == 'F005':
            for na in ('項番開始', '項番終了', '指定項番', '複写回数'):
                self.gs(na, 0)
            self.SAVE_GROUP = 'GRPB01'
            self.画面項目設定処理(self._su_g('項番表示(1)'))
        elif f in ('F091', 'F001', 'F092', 'F002'):
            self.スクロール処理()
        else:
            self.ERR_FLG = 1

    def 第１５項目群処理_チェック(self):
        """（665行）処理区分ごとに振り分ける。"""
        self.CHECK_FLG = 'ON'
        ku = self._su_g('明細処理区分')
        yaru = {1: self.第１５項目群処理_追加,
                2: self.第１５項目群処理_修正,
                3: self.第１５項目群処理_削除,
                4: self.第１５項目群処理_移動,
                5: self.第１５項目群処理_挿入,
                6: self.第１５項目群処理_複写,
                7: self.第１５項目群処理_函体修正,
                8: self.第１５項目群処理_科目修正}.get(ku)
        if yaru:
            yaru()

    # ── 追加（701行）────────────────────────
    def 第１５項目群処理_追加(self):
        self.link.詰める('項目処理区分', '1')
        lastkb = int(_su(self.W010.get('LASTKB')))
        if lastkb < 999999:
            self.WK_CNT = 0
            self.自動項番判定処理(1, lastkb, 999998)
            self.NEW_KOUBAN = lastkb + self.WK_CNT
            self.link.詰める('項番', self.NEW_KOUBAN)
            self.link.詰める('位置項番', lastkb)          # 96.02.15 ADD FTH
            self._watasu('E000', 'GRPC01', group='GRPB15')
        else:
            self._err(7, '処理区分')

    # ── 修正（737行）────────────────────────
    def 第１５項目群処理_修正(self):
        self.link.詰める('項目処理区分', '2')
        kou = self._su_g('指定項番')
        r = self._awkk_yomu(kou)
        if r is None:
            self._err(2, '指定項番')
            return
        if kou in (0, 999999):
            self._err(2, '指定項番')
            return
        if str(r.get('DELFLG') or '').strip() == '1':
            self._err(8, '指定項番')
            return
        self.link.詰める('項番', kou)
        self.link.詰める('位置項番', kou)                # 96.01.29 ADD FTH
        self._watasu('E000', 'GRPC01', group='GRPB02')

    # ── 削除（787行）────────────────────────
    def 第１５項目群処理_削除(self):
        self.link.詰める('項目処理区分', '3')
        hajime, owari = self._hani()
        if hajime is None:
            self._err(2, '項番開始', '項番終了')
            return
        if not self._hani_aru(hajime, owari):
            return
        # 削除フラグの付加（削除は「印をつける」だけ。消すのは第２項目群）
        self.MOVE_CNT = self._delflg_tateru(hajime, owari)
        self.画面項目設定処理(self._su_g('項番表示(1)'))
        self.CHECK_FLG = ''
        self.SAVE_GROUP = 'GRPB02'

    # ── 移動（886行）────────────────────────
    def 第１５項目群処理_移動(self):
        self.link.詰める('項目処理区分', '4')
        hajime, owari = self._hani()
        if hajime is None:
            self._err(2, '項番開始', '項番終了')
            return
        if not self._hani_aru(hajime, owari):
            return
        self.MOVE_CNT = self._delflg_tateru(hajime, owari)
        self.画面項目設定処理(self._su_g('項番表示(1)'))
        if not self._saki_kimeru(self.MOVE_CNT, hajime, owari):
            return
        self.SAVE_GROUP = 'GRPB02'
        self.CHECK_FLG = ''

    # ── 挿入（1053行）───────────────────────
    def 第１５項目群処理_挿入(self):
        self.link.詰める('項目処理区分', '5')
        kou = self._su_g('指定項番')
        if self._awkk_yomu(kou) is not None:
            self._err(2, '指定項番')          # 既にある項番へは挿せない
            return
        if kou in (0, 999999):
            self._err(2, '指定項番')
            return
        self.link.詰める('項番', kou)
        lastkb = int(_su(self.W010.get('LASTKB')))
        self.link.詰める('位置項番', lastkb if kou > lastkb else kou)
        self._watasu('E000', 'GRPC01', group='GRPB02')

    # ── 複写（1120行）───────────────────────
    def 第１５項目群処理_複写(self):
        self.link.詰める('項目処理区分', '6')
        self.ERR_FLG = 0
        hajime = self._su_g('項番開始')
        r = self._awkk_yomu(hajime)
        if r is None or hajime in (0, 999999):
            self._err(2, '項番開始')
            return
        if self._su_g('複写回数') == 0:
            self.gs('複写回数', 1)
        kaisu = self._su_g('複写回数')
        if not self._saki_kimeru(kaisu, hajime, hajime, erabi='指定項番',
                                 nai_err=11):
            return
        self.SAVE_GROUP = 'GRPB02'
        self.CHECK_FLG = ''

    # ── 函体修正（1222行）─────────────────────
    def 第１５項目群処理_函体修正(self):
        self.link.詰める('項目処理区分', '7')
        kou = self._su_g('指定項番')
        r = self._awkk_yomu(kou)
        if r is None:
            self._err(2, '指定項番')
            return
        if kou in (0, 999999):
            self._err(11, '指定項番')
            return
        kom = str(r.get('KOMKBN_1') or '').strip()
        sei = str(r.get('SEIKBN_1') or '').strip()
        if (kom, sei) not in (('1', '01'), ('1', '02'), ('1', '03'),
                              ('2', '01'), ('2', '02'), ('2', '03')):
            self._err(12, '指定項番')
            return
        if str(r.get('DELFLG') or '').strip() == '1':
            self._err(8, '指定項番')
            return
        self.link.詰める('項番', kou)
        self.link.詰める('位置項番', kou)
        self.link.詰める('リターンコード', '0000')
        self._watasu('E000', 'GRPD01', group='GRPB02')

    # ── 科目修正（1287行）─────────────────────
    def 第１５項目群処理_科目修正(self):
        self.link.詰める('項目処理区分', '8')
        kou = self._su_g('指定項番')
        r = self._awkk_yomu(kou)
        if r is None:
            self._err(2, '指定項番')
            return
        if kou in (0, 999999):
            self._err(11, '指定項番')
            return
        if str(r.get('DELFLG') or '').strip() == '1':
            self._err(8, '指定項番')
            return
        if str(r.get('KOMKBN_1') or '').strip() not in ('1', '2'):
            self._err(2, '指定項番')
            return
        self.link.詰める('項番', kou)
        self.link.詰める('位置項番', kou)
        self.link.詰める('リターンコード', '0000')
        self._watasu('E000', 'GRPE01', group='GRPB02')

    # ── 削除フラグの解除（1348行）───────────────
    def 第１５項目群処理_解除(self, hajime, owari):
        f = self.ファイル['AWKKFL1']
        if f.yomu(self.見積ナンバー, hajime) != fairu.SEIJOU:
            return
        while True:
            kou = int(_su(f['MITKOB']))
            if kou > owari or kou == 999999:
                break
            f['DELFLG'] = ' '
            self.AWKKFL1_REWRITE_RTN()
            if f.tsugi() != fairu.SEIJOU:
                break

    # ================================================================
    #  第２項目群処理（1369行）＝ 指定を受けて実際に更新する
    # ================================================================
    def 第２項目群処理(self):
        self.SAVE_GROUP = 'GRPB02'
        self.link.詰める('行き画面', 'GRPB02')
        f = self.DSP_FUNC
        hajime = self._su_g('項番開始')
        owari = self._su_g('項番終了') or hajime
        if f == 'E000':
            ku = self._su_g('明細処理区分')
            if ku == 3:
                self.第２項目群処理_削除(hajime, owari)
            elif ku == 4:
                self.第２項目群処理_移動(hajime, owari)
            elif ku == 6:
                self.第２項目群処理_複写(hajime)
            else:
                # 修正／挿入／函体修正／科目修正は子画面が済んで戻った合図
                self.END_FLG = 'ON'
            if self.END_FLG != 'ON':
                for na in ('項番開始', '項番終了', '指定項番', '複写回数'):
                    self.gs(na, 0)
                self.画面項目設定処理(self._su_g('項番表示(1)'))
                self.SAVE_GROUP = 'GRPB01'
        elif f == 'F005':
            ku = self._su_g('明細処理区分')
            if ku in (3, 4):
                self.第１５項目群処理_解除(hajime, owari)   # 削除フラグの解除
            self.画面項目設定処理(self._su_g('項番表示(1)'))
            self.SAVE_GROUP = 'GRPB15'
        else:
            self.ERR_FLG = 1

    # ── 第２項目群処理－削除（1557行）────────────────
    def 第２項目群処理_削除(self, hajime, owari):
        """削除フラグの立った項目を、金額ゼロにして鑑から差し引く。

           現行は「レコードを消す」のではなく **数量・単価・金額をゼロ**にし、
           明細側にも削除フラグを立てる（1570-1655行）。
        """
        f = self.ファイル['AWKKFL1']
        if f.hajime(self.見積ナンバー, hajime) != fairu.SEIJOU:
            return
        if f.tsugi() != fairu.SEIJOU:
            return
        while (str(f['MITUNO'] or '').strip() == self.見積ナンバー
               and int(_su(f['MITKOB'])) != 999999
               and int(_su(f['MITKOB'])) <= owari):
            kou = int(_su(f['MITKOB']))
            # 科目金額は鑑から差し引くので、ゼロにする前に控える（1606行）
            hiku = {k: _su(f[k]) for k in ('KENSA__1', 'SEKEI__1', 'KOJOKE_1',
                                           'UNTIN__1', 'HANKAN_1')}
            f['SURYO__1'] = 0
            for atama in ('SETAN', 'DCTKI', 'HAKIN', 'MITAN', 'KMKIN'):
                for i in range(1, 7):
                    f['%s%d_1' % (atama, i)] = 0
            self.AWKKFL1_REWRITE_RTN()
            # 鑑ファイル更新（1605行）科目金額を差し引く
            self._kagami_kamoku(hiku, hiku_suru=True)
            # 明細ファイル更新（1620行）削除フラグ＋金額ゼロ
            self._meisai_kesu(kou)
            if f.tsugi() != fairu.SEIJOU:
                break

    # ── 第２項目群処理－移動（1457行）────────────────
    def 第２項目群処理_移動(self, hajime, owari):
        """移動元を新しい項番へ写し、元を消す（1457-1553行）。"""
        f = self.ファイル['AWKKFL1']
        new_kouban = self.NEW_KOUBAN
        idx5 = 1
        wk = hajime - 1
        while idx5 <= self.MOVE_CNT:
            self.LST_KOUBAN = new_kouban
            # START-GRT（KEY > ）＝いま見た項番の次から（1474行）
            if f.hajime(self.見積ナンバー, wk, ijou=False) != fairu.SEIJOU:
                break
            if f.tsugi() != fairu.SEIJOU:
                break
            wk = int(_su(f['MITKOB']))
            if (str(f['MITUNO'] or '').strip() != self.見積ナンバー
                    or wk > owari or wk == 999999):
                break
            del_kouban = wk
            # 新しい項番で書く（1478行）
            f['MITKOB'] = new_kouban
            f['DELFLG'] = ' '
            self.AWKKFL1_WRITE_RTN()
            # 明細も新しい項番へ写して、元を消す（1487-1531行）
            self._meisai_utsusu(del_kouban, new_kouban)
            self._meisai_sakujo(del_kouban)
            # 移動元の項目を消す（1534行）
            if f.yomu(self.見積ナンバー, del_kouban) == fairu.SEIJOU:
                f.kesu(self.見積ナンバー, del_kouban)
            self._lastkb_nobasu()
            new_kouban += self.WK_CNT
            idx5 += 1

    # ── 第２項目群処理－複写（1661行）────────────────
    def 第２項目群処理_複写(self, hajime):
        """開始項番の1件を、複写回数ぶん新しい項番へ写す（1661-1740行）。"""
        f = self.ファイル['AWKKFL1']
        kaisu = self._su_g('複写回数') or 1
        new_kouban = self.NEW_KOUBAN
        for _ in range(kaisu):
            self.LST_KOUBAN = new_kouban
            if f.yomu(self.見積ナンバー, hajime) != fairu.SEIJOU:
                break
            # INITIALIZE W020-NOTBL(2)／製番・受光をクリア（1670-1676行）
            self._notbl2_kesu(f, 'AWKKFP')
            f['SEIBAN'] = ' '
            f['JYUKOU'] = 0
            f['STATUS'] = '0'
            f['MITKOB'] = new_kouban
            self.AWKKFL1_WRITE_RTN()
            # 鑑ファイル更新（1683行）科目金額を足す
            tasu = {k: _su(f[k]) for k in ('KENSA__1', 'SEKEI__1', 'KOJOKE_1',
                                           'UNTIN__1', 'HANKAN_1')}
            self._kagami_kamoku(tasu, hiku_suru=False)
            # 明細も写す（1695行）
            self._meisai_utsusu(hajime, new_kouban, notbl2=True)
            self._lastkb_nobasu()
            new_kouban += self.WK_CNT

    # ================================================================
    #  スクロール処理（2163行）
    # ================================================================
    def スクロール処理(self):
        self.CHECK_FLG = 'ON'
        f = self.ファイル['AWKKFL1']
        if self.DSP_FUNC in ('F091', 'F001'):
            # 前頁（2169行）いまの先頭から15件さかのぼる
            saki = self._su_g('項番表示(1)')
            mae = self._hiku('SELECT %s FROM %s WHERE %s = ? AND %s < ?'
                             ' ORDER BY %s DESC'
                             % (self.db.Q('MITKOB'), self.db.Q('AWKKFP'),
                                self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                                self.db.Q('MITKOB')),
                             (self.見積ナンバー, saki))
            mae = [int(_su(dict(r)['MITKOB'])) for r in mae]
            mae = [x for x in mae if x != 0]
            if len(mae) < 2:
                self.ERR_FLG = 5                 # 先頭ページです
                return
            atama = mae[min(len(mae), self.GYOSU) - 1]
            self.CHECK_FLG = ''
            self.画面項目設定処理(atama)
        else:
            # 次頁（2217行）いまの15行目の次から
            sue = self._su_g('項番表示(%d)' % self.GYOSU)
            if sue == 0 or f.yomu(self.見積ナンバー, sue) != fairu.SEIJOU:
                self.ERR_FLG = 6                 # 最終ページです
                return
            self.CHECK_FLG = ''
            self.画面項目設定処理(sue + 1)

    # ================================================================
    #  自動項番判定処理（2250行）
    # ================================================================
    def 自動項番判定処理(self, cnt, hajime, owari):
        """刻み（100→10→1）のうち、cnt 件ぶん入るいちばん大きいものを選ぶ。

           入らなければ WK-CNT は 0 のまま、IDX1 は 999 にならない
           （呼ぶ側はそれを「移動先の行数が足りません」とする）。
        """
        self.WK_CNT = 0
        self.IDX1 = 1
        while self.IDX1 <= 3:
            kizami = self.ADD_NO[self.IDX1 - 1]
            ima = (owari - hajime) // kizami
            if ima <= 0 or ima < cnt:
                self.IDX1 += 1
            else:
                self.WK_CNT = kizami
                self.IDX1 = 999
                return
        return

    # ================================================================
    #  ファイル更新処理（1745行）
    # ================================================================
    def AWKGFL1_REWRITE_RTN(self):
        f = self.ファイル['AWKGFL1']
        if f.kakinaosu() not in (fairu.SEIJOU, '22'):
            raise Abend('AWKGFL1', 'REWRITE', f.status)

    def AWKKFL1_REWRITE_RTN(self):
        f = self.ファイル['AWKKFL1']
        f['UPDDAY'] = self.WK_YMD
        f['UPDTIM'] = self.WK_TIME
        f['WSID'] = self.端末ＩＤ
        if f.kakinaosu() not in (fairu.SEIJOU, '22'):
            raise Abend('AWKKFL1', 'REWRITE', f.status)

    def AWKKFL1_WRITE_RTN(self):
        f = self.ファイル['AWKKFL1']
        f['CRTDAY'] = self.WK_YMD
        f['UPDDAY'] = self.WK_YMD
        f['UPDTIM'] = self.WK_TIME
        f['WSID'] = self.端末ＩＤ
        if f.kaku() not in (fairu.SEIJOU, '22'):
            raise Abend('AWKKFL1', 'WRITE', f.status)

    def AWKMFL1_REWRITE_RTN(self):
        f = self.ファイル['AWKMFL1']
        f['UPDDAY'] = self.WK_YMD
        f['UPDTIM'] = self.WK_TIME
        f['WSID'] = self.端末ＩＤ
        if f.kakinaosu() not in (fairu.SEIJOU, '22'):
            raise Abend('AWKMFL1', 'REWRITE', f.status)

    def AWKMFL1_WRITE_RTN(self):
        f = self.ファイル['AWKMFL1']
        f['CRTDAY'] = self.WK_YMD
        f['UPDDAY'] = self.WK_YMD
        f['UPDTIM'] = self.WK_TIME
        f['WSID'] = self.端末ＩＤ
        if f.kaku() not in (fairu.SEIJOU, '22'):
            raise Abend('AWKMFL1', 'WRITE', f.status)

    # ================================================================
    #  ここから下は、現行の「同じことを何度も書いてある所」をまとめた手伝い
    # ================================================================
    def _err(self, n, *koumoku):
        """ERR-FLG を立て、赤（EDIT-COLOR "R"）とカーソル（"C"）を置く。"""
        self.ERR_FLG = n
        for na in koumoku:
            na = self.ZOKU_MEI.get(na, na)
            try:
                self.画面.zoku(na, 'EDIT-COLOR', 'R')
                self.画面.zoku(na, 'EDIT-CURSOR', 'C')
            except KeyError:
                pass

    def _su_g(self, na):
        """画面の値を数で読む。"""
        return int(_su(self.g(na)))

    def _modoru(self, key, modori):
        """前項目／次項目（ＰＦ５／ＰＦ６）＝ 親へ戻る。"""
        self.link.詰める('キーＩＤ', key)
        self.link.詰める('画面情報',
                        self.画面.rec().decode('cp932', 'replace'))
        self.link.詰める('戻り画面', modori)
        self.END_FLG = 'ON'

    def _watasu(self, key, modori, group):
        """子画面へ渡す（キーＩＤ・画面情報・戻り画面を詰めて抜ける）。"""
        self.link.詰める('キーＩＤ', key)
        self.link.詰める('画面情報',
                        self.画面.rec().decode('cp932', 'replace'))
        self.link.詰める('行番', 0)
        self.link.詰める('戻り画面', modori)
        self.SAVE_GROUP = group
        self.END_FLG = 'ON'
        self.CHECK_FLG = ''

    def _hani(self):
        """項番開始・項番終了を読む。開始が0なら None（現行の OTHER）。"""
        hajime = self._su_g('項番開始')
        owari = self._su_g('項番終了')
        if hajime == 0:
            return None, None
        if owari == 0:
            owari = hajime
            self.gs('項番終了', owari)
        return hajime, owari

    def _hani_aru(self, hajime, owari):
        """開始・終了の項番が実在し、削除済みでないかを見る（805-860行）。"""
        for i, kou in enumerate((hajime, owari)):
            na = '項番開始' if i == 0 else '項番終了'
            r = self._awkk_yomu(kou)
            if r is None:
                self._err(2, na)
                return False
            if str(r.get('DELFLG') or '').strip() == '1':
                self._err(8, na)
                return False
        return True

    def _awkk_yomu(self, kouban):
        """ワーク項目を1件読む（AWKKFL1-RND-READ）。無ければ None。"""
        f = self.ファイル['AWKKFL1']
        if f.yomu(self.見積ナンバー, int(kouban)) != fairu.SEIJOU:
            return None
        return {k: f[k] for k in ('MITUNO', 'MITKOB', 'DELFLG', 'KOMKBN_1',
                                  'SEIKBN_1')}

    def _delflg_tateru(self, hajime, owari):
        """開始〜終了に削除フラグを立て、立てた件数を返す（816／945行）。"""
        f = self.ファイル['AWKKFL1']
        n = 0
        if f.yomu(self.見積ナンバー, hajime) != fairu.SEIJOU:
            return 0
        while True:
            kou = int(_su(f['MITKOB']))
            if (str(f['MITUNO'] or '').strip() != self.見積ナンバー
                    or kou == 999999 or kou > owari):
                break
            f['DELFLG'] = '1'
            n += 1
            self.AWKKFL1_REWRITE_RTN()
            if f.tsugi() != fairu.SEIJOU:
                break
        return n

    def _saki_kimeru(self, cnt, hajime, owari, erabi='指定項番', nai_err=2):
        """移動・複写の「指定項番」を見て、新項番と刻みを決める（968／1210行）。

           入らなければ ERR 9（移動先の行数が足りません）＋削除フラグ解除。
        """
        kou = self._su_g(erabi)
        if kou in (0, 999999):
            self._err(nai_err, erabi)
            self.第１５項目群処理_解除(hajime, owari)
            return False
        # 指定項番の「次」のレコードを見る（START KEY >= → SEQ-READ）
        tsugi = self._hiku1('SELECT %s FROM %s WHERE %s = ? AND %s >= ?'
                            ' ORDER BY %s'
                            % (self.db.Q('MITKOB'), self.db.Q('AWKKFP'),
                               self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                               self.db.Q('MITKOB')),
                            (self.見積ナンバー, kou))
        tsugi_kou = int(_su(tsugi['MITKOB'])) if tsugi else 0
        if tsugi_kou in (kou, 0):
            self._err(2, erabi)
            self.第１５項目群処理_解除(hajime, owari)
            return False
        lastkb = int(_su(self.W010.get('LASTKB')))
        if tsugi_kou == 999999:
            # 最終行への移動／複写＝最終項番から自動発番（1086行）
            self.自動項番判定処理(cnt, lastkb, 999998)
            if self.IDX1 != 999:
                self._err(9, erabi)
                self.第１５項目群処理_解除(hajime, owari)
                return False
            self.NEW_KOUBAN = lastkb + self.WK_CNT
        else:
            self.自動項番判定処理(cnt, kou, tsugi_kou)
            if self.IDX1 != 999:
                self._err(9, erabi)
                self.第１５項目群処理_解除(hajime, owari)
                return False
            self.NEW_KOUBAN = kou
        return True

    def _kagami_kamoku(self, atai, hiku_suru):
        """鑑の科目金額（KAMKIN_1〜5）を足す／引く（1605／1683行）。"""
        g = self.ファイル['AWKGFL1']
        if g.yomu(self.見積ナンバー) != fairu.SEIJOU:
            return
        kumi = (('KENSA__1', 'KAMKIN_1'), ('SEKEI__1', 'KAMKIN_2'),
                ('KOJOKE_1', 'KAMKIN_3'), ('UNTIN__1', 'KAMKIN_4'),
                ('HANKAN_1', 'KAMKIN_5'))
        for moto, saki in kumi:
            ima = _su(g[saki])
            g[saki] = ima - atai[moto] if hiku_suru else ima + atai[moto]
        self.AWKGFL1_REWRITE_RTN()
        self.W010 = {k: g[k] for k in self.W010} if self.W010 else self.W010

    def _lastkb_nobasu(self):
        """最終項番（LASTKB）を伸ばす（1528／1726行・93.04.27 ADD）。"""
        g = self.ファイル['AWKGFL1']
        if g.yomu(self.見積ナンバー) != fairu.SEIJOU:
            return
        if self.LST_KOUBAN > int(_su(g['LASTKB'])):
            g['LASTKB'] = self.LST_KOUBAN
            self.AWKGFL1_REWRITE_RTN()
            if self.W010:
                self.W010['LASTKB'] = self.LST_KOUBAN

    def _meisai_kesu(self, kouban):
        """明細に削除フラグを立て、金額・数量をゼロにする（1620-1650行）。"""
        m = self.ファイル['AWKMFL1']
        # START-GRT（KEY > 行番0）＝この項番の明細を先頭から（1626行）
        if m.hajime(self.見積ナンバー, kouban, 0,
                    ijou=False) != fairu.SEIJOU:
            return
        if m.tsugi() != fairu.SEIJOU:
            return
        while (str(m['MITUNO'] or '').strip() == self.見積ナンバー
               and int(_su(m['MITKOB'])) == kouban):
            m['DELFLG'] = '1'
            for i in range(1, 7):
                m['KINGA%d_1' % i] = 0
            m['SURYO__1'] = 0
            self.AWKMFL1_REWRITE_RTN()
            if m.tsugi() != fairu.SEIJOU:
                break

    def _meisai_utsusu(self, moto, saki, notbl2=False):
        """明細を別の項番へ写す（1493／1700行）。"""
        m = self.ファイル['AWKMFL1']
        if m.hajime(self.見積ナンバー, moto, 0,
                    ijou=False) != fairu.SEIJOU:         # START-GRT
            return
        if m.tsugi() != fairu.SEIJOU:
            return
        while (str(m['MITUNO'] or '').strip() == self.見積ナンバー
               and int(_su(m['MITKOB'])) == moto):
            if notbl2:
                self._notbl2_kesu(m, 'AWKMFP')
            m['MITKOB'] = saki
            self.AWKMFL1_WRITE_RTN()
            if m.tsugi() != fairu.SEIJOU:
                break

    def _meisai_sakujo(self, kouban):
        """移動元の明細を消す（1517行）。"""
        m = self.ファイル['AWKMFL1']
        if m.hajime(self.見積ナンバー, kouban, 0,
                    ijou=False) != fairu.SEIJOU:         # START-GRT
            return
        if m.tsugi() != fairu.SEIJOU:
            return
        while (str(m['MITUNO'] or '').strip() == self.見積ナンバー
               and int(_su(m['MITKOB'])) == kouban):
            gyo = m['GYOBAN']
            if m.tsugi() != fairu.SEIJOU:
                m.kesu(self.見積ナンバー, kouban, gyo)
                break
            m.kesu(self.見積ナンバー, kouban, gyo)

    def _notbl2_kesu(self, f, hyo):
        """INITIALIZE W0x0-NOTBL(2) ＝ 2つめの繰返し（_2）をクリアする。

           現行のレコードは同じ形の枠が2組（_1／_2）あり、複写・移動では
           2組目だけを初期化している（1670／1699行）。
        """
        try:
            retsu = self.db.retsu_mei(self.con, hyo)
        except Exception:                               # noqa: BLE001
            return
        for na in retsu:
            if na.endswith('_2'):
                try:
                    f[na] = 0
                except Exception:                       # noqa: BLE001
                    pass

    @property
    def WK_YMD(self):
        k = self._kyou or datetime.datetime.now()
        return '%04d%02d%02d' % (k.year, k.month, k.day)

    @property
    def WK_TIME(self):
        k = self._kyou or datetime.datetime.now()
        return '%02d%02d%02d' % (k.hour, k.minute, k.second)
