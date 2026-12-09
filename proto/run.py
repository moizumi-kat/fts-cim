# -*- coding: utf-8 -*-
"""起動。

  初回だけ：  python3 run.py --seed     （データベースを作って現物サンプルを入れる）
  ふだん：    python3 run.py            （http://127.0.0.1:5000 で開く）
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Windows のコマンドプロンプトは cp932 です。万一そこに無い文字を出そうとしても
# 途中で止まらないようにします（止まると作業がそこで終わってしまうため）。
try:
    sys.stdout.reconfigure(errors='replace')
    sys.stderr.reconfigure(errors='replace')
except Exception:
    pass

if '--seed' in sys.argv:
    from cim import seed
    try:
        n = seed.run()
    except ValueError as e:
        # 現行の桁に収まらない値があった。SQL Server は切り捨てでエラーになるので、
        # 中途半端に入れずにここで止める。
        print('\n' + '!' * 64)
        print('[中止] 現物サンプルが現行ファイルの桁に収まりませんでした。')
        print('  %s' % e)
        print('\n  この表示をそのままお送りください。修正版をお出しします。')
        print('!' * 64)
        sys.exit(1)
    # ■ 接続先を**正しく**出す（2026-12-09）
    #   ここは接続先に関わらず SQLITE_PATH を出していた。
    #   ＳＱＬ Ｓｅｒｖｅｒ につないでいても「ftscim.db を作りました」と
    #   出るので、**ＳＱＬｉｔｅ に入ってしまったように見える**。
    #   こちらで実際に誤解した（村上様も同じ誤解をされていたはず）。
    from cim import config as _c
    _saki = ('ＳＱＬ Ｓｅｒｖｅｒ' if _c.DRIVER == 'mssql'
             else 'ＳＱＬｉｔｅ（%s）' % _c.SQLITE_PATH)
    print('現物サンプルを入れました：%s（製番 %d件）' % (_saki, n))
    if '--run' not in sys.argv:
        sys.exit(0)

# ■ ★ＳＱＬ Ｓｅｒｖｅｒ のとき、**勝手にサンプルを入れ直さない**
#   （2026-12-09 実データ4,994件が0件になるのを実測して判明）
#   ここは接続先に関わらず「ＳＱＬｉｔｅのファイルが無ければ seed」
#   という作りだった。ＳＱＬ Ｓｅｒｖｅｒ につないでいると
#   ＳＱＬｉｔｅのファイルは当然無いので、**起動のたびに seed.run()**
#   が走る。seed.run() は 567表すべてを `DELETE FROM` するので、
#   **数時間かけて取り込んだ実データが全部消える。**
#   村上様が 起動.bat を押した瞬間に消えていた。
#   → ＳＱＬ Ｓｅｒｖｅｒ では何もしない。表が無ければ init() が作る。
#     サンプルが要るときは `run.py --seed` を明に叩いていただく。
from cim.config import SQLITE_PATH, DRIVER
if DRIVER != 'mssql' and not os.path.exists(SQLITE_PATH):
    from cim import seed
    seed.run()
    print('データベースが無かったので作りました：%s' % SQLITE_PATH)

# 既にあるデータベースにも、足りない表（聞き取りなど）を作っておく
from cim.db import connect, init
_c = connect(); init(_c); _c.close()

from cim.web import app
if __name__ == '__main__':
    port = int(os.environ.get('PORT', '5000'))
    # 既定は自分のPCの中だけ。社内LANの他のPCからも見せたいときは
    #   FTSCIM_HOST=0.0.0.0  を指定する（導入手順書 8 を参照）。
    #   ログイン機能はないので、つながる人は誰でも見られます。
    host = os.environ.get('FTSCIM_HOST', '127.0.0.1')
    print('FTS-CIM Python版 試作  →  http://127.0.0.1:%d' % port)
    if host != '127.0.0.1':
        print('  ※ 社内LANに公開しています（ログイン機能はありません）')
    app.run(host=host, port=port, debug=False)
