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

   ■ いまどこまで出来ているか（2026-12-22）
       表示に加えて、**入力も写した**。
         第１／第１５／第２項目群 … 項目区分・製品区分・単位・数量の受付
         第２５項目群 … 追加／修正／削除／移動／挿入（行番の指定）
         第３項目群  … **部品コードの受付**（セット展開・部品・コメント・ダクト）
         第４項目群  … 見積単価・工数の受付
         第５項目群  … 項目の確定と、数量ぶんの項目づくり
         第６項目群  … 削除・移動の確定（金額ゼロ化・積み上げ直し）
       ファイルの読み書きは鑑（a10040po）と同じ `fairu.Fairu`。

       ＊見積単価設定処理（4413行）の呼ばれかたは**2か所で逆**。現行どおり。
           明細項目設定処理（4266行）… INPUT-FLG =  "ON" のとき
           部品積み上げ処理（4405行）… INPUT-FLG ≠ "ON" のとき
         ＝人が単価を打ち替えたら、その値を活かす（計算し直さない）。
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
        self.WK_CNT = 0               # 行番の刻み（WK-CNT・自動行番判定処理）
        self.WK_KCNT = 0              # 項番の刻み（WK-KCNT・自動項番判定処理）
        self.WK_LOOP = 1              # 数量ぶんの項目を作る回数
        self.IDX1 = 0
        self.W030_FLG = ''
        self.端末ＩＤ = 'PY'
        self.WK_SETSURYO = 1          # セット親の数量（セット親検索処理が入れる）
        self.STR_SETCD = ''
        self.END_SETCD = ''
        self.退避行番 = 0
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

        # 掛率マスタの読込み（AKAKML1-RND-READ・522行／キーは固定の "1"）
        self.M060 = {}
        ka = self.ファイル.get('AKAKML1')
        if ka is not None and ka.yomu('1') == fairu.SEIJOU:
            self.M060 = {k: ka[k] for k in ('ROUMU', 'IKANHR', 'RIEKIR')}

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

        # 見積単価の算出（4266行）は INPUT-FLG = "ON" のときだけ
        #   （部品積み上げ の末尾は逆に「ON でないとき」＝4405行。現行どおり）
        if self.INPUT_FLG == 'ON':
            self.見積単価設定処理()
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
        # 見積単価の算出（4405行）人が単価を打ち替えていないときだけ
        if self.INPUT_FLG != 'ON':
            self.見積単価設定処理()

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

    # ================================================================
    #  見積単価設定処理（4413行）
    #    積算単価に、項目の掛率と鑑の掛率をかけて見積単価を出す。
    #    価格区分ごとに式が違う（古川標準／工業会／ＳＢ／営団／住宅公団）。
    #    営団（4）だけは労務費・管理費・利益率を積み上げる別建て。
    #
    #    ■ 裏取り（2026-12-22・見積 52760140 項番700・価格区分2）
    #      計算した見積単価と、項目ファイルに入っている値を突き合わせた。
    #        古川標準 317,646,000 ／ 工業会 744,753,000 ／ ＳＢ 301,368,000
    #        ／ 住宅公団 778,771,000  … **4つとも一致**
    #      営団だけは初回表示で 0 になる。これは**現行もそう**で、
    #      部品積み上げ処理（4090行）は 工数 を画面へ出す 4182行より
    #      先に走るため、営団の式が使う 工数 がまだ空だから。
    #      工数1090 を入れて手で計算すると
    #        労務 3,270,000 → 管理 490,500 → 原価 3,760,500
    #        → 利益 188,025 → 3,948,000
    #      となり、項目ファイルの MITAN4_1 ＝ 3,948,000 と一致する。
    #      ＝式は合っている。第４項目群（工数を打つ画面）を通れば出る。
    # ================================================================
    def 見積単価設定処理(self):
        w020 = self.W020 or {}
        seikbn = str(w020.get('SEIKBN_1') or '').strip()
        if not seikbn:
            return                                  # WHEN NOT SPACE の外
        # 鑑の掛率をどれで引くか（4417行）01/02/03 はそのまま、他は4
        i_kake = int(seikbn) if seikbn in ('01', '02', '03') else 4
        kakrit = _su((self.W010 or {}).get('KAKRIT_%d' % i_kake))
        komrit = _su(w020.get('KOMRIT_1'))

        def moto(i):
            return (self.WK_SETAN2[i] + self.WK_DCTKI[i]
                    + _su(w020.get('HAKIN%d_1' % i)))

        # 【古川標準】【工業会】【ＳＢ（雪印）】【住宅公団】は同じ形（4428行〜）
        for i in (1, 2, 3, 5):
            kin = arith.rounded(moto(i) * komrit * kakrit / 1000, 0)
            self.WK_MITAN[i] = kin * 1000
        # 【営団】（4462行）材料費→労務費→製造費→管理費→原価→利益
        zairyo = arith.rounded(moto(4) * komrit * kakrit, 0)
        roumu = _su(self.g('工数')) * _su(self.M060.get('ROUMU'))
        seizo = zairyo + roumu
        kanrihi = arith.rounded(seizo * _su(self.M060.get('IKANHR')) / 100, 0)
        genka = seizo + kanrihi
        rieki = arith.rounded(genka * _su(self.M060.get('RIEKIR')) / 100, 0)
        self.WK_MITAN[4] = arith.trunc((genka + rieki) / 1000, 0) * 1000

        # 見積金額の算出（4512行）基・面一式の 01/02/03 は数量を掛けない
        if seikbn in ('01', '02', '03'):
            for i in range(1, 7):
                self.WK_KMKIN[i] = self.WK_MITAN[i]
        else:
            su = _su(w020.get('SURYO__1'))
            for i in range(1, 7):
                self.WK_KMKIN[i] = self.WK_MITAN[i] * su
        # 見積単価，見積金額の表示（4537行）
        if 1 <= self.WK_KAKKBN <= 6:
            self.gs('見積単価', self.WK_MITAN[self.WK_KAKKBN])
            self.gs('見積金額', self.WK_KMKIN[self.WK_KAKKBN])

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
            # セットの中の部品（1250行）
            #   画面には**その行自身の数量**を出し、親のセット数は
            #   セット親検索処理 で WK-SETSURYO に取っておく（修正のとき
            #   「親の倍数か」を見るのに要る＝ERR14）。
            self.gs('部品コード', partcd)
            self.gs('部品数量', suryo if suryo else 1)
            self.END_SETCD = setcd
            self.gs('指定行番', gyo)
            self.セット親検索処理()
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
            # START-GRT（KEY > ）＝いま見た行の次から（2897行）
            if m.hajime(self.見積ナンバー, self.項番, wk,
                        ijou=False) != fairu.SEIJOU:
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
    # ================================================================
    #  第３項目群処理（1825行）＝ 部品コードを受け付ける
    #    部品コードの先頭1桁で行き先が決まる（1955行）
    #      "1"〜"3" … セットマスタ（ＡＳＥＴＭＰ）。親1行＋中の部品を展開
    #      "4"〜"9" … 部品マスタ（ＡＢＵＨＭＰ）。1行だけ
    #    先頭2桁が "95" はコメント行（金額を持たない）、"90" はダクト。
    # ================================================================
    def 第３項目群処理(self):
        self.CHECK_FLG = ''
        self.SAVE_GROUP = 'GRPC03'
        self.link.詰める('行き画面', 'GRPC03')
        f = self.DSP_FUNC
        if f == 'E000':
            if int(_su(self.g('部品数量'))) == 0:
                self.gs('部品数量', 1)
            ku = int(_su(self.g('明細処理区分')))
            if ku in (1, 5):
                if ku == 5:
                    self.IDX9 = 1
                self.第３項目群処理_チェック１()
            elif ku == 2:
                self.第３項目群処理_チェック２()
                self.画面再表示処理(int(_su(self.g('行番号表示(1)'))))
            if self.ERR_FLG == 0:
                self._lastgb_nobasu()
                self.部品積み上げ()
                if ku == 1:
                    self.SAVE_GROUP = 'GRPC03'
                    self.NEW_GYOBAN = 0
                    mei = self.g('明細区分')
                    self.第２５項目群処理_追加()
                    self.gs('部品コード', '')
                    self.gs('部品名', '')
                    self.gs('部品数量', 0)
                    self.gs('明細区分', mei)
                elif ku in (2, 5):
                    self.SAVE_GROUP = 'GRPC02'
                    mei = self.g('明細区分')
                    self.NEW_GYOBAN = 0
                    for na in ('明細処理区分', '行番開始', '行番終了',
                               '指定行番', '部品数量'):
                        self.gs(na, 0)
                    self.gs('部品コード', '')
                    self.gs('部品名', '')
                    self.gs('明細区分', mei)
            else:
                self.SAVE_GROUP = 'GRPC03'
        elif f == 'F005':
            self.gs('部品コード', '')
            self.gs('部品名', '')
            self.gs('部品数量', 0)
            self.gs('明細区分', 1)
            self.SAVE_GROUP = 'GRPC25'
        elif f == 'F006':
            self._tsugi_koumoku()
        else:
            self.ERR_FLG = 1

    # ── チェック１（追加・挿入）1949行 ──────────────
    def 第３項目群処理_チェック１(self):
        self.CHECK_FLG = ''
        self.LST_GYOBAN = self.NEW_GYOBAN
        cd = str(self.g('部品コード') or '').strip()
        mei = str(self.g('明細区分') or '').strip()
        atama1, atama2 = cd[:1], cd[:2]
        if atama1 in ('1', '2', '3') and mei == '1':
            self._set_tenkai(cd, mei)
        elif (atama1 in ('4', '5', '6', '7', '8') and mei == '1') \
                or atama1 == '9':
            self._buhin_toroku(cd, mei, atama2)
        else:
            self._err(3, '部品コード')

    def _set_tenkai(self, cd, mei):
        """セットマスタを引いて、親1行＋中の部品を並べる（1959-2066行）。"""
        st = self.ファイル['ASETML1']
        if st.yomu(cd) != fairu.SEIJOU:
            self._err(3, '部品コード')
            return
        suryo = int(_su(self.g('部品数量')))
        # セット内部品数の算出（1976行）
        naka = []
        for i in range(1, 31):
            pc = str(st['PARTCD_%d' % i] or '').strip()
            if not pc:
                break
            naka.append((pc, _su(st['SURYO__%d' % i])))
        idx3 = len(naka) + 1
        # 行番判定（1986行）セット内部品数ぶん入るか
        self.自動行番判定処理(idx3, self.NEW_GYOBAN, self._tsugi_gyoban())
        if self.IDX1 != 999:
            self.SAVE_GROUP = 'GRPC02'
            self._err(9, '指定行番')
            return
        m = self.ファイル['AWKMFL1']
        # セット内親レコードの登録（1993行）
        self._awkm_sara(m)
        m['MESKBN_1'] = mei
        m['SETCD__1'] = st['SETCD']
        m['NAME___1'] = st['SETNAM']
        m['SURYO__1'] = suryo
        m['DELFLG'] = ' '
        self.W030_FLG = 'ON'
        self.明細ファイル更新処理()
        # セット内部品の登録（1998行）
        setkin = Decimal(0)
        bu = self.ファイル['ABUHML1']
        kak = self.WK_KAKKBN
        for pc, su in naka:
            self.NEW_GYOBAN += self.WK_CNT
            self.LST_GYOBAN = self.NEW_GYOBAN
            self._awkm_sara(m)
            aru = (bu.yomu(pc) == fairu.SEIJOU)
            m['MESKBN_1'] = mei
            m['SETCD__1'] = st['SETCD']
            m['PARTCD_1'] = pc
            m['NAME___1'] = bu['PARTNA'] if aru else ''
            for i in range(1, 7):
                m['TANKA%d_1' % i] = bu['MITKAK_%d' % i] if aru else 0
            m['MENSEK'] = bu['MENSEK'] if aru else 0
            m['JYURYO'] = bu['JYURYO'] if aru else 0
            m['SURYO__1'] = su * suryo
            m['KUKOSU'] = bu['KUKOSU'] if aru else 0
            m['SEKOSU'] = bu['SEKOSU'] if aru else 0
            for i in range(1, 7):
                m['KINGA%d_1' % i] = _su(m['TANKA%d_1' % i]) * _su(m['SURYO__1'])
            m['DELFLG'] = ' '
            if 1 <= kak <= 6:
                setkin += _su(m['KINGA%d_1' % kak])
            self.W030_FLG = 'ON'
            self.明細ファイル更新処理()
            self.退避行番 = self.NEW_GYOBAN
        self.W030_FLG = ''
        # 画面の再表示と、積算単価のセット（2060行）
        self.明細画面表示処理()
        self.gs('単価', 0)
        self.gs('金額', setkin)

    def _buhin_toroku(self, cd, mei, atama2):
        """部品マスタを引いて1行だけ登録する（2072-2230行）。"""
        bu = self.ファイル['ABUHML1']
        if bu.yomu(cd) != fairu.SEIJOU:
            self._err(3, '部品コード')
            return
        m = self.ファイル['AWKMFL1']
        suryo = int(_su(self.g('部品数量')))
        if cd == '95000' and mei == '0':
            # コメントの処理（2078行）＝打った部品名をそのまま持つ
            self._awkm_sara(m)
            m['PARTCD_1'] = cd
            m['MESKBN_1'] = mei
            m['NAME___1'] = self.g('部品名')
            m['DELFLG'] = ' '
            self.W030_FLG = 'ON'
            self.明細ファイル更新処理()
            self.W030_FLG = ''
            self.退避行番 = self.NEW_GYOBAN
            self.明細画面表示処理()
            return
        if atama2 == '95' and mei == '0':
            # コメント（マスタの名前を使う・2104行）
            self._awkm_sara(m)
            m['PARTCD_1'] = bu['PARTCD']
            m['MESKBN_1'] = mei
            m['NAME___1'] = bu['PARTNA']
            self.gs('部品名', bu['PARTNA'])
            m['DELFLG'] = ' '
            self.W030_FLG = 'ON'
            self.明細ファイル更新処理()
            self.W030_FLG = ''
            self.退避行番 = self.NEW_GYOBAN
            self.明細画面表示処理()
            return
        if atama2 == '95' and mei == '1':
            self._err(3, '部品コード')
            return
        # 数量の決めかた（挿入でセットの中に入れるときは親のセット数ぶん）
        self._awkm_sara(m)
        if (int(_su(self.g('明細処理区分'))) == 5
                and getattr(self, 'STR_SETCD', '') == getattr(self, 'END_SETCD', None)
                and getattr(self, 'STR_SETCD', '')):
            self.セット親検索処理()
            m['SURYO__1'] = suryo * self.WK_SETSURYO
            m['SETCD__1'] = self.END_SETCD
        else:
            m['SURYO__1'] = suryo
        m['PARTCD_1'] = bu['PARTCD']
        m['MESKBN_1'] = mei
        sei = str(self.g('製品区分') or '').strip()
        if atama2 == '90' and mei == '1':
            # ダクト類は子画面（GRPD01）で寸法を入れてもらう（2147行）
            if sei not in ('01', '02', '03'):
                self._err(15, '部品コード')
                return
            m['NAME___1'] = bu['PARTNA']
            m['DELFLG'] = ' '
            self.W030_FLG = 'ON'
            self.明細ファイル更新処理()
            self.W030_FLG = ''
            self.link.詰める('戻り画面', 'GRPD01')
            self.link.詰める('行番', self.NEW_GYOBAN)
            self.link.詰める('頁番号', int(_su(self.g('行番号表示(%d)' % self.IDX9))))
            self.link.詰める('キーＩＤ', 'E000')
            self.link.詰める('リターンコード', '1000')
            self.link.詰める('画面情報',
                            self.画面.rec().decode('cp932', 'replace'))
            self.END_FLG = 'ON'
            return
        if mei != '1':
            self._err(3, '部品コード')
            return
        # 一般部品の処理（2170行）
        m['NAME___1'] = bu['PARTNA']
        self.gs('部品名', bu['PARTNA'])
        m['MENSEK'] = bu['MENSEK']
        m['JYURYO'] = bu['JYURYO']
        m['KUKOSU'] = bu['KUKOSU']
        m['SEKOSU'] = bu['SEKOSU']
        for i in range(1, 7):
            m['TANKA%d_1' % i] = bu['MITKAK_%d' % i]
            m['KINGA%d_1' % i] = _su(bu['MITKAK_%d' % i]) * _su(m['SURYO__1'])
        m['DELFLG'] = ' '
        kak = self.WK_KAKKBN
        tanka = _su(bu['MITKAK_%d' % kak]) if 1 <= kak <= 6 else Decimal(0)
        self.gs('単価', tanka)
        self.gs('金額', tanka * _su(m['SURYO__1']))
        self.W030_FLG = 'ON'
        self.明細ファイル更新処理()
        self.W030_FLG = ''
        self.退避行番 = self.NEW_GYOBAN
        self.明細画面表示処理()

    # ── チェック２（修正）2275行 ─────────────────
    def 第３項目群処理_チェック２(self):
        m = self.ファイル['AWKMFL1']
        gyo = int(_su(self.g('指定行番')))
        if m.yomu(self.見積ナンバー, self.項番, gyo) != fairu.SEIJOU:
            self._err(2, '指定行番')
            return
        setcd = str(m['SETCD__1'] or '').strip()
        partcd = str(m['PARTCD_1'] or '').strip()
        suryo = int(_su(self.g('部品数量')))
        if setcd and not partcd:
            self._set_oya_shusei(setcd, suryo, gyo)
        elif setcd and partcd:
            self._set_ko_shusei(suryo)
        else:
            self._buhin_shusei(suryo)

    def _set_oya_shusei(self, setcd, suryo, gyo):
        """セットの親を直す＝中の部品の数量も入れ直す（2281-2365行）。"""
        st = self.ファイル['ASETML1']
        aru = (st.yomu(setcd) == fairu.SEIJOU)
        m = self.ファイル['AWKMFL1']
        m['SURYO__1'] = suryo
        self.WK_SETSURYO = suryo
        m['DELFLG'] = ' '
        self.W030_FLG = ''
        self.明細ファイル更新処理()
        if not aru:
            return
        naka = {}
        for i in range(1, 31):
            pc = str(st['PARTCD_%d' % i] or '').strip()
            if not pc:
                break
            naka[pc] = _su(st['SURYO__%d' % i])
        # セット内部品の修正（2298行）
        # START-GRT（KEY > ）＝親の行は飛ばして、中の部品から読む（2300行）
        if m.hajime(self.見積ナンバー, self.項番, gyo,
                    ijou=False) != fairu.SEIJOU:
            return
        if m.tsugi() != fairu.SEIJOU:
            return
        while (str(m['MITUNO'] or '').strip() == self.見積ナンバー
               and int(_su(m['MITKOB'])) == self.項番
               and str(m['SETCD__1'] or '').strip() == setcd
               and str(m['PARTCD_1'] or '').strip()):
            pc = str(m['PARTCD_1'] or '').strip()
            m['SURYO__1'] = (naka[pc] * suryo) if pc in naka else suryo
            for i in range(1, 7):
                m['KINGA%d_1' % i] = (_su(m['TANKA%d_1' % i])
                                      * _su(m['SURYO__1']))
            m['DELFLG'] = ' '
            self.明細ファイル更新処理()
            if m.tsugi() != fairu.SEIJOU:
                break

    def _set_ko_shusei(self, suryo):
        """セットの中の部品を直す。親のセット数の倍数でないと誤り（2368行）。"""
        oya = self.WK_SETSURYO or 1
        if suryo < oya or (suryo % oya) != 0:
            self._err(14, '部品数量')
            return
        m = self.ファイル['AWKMFL1']
        m['SURYO__1'] = suryo
        for i in range(1, 7):
            m['KINGA%d_1' % i] = _su(m['TANKA%d_1' % i]) * suryo
        m['DELFLG'] = ' '
        self.W030_FLG = ''
        self.明細ファイル更新処理()
        self._tanka_kingaku_hyoji(m)

    def _buhin_shusei(self, suryo):
        """ふつうの部品を直す（2425行）。ダクトは子画面へ。"""
        m = self.ファイル['AWKMFL1']
        cd = str(self.g('部品コード') or '').strip()
        m['SURYO__1'] = suryo
        if cd[:2] == '90':
            sei = str(self.g('製品区分') or '').strip()
            if sei not in ('01', '02', '03'):
                self._err(15, '部品コード')
                return
            self.W030_FLG = ''
            self.明細ファイル更新処理()
            self.link.詰める('戻り画面', 'GRPD01')
            self.link.詰める('行番', int(_su(self.g('指定行番'))))
            self.link.詰める('頁番号', int(_su(self.g('行番号表示(1)'))))
            self.link.詰める('キーＩＤ', 'E000')
            self.link.詰める('リターンコード', '1000')
            self.link.詰める('画面情報',
                            self.画面.rec().decode('cp932', 'replace'))
            self.END_FLG = 'ON'
            return
        for i in range(1, 7):
            m['KINGA%d_1' % i] = _su(m['TANKA%d_1' % i]) * suryo
        self._tanka_kingaku_hyoji(m)
        m['DELFLG'] = ' '
        self.W030_FLG = ''
        self.明細ファイル更新処理()

    def _tanka_kingaku_hyoji(self, m):
        """単価・金額の表示（価格区分の欄を出す・2402行）。"""
        kak = self.WK_KAKKBN
        if 1 <= kak <= 6:
            self.gs('単価', m['TANKA%d_1' % kak])
            self.gs('金額', m['KINGA%d_1' % kak])

    # ── セット親検索処理（2240行）────────────────
    def セット親検索処理(self):
        """指定行番から上へさかのぼって、セットの親の数量を見つける。"""
        self.WK_SETSURYO = 1
        gyo = int(_su(self.g('指定行番')))
        saki = str(getattr(self, 'END_SETCD', '') or '').strip()
        r = self._hiku('SELECT %s, %s, %s FROM %s WHERE %s=? AND %s=? AND %s<?'
                       ' ORDER BY %s DESC'
                       % (self.db.Q('GYOBAN'), self.db.Q('SETCD__1'),
                          self.db.Q('SURYO__1'), self.db.Q('AWKMFP'),
                          self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                          self.db.Q('GYOBAN'), self.db.Q('GYOBAN')),
                       (self.見積ナンバー, self.項番, gyo))
        for x in r:
            d = dict(x)
            if str(d.get('SETCD__1') or '').strip() == saki:
                self.WK_SETSURYO = int(_su(d.get('SURYO__1'))) or 1
                return
            self.WK_SETSURYO = 1

    # ── 明細画面表示処理（3944行）──────────────────
    def 明細画面表示処理(self):
        """直前に書いた行が画面の中に入るように、10行さかのぼって出す。"""
        sue = int(getattr(self, '退避行番', 0) or 0)
        mae = self._hiku('SELECT %s FROM %s WHERE %s=? AND %s=? AND %s<=?'
                         ' ORDER BY %s DESC'
                         % (self.db.Q('GYOBAN'), self.db.Q('AWKMFP'),
                            self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                            self.db.Q('GYOBAN'), self.db.Q('GYOBAN')),
                         (self.見積ナンバー, self.項番, sue))
        mae = [int(_su(dict(r)['GYOBAN'])) for r in mae]
        kara = mae[min(len(mae), self.GYOSU) - 1] if mae else 0
        self.画面再表示処理(kara)

    def _awkm_sara(self, m):
        """INITIALIZE W030-AWKMFD ＝ レコードをまっさらにする。"""
        for na in self.db.retsu_mei(self.con, 'AWKMFP'):
            if na in ('MITUNO', 'MITKOB', 'GYOBAN'):
                continue
            try:
                m[na] = 0 if na.startswith(('SURYO', 'TANKA', 'KINGA',
                                            'MENSEK', 'JYURYO', 'KUKOSU',
                                            'SEKOSU', 'UPDCNT', 'DW', 'DH',
                                            'DD')) else ''
            except Exception:                           # noqa: BLE001
                pass

    def _tsugi_gyoban(self):
        """いまの NEW-GYOBAN より後ろにある行番（無ければ 99998）。"""
        r = self._hiku1('SELECT %s FROM %s WHERE %s=? AND %s=? AND %s>?'
                        ' ORDER BY %s'
                        % (self.db.Q('GYOBAN'), self.db.Q('AWKMFP'),
                           self.db.Q('MITUNO'), self.db.Q('MITKOB'),
                           self.db.Q('GYOBAN'), self.db.Q('GYOBAN')),
                        (self.見積ナンバー, self.項番, self.NEW_GYOBAN))
        return int(_su(r['GYOBAN'])) if r else 99998

    # ================================================================
    #  第４項目群処理（2505行）＝ 見積単価・工数を受け付ける
    # ================================================================
    def 第４項目群処理(self):
        self.SAVE_GROUP = 'GRPC04'
        self.link.詰める('行き画面', 'GRPC04')
        f = self.DSP_FUNC
        if f == 'E000':
            self.第４項目群処理_チェック()
            self.SAVE_GROUP = 'GRPC05'
        elif f == 'F005':
            self.link.詰める('キーＩＤ', 'F005')
            self.link.詰める('画面情報',
                            self.画面.rec().decode('cp932', 'replace'))
            self.link.詰める('リターンコード', '0000')
            self.END_FLG = 'ON'
            kak = str(self.W010.get('KAKKBN') or '').strip()
            sei = str(self.g('製品区分') or '').strip()
            if kak == '6':
                self.link.詰める('戻り画面', 'GRPE01')
            elif sei in ('01', '02', '03'):
                if self.WK_BHNCNT == 0 and self.WK_DCTCNT > 0:
                    self.SAVE_GROUP = 'GRPC02'
                    self.END_FLG = ''
                else:
                    self.link.詰める('戻り画面', 'GRPD01')
            else:
                self.SAVE_GROUP = 'GRPC02'
                self.END_FLG = ''
        else:
            self.ERR_FLG = 1

    def 第４項目群処理_チェック(self):
        """（2559行）打たれた見積単価を取り込み、見積金額を出す。

           人が単価を打ち替えたら INPUT-FLG を "ON" にする。これが立つと
           次の積み上げで「見積単価は人の値を使う」（部品積み上げの註）。
        """
        self.WK_KOSU4 = _su(self.g('工数'))
        tani = str(self.g('単位区分') or '').strip()
        tanka = _su(self.g('見積単価'))
        suryo = _su(self.g('数量'))
        # 画面用の見積金額（2562行）基一式・面一式は数量を掛けない
        self.gs('見積金額', tanka if tani in ('2', '4') else tanka * suryo)
        # 入力見積単価の判定（2573行）
        self.INPUT_FLG = ''
        kak = self.WK_KAKKBN
        if 1 <= kak <= 5:
            if tanka != self.WK_MITAN[kak]:
                self.INPUT_FLG = 'ON'
            self.WK_MITAN[kak] = tanka
        # ファイル用の見積金額（2603行）
        sei = str(self.g('製品区分') or '').strip()
        if sei in ('01', '02', '03') or tani in ('2', '4'):
            for i in range(1, 7):
                self.WK_KMKIN[i] = self.WK_MITAN[i]
        else:
            for i in range(1, 7):
                self.WK_KMKIN[i] = self.WK_MITAN[i] * suryo

    # ================================================================
    #  第５項目群処理（2675行）＝ 項目を確定し、数量ぶんの項目を作る
    # ================================================================
    def 第５項目群処理(self):
        self.SAVE_GROUP = 'GRPC05'
        self.link.詰める('行き画面', 'GRPC05')
        f = self.DSP_FUNC
        if f == 'E000':
            self.第５項目群処理_チェック()
            sei = str(self.g('製品区分') or '').strip()
            tani = str(self.g('単位区分') or '').strip()
            if sei in ('01', '02', '03') and tani not in ('2', '4') \
                    and self.WK_LOOP > 1:
                # 数量ぶんの項目を作る（2703行）
                self.第５項目群処理_項番チェック()
                self.自動項番判定処理(self.WK_LOOP, self.STR_MITKOB,
                                      self.END_MITKOB)
                self.項目明細ファイル作成処理()
            else:
                self.第５項目群処理_項番チェック()
                self.自動項番判定処理(1, self.STR_MITKOB, self.END_MITKOB)
            self.項番 += self.WK_KCNT
            self.link.詰める('項番', self.項番)
            if str(getattr(self.link, '項目処理区分', '') or '').strip() == '1':
                # 続けてもう1つ項目を作る（2717行）＝画面をまっさらにする
                self.画面.seigyo_shokika()
                for n in range(1, 4):
                    self.画面.gun_shoukyo(n)
                self.gs('項番表示', self.項番)
                self.WK_KAKKBN = (int(str(self.W010.get('KAKKBN') or '1').strip())
                                  if str(self.W010.get('KAKKBN') or '1').strip().isdigit()
                                  else 1)
                self.IDX9 = 1
                self.gs('積算単価', 0)
                self.SAVE_GROUP = 'GRPC01'
            else:
                self.link.詰める('戻り画面', 'GRPB01')
                self.link.詰める('キーＩＤ', 'E000')
                self.link.詰める('画面情報',
                                self.画面.rec().decode('cp932', 'replace'))
                self.link.詰める('リターンコード', '0000')
                self.END_FLG = 'ON'
        elif f == 'F005':
            ku = str(self.g('項目区分') or '').strip()
            self.SAVE_GROUP = 'GRPC04' if ku in ('1', '2') else 'GRPC15'
            self.gs('明細区分', 1)
        else:
            self.ERR_FLG = 1

    def 第５項目群処理_チェック(self):
        """（2757行）数量を WK-LOOP へ移し、項目ファイルを書いて最終項番を伸ばす。"""
        if str(self.g('項目区分') or '').strip() not in ('1', '2'):
            # コメント・小計行は積算を持たない（2762行）
            self.WK_SETAN = [Decimal(0)] * 7
            self.WK_SETAN2 = [Decimal(0)] * 7
            self.WK_DCTKI = [Decimal(0)] * 7
            self.WK_MITAN = [Decimal(0)] * 7
            self.WK_KMKIN = [Decimal(0)] * 7
            self.WK_KOSU1 = self.WK_KOSU2 = self.WK_KOSU3 = Decimal(0)
            self.WK_JYURYO1 = self.WK_JYURYO2 = Decimal(0)
        sei = str(self.g('製品区分') or '').strip()
        tani = str(self.g('単位区分') or '').strip()
        if sei in ('01', '02', '03') and tani not in ('2', '4'):
            self.WK_LOOP = int(_su(self.g('数量')))
            self.gs('数量', 1)
        else:
            self.WK_LOOP = 1
        self.項目ファイル更新処理()
        # 最終項番の格納（2800行）
        gm = self.ファイル['AWKGFL1']
        if gm.yomu(self.見積ナンバー) == fairu.SEIJOU:
            if self.項番 > int(_su(gm['LASTKB'])):
                gm['LASTKB'] = self.項番
                self.AWKGFL1_REWRITE_RTN()

    def 項目明細ファイル作成処理(self):
        """（3347行）同じ項目と明細を、数量ぶん別の項番へ写す。"""
        moto = self.項番
        k = self.ファイル['AWKKFL1']
        m = self.ファイル['AWKMFL1']
        kouban = self.項番
        for _ in range(2, self.WK_LOOP + 1):
            kouban += self.WK_KCNT
            if k.yomu(self.見積ナンバー, moto) != fairu.SEIJOU:
                break
            k['MITKOB'] = kouban
            self._notbl2_kesu(k, 'AWKKFP')
            k['SEIBAN'] = ' '
            k['JYUKOU'] = 0
            k['STATUS'] = '0'
            k['KOMKBN_1'] = '2'
            if k.kaku() not in (fairu.SEIJOU, '22'):
                raise Abend('AWKKFL1', 'WRITE', k.status)
            # 明細も写す（3373行）
            if m.hajime(self.見積ナンバー, moto, 0,
                        ijou=False) == fairu.SEIJOU and m.tsugi() == fairu.SEIJOU:
                while (str(m['MITUNO'] or '').strip() == self.見積ナンバー
                       and int(_su(m['MITKOB'])) == moto):
                    m['MITKOB'] = kouban
                    self._notbl2_kesu(m, 'AWKMFP')
                    if m.kaku() not in (fairu.SEIJOU, '22'):
                        raise Abend('AWKMFL1', 'WRITE', m.status)
                    if m.tsugi() != fairu.SEIJOU:
                        break
        # 最終項番の格納（3400行）
        gm = self.ファイル['AWKGFL1']
        if gm.yomu(self.見積ナンバー) == fairu.SEIJOU:
            if kouban > int(_su(gm['LASTKB'])):
                gm['LASTKB'] = kouban
                self.AWKGFL1_REWRITE_RTN()

    def _notbl2_kesu(self, f, hyo):
        """INITIALIZE W0x0-NOTBL(2) ＝ 2つめの繰返し（_2）をクリアする。"""
        try:
            retsu = self.db.retsu_mei(self.con, hyo)
        except Exception:                                  # noqa: BLE001
            return
        for na in retsu:
            if na.endswith('_2'):
                try:
                    f[na] = 0
                except Exception:                          # noqa: BLE001
                    pass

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
        """項番の刻みを決める（2959行）。結果は WK-KCNT。"""
        self._kizami(cnt, hajime, owari)
        self.WK_KCNT = self.WK_CNT

    def 自動行番判定処理(self, cnt, hajime, owari):
        """行番の刻みを決める（2984行）。結果は WK-CNT。"""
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
