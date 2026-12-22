# -*- coding: utf-8 -*-
"""A10070PO が使うファイルの定義。bin/gen_fairu.py が自動生成。**手で直さない。**

   FILE-CONTROL をそのまま写したもの。
   FAIRU の1件 = 論理名: (COBOLの名前, 物理表, [キーの列], 状態項目)
"""

FAIRU = {
    'AWKGFL1' : ('ワーク鑑'          , 'AWKGFP' , ['MITUNO'], 'W010-STACD'),
    'AWKKFL1' : ('ワーク項目'         , 'AWKKFP' , ['MITUNO', 'MITKOB'], 'W020-STACD'),
    'AWKMFL1' : ('ワーク明細'         , 'AWKMFP' , ['MITUNO', 'MITKOB', 'GYOBAN'], 'W030-STACD'),
    'ANAMML1' : ('名称マスタ'         , 'ANAMMP' , ['NAMKBN', 'NAMCD'], 'M010-STACD'),
    'ASIYML1' : ('仕様マスタ'         , 'ASIYMP' , ['SIYOCD'], 'M020-STACD'),
    'ABUHML1' : ('部品マスタ'         , 'ABUHMP' , ['PARTCD'], 'M030-STACD'),
    'ASETML1' : ('セットマスタ'        , 'ASETMP' , ['SETCD'], 'M040-STACD'),
    'CSHKML1' : ('製品区分マスタ'       , 'CSHKMP' , ['SEIKBN'], 'M050-STACD'),
    'AKAKML1' : ('掛率マスタ'         , 'AKAKMP' , ['YOBKEY'], 'M060-STACD'),
    'ATYUML1' : ('中分類マスタ'        , 'ATYUMP' , ['TYUBCD'], 'M070-STACD'),
}
