# -*- coding: utf-8 -*-
"""A10070PO（項目明細処理）。工程11-1 の子6本のうちの1本。

   現行 A10070PO.COB（4,916行）を写したもの。段落名・判定の順番は現行のまま。
   行番号を註に残してあるので、迷ったら現物の同じ行を見ること。

   ■ 全体の形（主処理 SECTION・481行）
       PERFORM 初期処理
       PERFORM 画面制御処理 UNTIL END-FLG = "ON"
       PERFORM 終了処理
       EXIT PROGRAM

   ■ 画面とファイル
       画面     A10070D1（ヘッダ19＋明細6×10行＋入力13＝92項目・9,984バイト）
                … gamen_a10070d1.py（bin/gen_gamen_kurikaesi.py が生成）
       ファイル 作業ファイル AWKGFP（鑑）・AWKKFP（項目）・AWKMFP（明細）
                マスタ CSHKMP（製品区分）・ANAMMP（名称）・ATYUMP（中分類）

   ■ **作業ファイルを読む**（項目画面 A10060PO と同じ）
     本ファイル（AJBGFP／AJBKFP／AJBMFP）ではなく作業ファイルを読む。
     `mitsumori.yomikomi()` が写しを受け持つ。

   ■ この画面がしている「積算」（現物 4036行〜）
     明細（部品）を1件ずつ読んで積み上げる。これが積算の実体。

         部品コードの上2桁       積み上げ先
         ─────────────────────────────────────────────
         空白・"95"              計上しない
         "90"（ダクト）          ダクト金額 WK-DCTKI(1〜6)
                                 ＋ダクト工数・ダクト重量
         それ以外（部品）        積算単価 WK-SETAN(1〜6)
                                 ＋組立工数・組立重量・設計工数
         ＊削除フラグ "1" の行は計上しない

     そのあと、製品区分が "02"／"03" で価格区分が "2" のときだけ
     中分類マスタの歩掛率を掛け（ROUNDED）、

         積算単価 ＝ 積算単価(価格区分) ＋ ダクト金額(価格区分) ＋ 発行金額

     工数は 0.9 を足して切り捨て（＝0.1以上の端数は切り上げ）。

   ■ いまどこまで出来ているか
       **表示まで**（初期処理・明細項目設定処理・画面項目設定処理）。
       入力（第２５項目群処理の追加／修正／削除／移動／挿入、部品の
       積み上げ直し＝見積単価設定処理）はこれから。出来ていない段落は
       未実装 を投げる（黙って素通りさせない）。

       ＊見積単価設定処理（4413行）は、現行でも INPUT-FLG = "ON"
         （＝人が入力して戻ってきたとき）しか通らない。初回表示では
         項目ファイルの見積単価・見積金額をそのまま出すのが現行の動き。
"""
from decimal import Decimal

from . import vld
from . import arith
from . import fairu
from . import gamen_a10070d1 as 画面定義
from .fairu_a10070po import FAIRU


class Abend(Exception):
    """異常終了処理（4888行）。"""

    def __init__(self, fl, mode, sts):
        super().__init__('A10070PO %s %s STATUS=%s' % (fl, mode, sts))


class 未実装(Exception):
    """まだ写していない段落。**黙って素通りさせない**ための印。"""

    def __init__(self, danraku, gyo):
        super().__init__('%s（現行 %d行）' % (danraku, gyo))
        self.danraku, self.gyo = danraku, gyo


class ExitProgram(Exception):
    """COBOL の EXIT PROGRAM。親（A10010PO）へ戻る。"""


def _su(v):
    """数として読む（空白・None は 0）。"""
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


class A10070PO:
    """項目明細処理。"""

    PGMID = 'A10070PO'
    GYOSU = 10                    # 画面に出る明細の行数（現行 IDX2 > 10）

    # 行番号テーブル（NUMBER-AREA）項目画面と同じ刻み
    ADD_NO = (100, 10, 1)

    # メッセージ（ERR-ITEM・197-243行）添字は ERR-FLG と同じ1始まり
    ERR = {
        1: '無効なキーが押されました！',
        2: '指定できない行番です',
        3: 'コードが存在しません',
        4: '項目レコードが存在しません',
        5: '先頭ページです',
        6: '最終ページです',
        7: 'この行には挿入できません',
        8: '削除済みの行番です',
        9: '移動先の行数が足りません',
        10: '変更できない項目区分です',
        11: '変更できない製品区分です',
        12: '展開できない数量です',
        13: '項目に誤りがあります',
        14: 'セット数と部品数の関係に誤りがあります',
        15: '製品区分と部品コードの関係に誤りがあります',
    }
    # ＰＦキーの案内（PF-ITEM・246-261行）
    PFK = {
        1: 'ＰＦ５：前項目　ＰＦ６：次項目',
        2: 'ＰＦ５：前項目　ＰＦ６：次項目　↑：前頁　↓：次頁',
        3: 'ＰＦ５：前項目',
        4: 'ＰＦ５：前項目　↑：前頁　↓：次頁',
        5: '',
    }

    def __init__(self, con=None, sousa=None, db=None, kyou=None):
        self.con, self.db, self.sousa = con, db, sousa
        self._kyou = kyou
        self.画面 = vld.Gamen(画面定義, sousa)
        self.END_FLG = ''
        self.IDX9 = 1
        self.WK_KAKKBN = 1
        self.INPUT_FLG = ''
        # 計算エリア（現物 KEISAN-AREA・1〜6 の表）
        self.WK_SETAN = [Decimal(0)] * 7       # 添字1〜6を使う
        self.WK_SETAN2 = [Decimal(0)] * 7
        self.WK_DCTKI = [Decimal(0)] * 7
        self.WK_MITAN = [Decimal(0)] * 7
        self.WK_KMKIN = [Decimal(0)] * 7
        self.WK_KOSU1 = self.WK_KOSU2 = self.WK_KOSU3 = Decimal(0)
        self.WK_JYURYO1 = self.WK_JYURYO2 = Decimal(0)
        self.WK_BHNCNT = self.WK_DCTCNT = 0
        # 制御・作業域（FLG-AREA／SAVE-AREA／INDEX-AREA・190行〜）
        self.ERR_FLG = 0
        self.CHECK_FLG = ''
        self.SAVE_GROUP = 'GRPC25'
        self.SAVE_MODE = 'NE'
        self.DSP_FUNC = ''
        self.MOVE_CNT = 0
        self.NEW_GYOBAN = 0
        self.LST_GYOBAN = 0
        self.WK_CNT = 0
        self.IDX1 = 0
        self.W030_FLG = ''
        self.端末ＩＤ = 'PY'
        # ファイル（FILE-CONTROL・43行〜／bin/gen_fairu.py が起こした表）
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
    #  主処理（481行）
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
    #  初期処理（493行）
    # ================================================================
    def 初期処理(self):
        import datetime
        kyou = self._kyou or datetime.datetime.now()
        # ACCEPT DATE-AREA FROM DATE（499行）＝ YYMMDD
        self.gs('システム日付',
                '%02d%02d%02d' % (kyou.year % 100, kyou.month, kyou.day))
        self.画面.seigyo_shokika()                 # 制御項目初期化処理（516行）

        self.見積ナンバー = str(getattr(self.link, '見積ナンバー', '') or '').strip()
        self.項番 = int(_su(getattr(self.link, '項番', 0)))
        self.頁番号 = int(_su(getattr(self.link, '頁番号', 0)))

        # 掛率マスタの読込み（AKAKML1-RND-READ・522行）は
        # 見積単価設定処理でしか使わないので、表示だけの今は引かない。

        # 鑑ファイルの読込み（525行）
        Q = self.db.Q
        g = self._hiku1('SELECT * FROM %s WHERE %s = ?'
                        % (Q('AWKGFP'), Q('MITUNO')), (self.見積ナンバー,))
        self.W010 = g or {}
        k = str((g or {}).get('KAKKBN') or '').strip()
        self.WK_KAKKBN = int(k) if k.isdigit() and 1 <= int(k) <= 6 else 1
        for i, na in enumerate(('配電盤', '制御盤', '分電盤', 'その他'), start=1):
            self.gs(na, (g or {}).get('KAKRIT_%d' % i))

        self.SAVE_GROUP = str(getattr(self.link, '行き画面', '') or '').strip()
        self.明細区分 = '1'
        self.INPUT_FLG = ''

        # ダミーレコードの付加（540-590行）は、本来「この見積の端」を
        # 作業ファイルに置いて順読みの行き止まりにするためのもの。
        # 表示だけの今は読む範囲を SQL で絞るので要らない。書き込みも
        # しない（＝現データを変えない）。入力を入れるときに戻す。

        # 明細項目設定処理（646行）
        self.明細項目設定処理()
        self.INPUT_FLG = ''

        # 明細画面の表示（648-652行）
        self.SAVE_MITUNO = self.見積ナンバー
        self.SAVE_MITKOB = self.項番
        self.画面項目設定処理()
        self.頁番号 = 0

    # ================================================================
    #  明細項目設定処理（4036行）＝ヘッダと積算
    # ================================================================
    def 明細項目設定処理(self):
        Q = self.db.Q
        # 項目ファイルの読込み（4041行）
        w020 = self._hiku1('SELECT * FROM %s WHERE %s = ? AND %s = ?'
                           % (Q('AWKKFP'), Q('MITUNO'), Q('MITKOB')),
                           (self.見積ナンバー, self.項番))
        self.W020 = w020 or {}
        if not w020:
            # WHEN OTHER（4270行）＝項目が無い。積算単価 0・項番だけ出す。
            self.gs('項番表示', self.項番)
            self.gs('積算単価', 0)
            self.項目なし = True
            return
        self.項目なし = False

        # 画面項目のセット（4044行）
        self.gs('項番表示', self.項番)
        self.gs('項目区分', w020.get('KOMKBN_1'))
        seikbn = str(w020.get('SEIKBN_1') or '').strip()
        self.gs('製品区分', w020.get('SEIKBN_1'))
        self.gs('見積書用品名', w020.get('MITSEM_1'))
        self.gs('品名', w020.get('SEIMEI_1'))
        self.gs('数量', w020.get('SURYO__1'))
        self.gs('単位区分', w020.get('TANICD_1'))
        self.gs('掛率', w020.get('KOMRIT_1'))
        for i in range(1, 7):
            self.WK_MITAN[i] = _su(w020.get('MITAN%d_1' % i))
            self.WK_KMKIN[i] = _su(w020.get('KMKIN%d_1' % i))

        # 製品区分の表示（4070行・CSHKML1-RND-READ）
        r = self._hiku1('SELECT * FROM %s WHERE %s = ?'
                        % (Q('CSHKMP'), Q('SEIKBN')), (seikbn,)) if seikbn else None
        self.gs('製品区分表示', (r or {}).get('SRYAKU') or '')

        # 単位の表示（4080行・ANAMML1-RND-READ 区分"01"）
        self.gs('単位名称', self._namae('01', w020.get('TANICD_1')))

        # 明細ファイルの読込み（積算単価の再計算・4090行）
        self.部品積み上げ()

        # 工数の表示（切り上げ・4182行）
        #   WK-KOSUA/B は PIC 9(04)（整数）なので、0.9 を足して詰めると
        #   0.1 以上の端数が切り上がる。
        kosua = arith.trunc(self.WK_KOSU1 + Decimal('0.9'), 0)
        kosub = arith.trunc(self.WK_KOSU2 + Decimal('0.9'), 0)
        ehakko = _su(w020.get('EHAKKO_1'))
        if seikbn in ('01', '02', '03'):
            kosu = kosua + kosub + ehakko
        else:
            kosu = (kosua + kosub) * _su(w020.get('SURYO__1')) + ehakko
        self.gs('工数', arith.trunc(kosu, 0))

        # 歩掛率と積算単価は 部品積み上げ の末尾でやる（4196／4240／4380行）

        # 見積単価の算出（4262行）は INPUT-FLG = "ON" のときだけ。
        if self.INPUT_FLG == 'ON':
            raise 未実装('見積単価設定処理', 4413)
        # 見積単価，見積金額の表示（4266行）
        self.gs('見積単価', self.WK_MITAN[self.WK_KAKKBN])
        self.gs('見積金額', self.WK_KMKIN[self.WK_KAKKBN])

    def 部品積み上げ(self):
        """明細（部品）を1件ずつ読んで積み上げる（現物 4285行＝部品積み上げ処理）。

           ★先頭で積算域を**まっさらにする**（現物 4294行の INITIALIZE）。
             2026-12-22 まではこれが抜けていた。表示だけのうちは1回しか
             呼ばないので表に出なかったが、削除・移動のあとに積み上げ直す
             （第６項目群処理）と二重に足してしまう。
        """
        # INITIALIZE SEKISAN-AREA／DAKUTO-AREA／WK-KOSU1-3／WK-BHNCNT ほか
        self.WK_SETAN = [Decimal(0)] * 7
        self.WK_SETAN2 = [Decimal(0)] * 7
        self.WK_DCTKI = [Decimal(0)] * 7
        self.WK_KOSU1 = self.WK_KOSU2 = self.WK_KOSU3 = Decimal(0)
        self.WK_JYURYO1 = self.WK_JYURYO2 = Decimal(0)
        self.WK_BHNCNT = self.WK_DCTCNT = 0
        Q = self.db.Q
        retsu = ('GYOBAN', 'DELFLG', 'PARTCD_1', 'DTYBCD_1', 'SURYO__1',
                 'KINGA1_1', 'KINGA2_1', 'KINGA3_1', 'KINGA4_1',
                 'KINGA5_1', 'KINGA6_1', 'JYURYO', 'KUKOSU', 'SEKOSU')
        seikbn = str((self.W020 or {}).get('SEIKBN_1') or '').strip()
        # START-GRT（GYOBAN = ZERO より大きい）＋ 順読み
        gyo = self._hiku(
            'SELECT %s FROM %s WHERE %s = ? AND %s = ? AND %s > 0 ORDER BY %s'
            % (', '.join(Q(x) for x in retsu), Q('AWKMFP'), Q('MITUNO'),
               Q('MITKOB'), Q('GYOBAN'), Q('GYOBAN')),
            (self.見積ナンバー, self.項番))
        for r in gyo:
            d = dict(r)
            if str(d.get('DELFLG') or '').strip() == '1':
                continue
            atama = str(d.get('PARTCD_1') or '')[:2]
            suryo = _su(d.get('SURYO__1'))
            if atama.strip() == '' or atama == '95':
                continue                               # 部品以外は計上しない
            if atama == '90':                          # ダクト
                dtybcd = str(d.get('DTYBCD_1') or '').strip()
                if seikbn in ('01', '02', '03') and dtybcd == '':
                    # 現行は AWKMFL1-DELETE-RTN（作業ファイルから消す）。
                    # 表示だけの今は計上しないだけにする（現データは変えない）。
                    continue
                for i in range(1, 7):
                    self.WK_DCTKI[i] += _su(d.get('KINGA%d_1' % i))
                self.WK_DCTCNT += 1
                self.WK_JYURYO2 += _su(d.get('JYURYO')) * suryo
                self.WK_KOSU2 += _su(d.get('KUKOSU')) * suryo
            else:                                      # 部品
                for i in range(1, 7):
                    self.WK_SETAN[i] += _su(d.get('KINGA%d_1' % i))
                self.WK_BHNCNT += 1
                self.WK_JYURYO1 += _su(d.get('JYURYO')) * suryo
                self.WK_KOSU1 += _su(d.get('KUKOSU')) * suryo
                self.WK_KOSU3 += _su(d.get('SEKOSU')) * suryo
        self._sekisan_tanka()

    def _sekisan_tanka(self):
        """歩掛率をかけて積算単価を出す（現物 4196／4240／4380行）。"""
        Q = self.db.Q
        w020 = self.W020 or {}
        seikbn = str(w020.get('SEIKBN_1') or '').strip()
        kakkbn = str((self.W010 or {}).get('KAKKBN') or '').strip()
        # 歩掛率（4196行）＝製品区分 02／03 かつ 価格区分 "2" のときだけ
        if seikbn in ('02', '03') and kakkbn == '2':
            # 現行は WK-TYUBCD1（先頭1桁）を "4"／"5" に差し替える（4206行）
            tyu = str(w020.get('TYUBCD_1') or '')
            tyu = (('4' if seikbn == '02' else '5') + tyu[1:]).strip()
            m = self._hiku1('SELECT * FROM %s WHERE RTRIM(%s) = ?'
                            % (Q('ATYUMP'), Q('TYUBCD')), (tyu,))
            if m:
                ho = _su(m.get('HGORIT_1'))
                for i in range(1, 6):          # 現物も (1)〜(5) だけ掛ける
                    self.WK_SETAN2[i] = arith.rounded(self.WK_SETAN[i] * ho, 0)
            else:
                for i in range(1, 6):
                    self.WK_SETAN2[i] = self.WK_SETAN[i]
        else:
            for i in range(1, 6):
                self.WK_SETAN2[i] = self.WK_SETAN[i]
        # 積算単価の表示セット（ダクト金額の加算含む・4240／4382行）
        if 1 <= self.WK_KAKKBN <= 5:
            i = self.WK_KAKKBN
            self.gs('積算単価', self.WK_SETAN2[i] + self.WK_DCTKI[i]
                    + _su(w020.get('HAKIN%d_1' % i)))

    def _namae(self, kbn, cd):
        """名称マスタ（ANAMMP）から略称を引く。無ければ空白。"""
        cd = str(cd or '').strip()
        if not cd:
            return ''
        Q = self.db.Q
        # ■ 桁合わせの空白に注意（2026-12-13）
        #   ＡＮＡＭＭＰ の名称コードは X(06)。現行は MOVE で左詰め＋空白
        #   埋めになる。ＳＱＬ Ｓｅｒｖｅｒ の char は桁まで空白で埋めて
        #   比べるので '1' でも当たるが、**ＳＱＬｉｔｅ は埋めない**ので
        #   当たらない（単位名称が空白になっていた）。RTRIM で両方そろえる。
        r = self._hiku1('SELECT * FROM %s WHERE %s = ? AND RTRIM(%s) = ?'
                        % (Q('ANAMMP'), Q('NAMKBN'), Q('NAMCD')), (kbn, cd))
        if not r:
            return ''
        for k in ('RYAKU', 'NAMRYA', 'RYAKUM'):
            if k in r:
                return r[k]
        return ''

    # ================================================================
    #  画面項目設定処理（3995行）＝明細10行
    # ================================================================
    def 画面項目設定処理(self):
        Q = self.db.Q
        retsu = ('GYOBAN', 'DELFLG', 'MESKBN_1', 'SETCD__1', 'PARTCD_1',
                 'NAME___1', 'SURYO__1')
        sql = ('SELECT %s FROM %s WHERE %s = ? AND %s = ? AND %s >= ? ORDER BY %s'
               % (', '.join(Q(x) for x in retsu), Q('AWKMFP'), Q('MITUNO'),
                  Q('MITKOB'), Q('GYOBAN'), Q('GYOBAN')))
        sql = self.db.kagiri_sql(sql, self.GYOSU)
        gyo = self._hiku(sql, (self.SAVE_MITUNO, self.SAVE_MITKOB, self.頁番号))

        idx2 = 1
        for r in gyo:
            d = dict(r)
            self.gs('行番号表示(%d)' % idx2, d.get('GYOBAN'))
            self.gs('明細区分表示(%d)' % idx2, d.get('MESKBN_1'))
            self.gs('セットコード表示(%d)' % idx2, d.get('SETCD__1'))
            self.gs('部品コード表示(%d)' % idx2, d.get('PARTCD_1'))
            self.gs('部品名表示(%d)' % idx2, d.get('NAME___1'))
            self.gs('数量表示(%d)' % idx2, d.get('SURYO__1'))
            # 削除フラグが立っていたら赤（現行は EDIT-COLOR に "R"）
            if str(d.get('DELFLG') or '').strip() == '1':
                for na in ('行番号表示', '明細区分表示', 'セットコード表示',
                           '部品コード表示', '部品名表示', '数量表示'):
                    self.画面.zoku('%s(%d)' % (na, idx2), 'EDIT-COLOR', 'R')
            idx2 += 1
            if idx2 > self.GYOSU:
                break
        self.IDX9 = 1 if idx2 < self.GYOSU + 1 else 2

    # ================================================================
    #  画面制御処理（665行）
    # ================================================================
    def 画面制御処理(self):
        self.メッセージ設定処理()
        self.画面出力処理()
        self.画面入力処理()
        self.画面.seigyo_shokika()              # 制御項目初期化処理（670行）
        self.入力項目チェック処理()

    def 終了処理(self):
        """（679行）CHECK-FLG を空にしてトランザクション終了。"""
        self.CHECK_FLG = ''

    # ── メッセージ設定処理（695行）──────────────────
    def メッセージ設定処理(self):
        self.gs('ＰＦキー', '')
        self.gs('メッセージ', '')
        n = {'GRPC03': 1, 'GRPC02': 2}.get(self.SAVE_GROUP)
        if n is None and self.SAVE_GROUP in ('GRPC01', 'GRPC15', 'GRPC04',
                                             'GRPC05', 'GRPC06', 'GRPC25'):
            n = 3
        if n:
            self.gs('ＰＦキー', self.PFK[n])
        # 現行は誤りのときも SAVE-MODE は "NE" のまま（717行）
        self.SAVE_MODE = 'NE'
        if self.ERR_FLG:
            self.gs('メッセージ', self.ERR.get(self.ERR_FLG, ''))
        self.ERR_FLG = 0

    def 画面出力処理(self):
        """（728行）WRITE DSP-REC FROM A10070D1"""
        self.画面.kaku('GRPALL')

    def 画面入力処理(self):
        """（750行）READ 画面ファイル（DSP-GROUP ← SAVE-GROUP）"""
        st = self.画面.yomu(self.SAVE_GROUP or 'GRPC25', self.SAVE_MODE)
        self.DSP_FUNC = getattr(self.画面.sousa, 'func', '') or ''
        return st

    # ── 入力項目チェック処理（776行）────────────────
    def 入力項目チェック処理(self):
        yaru = {'GRPC01': self.第１項目群処理,
                'GRPC15': self.第１５項目群処理,
                'GRPC02': self.第２項目群処理,
                'GRPC25': self.第２５項目群処理,
                'GRPC03': self.第３項目群処理,
                'GRPC04': self.第４項目群処理,
                'GRPC05': self.第５項目群処理,
                'GRPC06': self.第６項目群処理}.get(self.SAVE_GROUP)
        if yaru:
            yaru()

    # ================================================================
    #  第１項目群処理（802行）＝ 項目区分を受け付ける
    # ================================================================
    def 第１項目群処理(self):
        self.IDX9 = 1
        self.SAVE_GROUP = 'GRPC01'
        self.link.詰める('行き画面', 'GRPC01')
        if self.DSP_FUNC == 'E000':
            ku = str(self.g('項目区分') or '').strip()
            if ku in ('0', '1', '2', '3'):
                self.第１項目群処理_チェック()
                if self.CHECK_FLG != 'ON':
                    self.SAVE_GROUP = 'GRPC15'
            else:
                self._err(3, '項目区分')
        elif self.DSP_FUNC == 'F005':
            self.link.詰める('戻り画面', 'GRPB01')
            self.link.詰める('キーＩＤ', 'F005')
            self.link.詰める('画面情報',
                            self.画面.rec().decode('cp932', 'replace'))
            self.link.詰める('リターンコード', '0000')
            self.END_FLG = 'ON'
            # 追加・挿入の途中で戻ったら、作りかけの項目を消す（835行）
            if str(getattr(self.link, '項目処理区分', '') or '').strip() in ('1', '5'):
                self.項目ファイル削除処理()
        else:
            self.ERR_FLG = 1

    def 第１項目群処理_チェック(self):
        """（846行）項目区分が変えられる組み合わせか。"""
        self.CHECK_FLG = 'ON'
        shori = str(getattr(self.link, '項目処理区分', '') or '').strip()
        ima = str(self.g('項目区分') or '').strip()
        moto = str(self.W020.get('KOMKBN_1') or '').strip()
        if (shori in ('1', '5')
                or (shori == '2' and ima == moto)
                or (shori == '2' and (ima, moto) in (('1', '2'), ('2', '1')))):
            self.CHECK_FLG = ''
        else:
            self._err(10, '項目区分')

    # ================================================================
    #  第１５項目群処理（871行）＝ 製品区分・単位・数量を受け付ける
    # ================================================================
    def 第１５項目群処理(self):
        self.SAVE_GROUP = 'GRPC15'
        self.link.詰める('行き画面', 'GRPC15')
        if self.DSP_FUNC == 'E000':
            if not str(self.g('品名') or '').strip():
                self.gs('品名', self.g('見積書用品名'))     # 93.04.27 ADD
            ku = str(self.g('項目区分') or '').strip()
            if ku in ('1', '2'):
                self.第１５項目群処理_チェック()
                if self.CHECK_FLG != 'ON':
                    self.項目ファイル更新処理()
                    self.gs('明細区分', 1)
                    self.gs('明細処理区分', 1)
                    self.CHECK_FLG = ''
                    # 明細があれば GRPC02、無ければそのまま追加へ（900行）
                    if self._meisai_aru():
                        self.SAVE_GROUP = 'GRPC02'
                    else:
                        self.第２５項目群処理_追加()
            elif ku in ('0', '3'):
                self.SAVE_GROUP = 'GRPC05'
            else:
                self._err(10, '項目区分')
        elif self.DSP_FUNC == 'F005':
            self.SAVE_GROUP = 'GRPC01'
        else:
            self.ERR_FLG = 1

    def 第１５項目群処理_チェック(self):
        """（930行）製品区分→単位→数量 の順に見る。"""
        self.CHECK_FLG = 'ON'
        shori = str(getattr(self.link, '項目処理区分', '') or '').strip()
        sei = str(self.g('製品区分') or '').strip()
        moto = str(self.W020.get('SEIKBN_1') or '').strip()
        if not (shori in ('1', '5')
                or (shori == '2' and sei == moto)
                or (shori == '2' and (sei, moto) in (('02', '03'),
                                                     ('03', '02')))):
            self._err(11, '製品区分')
            return
        # 製品区分マスタ（CSHKML1-RND-READ・943行）
        f = self.ファイル['CSHKML1']
        if f.yomu(sei) != fairu.SEIJOU:
            self._err(3, '製品区分')
            return
        self.gs('製品区分表示', f['SRYAKU'])
        # 単位（ANAMML1-RND-READ・951行）
        tani = str(self.g('単位区分') or '').strip()
        n = self.ファイル['ANAMML1']
        if n.yomu('01', tani) != fairu.SEIJOU:
            self._err(3, '単位区分')
            return
        self.gs('単位名称', n['RYAKU'])
        if int(_su(self.g('掛率'))) == 0:
            self.gs('掛率', 1)
        # 数量（957行）
        suryo = int(_su(self.g('数量')))
        if suryo in (0, 1):
            self.gs('数量', 1)
            self.CHECK_FLG = ''
            return
        if sei not in ('01', '02', '03'):
            self.CHECK_FLG = ''
            return
        if tani in ('2', '4'):
            self.CHECK_FLG = ''
            return
        # 数量ぶんの項番が入るか（自動項番判定・972行）
        self.第５項目群処理_項番チェック()
        self.自動項番判定処理(suryo, self.STR_MITKOB, self.END_MITKOB)
        if self.IDX1 == 999:
            self.CHECK_FLG = ''
        else:
            self._err(12, '数量')

    # ================================================================
    #  第２項目群処理（1017行）＝ 明細処理区分を受け付ける
    # ================================================================
    def 第２項目群処理(self):
        self.SAVE_GROUP = 'GRPC02'
        self.link.詰める('行き画面', 'GRPC02')
        f = self.DSP_FUNC
        if f == 'E000':
            self.gs('明細区分', 1)
            ku = int(_su(self.g('明細処理区分')))
            if ku == 1:
                self.NEW_GYOBAN = 0
                self.第２５項目群処理_追加()
            elif ku in (2, 3, 4, 5):
                self.SAVE_GROUP = 'GRPC25'
            else:
                self._err(13, '明細処理区分')
        elif f == 'F005':
            self.SAVE_GROUP = 'GRPC15'
        elif f == 'F006':
            self._tsugi_koumoku()
        elif f in ('F091', 'F001', 'F092', 'F002'):
            self.スクロール処理()
            self.SAVE_GROUP = 'GRPC02'
        else:
            self.ERR_FLG = 1

    def _tsugi_koumoku(self):
        """（1045行）次項目（ＰＦ６）＝ 価格区分と製品区分で行き先が決まる。"""
        self.link.詰める('キーＩＤ', 'F006')
        self.link.詰める('画面情報',
                        self.画面.rec().decode('cp932', 'replace'))
        self.link.詰める('リターンコード', '0000')
        self.END_FLG = 'ON'
        kak = str(self.W010.get('KAKKBN') or '').strip()
        sei = str(self.g('製品区分') or '').strip()
        bhn = (sei in ('01', '02', '03'))
        if kak == '6':
            if bhn and self.WK_BHNCNT == 0 and self.WK_DCTCNT > 0:
                self.link.詰める('戻り画面', 'GRPE01')
            elif bhn:
                self.link.詰める('戻り画面', 'GRPD01')
            else:
                self.link.詰める('戻り画面', 'GRPE01')
            self.項目ファイル更新処理()
        elif bhn:
            if self.WK_BHNCNT == 0 and self.WK_DCTCNT > 0:
                self.SAVE_GROUP = 'GRPC04'
                self.END_FLG = ''
                self.部品積み上げ()
            else:
                self.link.詰める('戻り画面', 'GRPD01')
                self.項目ファイル更新処理()
        else:
            self.SAVE_GROUP = 'GRPC04'
            self.END_FLG = ''
            self.部品積み上げ()

    # ================================================================
    #  第２５項目群処理（1121行）＝ 行番の指定を受け付ける
    # ================================================================
    def 第２５項目群処理(self):
        self.SAVE_GROUP = 'GRPC25'
        self.link.詰める('行き画面', 'GRPC25')
        f = self.DSP_FUNC
        if f == 'E000':
            ku = int(_su(self.g('明細区分')))
            if ku == 0:
                self.gs('部品コード', '95000')        # 93.04.27 ADD
                self.第２５項目群処理_チェック()
            elif ku == 1:
                self.第２５項目群処理_チェック()
            else:
                self._err(13, '明細区分')
        elif f == 'F005':
            for na in ('明細処理区分', '行番開始', '行番終了', '指定行番'):
                self.gs(na, 0)
            self.SAVE_GROUP = 'GRPC02'
        else:
            self.ERR_FLG = 1

    def 第２５項目群処理_チェック(self):
        """（1158行）明細処理区分ごとに振り分ける。"""
        self.CHECK_FLG = 'ON'
        self.SAVE_GROUP = 'GRPC25'
        ku = int(_su(self.g('明細処理区分')))
        if ku == 1:
            self.NEW_GYOBAN = 0                      # 94.01.07 ADD
            self.第２５項目群処理_追加()
        elif ku == 2:
            self.第２５項目群処理_修正()
        elif ku == 3:
            self.第２５項目群処理_削除()
        elif ku == 4:
            self.第２５項目群処理_移動()
        elif ku == 5:
            self.第２５項目群処理_挿入()

    # ── 追加（1188行）───────────────────────
    def 第２５項目群処理_追加(self):
        self.link.詰める('項目明細処理区分', '1')
        self.SAVE_GROUP = 'GRPC02'
        k = self.ファイル['AWKKFL1']
        if k.yomu(self.見積ナンバー, self.項番) != fairu.SEIJOU:
            self._err(4, '明細処理区分')
            return
        lastgb = int(_su(k['LASTGB']))
        if lastgb >= 99999:
            self._err(7, '明細処理区分')
            return
        self.自動行番判定処理(1, lastgb, 99998)
        if self.NEW_GYOBAN == lastgb:
            if lastgb <= 0:
                self.NEW_GYOBAN = 100
        else:
            self.NEW_GYOBAN = lastgb + self.WK_CNT
        self.CHECK_FLG = ''
        self.W030_FLG = 'ON'
        self.SAVE_GROUP = 'GRPC03'

    # ── 修正（1229行）───────────────────────
    def 第２５項目群処理_修正(self):
        self.link.詰める('項目明細処理区分', '2')
        self.SAVE_GROUP = 'GRPC25'
        gyo = int(_su(self.g('指定行番')))
        m = self.ファイル['AWKMFL1']
        if gyo == 0 or m.yomu(self.見積ナンバー, self.項番, gyo) != fairu.SEIJOU:
            self._err(2, '指定行番')
            return
        setcd = str(m['SETCD__1'] or '').strip()
        partcd = str(m['PARTCD_1'] or '').strip()
        suryo = int(_su(m['SURYO__1']))
        if setcd and not partcd:
            self.gs('部品コード', setcd)
            self.gs('部品数量', suryo)
        elif setcd and partcd:
            # セットの中の部品＝親のセット数で割って出す（1250行）
            self.gs('部品コード', partcd)
            self.gs('部品数量', suryo if suryo else 1)
        else:
            self.gs('部品コード', partcd)
            self.gs('部品数量', suryo)
        self.gs('部品名', m['NAME___1'])
        self.W030_FLG = ''
        self.CHECK_FLG = ''
        self.NEW_GYOBAN = gyo
        self.SAVE_GROUP = 'GRPC03'

    # ── 削除（1291行）───────────────────────
    def 第２５項目群処理_削除(self):
        self.link.詰める('項目明細処理区分', '3')
        self.SAVE_GROUP = 'GRPC25'
        hajime, owari = self._hani()
        if hajime is None:
            self._err(2, '行番開始', '行番終了')
            return
        if not self._hani_aru(hajime, owari):
            return
        self.MOVE_CNT = self._delflg_tateru(hajime, owari)
        self.gs('行番終了', owari)
        self.画面再表示処理(int(_su(self.g('行番号表示(1)'))))
        self.CHECK_FLG = ''
        self.SAVE_GROUP = 'GRPC06'

    # ── 移動（1467行）───────────────────────
    def 第２５項目群処理_移動(self):
        self.link.詰める('項目明細処理区分', '4')
        self.SAVE_GROUP = 'GRPC25'
        hajime, owari = self._hani()
        if hajime is None:
            self._err(2, '行番開始', '行番終了')
            return
        if not self._hani_aru(hajime, owari):
            return
        self.MOVE_CNT = self._delflg_tateru(hajime, owari)
        self.画面再表示処理(int(_su(self.g('行番号表示(1)'))))
        if not self._saki_kimeru(self.MOVE_CNT, hajime, owari):
            return
        self.CHECK_FLG = ''
        self.SAVE_GROUP = 'GRPC06'

    # ── 挿入（1700行）───────────────────────
    def 第２５項目群処理_挿入(self):
        self.link.詰める('項目明細処理区分', '5')
        self.SAVE_GROUP = 'GRPC25'
        gyo = int(_su(self.g('指定行番')))
        if gyo == 0:
            self._err(2, '指定行番')
            return
        m = self.ファイル['AWKMFL1']
        if m.yomu(self.見積ナンバー, self.項番, gyo) == fairu.SEIJOU:
            self._err(2, '指定行番')          # 既にある行には挿せない
            return
        # 前後の行番をみて刻みを決める（1708-1765行）
        mae = self._hiku1('SELECT %s FROM %s WHERE %s=? AND %s=? AND %s<?'
                          ' ORDER BY %s DESC'
                          % (self.db.Q('GYOBAN'), self.db.Q('AWKMFP'),
                             self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                             self.db.Q('GYOBAN'), self.db.Q('GYOBAN')),
                          (self.見積ナンバー, self.項番, gyo))
        ato = self._hiku1('SELECT %s FROM %s WHERE %s=? AND %s=? AND %s>?'
                          ' ORDER BY %s'
                          % (self.db.Q('GYOBAN'), self.db.Q('AWKMFP'),
                             self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                             self.db.Q('GYOBAN'), self.db.Q('GYOBAN')),
                          (self.見積ナンバー, self.項番, gyo))
        if ato is None:
            self._err(7, '指定行番')          # うしろが無い＝挿せない
            return
        self.自動行番判定処理(1, int(_su(mae['GYOBAN'])) if mae else 0,
                              int(_su(ato['GYOBAN'])))
        self.NEW_GYOBAN = gyo
        self.CHECK_FLG = ''
        self.W030_FLG = 'ON'
        self.SAVE_GROUP = 'GRPC03'

    # ── 削除フラグの解除（1799行）───────────────
    def 第２５項目群処理_解除(self, hajime, owari):
        m = self.ファイル['AWKMFL1']
        if m.yomu(self.見積ナンバー, self.項番, hajime) != fairu.SEIJOU:
            return
        while True:
            if (str(m['MITUNO'] or '').strip() != self.見積ナンバー
                    or int(_su(m['MITKOB'])) != self.項番
                    or int(_su(m['GYOBAN'])) > owari):
                break
            m['DELFLG'] = ' '
            self.AWKMFL1_REWRITE_RTN()
            if m.tsugi() != fairu.SEIJOU:
                break

    # ================================================================
    #  第６項目群処理（2834行）＝ 削除・移動を確定する
    # ================================================================
    def 第６項目群処理(self):
        self.SAVE_GROUP = 'GRPC06'
        self.link.詰める('行き画面', 'GRPC06')
        hajime = int(_su(self.g('行番開始')))
        owari = int(_su(self.g('行番終了'))) or hajime
        f = self.DSP_FUNC
        if f == 'E000':
            ku = int(_su(self.g('明細処理区分')))
            if ku == 3:
                self._kakutei_sakujo(hajime, owari)
            elif ku == 4:
                self._kakutei_idou(hajime, owari)
            if ku in (3, 4):
                self.INPUT_FLG = ''
                self.部品積み上げ()
                self.画面再表示処理(int(_su(self.g('行番号表示(1)'))))
                self.SAVE_GROUP = 'GRPC02'
                for na in ('明細処理区分', '行番開始', '行番終了', '指定行番'):
                    self.gs(na, 0)
                self.gs('明細区分', 1)
                self._lastgb_nobasu()
                self.NEW_GYOBAN = 0
        elif f == 'F005':
            ku = int(_su(self.g('明細処理区分')))
            if ku in (3, 4):
                self.第２５項目群処理_解除(hajime, owari)
                self.画面再表示処理(int(_su(self.g('行番号表示(1)'))))
            self.SAVE_GROUP = 'GRPC25'
            self.gs('明細区分', 1)
        else:
            self.ERR_FLG = 1

    def _kakutei_sakujo(self, hajime, owari):
        """削除の確定（2845行）＝金額・数量をゼロにする。"""
        m = self.ファイル['AWKMFL1']
        if m.yomu(self.見積ナンバー, self.項番, hajime) != fairu.SEIJOU:
            return
        while True:
            if (str(m['MITUNO'] or '').strip() != self.見積ナンバー
                    or int(_su(m['MITKOB'])) != self.項番
                    or int(_su(m['GYOBAN'])) > owari):
                break
            for i in range(1, 7):
                m['KINGA%d_1' % i] = 0
            m['SURYO__1'] = 0
            self.AWKMFL1_REWRITE_RTN()
            if m.tsugi() != fairu.SEIJOU:
                break

    def _kakutei_idou(self, hajime, owari):
        """移動の確定（2886行）＝新しい行番へ写して元を消す。"""
        m = self.ファイル['AWKMFL1']
        idx5 = 1
        wk = hajime - 1
        while idx5 <= self.MOVE_CNT:
            if m.hajime(self.見積ナンバー, self.項番, wk) != fairu.SEIJOU:
                break
            if m.tsugi() != fairu.SEIJOU:
                break
            wk = int(_su(m['GYOBAN']))
            if (str(m['MITUNO'] or '').strip() != self.見積ナンバー
                    or int(_su(m['MITKOB'])) != self.項番 or wk > owari):
                break
            dlt = wk
            m['DELFLG'] = ' '
            self.W030_FLG = 'ON'
            self.明細ファイル更新処理()
            if m.yomu(self.見積ナンバー, self.項番, dlt) == fairu.SEIJOU:
                m.kesu(self.見積ナンバー, self.項番, dlt)
            self.LST_GYOBAN = self.NEW_GYOBAN
            self.NEW_GYOBAN += self.WK_CNT
            idx5 += 1
        self.W030_FLG = ''

    # ================================================================
    #  第３項目群処理・第４項目群処理・第５項目群処理（これから）
    # ================================================================
    def 第３項目群処理(self):
        """部品コードを受け付ける（1825行）。部品マスタ・セットマスタ照合。"""
        raise 未実装('第３項目群処理（部品コードの受付）', 1825)

    def 第４項目群処理(self):
        raise 未実装('第４項目群処理', 2505)

    def 第５項目群処理(self):
        raise 未実装('第５項目群処理', 2675)

    def 第５項目群処理_項番チェック(self):
        """（2805行）数量ぶんの項番が入るか、前後の項番を取る。"""
        k = self._hiku1('SELECT %s FROM %s WHERE %s=? AND %s>? ORDER BY %s'
                        % (self.db.Q('MITKOB'), self.db.Q('AWKKFP'),
                           self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                           self.db.Q('MITKOB')),
                        (self.見積ナンバー, self.項番))
        self.STR_MITKOB = self.項番
        self.END_MITKOB = int(_su(k['MITKOB'])) if k else 999999

    # ================================================================
    #  自動行番・自動項番の判定（2959／2984行）
    # ================================================================
    def 自動項番判定処理(self, cnt, hajime, owari):
        self._kizami(cnt, hajime, owari)

    def 自動行番判定処理(self, cnt, hajime, owari):
        self._kizami(cnt, hajime, owari)

    def _kizami(self, cnt, hajime, owari):
        """刻み（100→10→1）のうち cnt 件ぶん入るいちばん大きいものを選ぶ。"""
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

    # ================================================================
    #  画面再表示処理（3009行）・スクロール処理（3863行）
    # ================================================================
    def 画面再表示処理(self, kara=None):
        self.SAVE_MITUNO = self.見積ナンバー
        self.SAVE_MITKOB = self.項番
        if kara is not None:
            self.頁番号 = int(kara)
        self.画面.gun_shoukyo(2)
        self.画面項目設定処理()

    def スクロール処理(self):
        self.CHECK_FLG = 'ON'
        if self.DSP_FUNC in ('F091', 'F001'):
            saki = int(_su(self.g('行番号表示(1)')))
            mae = self._hiku('SELECT %s FROM %s WHERE %s=? AND %s=? AND %s<?'
                             ' ORDER BY %s DESC'
                             % (self.db.Q('GYOBAN'), self.db.Q('AWKMFP'),
                                self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                                self.db.Q('GYOBAN'), self.db.Q('GYOBAN')),
                             (self.見積ナンバー, self.項番, saki))
            mae = [int(_su(dict(r)['GYOBAN'])) for r in mae]
            if not mae:
                self.ERR_FLG = 5
                return
            self.CHECK_FLG = ''
            self.画面再表示処理(mae[min(len(mae), self.GYOSU) - 1])
        else:
            sue = int(_su(self.g('行番号表示(%d)' % self.GYOSU)))
            m = self.ファイル['AWKMFL1']
            if sue == 0 or m.yomu(self.見積ナンバー, self.項番,
                                  sue) != fairu.SEIJOU:
                self.ERR_FLG = 6
                return
            self.CHECK_FLG = ''
            self.画面再表示処理(sue + 1)

    # ================================================================
    #  ファイル更新処理（3024行〜）
    # ================================================================
    def AWKKFL1_REWRITE_RTN(self):
        f = self.ファイル['AWKKFL1']
        f['UPDDAY'] = self.WK_YMD
        f['UPDTIM'] = self.WK_TIME
        f['WSID'] = self.端末ＩＤ
        if f.kakinaosu() not in (fairu.SEIJOU, '22'):
            raise Abend('AWKKFL1', 'REWRITE', f.status)

    def AWKMFL1_REWRITE_RTN(self):
        f = self.ファイル['AWKMFL1']
        f['UPDDAY'] = self.WK_YMD
        f['UPDTIM'] = self.WK_TIME
        f['WSID'] = self.端末ＩＤ
        if f.kakinaosu() not in (fairu.SEIJOU, '22'):
            raise Abend('AWKMFL1', 'REWRITE', f.status)

    def 明細ファイル更新処理(self):
        """（3296行）W030-FLG が "ON" なら WRITE、でなければ REWRITE。"""
        f = self.ファイル['AWKMFL1']
        f['UPDTIM'] = self.WK_TIME
        f['UPDDAY'] = self.WK_YMD
        f['UPDCNT'] = self.W010.get('UPDCNT')
        f['WSID'] = self.端末ＩＤ
        if self.W030_FLG == 'ON':
            f['MITUNO'] = self.見積ナンバー
            f['MITKOB'] = self.項番
            f['GYOBAN'] = self.NEW_GYOBAN
            f['CRTDAY'] = self.WK_YMD
            if f.kaku() not in (fairu.SEIJOU, '22'):
                raise Abend('AWKMFL1', 'WRITE', f.status)
        else:
            if f.kakinaosu() not in (fairu.SEIJOU, '22'):
                raise Abend('AWKMFL1', 'REWRITE', f.status)

    def 項目ファイル更新処理(self):
        """（3122行）画面のヘッダをワーク項目へ書き戻す。

           現行はここで項目の名称・数量・単位・掛率などを入れ直す。
           いまは**画面に出ている分だけ**を写している（部品の積み上げは
           部品積み上げ処理が受け持つ）。
        """
        k = self.ファイル['AWKKFL1']
        aru = (k.yomu(self.見積ナンバー, self.項番) == fairu.SEIJOU)
        if not aru:
            k['MITUNO'] = self.見積ナンバー
            k['MITKOB'] = self.項番
            k['CRTDAY'] = self.WK_YMD
        k['KOMKBN_1'] = self.g('項目区分')
        k['SEIKBN_1'] = self.g('製品区分')
        k['MITSEM_1'] = self.g('見積書用品名')
        k['SEIMEI_1'] = self.g('品名')
        k['SURYO__1'] = int(_su(self.g('数量')))
        k['TANICD_1'] = self.g('単位区分')
        k['KOMRIT_1'] = int(_su(self.g('掛率')))
        k['UPDDAY'] = self.WK_YMD
        k['UPDTIM'] = self.WK_TIME
        k['WSID'] = self.端末ＩＤ
        if aru:
            if k.kakinaosu() not in (fairu.SEIJOU, '22'):
                raise Abend('AWKKFL1', 'REWRITE', k.status)
        else:
            if k.kaku() not in (fairu.SEIJOU, '22'):
                raise Abend('AWKKFL1', 'WRITE', k.status)

    def 項目ファイル削除処理(self):
        """（3822行）作りかけの項目と、その明細を消す。"""
        k = self.ファイル['AWKKFL1']
        if k.yomu(self.見積ナンバー, self.項番) != fairu.SEIJOU:
            return
        k.kesu(self.見積ナンバー, self.項番)
        m = self.ファイル['AWKMFL1']
        if m.hajime(self.見積ナンバー, self.項番, 0) != fairu.SEIJOU:
            return
        if m.tsugi() != fairu.SEIJOU:
            return
        while (str(m['MITUNO'] or '').strip() == self.見積ナンバー
               and int(_su(m['MITKOB'])) == self.項番):
            gyo = int(_su(m['GYOBAN']))
            susumu = m.tsugi()
            m.kesu(self.見積ナンバー, self.項番, gyo)
            if susumu != fairu.SEIJOU:
                break

    # ================================================================
    #  手伝い
    # ================================================================
    def _err(self, n, *koumoku):
        self.ERR_FLG = n
        for na in koumoku:
            try:
                self.画面.zoku(na, 'EDIT-COLOR', 'R')
                self.画面.zoku(na, 'EDIT-CURSOR', 'C')
            except KeyError:
                pass

    def _meisai_aru(self):
        r = self._hiku1('SELECT %s FROM %s WHERE %s=? AND %s=? ORDER BY %s'
                        % (self.db.Q('GYOBAN'), self.db.Q('AWKMFP'),
                           self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                           self.db.Q('GYOBAN')),
                        (self.見積ナンバー, self.項番))
        return r is not None

    def _hani(self):
        hajime = int(_su(self.g('行番開始')))
        owari = int(_su(self.g('行番終了')))
        if hajime == 0:
            return None, None
        if owari == 0:
            owari = hajime
            self.gs('行番終了', owari)
        return hajime, owari

    def _hani_aru(self, hajime, owari):
        m = self.ファイル['AWKMFL1']
        for i, gyo in enumerate((hajime, owari)):
            na = '行番開始' if i == 0 else '行番終了'
            if m.yomu(self.見積ナンバー, self.項番, gyo) != fairu.SEIJOU:
                self._err(2, na)
                return False
            if str(m['DELFLG'] or '').strip() == '1':
                self._err(8, na)
                return False
        return True

    def _delflg_tateru(self, hajime, owari):
        m = self.ファイル['AWKMFL1']
        n = 0
        if m.yomu(self.見積ナンバー, self.項番, hajime) != fairu.SEIJOU:
            return 0
        while True:
            if (str(m['MITUNO'] or '').strip() != self.見積ナンバー
                    or int(_su(m['MITKOB'])) != self.項番
                    or int(_su(m['GYOBAN'])) > owari):
                break
            m['DELFLG'] = '1'
            n += 1
            self.AWKMFL1_REWRITE_RTN()
            if m.tsugi() != fairu.SEIJOU:
                break
        return n

    def _saki_kimeru(self, cnt, hajime, owari):
        """移動先の行番と刻みを決める（1570行あたり）。"""
        gyo = int(_su(self.g('指定行番')))
        if gyo == 0:
            self._err(2, '指定行番')
            self.第２５項目群処理_解除(hajime, owari)
            return False
        ato = self._hiku1('SELECT %s FROM %s WHERE %s=? AND %s=? AND %s>=?'
                          ' ORDER BY %s'
                          % (self.db.Q('GYOBAN'), self.db.Q('AWKMFP'),
                             self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                             self.db.Q('GYOBAN'), self.db.Q('GYOBAN')),
                          (self.見積ナンバー, self.項番, gyo))
        ato_gyo = int(_su(ato['GYOBAN'])) if ato else 0
        if ato_gyo == gyo:
            self._err(2, '指定行番')
            self.第２５項目群処理_解除(hajime, owari)
            return False
        k = self.ファイル['AWKKFL1']
        lastgb = (int(_su(k['LASTGB']))
                  if k.yomu(self.見積ナンバー, self.項番) == fairu.SEIJOU else 0)
        if ato_gyo == 0:
            self.自動行番判定処理(cnt, lastgb, 99998)
            if self.IDX1 != 999:
                self._err(9, '指定行番')
                self.第２５項目群処理_解除(hajime, owari)
                return False
            self.NEW_GYOBAN = lastgb + self.WK_CNT
        else:
            self.自動行番判定処理(cnt, gyo, ato_gyo)
            if self.IDX1 != 999:
                self._err(9, '指定行番')
                self.第２５項目群処理_解除(hajime, owari)
                return False
            self.NEW_GYOBAN = gyo
        return True

    def _lastgb_nobasu(self):
        """最終行番（LASTGB）を伸ばす（2949行）。"""
        k = self.ファイル['AWKKFL1']
        if k.yomu(self.見積ナンバー, self.項番) != fairu.SEIJOU:
            return
        if self.LST_GYOBAN > int(_su(k['LASTGB'])):
            k['LASTGB'] = self.LST_GYOBAN
            self.AWKKFL1_REWRITE_RTN()

    @property
    def WK_YMD(self):
        import datetime
        k = self._kyou or datetime.datetime.now()
        return '%04d%02d%02d' % (k.year, k.month, k.day)

    @property
    def WK_TIME(self):
        import datetime
        k = self._kyou or datetime.datetime.now()
        return '%02d%02d%02d' % (k.hour, k.minute, k.second)
