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
from . import gamen_a10070d1 as 画面定義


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

    GYOSU = 10                    # 画面に出る明細の行数（現行 IDX2 > 10）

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

        # 歩掛率（4196行）＝製品区分 02／03 かつ 価格区分 "2" のときだけ
        kakkbn = str((self.W010 or {}).get('KAKKBN') or '').strip()
        if seikbn in ('02', '03') and kakkbn == '2':
            # 現行は WK-TYUBCD1（先頭1桁）を "4"／"5" に差し替える（4206行）
            tyu = str(w020.get('TYUBCD_1') or '')
            tyu = (('4' if seikbn == '02' else '5') + tyu[1:]).strip()
            # 桁合わせの空白をそろえる（_namae の註と同じ）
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

        # 積算単価の表示セット（ダクト金額の加算含む・4240行）
        if 1 <= self.WK_KAKKBN <= 5:
            i = self.WK_KAKKBN
            self.gs('積算単価', self.WK_SETAN2[i] + self.WK_DCTKI[i]
                    + _su(w020.get('HAKIN%d_1' % i)))

        # 見積単価の算出（4262行）は INPUT-FLG = "ON" のときだけ。
        if self.INPUT_FLG == 'ON':
            raise 未実装('見積単価設定処理', 4413)
        # 見積単価，見積金額の表示（4266行）
        self.gs('見積単価', self.WK_MITAN[self.WK_KAKKBN])
        self.gs('見積金額', self.WK_KMKIN[self.WK_KAKKBN])

    def 部品積み上げ(self):
        """明細（部品）を1件ずつ読んで積み上げる（現物 4100-4180行）。"""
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
        self.画面出力処理()
        self.画面入力処理()
        raise 未実装('入力項目チェック処理ほか（第２５項目群）', 776)

    def 画面出力処理(self):
        """（728行）WRITE DSP-REC FROM A10070D1"""
        self.画面.kaku('GRPALL')

    def 画面入力処理(self):
        """（750行）READ 画面ファイル（DSP-GROUP ← SAVE-GROUP）"""
        self.画面.yomu(self.SAVE_GROUP or 'GRPC25')

    def 終了処理(self):
        raise 未実装('終了処理', 679)
