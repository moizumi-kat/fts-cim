# -*- coding: utf-8 -*-
"""お渡し用の zip を組み立てる。

    python bin/zip_tsukuru.py [出来上がりの置き場]

■ なぜ台本にしておくか（2026-12-02）
  前回（2026-12-01）は手で組み立てたため、**手順書に書き漏れ**が出た。
    ・`データ取り込み.bat` が「手順書 8(3)」を指しているのに、
      手順書にその節が無かった。
    ・索引（`sakuin.py`）を張る手順がどこにも無かった。
      張らないと読み取りが全表走査になり、照合に25分かかる。
  組み立てを台本にして、**書いたものと入れるものがずれない**ようにする。

■ 入れないもの
  ・`ftscim.db`（約6ＧＢ・現地で作る）
  ・`tenso/`（ＦＩＭＰＯＲＴ が書いた実データのＣＳＶ）
  ・`__pycache__` / `*.pyc` / `*.bak*` / `*.log` / 確認結果
"""
import os, sys, io, pathlib, zipfile, datetime

NE = pathlib.Path(__file__).resolve().parent.parent      # リポジトリの根
HI = datetime.date.today().strftime('%Y%m%d')
NA = os.environ.get('ZIP_NA') or ('FTSCIM_試作_%s' % HI)
# 同じ日に作り直したときは、お渡し済みの版と取り違えないよう
#   ZIP_NA='FTSCIM_試作_20261222_訂正版'  のように名前を分けられる（2026-12-22）

# 入れないもの（名前の一部で判定）
NOZOKU_BUN = ('__pycache__', '/.git', '/tenso/')
NOZOKU_SUE = ('.pyc', '.pyo', '.db', '.db-journal', '.db-wal', '.log')

# ■ 過去の版の記録。**消さずに 99_これまでの記録 へ寄せる**（2026-12-10）
#   `01_ソフト/proto` に10月の文書が4本混じっていて、村上様が
#   「どれが今の話か」で迷う状態だった。中身は記録として要るので
#   捨てずに、現物とは別の場所へ置く。
MUKASHI = (
    '★まず これだけ_20261210版.txt',
    '至急_起動batで実データが消えます_20261210.txt',
    '★ファイル定義を現行のままにしました.txt',
    '★第5版 COBOLロジックの移植.txt',
    '★第6版 月度と全項目つき合わせ.txt',
    '★第10版 数の型（Decimal）の不具合の修正.txt',
    # ★`止まったところ_ご確認用.txt` は 2026-12-25 に現在の内容へ書き直した
    #   （24本・区分を実態に合わせた）ので、記録ではなく**現物**として入れる。
    # 2026-12-15 の版から、前の版の文書も記録へ寄せる
    '打合せ用_いまの状況_20261213.txt',
    '村上様へのお願い_20261214.txt',
    # 2026-12-19 の版から
    '★まず これだけ_20261210版.txt',
    # 2026-12-21 の版から
    '★まず これだけ_20261219版.txt',
    # 2026-12-22 の版から
    '★まず これだけ_20261221版.txt',
    # 2026-12-22 訂正版から。村上様のご指摘で用済み（原文は全て提供済み）
    '村上様へのお願い_20261219_足りない原文.txt',
    # 2026-12-24 の版から。お詫びと訂正は読んでいただいたので記録へ
    '★まず これだけ_20261222版.txt',
    '村上様へ_お詫びと訂正_20261222.txt',
    # 2026-12-25 の版から
    '★まず これだけ_20261224版.txt',
    # ご回答（2026-12-25・工程105 ＣＳＥＩＪＬ１／工程44 ゼロのテーブルは
    #   出力しない）をいただいて反映済みなので、記録へ寄せる
    '村上様へのお願い_20261224_ご確認2点.txt',
)
# 走らせた結果そのもの。配るものではない
SEISEIBUTSU = ('止まったところ.txt', '確認結果.txt')


def iranai(rel: str) -> bool:
    r = '/' + rel.replace(os.sep, '/')
    if any(b in r for b in NOZOKU_BUN):
        return True
    if r.endswith(NOZOKU_SUE):
        return True
    na = r.rsplit('/', 1)[-1]
    if '.bak' in na or na.startswith('確認結果'):
        return True
    return False


# ---- 現地で叩く bat（Windows・cp932 で入れる）-------------------------
BAT = {}

BAT['はじめて実行.bat'] = r"""@echo off
rem  初回だけ。部品を入れて、表を作ります（手順書 4）。
cd /d "%~dp0"
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo 部品が入れられませんでした。つながらないサーバの場合は
  echo 手順書の「vendor フォルダ」の項をご覧ください。
  pause
  exit /b 1
)
python run.py --seed
echo.
pause
"""

BAT['データ取り込み.bat'] = r"""@echo off
rem  ＳＦＬ．ｚｉｐ から実データを取り込みます（手順書 8(3)）。
rem  使い方： このファイルに SFL.zip をドラッグ＆ドロップ
rem           または  データ取り込み.bat D:\受領\SFL.zip
cd /d "%~dp0"
if "%~1"=="" (
  echo SFL.zip の場所を指定してください。
  echo   例）データ取り込み.bat D:\受領\SFL.zip
  echo   または このファイルに SFL.zip をドラッグ＆ドロップ
  pause
  exit /b 1
)
echo 567 表・約 1,491 万件を取り込みます。数時間かかります。
echo そのあと索引（インデックス）を張ります。
echo 「474本の索引を張りました」まで出て終わりです。
echo ディスクの空きは 15GB 以上をご確認ください（DBは約6GBになります）。
echo.
python load_sfl_zip.py "%~1"
echo.
pause
"""

BAT['索引を張る.bat'] = r"""@echo off
rem  索引（インデックス）を張ります（手順書 8(4)）。
rem  取り込みの最後で自動的に張るので、通常は不要です。
rem  取り込みが索引の途中で止まったときだけ使ってください。
rem  何度流しても害はありません。
cd /d "%~dp0"
python sakuin.py
echo.
pause
"""

BAT['社内LANに公開して起動.bat'] = r"""@echo off
rem  1台のPCを一時的に社内ＬＡＮへ公開して試すとき（手順書 8・ほかのPCから）。
rem  何人もが常時使う場合は「サーバとして起動.bat」をお使いください。
cd /d "%~dp0"
set FTSCIM_HOST=0.0.0.0
echo 同じ社内LANのパソコンから  http://<このPCのIPアドレス>:5000
echo 止めるときは Ctrl+C
python run.py
pause
"""

BAT['接続確認.bat'] = r"""@echo off
rem  表と件数を確かめます（手順書 7）。
cd /d "%~dp0"
python dbcheck.py
echo.
pause
"""

BAT['確認.bat'] = r"""@echo off
rem  現物の紙と数字が合うか照合します（手順書 8(2)）。
cd /d "%~dp0"
python verify.py
echo.
pause
"""

BAT['確認結果を保存.bat'] = r"""@echo off
rem  照合の結果を 確認結果.txt にまとめます（パスワードは伏せ字）。
cd /d "%~dp0"
python report.py
echo.
pause
"""

BAT['サーバとして起動.bat'] = r"""@echo off
rem  何人もが同時に使うとき（waitress・手順書 9）。
cd /d "%~dp0"
python serve.py
pause
"""

BAT['起動.bat'] = r"""@echo off
rem  1人で試すとき（手順書 5）。
cd /d "%~dp0"
python run.py
pause
"""

YOMU = """================================================================
 02_データ について
================================================================

 このフォルダは空です。実データはここには入っていません。

 村上様が 2026-11-24 にご提供くださった

        SFL.zip  （492本・展開すると約 7.4GB）

 を、このフォルダか、サーバ上の任意の場所へ置いてください。
 **展開は不要です。zip のままお使いください。**

 置いたら、手順書 8(3) のとおりに取り込みます。

        01_ソフト\\proto\\データ取り込み.bat  に zip をドラッグ＆ドロップ

 または

        cd /d C:\\FTSCIM\\proto
        python load_sfl_zip.py D:\\受領\\SFL.zip

 ・567 表・約 1,491 万件です。数時間かかります。
 ・1本ずつ取り出して取り込み、終わったら消すので、
   展開用に 7.4GB を空ける必要はありません。
 ・まず数本だけ試したいときは、表名を並べてください。

        python load_sfl_zip.py D:\\受領\\SFL.zip ABUHMP ASETMP

 ・取り込みのあと、件数は  接続確認.bat  で確かめられます。

----------------------------------------------------------------
 ★索引（インデックス）について
----------------------------------------------------------------

 取り込みの最後で**自動的に張ります**。
 「474本の索引を張りました」まで出て終わりです。

 索引が無いと**動きが数百倍遅くなります**。現行は索引ファイルなので
 読み取りはキーで1件を引きますが、索引が無いと毎回が全表走査に
 なり、照合に25分かかりました（AJBMFP は 880万件あります）。

 取り込みが索引の途中で止まった場合だけ、あとから

        01_ソフト\\proto\\索引を張る.bat    （または python sakuin.py）

 を実行してください。何度流しても害はありません。

----------------------------------------------------------------
 ★ディスクの空きについて
----------------------------------------------------------------

 データベースは **約6ＧＢ** になります。取り込みの途中は作業領域も
 使うため、**空き15ＧＢ以上**をご確認のうえ始めてください。

----------------------------------------------------------------
 ★データベース名について
----------------------------------------------------------------

 試作は**書き込みをします**。本番と同じデータベースを指さないよう、
 必ず別の名前（例 FTSCIM_PROTO）をお使いください。
 dbcheck.py と cleanup_old.py に取り違いを止める歯止めを入れて
 ありますが、名前を分けていただくのが確実です。
"""


def main():
    saki = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else NE.parent
    deki = saki / ('%s.zip' % NA)
    n = 0
    with zipfile.ZipFile(deki, 'w', zipfile.ZIP_DEFLATED) as z:
        # ソフト本体（proto / bin / README）
        for moto in ('proto', 'bin'):
            for p in sorted((NE / moto).rglob('*')):
                if not p.is_file():
                    continue
                rel = str(p.relative_to(NE))
                if iranai(rel):
                    continue
                na2 = p.name
                if na2 in SEISEIBUTSU:
                    continue                      # 走らせた結果は配らない
                if na2 in MUKASHI:
                    z.write(p, '%s/99_これまでの記録/%s' % (NA, na2))
                    n += 1
                    continue
                z.write(p, '%s/01_ソフト/%s' % (NA, rel.replace(os.sep, '/')))
                n += 1
        # ■ ＣＯＢＯＬ・ＣＬ の原文（2026-12-14）
        #   画面の「変換したプログラムを実データで動かす」は、原文をその場で
        #   写して動かす。原文を入れていなかったため、村上様の環境では
        #   動かしようがなかった（ModuleNotFoundError のあとに、原文が無い
        #   というところで必ず止まる）。古川電気工業様ご自身の資産なので、
        #   そのままお返しする形で同梱する。
        moto = NE / 'cim' / 'utf8'
        n_moto = 0
        if moto.is_dir():
            for p2 in sorted(moto.iterdir()):
                if not p2.is_file():
                    continue
                z.write(p2, '%s/01_ソフト/cim/utf8/%s' % (NA, p2.name))
                n_moto += 1
                n += 1
            print('   ＣＯＢＯＬ・ＣＬ の原文 %d本を入れました。' % n_moto)
        else:
            print('   ★原文のフォルダ（%s）がありません。' % moto)

        # ■ ＪＥＦ変換表の現物（2026-12-15・村上様ご提供）
        #   `bin/jef_hyo.py` はこれを機械で起こしたもの。**出どころが
        #   分かるように現物も一緒に入れる**（18ＫＢ）。作り直すときは
        #       python bin/gen_jef_hyo.py genbutsu/FMB1JEFM.TXT bin/jef_hyo.py
        for na3 in ('FMB1JEFM.TXT', 'JEFコード変換手順書.txt'):
            p3 = NE / 'genbutsu' / na3
            if p3.is_file():
                z.write(p3, '%s/01_ソフト/genbutsu/%s' % (NA, na3))
                n += 1
            else:
                print('   ★ＪＥＦ変換表の現物（%s）がありません' % na3)

        if (NE / 'README.md').is_file():
            z.write(NE / 'README.md', '%s/01_ソフト/README.md' % NA)
            n += 1

        # 現地で叩く bat（Windows なので cp932）
        for na, naka in BAT.items():
            z.writestr('%s/01_ソフト/proto/%s' % (NA, na),
                       naka.replace('\n', '\r\n').encode('cp932'))
            n += 1

        # データの置き場の案内
        z.writestr('%s/02_データ/お読みください.txt' % NA,
                   YOMU.replace('\n', '\r\n').encode('cp932'))
        n += 1

        # 手順書は 01_ソフト/proto のものを一番上にも置く（見つけやすく）
        # 2026-12-22 「お願い_20261219_足りない原文」は、村上様のご指摘で
        #   用済みになった（原文は全て提供済み・こちらの数え違い）。
        #   上位に残すと生きた依頼書に見えるので記録へ寄せ、
        #   代わりに「お詫びと訂正」を上位へ置く。
        # 2026-12-25 「ご確認2点」はご回答をいただいて反映済みなので上位から外し、
        #   「止まったところ_ご確認用」（24本・全件）を上位へ置く。
        for na in ('★まず これだけ.txt',
                   '止まったところ_ご確認用.txt',
                   'サーバ導入手順書.txt',
                   'ＥＣ２導入手順書.txt'):
            p = NE / 'proto' / na
            if p.is_file():
                z.write(p, '%s/%s' % (NA, na))
                n += 1
            else:
                print('   ★%s が proto にありません' % na)

    print('%s  （%d ファイル／%s バイト）'
          % (deki, n, format(deki.stat().st_size, ',')))

    # ■ 書いたものと入れたものがずれていないか、その場で検める
    with zipfile.ZipFile(deki) as z:
        namae = z.namelist()
        warui = []
        if not any(x.endswith('/sakuin.py') for x in namae):
            warui.append('sakuin.py が入っていない')
        # ★索引のキーの一覧。これが無いと現地で**黙って0本**になる
        #   （ＣＯＢＯＬ原文は同梱していないため。2026-12-02 実測）
        han = [x for x in namae if x.endswith('/sakuin.json')]
        if not han:
            warui.append('sakuin.json（索引のキーの一覧）が入っていない')
        else:
            import json
            k = json.loads(z.read(han[0]).decode('utf-8'))
            kumi = sum(len(v) for v in k.values())
            if kumi < 400:
                warui.append('sakuin.json のキーが %d通りしかない（474通りのはず）'
                             % kumi)
            else:
                print('   検め: 索引のキー %d表・%d通りが入っています。'
                      % (len(k), kumi))
        # 原文が入っているか（入っていないと「実データで動かす」が使えない）
        kob = [x for x in namae if '/cim/utf8/' in x and x.upper().endswith('.COB')]
        if len(kob) < 800:
            warui.append('ＣＯＢＯＬ の原文が %d本しか入っていない（863本のはず）'
                         % len(kob))
        else:
            print('   検め: ＣＯＢＯＬ の原文 %d本が入っています。' % len(kob))
        if not any(x.endswith('索引を張る.bat') for x in namae):
            warui.append('索引を張る.bat が入っていない')
        for x in namae:
            if x.endswith('サーバ導入手順書.txt'):
                t = z.read(x).decode('cp932')
                if 'load_sfl_zip' not in t:
                    warui.append('手順書に実データの取り込み手順が無い')
                if 'sakuin' not in t:
                    warui.append('手順書に索引の手順が無い')
                if '(3)' not in t:
                    warui.append('手順書に 8(3) が無い（bat が指している）')
        # 手順書が名前を挙げている bat が、全部入っているか
        import re
        moji = ''   # 文書の中身をつなげたもの（bat と .txt の検めで使う）
        for x in namae:
            if x.endswith(('サーバ導入手順書.txt', 'ＥＣ２導入手順書.txt',
                           'お読みください.txt', '★まず これだけ.txt')):
                moji += z.read(x).decode('cp932')
        aru = set(x.split('/')[-1] for x in namae if x.endswith('.bat'))
        yobu = set(re.findall(
            r'[0-9A-Za-zぁ-んァ-ヶ一-龠ａ-ｚＡ-Ｚ０-９・ー]+\.bat', moji))
        for b in sorted(yobu - aru):
            warui.append('手順書が %s を呼んでいるのに入っていない' % b)
        for b in sorted(aru - yobu):
            warui.append('%s が入っているのに手順書に出てこない' % b)
        # 文書が名前を挙げている .txt が入っているか（参照切れ）
        #   以前 `★まず これだけ.txt` が「★第4版の修正点.txt をご覧
        #   ください」と書いているのに、その紙が入っていなかった。
        #   ■ 文中から名前を切り出すので、**断片を拾わない**ようにする
        #     （2026-12-02 実測：`ftscim.db・確認結果.txt` から
        #       `db・確認結果.txt` を、`★まず これだけ.txt` から
        #       `これだけ.txt` を拾って誤検出した）
        aru_txt = set(x.split('/')[-1] for x in namae if x.endswith('.txt'))
        # これから作られるもの・ログは、入っていなくて当たり前
        yurusu = {'確認結果.txt', 'torikomi.log'}
        # 名前に空白は許さない（前の語まで飲み込むため）。空白入りの
        # 名前（`★まず これだけ.txt`）は、下の末尾一致で拾える。
        for nama in set(re.findall(
                r'[★0-9A-Za-zぁ-んァ-ヶ一-龠ａ-ｚＡ-Ｚ０-９ー_\.]+\.txt',
                moji)):
            x = nama.strip()
            if not x or x in yurusu or x in aru_txt:
                continue
            # 入っているファイル名の末尾と一致すれば、同じものを指している
            if any(a.endswith(x) or x.endswith(a) for a in aru_txt):
                continue
            warui.append('文書が %s を指しているのに入っていない' % x)
        if any(x.endswith('.db') for x in namae):
            warui.append('データベースが入ってしまっている')
        if any('/tenso/' in x for x in namae):
            warui.append('実データのＣＳＶが入ってしまっている')
        if warui:
            print('★おかしいところ:')
            for w in warui:
                print('   ・%s' % w)
            return 1
        print('   検め: 索引の手順・取り込みの手順とも入っています。')
        print('   検め: データベース・実データＣＳＶは入っていません。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
