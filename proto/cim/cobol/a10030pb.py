# -*- coding: utf-8 -*-
"""A10030PB ＝ 見積を**本ファイルからワークへ展開する**うしろの処理。

   現物 `A10030PB.COB`（1,463行）を写したもの。

   ■ この本の役まわり（2026-12-18 に突き止めた）
     鑑画面（A10040PO）で「修正」を選ぶと、鑑は

       1. チェックＦ（ACHKFP）に札を1枚出す（`チェックＦ出力処理Ｒ`）
       2. ＶＬＤ２（VLDA1002）へ「この見積を展開して」と1件積む
          （`バック開始処理２`。処理ＩＤ２＝処理区）
       3. チェックＦの **転記済フラグ項目（TENKFK）＝"1" かつ
          転記済フラグ明細（TENKFM）＝"1"** になるまで待つ

     その2〜3のあいだで動くのが**この本**。
       鑑ファイル（AJBGFP）→ ワーク鑑（AWKGFP）
       項目ファイル（AJBKFP）→ ワーク項目（AWKKFP）
       明細ファイル（AJBMFP）→ ワーク明細（AWKMFP）
     を写してから、上の2つの旗を立てる。

     ＊ＶＬＤ１（VLDA1001）を読む `A10020PB`（3,607行）は**逆向き**
       （ワーク → 本ファイル＝確定時の反映）。別の本なので混同しない。

   ■ 写すときに助かったこと（実測）
     本ファイルとワークは**列の名前も並びも同一**
     （AJBGFP↔AWKGFP 204列／AJBKFP↔AWKKFP 333列／AJBMFP↔AWKMFP 59列）。
     原文も `MOVE Ｄ１－情報物件鑑レコード TO Ｗ１－情報物件鑑レコード` と
     **レコード丸ごと**写している。ですのでこちらも辞書を丸ごと写す。

   ■ 原文との違い（断っておく）
     ・ＶＬＤ２を READ する輪（`PERFORM MAIN-BLOCK UNTIL SW-MAIN = 終了`）は、
       試作では**積まれたメッセージを順に渡す**形にした（`nagasu`）。
       1件ぶんの中身（`MAIN-BLOCK`）は原文のまま。
     ・`READ-AWKKF-RTN` などにある「読んだ直後の REWRITE」は写していない。
       **同じ中身を書き戻すだけ**で、データは変わらないため
       （ＡＳＰでは札を押さえる意味があるが、ここでは要らない）。
"""
import datetime

from . import fairu
from .fairu_a10030pb import FAIRU


class 未実装(Exception):
    """まだ写していない所。**黙って素通りさせない**ための合図。"""

    def __init__(self, nani, gyo=None, wake=''):
        self.nani, self.gyo, self.wake = nani, gyo, wake
        super().__init__('%s%s はまだ写していません%s'
                         % (nani, ('（A10030PB.COB %d行）' % gyo) if gyo else '',
                            ('：' + wake) if wake else ''))


class Abend(Exception):
    """ＡＢＥＮＤ－ＲＴＮ（1431行）。ファイル名・操作・状態を出して落ちる。"""

    def __init__(self, fairu_na, mode, sts, kagi=()):
        self.fairu, self.mode, self.sts, self.kagi = fairu_na, mode, sts, kagi
        super().__init__('***** A10030PB V01/L01 ABEND ***** %s %s STS=%s %s'
                         % (fairu_na, mode, sts, kagi))


class A10030PB:
    # ファイル状態（38-42行の定数）
    正常, 終了, 重複, 無効, 誤り = '00', '10', '22', '23', '99'

    def __init__(self, con=None, db=None, kyou=None):
        self.con, self.db = con, db
        self.ファイル = {}
        if con is not None and db is not None:
            for ronri, (_na, hyo, kagi, _sts) in FAIRU.items():
                self.ファイル[ronri] = fairu.Fairu(con, hyo, kagi, ronri, db=db)
        self._kyou = kyou
        self.SW_ERR = ' '
        self.見積ＮＯ２ = ''
        self.処理ＩＤ２ = ''
        self.複写先見積ＮＯ２ = ''
        self.WK_UPD_DATE = 0           # 更新日（西暦つき8桁）
        self.WK_SYS_TIME = 0           # 更新時間（6桁）
        self.書いた = {'ワーク鑑': 0, 'ワーク項目': 0, 'ワーク明細': 0}

    # ================================================================
    #  処理日・処理時間の設定（934行 UPDT-SET-RTN）
    # ================================================================
    def UPDT_SET_RTN(self):
        k = self._kyou or datetime.datetime.now()
        yy = k.year % 100
        seireki = 19 if yy >= 90 else 20          # 93.04.08 の直し（西暦2桁）
        self.WK_UPD_DATE = int('%02d%02d%02d%02d' % (seireki, yy, k.month, k.day))
        self.WK_SYS_TIME = k.hour * 10000 + k.minute * 100 + k.second

    # ================================================================
    #  入口
    # ================================================================
    def nagasu(self, kyuu):
        """ＶＬＤ２に積まれたぶんを順に処理する（`PERFORM MAIN-BLOCK UNTIL …`）。

           kyuu … `vld_msg.Kyuu`（`tamatta` に書いたレコードが並ぶ）
           戻り … 処理した件数
        """
        from . import vld_rec
        ichi = {t[0]: t for t in vld_rec.REC2 if t[1] is not None}
        n = 0
        for rec in list(kyuu.tamatta):
            s = rec.decode('cp932', 'replace')

            def hiku(na):
                _na, _kata, _keta, naga, i = ichi[na]
                return s[i:i + naga].strip()

            self.実行(hiku('見積ＮＯ２'), hiku('処理ＩＤ２'),
                      hiku('複写先見積ＮＯ２'))
            n += 1
        kyuu.tamatta = []
        return n

    def 実行(self, 見積ＮＯ２, 処理ＩＤ２, 複写先見積ＮＯ２=''):
        """ＭＡＩＮ－ＢＬＯＣＫ（344行）1件ぶん。"""
        self.見積ＮＯ２ = (見積ＮＯ２ or '').strip()
        self.処理ＩＤ２ = (処理ＩＤ２ or '').strip()
        self.複写先見積ＮＯ２ = (複写先見積ＮＯ２ or '').strip()
        self.SW_ERR = ' '
        self.ダミーレコード付与()                      # （352行）6/23 追加
        if self.処理ＩＤ２ == '7':
            self.全ワーク削除処理Ｒ()                  # （356行）
            return
        self.MAIN_0100_RTN()                           # チェックファイル処理
        if self.SW_ERR == ' ':
            self.MAIN_0200_RTN()                       # 鑑ワークファイル更新
        if self.SW_ERR == ' ':
            self.MAIN_0300_RTN()                       # 項目ワークファイル削除
        if self.SW_ERR == ' ':
            self.MAIN_0400_RTN()                       # 明細ワークファイル削除
        if self.SW_ERR == ' ':
            self.MAIN_0500_RTN()                       # 項目ワークファイル追加
        if self.SW_ERR == ' ':
            self.MAIN_0600_RTN()                       # チェックファイル更新①
        if self.SW_ERR == ' ':
            self.ダミーレコード生成()                  # （383行）
            self.MAIN_0700_RTN()                       # 明細ワークファイル追加
        if self.SW_ERR == ' ':
            self.MAIN_0800_RTN()                       # チェックファイル更新②
        if self.処理ＩＤ２ in ('5', '6'):              # （391行）
            self.チェックＦ削除処理Ｒ()

    # ── 相手の見積ナンバー（複写は複写先）──────────
    def _saki(self):
        return (self.複写先見積ＮＯ２ if self.処理ＩＤ２ in ('5', '6')
                else self.見積ＮＯ２)

    # ================================================================
    #  全ワーク削除処理Ｒ（264行）＝ 処理ＩＤ "7"（やめた）
    # ================================================================
    def 全ワーク削除処理Ｒ(self):
        self.SW_ERR = ' '
        self.MAIN_0250_RTN()                           # 鑑ワーク削除
        if self.SW_ERR == ' ':
            self.MAIN_0300_RTN()                       # 項目ワーク削除
        if self.SW_ERR == ' ':
            self.MAIN_0400_RTN()                       # 明細ワーク削除
        if self.処理ＩＤ２ in ('5', '6'):
            self.チェックＦ削除処理Ｒ(self.複写先見積ＮＯ２)
        self.チェックＦ削除処理Ｒ()

    def チェックＦ削除処理Ｒ(self, mituno=None):
        """（292行）札を1枚はがす。

           ＊原文は呼ぶ前に `MOVE 複写先見積ＮＯ２ TO Ｄ４－見積ナンバー` と
             しているが、この段落の頭で `MOVE 見積ＮＯ２` と**上書きして**
             いるので、複写先のぶんは実際には消えない（原文のまま写す）。
        """
        f = self.ファイル['ACHKFL1']
        st = f.yomu(self.見積ＮＯ２ if mituno is None else self.見積ＮＯ２)
        if st == self.正常:
            if f.kesu() != self.正常:
                raise Abend('ACHKFL1', 'DELETE', f.status)
        else:
            raise Abend('ACHKFL1', 'READ', st)

    # ================================================================
    #  チェックファイル処理（469行 MAIN-0100-RTN）
    # ================================================================
    def MAIN_0100_RTN(self):
        f = self.ファイル['ACHKFL1']
        st = f.yomu(self.見積ＮＯ２)
        if st == self.正常:
            self.UPDT_SET_RTN()
            f['UPDDAY'] = self.WK_UPD_DATE
            f['UPDTIM'] = self.WK_SYS_TIME
            f['MITUNO'] = self.見積ＮＯ２
            if f.kakinaosu() != self.正常:
                raise Abend('ACHKFL1', 'REWRITE', f.status)
        else:
            # 93.03.25 に「無ければ作る」をやめ、ＡＢＥＮＤ に変えた（原文の註）。
            # 札は鑑画面の `チェックＦ出力処理Ｒ` が先に出しているはず。
            raise Abend('ACHKFL1', 'READ', st)

    # ================================================================
    #  鑑ワークファイル更新（502行 MAIN-0200-RTN）
    # ================================================================
    def MAIN_0200_RTN(self):
        d = self.ファイル['AJBGFL1']
        w = self.ファイル['AWKGFL1']
        if d.yomu(self.見積ＮＯ２) != self.正常:
            return                                     # IF SW-FILE-AJBGF = 正常
        if self.処理ＩＤ２ == '3':                     # 93.03.23 追加
            d['MITGAK_2'] = d['MITGAK_1']              # 見積総額(1)→(2)
            d['SASKIN_2'] = d['SASKIN_1']              # 差引金額(1)→(2)
        if d.kakinaosu() != self.正常:
            raise Abend('AJBGFL1', 'REWRITE', d.status)
        st = w.yomu(self._saki() if self.処理ＩＤ２ in ('5', '6')
                    else self.見積ＮＯ２)
        naka = dict(d.rec)                             # レコード丸ごと写す
        if st == self.正常:
            w.rec = naka
            if w.kakinaosu() != self.正常:
                raise Abend('AWKGFL1', 'REWRITE', w.status)
        elif st == self.無効:
            w.rec = naka
            if self.処理ＩＤ２ in ('5', '6'):          # 93.03.28 追加
                # `INITIALIZE Ｗ１－受注分金額`（640行）。定義体に同じ名前の
                # 集団項目が無く（近いのは「受注予定金額受注」）、どこまでを
                # 指すか確かめられない。**推測で消さない**（方針1-3）。
                self._gun(w.hyo, '受注分金額', 640)
                w['MITUNO'] = self.複写先見積ＮＯ２
                w['DELFLG'] = ' '
                for na in ('JUYOTE', 'ALLSEB', 'HAKOHI', 'HENKHI'):
                    w[na] = 0                          # 受注予定日・全製番数・発行日・変更日
                w['UPDCNT'] = 0
                w['NYUSEB'] = 0                        # 入金済製番数
                w['GENKNO'] = ' '                      # 原計ナンバー
                w['HTYKBN'] = ' '                      # 不注区分（2018.12.10 追加）
                w['HTYRIY'] = ' '                      # 不注理由
            if self.処理ＩＤ２ == '5':
                w['SINKBN'] = 6                        # 進捗区分
                w['NANIDO'] = 3                        # 難易度
                w['FASTNK'] = 0
                w['LASTNK'] = 0
                w['BUHINM'] = 1                        # 部品メーカ
                for na in ('NYUSAT', 'GENSET', 'JUDEN', 'SYUNKO'):
                    w[na] = 0                          # 入札日・現説日・受電日・竣工日
                for na in (self._gun(w.hyo, 'メーカテーブル', 643)
                           + ['GENNAM', 'GENJU1', 'GENJU2']
                           + self._gun(w.hyo, '備考', 646)):
                    w[na] = ' '
            if w.kaku() != self.正常:
                raise Abend('AWKGFL1', 'WRITE', w.status)
            self.書いた['ワーク鑑'] += 1

    # ================================================================
    #  鑑ワークファイル削除（585行 MAIN-0250-RTN）
    # ================================================================
    def MAIN_0250_RTN(self):
        w = self.ファイル['AWKGFL1']
        if w.yomu(self.見積ＮＯ２) == self.正常:
            if w.kesu() != self.正常:
                raise Abend('AWKGFL1', 'DELETE', w.status)

    # ================================================================
    #  項目ワークファイル削除（598行 MAIN-0300-RTN）
    # ================================================================
    def MAIN_0300_RTN(self):
        self._ワークを消す('AWKKFL1', ('MITKOB',), (999999,))

    # ================================================================
    #  明細ワークファイル削除（634行 MAIN-0400-RTN）
    # ================================================================
    def MAIN_0400_RTN(self):
        self._ワークを消す('AWKMFL1', ('MITKOB', 'GYOBAN'), (999999, 99999))

    def _ワークを消す(self, ronri, ato, shimai):
        """その見積のワークを頭から消す。**しまいの印**まで来たら終わり。

           6/23 の追加で、ワークには「しまいの印」（項番 999999・行番 99999）の
           ダミーが1件入れてある。そこまで消したら抜ける（原文どおり）。
        """
        w = self.ファイル[ronri]
        if w.hajime(self.見積ＮＯ２, *([0] * len(ato))) != fairu.SEIJOU:
            return
        while True:
            if w.tsugi() != fairu.SEIJOU:
                break                                  # AT END
            if (w['MITUNO'] or '').strip() != self.見積ＮＯ２:
                break                                  # 別の見積に移った
            owari = all(int(w[na] or 0) == v for na, v in zip(ato, shimai))
            if w.kesu() != self.正常:
                raise Abend(ronri, 'DELETE', w.status)
            if owari:
                break

    # ================================================================
    #  項目ワークファイル追加（673行 MAIN-0500-RTN）
    # ================================================================
    def MAIN_0500_RTN(self):
        self._ワークへ写す('AJBKFL1', 'AWKKFL1', ('MITKOB',), 'ワーク項目')

    # ================================================================
    #  明細ワークファイル追加（808行 MAIN-0700-RTN）
    # ================================================================
    def MAIN_0700_RTN(self):
        self._ワークへ写す('AJBMFL1', 'AWKMFL1', ('MITKOB', 'GYOBAN'), 'ワーク明細')

    def _ワークへ写す(self, moto_na, saki_na, ato, kazoe):
        """本ファイルの行を順に読んで、ワークへ1件ずつ書く。"""
        d = self.ファイル[moto_na]
        w = self.ファイル[saki_na]
        henkou = None                                  # Ｄ１－変更回数（ID "3" で使う）
        if self.処理ＩＤ２ == '3':
            henkou = self.ファイル['AJBGFL1']['UPDCNT']
        if d.hajime(self.見積ＮＯ２, *([0] * len(ato))) != fairu.SEIJOU:
            return
        while True:
            if d.tsugi() != fairu.SEIJOU:
                break
            if (d['MITUNO'] or '').strip() != self.見積ＮＯ２:
                break
            naka = dict(d.rec)
            if self.処理ＩＤ２ == '3':                 # 新旧テーブル(1)→(2)
                # `MOVE Ｄ２－新旧テーブル(1) TO (2)`（689行）。
                # 新旧テーブルは**ＯＣＣＵＲＳ ２の集団項目**で、その中に
                # さらに繰返し（科目金額 等）が入れ子になっている。
                # 表の列名は入れ子を潰して `_1`〜`_5` と平らに並んでいるため、
                # **どこまでが新旧テーブルの中か**が列名からは決まらない。
                # ＸＦＤＬＩＢ のコピー原文が要る。**推測で写さない**。
                raise 未実装('新旧テーブル(1)→(2) の写し', 689,
                             'ＸＦＤＬＩＢ のコピー原文が未入手で、'
                             '入れ子の繰返しの範囲が決まりません')
                naka['UPDCNT'] = int(henkou or 0) + 1
                d.rec = dict(naka)
                if d.kakinaosu() != self.正常:
                    raise Abend(moto_na, 'REWRITE', d.status)
            if self.処理ＩＤ２ in ('5', '6'):          # 93.03.22 追加
                naka['MITUNO'] = self.複写先見積ＮＯ２
                if saki_na == 'AWKKFL1':
                    naka['SEIBAN'] = ' '               # 製番
                    for na in ('JYUKOU', 'KANNOK', 'BOXNOK', 'CHNOK', 'DCTNOK'):
                        naka[na] = 0
                    naka['STATUS'] = '0'               # 進捗状況
                naka['UPDCNT'] = 0
                if (naka.get('DELFLG') or '').strip() == '1':
                    continue                           # 消えている行は写さない
            w.rec = naka
            if w.kaku() != self.正常:
                raise Abend(saki_na, 'WRITE', w.status)
            self.書いた[kazoe] += 1

    @staticmethod
    def _gun(hyo, ja, gyo=None):
        """集団項目（ＣＯＢＯＬの `Ｗ１－メーカテーブル` 等）の中の列を返す。

           出どころは**ファイル定義体**（`proto/cim/fdef_rec.json`）。
           ＸＦＤＬＩＢ のコピー原文は未入手なので、ＣＯＢＯＬ の日本語名と
           定義体の日本語名が**そのまま合うものだけ**を引く。
           合わないものは**推測せず `未実装` で止める**（方針1-3）。
        """
        import json, pathlib as _p
        koko = _p.Path(__file__).resolve().parent.parent / 'fdef_rec.json'
        d = json.loads(koko.read_text(encoding='utf-8')).get(hyo) or {}
        for x in d.get('gun', ()):
            if x['ja'] == ja:
                ko, kuri = [], x.get('kaisu') or {}
                for na in x['ko']:
                    n = kuri.get(na)
                    ko += (['%s_%d' % (na, i) for i in range(1, n + 1)] if n
                           else [na])
                return ko
        raise 未実装('集団項目「%s」（%s）' % (ja, hyo), gyo,
                     'ＸＦＤＬＩＢ のコピー原文が未入手で、'
                     'ファイル定義体に同じ名前の集団項目がありません')

    @staticmethod
    def _shinkyuu(hyo):
        """**新旧テーブル**（ＯＣＣＵＲＳ ２）の中の列を返す。

           表の列は `KOMKBN_1`／`KOMKBN_2` のように添字つきで並ぶ。
           `_1` と `_2` があって `_3` が無いものが新旧テーブルの中身
           （`_3` 以上まであるものは別のＯＣＣＵＲＳ）。
           実測：AJBKFP 58本・AJBMFP 22本。
        """
        from ..schema_gen import TABLES
        cols = [c[0] for c in TABLES[hyo]['cols']]
        aru = set(cols)
        return [c[:-2] for c in cols
                if c.endswith('_1') and c[:-2] + '_2' in aru
                and c[:-2] + '_3' not in aru]

    # ================================================================
    #  チェックファイル更新①②（734／863行）＝ 旗を立てる
    # ================================================================
    def MAIN_0600_RTN(self):
        self._hata('TENKFK')                           # 転記済フラグ項目

    def MAIN_0800_RTN(self):
        self._hata('TENKFM')                           # 転記済フラグ明細

    def _hata(self, na):
        f = self.ファイル['ACHKFL1']
        if f.yomu(self._saki()) != self.正常:
            return                                     # IF SW-FILE-ACHKF = 正常
        self.UPDT_SET_RTN()
        f['UPDDAY'] = self.WK_UPD_DATE
        f['UPDTIM'] = self.WK_SYS_TIME
        f['WSID'] = ' '
        f[na] = '1'
        if f.kakinaosu() != self.正常:
            raise Abend('ACHKFL1', 'REWRITE', f.status)

    # ================================================================
    #  ダミーレコード（888／756行）＝ 「しまいの印」
    # ================================================================
    def ダミーレコード付与(self):
        """（888行）6/23 追加。しまいの印を1件ずつ置く。**既にあれば そのまま**。"""
        for ronri, kagi in (('AWKKFL1', (self.見積ＮＯ２, 999999)),
                            ('AWKMFL1', (self.見積ＮＯ２, 999999, 99999))):
            self._shimai(ronri, kagi)

    def ダミーレコード生成(self):
        """（756行）明細・項目に、頭（0）としまい（999999）の印を置く。"""
        saki = self._saki()
        self._shimai('AWKMFL1', (saki, 0, 0))
        self._shimai('AWKMFL1', (saki, 999999, 99999))
        self._shimai('AWKKFL1', (saki, 0))
        self._shimai('AWKKFL1', (saki, 999999))

    def _shimai(self, ronri, kagi):
        w = self.ファイル[ronri]
        w.rec = {}
        for na, v in zip(FAIRU[ronri][2], kagi):
            w[na] = v
        w['DELFLG'] = '1'
        st = w.kaku()
        if st not in (self.正常, self.重複):
            raise Abend(ronri, 'WRITE', st, kagi)
