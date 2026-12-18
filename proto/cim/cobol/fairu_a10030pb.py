# -*- coding: utf-8 -*-
"""A10030PB が使うファイルの定義。

   ■ なぜ手で書いたか（2026-12-18）
     `bin/gen_fairu.py` は `RECORD KEY IS AJBG-MITUNO` の「-」より後ろを
     列名にして起こす。ところが A10030PB は
         COPY AJBGFL1 OF XFDLIB  JOINING  Ｄ１  AS PREFIX
     という書き方で、キーが **`Ｄ１－見積ナンバー` と日本語**になっている。
     機械では列名に落ちないので、**ファイル定義体（表定義）の日本語名と
     突き合わせて**手で書いた。突き合わせは下のとおり。

         Ｄ１－見積ナンバー → AJBGFP.MITUNO    （見積ナンバー）
         Ｄ２－見積項番     → AJBKFP.MITKOB    （見積項番）
         Ｄ３－行番         → AJBMFP.GYOBAN    （行番）
         Ｗ１／Ｗ２／Ｗ３   → ワーク側。**列の並びは本ファイルと同一**
                              （AJBGFP↔AWKGFP 204列・AJBKFP↔AWKKFP 333列・
                                AJBMFP↔AWKMFP 59列。名前も順も一致を実測）

   FAIRU の1件 = 論理名: (COBOLの名前, 物理表, [キーの列], 状態項目)
"""

FAIRU = {
    'AJBGFL1': ('鑑ファイル',   'AJBGFP', ['MITUNO'],                     'WK-STS-AJBGF'),
    'AJBKFL1': ('項目ファイル', 'AJBKFP', ['MITUNO', 'MITKOB'],           'WK-STS-AJBKF'),
    'AJBMFL1': ('明細ファイル', 'AJBMFP', ['MITUNO', 'MITKOB', 'GYOBAN'], 'WK-STS-AJBMF'),
    'ACHKFL1': ('チェックＦ',   'ACHKFP', ['MITUNO'],                     'WK-STS-ACHKF'),
    'AWKGFL1': ('ワーク鑑',     'AWKGFP', ['MITUNO'],                     'WK-STS-AWKGF'),
    'AWKKFL1': ('ワーク項目',   'AWKKFP', ['MITUNO', 'MITKOB'],           'WK-STS-AWKKF'),
    'AWKMFL1': ('ワーク明細',   'AWKMFP', ['MITUNO', 'MITKOB', 'GYOBAN'], 'WK-STS-AWKMF'),
}
