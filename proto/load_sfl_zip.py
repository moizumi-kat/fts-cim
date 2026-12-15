# -*- coding: utf-8 -*-
"""SFL.zip（村上様・2026-12-15／495本）をそのまま取り込む。

   ＊2026-12-15 の版は、11-24 版の JUZANFP（2.2MB・不完全）を
     8.2MB に差し替えたもの。ほかの494本はバイト単位で同じ（実測）。

    python load_sfl_zip.py <SFL.zip> [表名 …]

1本ずつ取り出して取り込み、終わったら消す（展開しきると7.4GB要るため）。
分割されているもの（AJBKFP1/2 → AJBKFP、AJBMFP1/2/3 → AJBMFP）は、
**同じ表へ足し込む**（ファイルごとに CNTL があるので、別々に読んで足すのが正しい）。
"""
import os, re, sys, zipfile, pathlib, tempfile, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
for _b in ('bin', os.path.join('fts-cim-repo', 'bin')):
    _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', _b)
    if os.path.isdir(_p):
        sys.path.insert(0, _p)
try:
    sys.stdout.reconfigure(errors='replace', line_buffering=True)
except Exception:
    pass
import sfl
from cim.db import connect, Q, ex, exm, keta_soroe, keta_naosu
from cim.schema_gen import TABLES


def hyo_na(stem):
    """ファイル名 → 表名。末尾の数字は分割の通し番号なので落とす。"""
    t = stem.upper()
    if t in TABLES:
        return t
    k = t.rstrip('0123456789')
    return k if k in TABLES else None


# ■ まとめ送り（fast_executemany）を使うか。
#   既定は使う。何かあれば FTSCIM_FAST_INSERT=0 で従来の1行ずつに戻せる。
from cim import config as _cfg
_HAYAI = (os.environ.get('FTSCIM_FAST_INSERT', '1') != '0'
          and _cfg.DRIVER == 'mssql')
HAYAI_KOUHO = (True, False) if _HAYAI else (False,)

# ■ **対象外と決めたファイル**（2026-12-11・調べて確定）
#   ＳＦＬ に入っているが表定義が無いもの。どれも
#   **退避（ＳＡＶＦＩＬＥ）か変換出力（ＣＮＶＦＩＬＥ）の控え**で、
#   **読む ＣＯＢＯＬ は1本も無い**（863本を検索して0本）。
#   見落としと区別できるよう、理由つきで出す。
TAISHOGAI = {
    'AJKTFS':   '退避・変換出力の控え（ＳＡＶＦＩＬＥ／ＣＮＶＦＩＬＥ。読むＣＯＢＯＬ無し）',
    'D20520BK': '変換出力の控え（ＣＬ３Ｄ００００ の ＣＮＶＦＩＬＥ。読むＣＯＢＯＬ無し）',
    'D20530BK': '変換出力の控え（ＣＬ３Ｄ００００ の ＣＮＶＦＩＬＥ。読むＣＯＢＯＬ無し）',
    'JUZANFP':  '退避の控え・圧縮形式（ＳＡＶＪＵＺＡＮ.ＣＬ＝銀行提出用総手持'
                'ファイル退避。読むＣＯＢＯＬ無し）',
}

HAN = '2026-12-15'      # この版の目印。ログに出して**どの版が動いたか**が分かるようにする


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    zipmichi = sys.argv[1]
    hoshii = {t.upper() for t in sys.argv[2:]}
    z = zipfile.ZipFile(zipmichi)
    # ■ **どの版が動いたか**をログの先頭に出す（2026-12-09）
    #   修正版を当てていただいたのか、前の版のままなのかが
    #   ログから判別できず、原因の切り分けに手間取った。
    print('ＦＴＳ－ＣＩＭ 取り込み  版 %s' % HAN)
    print()
    meibo = collections.defaultdict(list)       # 表名 → [zip の中の名前]
    hoka = []
    for n in z.namelist():
        if not n.upper().endswith('.SFL'):
            continue
        t = hyo_na(pathlib.Path(n).stem)
        if t is None:
            hoka.append(n)
            continue
        if hoshii and t not in hoshii:
            continue
        meibo[t].append(n)

    con = connect()
    ok = ng = 0
    kensu = 0
    warui = []
    modoshi_hyo = []
    kari = pathlib.Path(tempfile.mkdtemp(prefix='sfl_'))
    try:
        for t in sorted(meibo):
            atama = [c[0] for c in TABLES[t]['cols']]
            # ■ まとめ送り→だめなら1行ずつ（2026-12-10）
            #   ＳＱＬ Ｓｅｒｖｅｒ では列の多い表の取り込みが遅すぎた
            #   （ＡＪＢＫＦＰ 333列＝84件/秒・1.6GB 1本で10時間超）。
            #   まとめ送りで入れて、万一弾かれたら **その表をまるごと
            #   巻き戻して** 従来どおり1行ずつで入れ直す。
            #   中途半端に入れたままにはしない。
            modoshita = False
            for hayai in HAYAI_KOUHO:
                ex(con, 'DELETE FROM %s' % t)
                n = 0
                dame = None
                kuwashiku = None
                # **1件ずつ流しながら入れる**（AJBMFP1 は 1.9GB あり、
                # 全件リストに持つとメモリが足りない＝実際に殺された 2026-11-24）。
                for nm in sorted(meibo[t]):
                    p = kari / pathlib.Path(nm).name
                    try:
                        with z.open(nm) as fi, open(p, 'wb') as fo:
                            while True:
                                buf = fi.read(1 << 22)
                                if not buf:
                                    break
                                fo.write(buf)
                        bun = 'INSERT INTO %s(%s) VALUES(%s)' % (
                            t, ','.join(Q(k) for k in atama),
                            ','.join('?' * len(atama)))
                        # ■ 小数の桁を**列の定義どおりにそろえる**（2026-12-07）
                        #   行ごとに桁が変わると ＳＱＬ Ｓｅｒｖｅｒ が弾く。
                        #   詳しくは db.keta_soroe の注記。
                        keta = keta_soroe(TABLES[t]['cols'])
                        tama = []
                        for d in sfl.nagare(str(p), TABLES[t]['cols']):
                            tama.append(tuple(keta_naosu(d.get(k), keta.get(k))
                                              for k in atama))
                            if len(tama) >= 5000:
                                # pyodbc の Connection に executemany は無い。
                                # カーソル経由（db.exm）を必ず通す。
                                exm(con, bun, tama, hayai)
                                n += len(tama)
                                tama = []
                        if tama:
                            exm(con, bun, tama, hayai)
                            n += len(tama)
                    except Exception as e:
                        # ■ **メッセージを切ってはいけない**（2026-12-09）
                        #   ここを `str(e)[:60]` にしていたため、
                        #       ProgrammingError: ('42000', "[42000] [Microsoft][ODBC
                        #       Driver 18 for SQL Server
                        #   でちょうど切れて、**原因が書いてある先が出なかった**。
                        #   村上様に2度メッセージをお願いしたが、何度流しても
                        #   出ないものを頼んでいた。切るのをやめる。
                        #   どこまで入ったか（何件目か）も出す。原因を絞るのに要る。
                        dame = '%s: %s' % (type(e).__name__, e)
                        #   理由（dame）は呼び手が1回だけ出すので、
                        #   ここでは繰り返さない（2026-12-11）。
                        kuwashiku = (
                            '  %s の %d件目あたりで止まりました'
                            '／列 %d／1回に流す件数 %d'
                            % (t, n + len(tama) + 1, len(atama), 5000))
                        break
                    finally:
                        if p.exists():
                            p.unlink()
                if not dame:
                    break
                con.rollback()
                if hayai:
                    modoshita = True      # まとめ送りが通らなかった表
                    continue
                break
            if dame and t in TAISHOGAI:
                # 対象外と決めたもの。落ちた表には数えない（2026-12-11）
                con.rollback()
                print('  %-10s 対象外（%s）' % (t, TAISHOGAI[t]))
                continue
            if dame:
                con.rollback()
                # ■ **同じ理由を3回出さない**（2026-12-11）
                #   以前は ここ・詳細・最後のまとめ で同じ長文を3回出して
                #   いた。村上様が「数本の表でエラー」と読まれたが、
                #   実際は ＪＵＺＡＮＦＰ **1本**だった（2026-12-11 のログ）。
                #   表ごとの行は1行に収め、理由は最後に1回だけ出す。
                mijikaku = dame.split('。')[0]
                if len(mijikaku) > 70:
                    mijikaku = mijikaku[:70] + '…'
                print('  %-10s ★取り込めませんでした（理由は最後にまとめて出します）'
                      % t)
                print('             %s' % mijikaku)
                warui.append((t, dame, kuwashiku))
                ng += 1
                continue
            con.commit()
            print('  %-10s %10s件  (%s)'
                  % (t, format(n, ','), ' '.join(sorted(
                      pathlib.Path(x).name for x in meibo[t]))))
            if modoshita:
                print('             ↑ まとめ送りが通らず、1行ずつで入れ直しました')
                modoshi_hyo.append(t)
            ok += 1
            kensu += n
    finally:
        con.close()
        for x in kari.glob('*'):
            x.unlink()
        kari.rmdir()

    print()
    print('%d表 %s件を取り込みました'
          % (ok, format(kensu, ',')))
    if ng == 0:
        print('取り込めなかった表はありません。')
    else:
        print('★ 取り込めなかった表は %d本 です（下に理由を書きます）' % ng)
    if warui:
        print()
        for t, dame, kuwashiku in warui:
            print('―― %s ――' % t)
            print('  %s' % dame)
            if kuwashiku:
                print(kuwashiku)
        print()
    if modoshi_hyo:
        print('まとめ送りが通らず1行ずつで入れ直した表 %d: %s'
              % (len(modoshi_hyo), ' '.join(modoshi_hyo)))
    if hoka:
        na_ra = [pathlib.Path(x).stem.upper() for x in hoka]
        wakaru = [x for x in na_ra if x in TAISHOGAI]
        nazo = [x for x in na_ra if x not in TAISHOGAI]
        if wakaru:
            print()
            print('対象外と決めたファイル %d本（調べて確定済み・問題ではありません）'
                  % len(wakaru))
            for x in wakaru:
                print('   %-10s %s' % (x, TAISHOGAI[x]))
        if nazo:
            print()
            print('★ 表定義が無く、理由も分かっていないファイル %d本: %s'
                  % (len(nazo), ' '.join(nazo)))
            print('   お知らせください。調べます。')

    # ■ 索引（インデックス）を張る。**取り込みと続けてやる**（2026-12-02）
    #   現行は索引ファイルなので COBOL の READ はキーで1件を引く。
    #   索引が無いと**毎回の READ が全表走査**になり、鑑の検算が
    #   25分かかった（AJBMFP は 880万件）。手順書に書いて人にやらせると
    #   **張り忘れる**ので、取り込みの最後でこちらから張る。
    #   既にあれば何もしない（CREATE INDEX IF NOT EXISTS）ので、
    #   何度流しても害は無い。
    print()
    print('■ 索引を張ります（これをしないと動きが数百倍遅くなります）')
    try:
        import sakuin
        if sakuin.main():
            # 0本だった（キーの一覧が無い等）。黙って終わらせない。
            print()
            print('★取り込みは終わりましたが、索引が張れていません。')
            print('  上の案内のとおりに直してから')
            print('      python sakuin.py')
            print('  を実行してください。')
            return 1
    except Exception as e:
        print('   索引を張れませんでした: %s' % e)
        print('   あとで  python sakuin.py  を実行してください。')
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
