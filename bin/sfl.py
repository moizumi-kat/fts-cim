# -*- coding: utf-8 -*-
"""富士通ASPの保存ファイル（.SFL）から、レコードをそのまま取り出す。

  ■ 出どころ（2026-11-24）
    村上様が SFL.zip に同梱してくださった **sfl2csv.ps1**（.SFL を CSV にする
    PowerShell）が、形式を正確に書き起こしている。ここはその仕様どおりに作った。
    → genbutsu/20261124_SFL/sfl2csv.ps1
    それまでは「筋の通るレコードが並ぶ位置を探す」という当てもので読んでいた。
    当てものは120本中80本しか刻みを当てられず、**SF編成を取り違えていた**
    （SF編成はブロック構造なので、すきま無く並んでいない）。

  ■ 形式は 256バイト境界のブロックで見分ける
    PF編成（物理ファイル）… どこかの 256バイト境界に EBCDIC "CNTL" がある
      CNTL +0x10  レコード長（2バイト）
      CNTL +0x20  有効件数（4バイト）
      CNTL +0x24  総件数（削除済みを含む・4バイト）
      データ部は CNTL +0x800 から。
        1枠 ＝ 印1バイト（0x80 有効／0x00 削除済み）＋レコード
        印が 0xFF で終わり。
    SF編成（順編成ファイル）… 0x300 に EBCDIC "FLB " がある
      0x328  レコード長（2バイト）
      0x32A  1ブロックのレコード数
      0x32B  ブロック長（512バイト単位）
      データ部は 0x500 から。各ブロックの先頭4バイトは
        件数（2バイト）＋ブロック番号（2バイト）。件数 0x8000 のブロックで終わり。
      **SF編成はファイルの中に項目定義を持たない** → 定義体（.SMB）から与える。

  ■ 値の入りかた（型は定義体の X/N/U/P）
    X … EBCDIC（cp037）n バイト
    N … JEF n バイト。0x4040 は全角空白。どちらも 0xA1〜0xFE なら EUC-JP と同じ。
    U … ゾーン10進。各バイトの下位4ビットが数字。最後のバイトの上位が 0xD0 なら負。
    P … パック10進。16進にして最後の1桁が符号（D か B なら負）。
    小数は桁で表す（COBOL は小数点を持たない）ので、定義の小数桁で割る。
"""
import re, functools, pathlib
from decimal import Decimal

try:
    from . import teigitai_moji            # JEF の読み取りを使い回す
except Exception:
    import teigitai_moji

SEI = 0x80                                  # 有効なレコードの印
KESHI = 0x00                                # 削除済み
OWARI = 0xFF                                # 終わりの印

_CNTL = bytes((0xC3, 0xD5, 0xE3, 0xD3))     # EBCDIC "CNTL"
_FLB = bytes((0xC6, 0xD3, 0xC2, 0x40))      # EBCDIC "FLB "


def _u16(b, o):
    return b[o] * 256 + b[o + 1]


def _u32(b, o):
    return _u16(b, o) * 65536 + _u16(b, o + 2)


# ── 形式を見分けて、レコードの位置を並べる ───────────
def kaiseki(michi_ka_byte):
    """.SFL → {'kata','naga','ichi','yuukou','soukei','kesu','owari_made'}

       ichi は**有効なレコードの先頭位置**の並び。
    """
    b = (michi_ka_byte if isinstance(michi_ka_byte, (bytes, bytearray))
         else pathlib.Path(michi_ka_byte).read_bytes())

    cntl = -1
    for o in range(0, len(b) - 4, 256):
        if b[o:o + 4] == _CNTL:
            cntl = o
            break

    if cntl >= 0:
        naga = _u16(b, cntl + 0x10)
        yuukou = _u32(b, cntl + 0x20)
        soukei = _u32(b, cntl + 0x24)
        ichi, kesu = [], 0
        p = cntl + 0x800
        while p + naga < len(b) and b[p] != OWARI:
            if b[p] == SEI:
                ichi.append(p + 1)
            else:
                kesu += 1
            p += naga + 1
        return {'kata': 'PF', 'naga': naga, 'ichi': ichi, 'yuukou': yuukou,
                'soukei': soukei, 'kesu': kesu,
                'owari_made': p + naga < len(b)}

    if b[0x300:0x304] != _FLB:
        if _assyuku(b):
            raise ValueError(_ASSYUKU_BUN)
        raise ValueError('CNTL も FLB も見つかりません（未対応の形式）')

    naga = _u16(b, 0x328)
    hako = b[0x32A]                          # 1ブロックのレコード数
    hako_naga = b[0x32B] * 512               # ブロック長
    ichi = []
    p = 0x500
    while p + 4 <= len(b):
        kazu = _u16(b, p)
        if kazu == 0x8000:
            break
        if kazu > hako:
            raise ValueError('ブロックの件数が不正（0x%X で %d 件）' % (p, kazu))
        for k in range(kazu):
            ichi.append(p + 4 + k * naga)
        p += hako_naga
    return {'kata': 'SF', 'naga': naga, 'ichi': ichi, 'yuukou': len(ichi),
            'soukei': len(ichi), 'kesu': 0, 'hako': hako,
            'hako_naga': hako_naga, 'owari_made': p + 4 <= len(b)}


# ── 型とバイト数 ───────────────────────────────
def _assyuku(b):
    """先頭が「ＣＯＭＰＲＥＳＳ」なら、退避ジョブが圧縮した控え。

    ■ ＪＵＺＡＮＦＰ.ＳＦＬ だけこれだった（2026-12-10 実測）
      先頭8バイトが ＪＥＦ の 'COMPRESS'（続けて 'Ver001'）。
      そのあとは普通の ＳＦＬ に見えるが、中の記録は圧縮されていて
      空白埋め（0x40）が 0.4% しか無い（非圧縮なら数十%）。
      この表を使う現行プログラムは ＳＡＶＪＵＺＡＮ.ＣＬ ＝
      「銀行提出用総手持ファイル退避（ＭＯへの退避）」だけで、
      **読むプログラムは無い＝退避された控えそのもの**。
      推測で解くと誤ったデータが入るので、解かずに
      「圧縮なしで出し直してください」と伝える。
    """
    return bytes(b[:8]) == b'\xc3\xd6\xd4\xd7\xd9\xc5\xe2\xe2'    # ＪＥＦ の 'COMPRESS'


_ASSYUKU_BUN = (
    '圧縮された形式です（先頭が ＣＯＭＰＲＥＳＳ Ver001）。'
    ' これは退避ジョブ（例 ＳＡＶＪＵＺＡＮ.ＣＬ＝銀行提出用総手持ファイル退避）が'
    ' 圧縮して書き出した控えで、普通の ＳＦＬ ではありません。'
    ' 中身を推測で解くと誤ったデータが入るので、取り込みません。'
    ' → この1本だけ、圧縮なしで出し直していただければ取り込めます。')


@functools.lru_cache(maxsize=None)
def naga(ty):
    """列の型 → バイト数。定義体の型と1対1（可変長は無い）。

       以前は varchar／nvarchar に「先頭2バイトの長さ欄」があるとみていたが、
       それは誤りだった（2026-11-24）。ABUHMP 部品名称の謎の2バイトは
       長さ欄ではなく、DDL が char(30) と2バイト足りなかったため
       （定義体では X(32)。実データに32文字が16件ある）。
    """
    m = re.match(r'(nvarchar|varchar|char|nchar|numeric|decimal)\((\d+)(?:,(\d+))?\)',
                 str(ty))
    if not m:
        raise ValueError('知らない型: %r' % ty)
    k, a = m.group(1), int(m.group(2))
    if k in ('char', 'varchar'):
        return a
    if k in ('nchar', 'nvarchar'):
        return a * 2
    if k == 'numeric':
        return a
    return (a + 2) // 2


@functools.lru_cache(maxsize=None)
def _rec_naga(cols):
    return sum(naga(c[1]) for c in cols)


def rec_naga(cols):
    """列の並び → レコード長（印の1バイトは含めない）。"""
    return _rec_naga(tuple(cols))


# ── 値の取り出し ───────────────────────────────
def _zone(b, shou=0):
    """ゾーン10進。各バイトの下位4ビットが数字。最後の上位が 0xD0 なら負。"""
    if not b:
        return None
    s = ''.join(str(x & 0x0F) for x in b)
    if not s.isdigit():
        return None
    v = Decimal(s)
    if (b[-1] & 0xF0) == 0xD0:
        v = -v
    return v / (10 ** shou) if shou else v


KETA_KIRI = {}          # 宣言の桁より長くて切った数（列名 → 件数）。調べ物用


def _pack(b, shou=0, dare=None, keta=None):
    """パック10進。16進にして最後の1桁が符号（D か B なら負）。

    ■ **空白のままの欄は 0 にする**（2026-12-10 実測）
      ＥＢＣＤＩＣ の空白は 0x40。日付欄などが未設定のまま空白で
      埋まっていることがあり、それをパック10進として読むと

          0x40 x5 → hex '4040404040' → 符号 '0'・数 '404040404'

      となって、**9桁の数に見えてしまう**。
      ＣＮＴＫＦＰ の 着手予定日／完了予定日 が各8件これで、
      定義は decimal(8,0)（8桁）なので ＳＱＬ Ｓｅｒｖｅｒ が

          DataError: ('22003', ... Arithmetic overflow error converting
             numeric to data type numeric

      で弾いた。ＳＱＬｉｔｅ は桁を見ないので**黙って 404040404 が入る**。
      桁の広い列（decimal(15,0) 等）では ＳＱＬ Ｓｅｒｖｅｒ でも
      定義内に収まるので、**エラーも出ずに入ってしまう**。それが怖い。

      ゾーン10進の側は、もともと 0x40 を 0 と読む（0x40 & 0x0F = 0）。
      ＝**空白の数値欄は 0**、という扱いが既にある。パック側もそれに
      合わせる。レコードごと落とす（None を返す）のは**データが消える**
      ので採らない。
    """
    if not b:
        return None
    s = b.hex().upper()
    fugo, kazu = s[-1], s[:-1]
    if not kazu.isdigit():
        return None
    # ■ **宣言された桁数より多い先頭は、ＣＯＢＯＬ では使われない**（2026-12-10）
    #   PIC 9(08) COMP-3 は (8+2)//2 = 5 バイト＝桁が9つ入る器で、
    #   **先頭の1桁は使われない**（ＣＯＢＯＬ は下位8桁だけ見る）。
    #   ここを9桁ぜんぶ読んでいたため、未設定で空白（0x40）のまま
    #   だった ＣＮＴＫＦＰ の 着手予定日／完了予定日（40 40 40 40 4F）が
    #       404040404（9桁）
    #   になり、decimal(8,0) に入らず ＳＱＬ Ｓｅｒｖｅｒ が
    #       DataError: ('22003', ... Arithmetic overflow error converting
    #          numeric to data type numeric
    #   で弾いた（ＳＱＬｉｔｅ は桁を見ないので黙って入っていた）。
    #   下位8桁を取れば 4040404 で、ＣＯＢＯＬ が見る値と同じになる。
    #   まともな値（例 20261201）は先頭桁が 0 なので**何も変わらない**。
    if keta and len(kazu) > keta:
        if dare and kazu[:-keta].strip('0'):
            # 落ちる先頭が 0 でない＝**値が実際に変わる**ところだけ数える
            KETA_KIRI[dare] = KETA_KIRI.get(dare, 0) + 1
        kazu = kazu[-keta:]
    v = Decimal(kazu)
    if fugo in ('D', 'B'):
        v = -v
    return v / (10 ** shou) if shou else v


SO, SI = 0x28, 0x29          # 日本語の開始／終了コード


def _moji(b):
    """文字項目（X）のバイト列 → 文字。**シフトコードがあれば混じり読み**。

       ■ 根拠（2026-11-26 村上様ご回答）
         「SHIFT1 は日本語データ開始コード X'28'、SHIFT2 は日本語データ
           終了コード X'29'」
         文字項目の中に、この2つで囲んで日本語（ＪＥＦ2バイト）を入れる。
         ＡＢＵＨＭＰ の部品名称は 4,994件のうち **2,901件**がこれを含む。
             4040 e5d4 40 4d 40 f8f0 28 b3d1 29 5d
             ＝「  VM ( 80」＋〈日本語開始〉角〈終了〉＋「)」
         1バイトずつ読んでいたため「  VM ( 80·J)」と化けていた。

       ■ 安全側（方針1-3）
         **開始・終了の対がある項目だけ**混じり読みにする。無い項目は
         これまでどおり1バイトずつ（＝回帰ゼロ）。ＥＢＣＤＩＣ の
         `(` は 0x4D・`)` は 0x5D なので、0x28／0x29 を括弧と
         取り違えることはない。
    """
    if SO in b and SI in b and b.index(SO) < b.rindex(SI):
        # ★データ用の混在読み（2026-12-14）。以前は見出し用の `_mazari()` を
        #   呼んでいたため、半角カナの表が当たらず（'ｱﾗ-ﾑ'→'aÝ-w'）、
        #   外字が3文字に開いて桁が変わっていた。詳しくは
        #   teigitai_moji.mazari_data の註。
        return teigitai_moji.mazari_data(b)
    return teigitai_moji.ebcdic_data(b)


def _ebcdic(b):
    """EBCDIC n バイト → n 文字。**末尾の空白は切らない**（2026-11-24）。

       COBOL の項目は固定長で、現行ファイルは末尾を空白（0x40）で埋めている。
       切ってしまうと、SQL Server の char(n)（桁いっぱいまで空白で埋めて返す）
       と振る舞いが変わり、実データとの突き合わせで食い違う
       （鑑の 件名３・特記事項 で実測。9,796件＋α がずれた）。
    """
    return teigitai_moji.ebcdic_data(b)


def _jef(b):
    """JEF n×2 バイト → n 文字。**末尾の全角空白も切らない**（_ebcdic と同じ理由）。

       外字は**桁が変わらない**置き換えを使う（nibyte_data）。見出し用の
       'No.'（3文字）を使うと固定長の項目で後ろの文字が半分に切れる。
    """
    return teigitai_moji.nibyte_data(b)


KAHEN = {
    # 「先頭2バイト＝後ろに続く有効データのバイト数（2バイトバイナリ）」の
    # **可変長文字項目**。表名 → 列名。
    #
    # ■ 根拠（2026-11-26）
    #   村上様ご回答「定義体の先頭2バイトは後ろに続く有効データのバイト数を
    #   2バイトのバイナリで表したもの。データベースのテーブルにデータを
    #   入れ込むときは先頭2バイトは対象外になります」
    #
    # ■ 定義体には可変長の印が無い（実測）
    #   ABUHMP の PARTNA と PARTCD の項目レコードを 0x00〜0x40 まで
    #   突き合わせたが、違うのは名前・位置・桁だけだった。
    #   ですので**実データで判定する**（`bin/chk_kahencho.py`）。判定は
    #     ① 先頭2バイトの n が 0 ≦ n ≦ 桁数−2
    #     ② 位置 2+n から後ろは全部詰め物（0x40／0x20／0x00）
    #
    # ■ 安全側に寄せている（方針1-3）
    #   取り違えて可変長にすると値が2バイトずれて**黙って間違う**。
    #   ですので**実データで確かめたものと、村上様が名指しされたものだけ**。
    #   同じレイアウトの写し（AWKMFP／FAJBMFP／TAJBMFP／論理ファイル）は
    #   実データが手元に無いので入れていない。届いたら chk_kahencho.py で
    #   判定して足す。
    'ABUHMP':   {'PARTNA'},                  # 部品名称 実測 4,994件すべて一致
    'ASETMP':   {'SETNAM'},                  # セット回路名称 実測 1,987件
    'BUHHOSFP': {'BUHMEI'},                  # 部品補足名称 実測 2,542件（52桁）
    'AJBMFP':   {'NAME___1', 'NAME___2'},    # 名称 村上様が名指しされた2列
    'FAJBMFP':  {'NAME___1', 'NAME___2'},    # 同じレイアウト・実データでも確認
}
# ■ AJBMFP／FAJBMFP の名称が2列ある理由（2026-11-26 実測）
#   定義体は `NAME`（32桁）1項目だが、親の集団項目 `NOTBL`（新旧テーブル）が
#   **ＯＣＣＵＲＳ 2** なので、列は NAME___1（位置34）と NAME___2（位置166・
#   刻み132）の2つになる。村上様が名指しされた NAME___1／NAME___2 はこれ。
#
# ■ 入れていないもの（実データが手元に無い）
#   AWKMFP／TAJBMFP（.SFL が空）・論理ファイル（ABUHML1 等。取り込みは
#   物理ファイルだけなので要らない）。届いたら chk_kahencho.py で判定する。


# **シフト符号（X'28'／X'29'）そのものを持つ列**。表名 → 列名。
#
# ■ 根拠（2026-12-15）
#   村上様ご回答「KFKNSBK の SHIFT1／SHIFT2 は X'28'／X'29' で、
#   データベースにも試作にも対象外です」
#   中身は日本語の始まり・終わりの合図で、値ではない。そのまま入れると
#   データベースを見たときに**変な文字（制御文字）**として出る。
#
# ■ 名前では引けない（実測でやり直した）
#   はじめは見出しが「シフトコード」「全角Ｓ／全角Ｅ」の列だけ対象外に
#   したが、**同じ中身なのに見出しの書き方が7通りあって大量に漏れた**。
#       シフトコード１／２      KFKNSBK ほか6表
#       全角Ｓ０１０／全角Ｅ０１０  AURPFS
#       ＳＯ０１／ＳＩ０１        CMIYAFP
#       件名シフト開始／終了      GKUMIKSF
#       漢字開始１／漢字終了１     SAKZPCSF
#       文字判断１／２          BANKINSF
#       **見出しが無い**         TENURISF／TENURI2F／TENURI3F
#   名前の揺れは数えきれないので、**中身で決めた**（方針1-1）。
#   判定は「その列の値が**1件残らず** X'28' か X'29'」のときだけ。
#   1件でも違う値があれば本物のデータなので対象外にしない。
#   洗い出す道具 … `python3 -I bin/chk_shift_retsu.py <SFL.zip>`
#   ＥＢＣＤＩＣ の `(` は 0x4D・`)` は 0x5D なので、括弧と
#   取り違えることはない。表が増えたら同じ道具で引き直すこと。
SHIFT_RETSU = {
    'AURPFS':   None,            # 62列（全角Ｓ…全角Ｅ）。見出しで引く＝下の判定
    'CMIYAFP':  {'HEN1', 'HEN2', 'HEN3', 'HEN4'},            # 実測 7,739件
    'TENURI3F': {'URHEN1', 'URHEN2', 'URHEN3', 'URHEN4'},    # 実測 7,739件
    'TENURI2F': {'URHEN1', 'URHEN2', 'URHEN3', 'URHEN4'},    # 実測 7,673件
    'TENURISF': {'URHEN1', 'URHEN2', 'URHEN3', 'URHEN4'},    # 実測 7,673件
    'GKUMIKSF': {'KENFG1', 'KENFG2', 'TANFG1', 'TANFG2',
                 'AENFG1', 'AENFG2', 'SEIFG1', 'SEIFG2',
                 'SHIFG1', 'SHIFG2', 'SHIFG3', 'SHIFG4'},    # 実測 5,774件
    'SAKZPCSF': {'FLAG%d' % i for i in range(1, 13)},        # 実測 3,171件
    'BANKINSF': {'MOJI01', 'MOJI02'},                        # 実測 125件
    'KFKNSWK':  {'SHIFT1', 'SHIFT2'},                        # 実測 116件
    'KFKNSBK':  {'SHIFT1', 'SHIFT2'},                        # 実測 84件（村上様名指し）
    'KFKNSDF':  {'SHIFT1', 'SHIFT2'},                        # 実測 84件
    'KFKSWK':   {'SHIFT1', 'SHIFT2'},                        # 実測 84件
    'KFKNSDFA': {'SHIFT1', 'SHIFT2'},                        # 実測 76件
    'KFKNSDFB': {'SHIFT1', 'SHIFT2'},                        # 実測 76件
}


def kahen_hiku(michi):
    """ファイル名から、その表の可変長項目の列名を返す。

       `AJBMFP1.SFL`／`AJBMFP2.SFL` のように**分割して書き出された**ものが
       あるので（村上様 2026-11-24「AJBMFP1,2,3 ⇒ AJBMFP」）、
       末尾の数字を落としても引く。
    """
    na = pathlib.Path(michi).stem.upper()
    if na in KAHEN:
        return KAHEN[na]
    m = re.match(r'^(.*?)\d+$', na)
    if m and m.group(1) in KAHEN:
        return KAHEN[m.group(1)]
    return frozenset()


def shift_hiku(michi):
    """ファイル名から、その表のシフト符号の列名を返す（`kahen_hiku` と同じ引き方）。

       `AURPFS` だけは 62列あり見出し（全角Ｓ／全角Ｅ）で引けるので、
       一覧では None にしてある（`dan()` が見出しから拾う）。
    """
    na = pathlib.Path(michi).stem.upper()
    if na not in SHIFT_RETSU:
        m = re.match(r'^(.*?)\d+$', na)
        na = m.group(1) if m else na
    return frozenset(SHIFT_RETSU.get(na) or ())


def _kahen_atai(bb):
    """可変長文字項目のバイト列 → **先頭2バイトを外した**バイト列。

       桁数は変えない（2バイトぶん右を空白で埋める）。レコードの中の
       位置も、ほかの列の位置も動かさないため。
    """
    n = int.from_bytes(bb[:2], 'big')
    honbun = bb[2:]
    if 0 <= n <= len(honbun):
        honbun = honbun[:n] + b'\x40' * (len(honbun) - n)
    return honbun + b'\x40\x40'


@functools.lru_cache(maxsize=None)
def dan(cols, shift_na=None):
    """列の並び → 1レコードを解く手順。**表ごとに1回だけ**作る。

    ■ ここが取り込みの速さを決めていた（2026-12-10 実測）
      以前は hitotsu() が **1行ごと・1列ごとに** naga()／str()／
      re.match() を呼び直していた。ＡＪＢＫＦＰ は列が333本あるので、
      1,201件を読むだけで naga() 40万回・re.match 77万回（実測）。
      型は表ごとに決まっていて行ごとに変わらないので、1回ぶん解いて
      使い回す。**取り出す値は一切変わらない**（同じ結果になることを
      全表で突き合わせて確認済み）。
    """
    # ■「全角Ｓ…全角Ｅ」で囲まれた列は、定義が X（1バイト）でも
    #   **中身は2バイト**（2026-12-14 実測）。
    #   帳票用のワークファイル ＡＵＲＰＦＳ だけが、シフト符号（0x28／0x29）を
    #   **別の列として持っている**（列名 X28010／X29010、見出し「全角Ｓ０１０」
    #   「全角Ｅ０１０」）。囲まれた列を1バイトで読むと
    #       '·4ﾜ^¥1ﾜK  ﾐWﾐﾍﾐFﾐCﾐﾙ'  ← 読めない
    #   になる。2バイトで読むと
    #       '株式会社　ユアテック'
    #   と出る。実データ186件すべてで X28*＝0x28・X29*＝0x29 を確認済み。
    #
    # ■ シフト符号そのものを入れている列は**対象外**（2026-12-15 村上様ご回答）
    #   「KFKNSBK の SHIFT1／SHIFT2 は X'28'／X'29' で、データベースにも
    #     試作にも対象外です」
    #   中身は日本語の始まり・終わりの合図（制御文字）で、値ではない。
    #   そのまま入れると、データベースを見たときに**変な文字**として出る。
    #   列は残して**空**で入れる（列を消すと定義体と並びが合わなくなる）。
    #   8表76列（ＡＵＲＰＦＳ 62・ＫＦＫＮＳＢＫ等 各2）。
    nibyte_retsu = set()
    shift_retsu = set(shift_na or ())
    _naka = False
    for na_, _ty, _ja, _pic in cols:
        if '全角Ｓ' in _ja:
            _naka = True
            shift_retsu.add(na_)
            continue
        if '全角Ｅ' in _ja:
            _naka = False
            shift_retsu.add(na_)
            continue
        if _naka:
            nibyte_retsu.add(na_)

    out = []
    i = 0
    for na_, ty, _ja, _pic in cols:
        n = naga(ty)
        k = str(ty)
        if na_ in shift_retsu:
            shu, shou, keta = 'S', 0, 0          # シフト符号＝対象外（空で入れる）
        elif k.startswith(('nchar', 'nvarchar')):
            shu, shou, keta = 'J', 0, 0
        elif k.startswith(('char', 'varchar')):
            shu, shou, keta = ('J' if na_ in nibyte_retsu else 'A'), 0, 0
        else:
            m = re.match(r'(numeric|decimal)\((\d+),(\d+)\)', k)
            shu = 'Z' if m.group(1) == 'numeric' else 'P'
            shou = int(m.group(3))
            keta = int(m.group(2))          # 宣言された総桁数
        out.append((na_, shu, i, i + n, n, shou, keta if shu == 'P' else 0))
        i += n
    return tuple(out)


def _hitotsu_dan(rec, dd, kahen=()):
    """dan() で作った手順で1レコードを解く（中身は旧 hitotsu と同じ）。"""
    d = {}
    for na_, shu, a, b, n, shou, keta in dd:
        bb = rec[a:b]
        if len(bb) < n:
            return None
        if shu == 'S':
            d[na_] = ''                  # シフト符号＝対象外（村上様 2026-12-15）
        elif shu == 'J':
            d[na_] = _jef(bb)
        elif shu == 'A':
            d[na_] = _moji(_kahen_atai(bb) if na_ in kahen else bb)
        else:
            v = _zone(bb, shou) if shu == 'Z' else _pack(bb, shou, na_, keta)
            if v is None:
                return None                  # HIGH-VALUE 等。呼び手が空で埋める
            d[na_] = v
    return d


def hitotsu(rec, cols, kahen=()):
    """1レコードのバイト列 → {列名: 値}。筋が通らなければ None。"""
    return _hitotsu_dan(rec, dan(tuple(cols)), kahen)


def yomu(michi, cols):
    """.SFL 1本 → ([ {列名: 値} ], データの先頭位置, 読めなかった枠の数)。"""
    kahen = kahen_hiku(michi)
    b = pathlib.Path(michi).read_bytes()
    j = kaiseki(b)
    if j['naga'] != rec_naga(cols):
        raise ValueError('レコード長が合いません（ファイル %d / 定義 %d）'
                         % (j['naga'], rec_naga(cols)))
    out, dame = [], 0
    dd = dan(tuple(cols), shift_hiku(michi))
    for p in j['ichi']:
        r = _hitotsu_dan(b[p:p + j['naga']], dd, kahen)
        if r is None:
            dame += 1
            continue
        out.append(r)
    return out, (j['ichi'][0] if j['ichi'] else 0), dame


def yomitoru(michi, cols):
    """load_sfl.py 向け。(列の並び, レコードの並び, 先頭位置) を返す。

       型の当て直し（旧 toku）は要らなくなった。レコード長はファイル自身が
       持っており、定義体（.SMB）と合うことを確かめるだけでよい。
    """
    rec, st, _dame = yomu(michi, cols)
    return cols, rec, st


# ── PF編成はファイル自身が項目定義を持つ ─────────────
"""■ どこにあるか（sfl2csv.ps1 より・2026-11-24）
     0x040E  項目数（2バイト）
     1280 + i*32 から1項目32バイト
       +8  (8)  項目名（EBCDIC）
       +16 (2)  1要素のバイト長
       +18 (1)  型（U ゾーン10進／P パック10進／X 英数／N 日本語JEF）
       +20 (2)  桁数
       +24 (2)  レコード内の開始位置（1起点）
       +26 (2)  繰返し1回分のバイト長
       +28 (2)  繰返し回数（0＝繰返しなし）
   **小数の桁はここに無い**（スクリプトも小数点を付けずに出す）。
   小数が要るときは定義体（.SMB）から取る。
"""


def ko_teigi(michi_ka_byte):
    """PF編成の .SFL → 項目定義の並び。SF編成は定義を持たないので [] を返す。"""
    b = (michi_ka_byte if isinstance(michi_ka_byte, (bytes, bytearray))
         else pathlib.Path(michi_ka_byte).read_bytes())
    cntl = -1
    for o in range(0, len(b) - 4, 256):
        if b[o:o + 4] == _CNTL:
            cntl = o
            break
    if cntl < 0:
        return []
    out = []
    for i in range(_u16(b, 0x40E)):
        o = 1280 + i * 32
        if o + 32 > len(b):
            break
        out.append({
            'na': b[o + 8:o + 16].decode('cp037', 'replace').strip(),
            'naga': _u16(b, o + 16),
            'kata': b[o + 18:o + 19].decode('cp037', 'replace'),
            'keta': _u16(b, o + 20),
            'ichi': _u16(b, o + 24),
            'step': _u16(b, o + 26),
            'kaisu': _u16(b, o + 28),
        })
    return out


def hirogeru(ko):
    """項目定義 → (列名, 項目, レコード内のオフセット0起点) の並び。

       **繰返しが「連なり」か「交互」かは 刻み(step) と 長さ(naga) で決まる**
       （2026-11-24 実測）。
         刻み＝長さ … その項目の繰返しが連続して並ぶ（例 AJBGFP MITGAK
                       位置549 長7 刻み7 反復2 → 549, 556）
         刻み＞長さ … 兄弟と交互に並ぶ＝集団項目の繰返し（例 NOKIB4SF
                       KAISHI 位置42 長4 刻み8 反復50、OWARI 位置46 長4 刻み8）
       sfl2csv.ps1 は「同じ刻み・反復の項目をまとめる」としているが、それだと
       AJBGFP の MITGAK と SASKIN（どちらも刻み7・反復2だが連なり）を交互に
       並べてしまう。値は明示オフセットで読むので CSV の値は正しく、列の順だけ
       入れ替わる。ここでは**位置どおりの順**にする（定義体から起こした表定義と
       一致し、422本中392本はもともと一致していた）。
       列名は英名を _ で6文字に詰めて _1, _2 …（変換仕様書4.2）。
    """
    out = []
    i = 0
    while i < len(ko):
        k = ko[i]
        if not k['kaisu']:
            out.append((k['na'], k, k['ichi'] - 1))
            i += 1
            continue
        if k['step'] == k['naga']:
            # 連なり。この項目だけで展開する。
            for n in range(1, k['kaisu'] + 1):
                out.append(('%s_%d' % (k['na'].ljust(6, '_'), n), k,
                            k['ichi'] - 1 + (n - 1) * k['step']))
            i += 1
            continue
        # 交互。同じ刻み・反復で、1回分の中に収まる兄弟をまとめる。
        g = [k]
        j = i + 1
        while (j < len(ko) and ko[j]['kaisu'] == k['kaisu']
               and ko[j]['step'] == k['step']
               and ko[j]['ichi'] < k['ichi'] + k['step']):
            g.append(ko[j])
            j += 1
        for n in range(1, k['kaisu'] + 1):
            for m in g:
                out.append(('%s_%d' % (m['na'].ljust(6, '_'), n), m,
                            m['ichi'] - 1 + (n - 1) * m['step']))
        i = j
    return out


# ── 大きいファイルを逐次に読む ─────────────────────
"""■ なぜ要るか（2026-11-24）
   AJBMFP1.SFL は 1.9GB、AJBKFP1.SFL は 1.7GB ある。ファイルを丸ごと読んで
   レコードを全部リストに持つ作りだとメモリが足りず、取り込みが途中で殺された。
   そこでヘッダだけ読んで、あとは**少しずつ読みながら1件ずつ返す**。
"""
_YOMI = 1 << 23                             # 一度に読む量（8MB）


def _cntl_sagasu(f, kagiri=1 << 26):
    """開いたファイルから CNTL の位置を探す。無ければ -1。256バイト境界のみ見る。"""
    f.seek(0)
    ichi = 0
    nokori = b''
    while ichi < kagiri:
        b = f.read(_YOMI)
        if not b:
            break
        b = nokori + b
        for o in range(0, len(b) - 3, 256):
            if b[o:o + 4] == _CNTL:
                return ichi + o
        tsukatta = (len(b) // 256) * 256
        nokori = b[tsukatta:]
        ichi += tsukatta
    return -1


def atama(michi):
    """.SFL のヘッダだけ読む → {'kata','naga','hajime','yuukou','soukei',...}"""
    with open(michi, 'rb') as f:
        cntl = _cntl_sagasu(f)
        if cntl >= 0:
            f.seek(cntl)
            h = f.read(0x30)
            return {'kata': 'PF', 'naga': _u16(h, 0x10),
                    'yuukou': _u32(h, 0x20), 'soukei': _u32(h, 0x24),
                    'hajime': cntl + 0x800}
        f.seek(0x300)
        h = f.read(0x30)
        if h[:4] != _FLB:
            f.seek(0)
            if _assyuku(f.read(8)):
                raise ValueError(_ASSYUKU_BUN)
            raise ValueError('CNTL も FLB も見つかりません（未対応の形式）')
        return {'kata': 'SF', 'naga': _u16(h, 0x28), 'hako': h[0x2A],
                'hako_naga': h[0x2B] * 512, 'hajime': 0x500,
                'yuukou': None, 'soukei': None}


def nagare(michi, cols):
    """.SFL を少しずつ読みながら {列名: 値} を1件ずつ返す。

       レコード長が定義と合わなければ、最初に例外にする（黙って読まない）。
    """
    j = atama(michi)
    naga_ = j['naga']
    # 手順は**この1本のあいだ不変**なので、ここで1回だけ作る（2026-12-10）
    dd = dan(tuple(cols), shift_hiku(michi))
    # ★可変長文字項目（先頭2バイト＝有効バイト数）を外す（2026-12-13）
    #   ここが**抜けていた**。`yomu()` には渡していたが、実際の取り込み
    #   （`proto/load_sfl_zip.py`）が使うのはこちら。そのため
    #   ＡＢＵＨＭＰ の部品名称・ＡＪＢＭＦＰ の名称などが、先頭2バイトの
    #   バイナリを付けたまま入っていた（画面に出して見つけた）。
    kahen = kahen_hiku(michi)
    if naga_ != rec_naga(cols):
        raise ValueError('レコード長が合いません（ファイル %d / 定義 %d）'
                         % (naga_, rec_naga(cols)))
    with open(michi, 'rb') as f:
        if j['kata'] == 'PF':
            waku = naga_ + 1
            f.seek(j['hajime'])
            nokori = b''
            while True:
                b = f.read(max(_YOMI // waku, 1) * waku)
                if not b:
                    return
                b = nokori + b
                n = len(b) // waku
                for i in range(n):
                    p = i * waku
                    if b[p] == OWARI:
                        return
                    if b[p] != SEI:
                        continue
                    r = _hitotsu_dan(b[p + 1:p + waku], dd, kahen)
                    if r is not None:
                        yield r
                nokori = b[n * waku:]
        else:
            hako, hako_naga = j['hako'], j['hako_naga']
            f.seek(j['hajime'])
            while True:
                b = f.read(hako_naga)
                if len(b) < 4:
                    return
                kazu = _u16(b, 0)
                if kazu == 0x8000:
                    return
                if kazu > hako:
                    raise ValueError('ブロックの件数が不正（%d 件）' % kazu)
                for k in range(kazu):
                    p = 4 + k * naga_
                    r = _hitotsu_dan(b[p:p + naga_], dd, kahen)
                    if r is not None:
                        yield r
