# -*- coding: utf-8 -*-
"""画面（Flask）。

画面遷移は、村上様提供の「営業日報照会の画面遷移図」と、実ソース
（NPJYU4CS／NPJYU5CS と JYUSYORI・SZUGAMEN・URIGAMEN・JHYSYORI・GENSYOR1・
 BUTSYOR1・SINSYORI・KETGAMEN）で裏取りしたとおりです。

  営業日報照会（CHK4S010）        拠点行 J/Z/U → 3つの一覧、一覧の製番行 J → 受注票照会
  営業日報（Ａ）照会（CHK5S010）  上に加えて 製番行 G（物件検討あり→検討物件／なし→実行予算）、
                                  S → 営業用工程進捗、K → 打合せ決定内容
                                  ※ K は出図一覧・売上一覧だけ（受注一覧には無い）
"""
import csv, io, datetime, hmac, secrets
from flask import (Flask, render_template, request, redirect, url_for, abort,
                   Response, make_response, session)
from . import repo, koutei, hearing, jikkou, master, config, mitsumori, nagare
from . import genka
from . import noki as nokimod
from . import sakuzu as sakuzumod
from . import calendar as calmod
from . import caset as casetmod
from . import chouhyou, jokyo
from . import seiban as seibanmod
from . import tantou, nouki, shiire, sekkei, unit, shikakari, henkou
from . import uriage, zaiko, kentou
from .db import connect
from . import db as cimdb

app = Flask(__name__)
# 値が無い項目は空欄で出す（現行の画面と同じ）。None と表示しない。
app.jinja_env.finalize = lambda v: '' if v is None else v

LIST_OPS  = {'J': 'JGS', 'Z': 'JGSK', 'U': 'JGSK'}   # 実ソースで確認した選択肢
LIST_TITLE= {'J': '日報内訳　受注一覧', 'Z': '日報内訳　出図一覧', 'U': '日報内訳　売上一覧'}
LIST_SEL  = {'J': 'J:受票', 'Z': 'J:受注票', 'U': 'J:受注票'}
OPLBL     = {'J': '受注票照会', 'G': '製番別実行予算集計／検討物件', 'S': '営業用工程進捗', 'K': '打合せ決定内容'}
NO = {'営業日報照会': 211, '営業日報（Ａ）照会': 212, '営業日報マスタ（目標）メンテナス': 210}


# ------------------------------- ログイン（2026-12-02）
#   社内サーバ（社内ＬＡＮの中）だけなら要りませんが、**クラウドに置くと
#   ＵＲＬを知っている人なら誰でも全データが見られます**。中身は受注・
#   売上・原価・取引先・見積の実データ1,491万件なので、外に出す前に
#   必ず入れる必要があります。
#   積算コード選定システムと**同じ作り**に揃えています
#   （メールアドレス＝利用者ＩＤ ＋ 共通パスワード）。
#
#     APP_PASSWORD  未設定なら**認証オフ**（社内ＬＡＮでの試用向け）。
#                   クラウドに置くときは必ず設定してください。
#     APP_SECRET    未設定だと起動のたびにログインし直しになります。
APP_PASSWORD = config.setting('APP_PASSWORD', '')
app.secret_key = config.setting('APP_SECRET', '') or secrets.token_hex(32)

# ログインの要らない行き先（ここ以外は全部ログインが要る）
_SUTOORU = ('login', 'static')


@app.before_request
def _mon():
    """全部の画面をまとめて守る。

       画面ごとに付けて回ると**足し忘れ**が出るので、入口で一括にする。
    """
    if not APP_PASSWORD:
        return None
    if request.endpoint in _SUTOORU:
        return None
    if session.get('auth'):
        return None
    return redirect('/login')


LOGIN_HTML = """<!DOCTYPE html><html lang=ja><head><meta charset=UTF-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>ログイン</title>
<style>body{font-family:'Yu Gothic',Meiryo,sans-serif;background:#f7f5ef;display:flex;
align-items:center;justify-content:center;height:100vh;margin:0}
.box{background:#fff;border:1px solid #d6d1c4;border-radius:10px;padding:32px;width:330px}
h1{font-size:16px;color:#1e3a28;margin:0 0 4px}
.s{font-size:12px;color:#6b665c;margin:0 0 18px}
input{width:100%;padding:10px;border:1px solid #d6d1c4;border-radius:6px;font-size:14px;
box-sizing:border-box}
button{width:100%;margin-top:12px;padding:11px;background:#1e3a28;color:#fff;border:0;
border-radius:6px;font-size:14px;font-weight:700;cursor:pointer}
.e{color:#c0504d;font-size:12px;margin-top:10px}</style></head>
<body><form class=box method=post action=/login onsubmit="saveEm()">
<h1>ＦＴＳ－ＣＩＭ　試作</h1>
<p class=s>古川電気工業株式会社</p>
<input type=email name=user id=uid list=emails required autofocus autocomplete=off
       placeholder="メールアドレス（利用者ＩＤ）" style="margin-bottom:10px">
<datalist id=emails></datalist>
<input type=password name=pw placeholder="パスワード">
<button>ログイン</button>
{ERR}</form>
<script>
function _g(){try{return JSON.parse(localStorage.getItem('ftscim_emails')||'[]')}catch(e){return[]}}
document.getElementById('emails').innerHTML=_g().map(function(e){
  return '<option value="'+String(e).replace(/[<>&"]/g,'')+'">'}).join('');
try{document.getElementById('uid').value=localStorage.getItem('ftscim_email_last')||''}catch(e){}
function saveEm(){var em=(document.getElementById('uid').value||'').trim();if(!em)return;
  var l=_g().filter(function(x){return x!==em});l.unshift(em);l=l.slice(0,20);
  try{localStorage.setItem('ftscim_emails',JSON.stringify(l));
      localStorage.setItem('ftscim_email_last',em)}catch(e){}}
</script></body></html>"""


@app.route('/login', methods=['GET', 'POST'])
def login():
    if not APP_PASSWORD:
        return redirect('/')
    if request.method == 'POST':
        # hmac.compare_digest ＝ 1文字ずつ比べて途中で止めない（当て推量よけ）
        if hmac.compare_digest(request.form.get('pw', ''), APP_PASSWORD):
            session['auth'] = True
            session['user'] = request.form.get('user', '').strip()[:200]
            return redirect('/')
        return Response(LOGIN_HTML.replace(
            '{ERR}', '<div class=e>パスワードが違います</div>'),
            mimetype='text/html')
    return Response(LOGIN_HTML.replace('{ERR}', ''), mimetype='text/html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')


def _tsunagi():
    """いま**どちらのデータベースにつないでいるか**を一言で返す。

    ■ なぜ画面に出すか（2026-12-14）
      「ＳＱＬｉｔｅ で動いているのか、ＳＱＬ Ｓｅｒｖｅｒ で動いているのか」
      が画面から分からず、動かないときの切り分けに手間取った。
      既定は ＳＱＬｉｔｅ で、`FTSCIM_DRIVER=mssql` と `FTSCIM_DSN` を
      設定したときだけ ＳＱＬ Ｓｅｒｖｅｒ につなぐ。設定し忘れると
      **黙って ＳＱＬｉｔｅ のまま**動くので、ここに必ず出す。

      ＊接続文字列のパスワードは**絶対に出さない**。出すのはサーバ名と
        データベース名だけ（方針1-4）。
    """
    import re as _re
    if config.DRIVER == 'mssql':
        dsn = config.MSSQL_DSN or ''
        sv = (_re.search(r'SERVER=([^;]*)', dsn, _re.I) or [None, '?'])[1]
        db = (_re.search(r'DATABASE=([^;]*)', dsn, _re.I) or [None, '?'])[1]
        return 'ＳＱＬ Ｓｅｒｖｅｒ（%s / %s）' % (sv.strip(), db.strip())
    import os as _os
    michi = config.SQLITE_PATH
    aru = '' if _os.path.exists(michi) else '　★ファイルがありません'
    return 'ＳＱＬｉｔｅ（%s）%s' % (_os.path.basename(michi), aru)


def _nav(cur=None, q=''):
    con = connect()
    try:
        done = hearing.done_set(con)
    finally:
        con.close()
    tree = koutei.tree()
    if q:
        ql = q.lower()
        t2 = []
        for d in tree:
            cs = []
            for c in d['chu']:
                its = [p for p in c['rows'] if ql in (p['nm'] + p['cl']).lower()]
                if its: cs.append({'nm': c['nm'], 'rows': its})
            if cs: t2.append({'nm': d['nm'], 'chu': cs})
        tree = t2
        n = sum(len(c['rows']) for d in tree for c in d['chu'])
        cnt = '%d / %d 工程' % (n, len(koutei.all()))
    else:
        cnt = '%d 工程' % len(koutei.all())
    return {'tree': tree, 'cnt': cnt, 'cur': cur, 'q': q, 'done': done,
            'tsunagi': _tsunagi(),
            'riyousha': session.get('user', '') if APP_PASSWORD else ''}


@app.route('/')
def home():
    q = request.args.get('q', '').strip()
    return render_template('home.html', st=koutei.stats(), **_nav(None, q))


@app.route('/koutei/<int:no>')
def koutei_page(no):
    p = koutei.get(no)
    if not p: abort(404)
    return render_template('koutei.html', p=p,
                           senyou=(p.get('url') or koutei.IMPLEMENTED.get(p['nm'], '')),
                           **_nav(no))


# ------------------------------- 工程を実データで動かす（2026-11-24）
@app.route('/tables/<name>')
def table_rows(name):
    """表の中身を見る（実データの確かめ用・2026-11-24）。

       列名は現行の項目名（英名）＋日本語の項目名を見出しに添える。
       読むだけ。並び順は表のとおり（rowid 順）。
    """
    from .schema_gen import TABLES
    from .db import q, Q, kagiri_sql
    t = TABLES.get(name)
    if not t:
        abort(404)
    kazu = max(1, min(200, int(request.args.get('n', 50))))
    saki = max(0, int(request.args.get('p', 0)))
    con = connect()
    try:
        try:
            zen = q(con, 'SELECT COUNT(*) AS n FROM %s' % Q(name))[0]['n']
        except Exception:
            zen = 0
        try:
            gyo = q(con, kagiri_sql('SELECT * FROM %s' % Q(name),
                                    kazu, saki))
        except Exception as e:
            # ■ ここで黙って空にしていたので不具合が隠れた（2026-12-06）
            #   `kagiri_sql` の import をこの関数に入れ忘れていたとき、
            #   NameError がここで飲み込まれ、**中身が空のまま200**を
            #   返していた。画面を開いただけでは気づけない。
            #   何があったかを残す。
            app.logger.warning('表の中身が読めません %s: %s', name, e)
            gyo = []
            zen = 0
            yomenai = '%s: %s' % (type(e).__name__, e)
    finally:
        con.close()
    cols = [{'nm': c[0], 'ja': c[2], 'pic': c[3]} for c in t['cols']]
    return render_template('table_rows.html', t=t, name=name, cols=cols,
                           gyo=[dict(r) for r in gyo], zen=zen,
                           kazu=kazu, saki=saki, **_nav())


def _cl_dake(p, yoberu, aru):
    """ＣＯＢＯＬ の原文が1本も無い工程の**理由**（2026-12-25）。

       以前はＣＬを ＣＯＢＯＬ として動かそうとして、赤い
         「写せません: FileNotFoundError: ＣＯＢＯＬ の原文（…）がありません」
       を出していた。原文が足りないのではないので、理由を分けて書く。
         caset       … 原文は**元から無い**（ＣＡＳＥＴ生成）。仕様書から起こす
         tsukuranai  … 作らないと決めた分
         それ以外    … ＣＬ（手順書）の仕事。ＣＯＢＯＬ ではない
    """
    if not yoberu or any(aru.values()):
        return None
    moto = {ci.get('n'): ci.get('moto') for ci in (p.get('callinfo') or [])}
    wake = {moto.get(x) for x in yoberu}
    if wake == {'caset'}:
        riyuu = ('呼ぶ先がＣＡＳＥＴ（自動生成）なので、ＣＯＢＯＬ の原文は'
                 '**元からありません**。仕様書（冊子）から起こします。')
    elif wake == {'tsukuranai'}:
        riyuu = '作らないと決めた分です（対象外）。'
    else:
        riyuu = ('**原文が足りないのではなく**、ＣＯＢＯＬ ではない仕事'
                 '（退避・ＦＡＸ送信・一括出力の段取りなど）です。')
    return {'na': list(yoberu), 'riyuu': riyuu}


@app.route('/ugokasu/<int:no>')
@app.route('/ugokasu/<int:no>/<pgm>')
def ugokasu_page(no, pgm=None):
    """工程が呼ぶプログラムを**実際に動かして**、画面定義どおりに見せる。

       書き込みは取り消す（ROLLBACK）。確かめるだけで現データを汚さない。
    """
    p = koutei.get(no)
    if not p:
        abort(404)
    yoberu = jikkou.koutei_pgm(p)
    if pgm is None and yoberu:
        # ■ 先頭がＣＬ（手順書）のことがある（2026-12-19）
        #   工程が呼ぶ1本目は ＣＬ だけで ＣＯＢＯＬ の原文が無い場合がある
        #   （CA1Z1100・PPROF001・SAKUCLAC など）。そのまま動かそうとすると
        #   「原文がありません」で止まり、画面まで行けない。原文がある
        #   最初の1本を既定にする（どれを動かすかは人が選び直せる）。
        #   ★ さらに「**画面を持つ**最初の1本」を優先する（2026-12-19）
        #     工程が呼ぶ1本目はバッチのことが多く、画面を持つのは
        #     あとのほうにいる（工程155 資材発注価格確認照会 は
        #     FSIZIBCF ではなく FSIZIBCS が画面）。28工程で既定が変わる。
        #   ★ＣＯＢＯＬ の原文が1本も無い工程は、**何も動かさない**
        #     （2026-12-25）。以前は `yoberu[0]`（＝ＣＬ）を ＣＯＢＯＬ として
        #     動かそうとして、赤い
        #       「写せません: FileNotFoundError: ＣＯＢＯＬ の原文（CD4X0122.COB）
        #         がありません」
        #     を出していた。原文が無いのではなく**ＣＬ の仕事**（＝ＣＯＢＯＬ
        #     ではない）なので、これは不具合ではない。測定では 60工程が
        #     この見かけで、うち 13工程は専用画面も無いため「壊れている」
        #     ようにしか見えなかった（工程36・79〜82・139・171・189・232 ほか）。
        #     下の「帳票を出す／処理の記録」（ＣＬ の道筋）へ誘導する。
        pgm = (next((c for c in yoberu
                     if jikkou.genbun_aru(c) and jikkou.gamen_mochi(c)), None)
               or next((c for c in yoberu if jikkou.genbun_aru(c)), None))
    r = {'tomatta': None, 'dekita': None, 'gamen': [], 'gamen_cob': [], 'kaita': {}}
    # ★画面に条件を入れて動かす（2026-12-25）
    #   `i_<項目コード>` で渡す。何も入っていなければ**従来どおり**
    #   条件なしで動かす（巡回・測定の動きは変えない）。
    iri = jikkou.gamen_iri(pgm) if pgm else {}
    ire = {k: (request.args.get('i_' + k) or '').strip() for k in iri}
    ire = {k: v for k, v in ire.items() if v}
    if pgm:
        if pgm not in yoberu:
            abort(404)              # 一覧にあるプログラムだけ動かす
        r = jikkou.ugokasu(pgm, ire=ire or None)
    aru = {c: jikkou.genbun_aru(c) for c in yoberu}
    # 帳票向き＝種別が帳票、または動かす1本が画面定義体を持たない
    #   （画面が無い処理を「止まりました」で見せると、動いていないように
    #     見えてしまう。中身はＣＬ から条件つきで出すのが正しい道。）
    chouhyou_muki = (p.get('kind') == '帳票'
                     or (pgm is not None and not jikkou.gamen_mochi(pgm)))
    return render_template('ugokasu.html', p=p, pgm=pgm, r=r, aru=aru,
                           cl_dake=_cl_dake(p, yoberu, aru),
                           iri=sorted(iri.values(),
                                      key=lambda x: (x['gyo'] or 0,
                                                     x['keta'] or 0)),
                           ire=ire,
                           chouhyou_muki=chouhyou_muki, dasu_na=_dasu_na(p),
                           cl_aru=chouhyou.cl_michi(p.get('cl')) is not None,
                           senyou=(p.get('url') or koutei.IMPLEMENTED.get(p['nm'], '')),
                           **_nav(no))


@app.route('/jokyo')
def jokyo_page():
    """405工程の「いま何が見られるか」。縮小版を決めるための一覧。"""
    k = (request.args.get('k') or '').strip() or None
    q = (request.args.get('q') or '').strip()
    gyo, sokutei = jokyo.ichiran(k, q)
    ku, dai, zen = jokyo.kazu()
    return render_template('jokyo.html', gyo=gyo, sokutei=sokutei,
                           ku=ku, dai=dai, zen=zen, kubun=jokyo.KUBUN,
                           erabi=k or '', sagasu=q, **_nav(None))


def _dasu_na(p):
    """「出す」ボタンの名前。帳票は帳票、それ以外は処理の記録。"""
    return '帳票を出す' if p.get('kind') == '帳票' else '動かしてみる（処理の記録）'


# ------------------------------------------------- 設計・製造の進み具合／職場
@app.route('/sekkei')
def sekkei_susumi():
    return render_template('sekkei.html', d=sekkei.susumi(), **_nav(None))


@app.route('/kentou')
def kentou_page():
    return render_template('kentou.html', d=kentou.ichiran(), **_nav(None))


@app.route('/zaiko')
def zaiko_page():
    return render_template('zaiko.html', d=zaiko.ichiran(), **_nav(None))


@app.route('/uriage')
def uriage_page():
    return render_template('uriage.html', d=uriage.ichiran(), **_nav(None))


@app.route('/shikakari')
def shikakari_page():
    return render_template('shikakari.html', d=shikakari.ichiran(),
                           **_nav(None))


@app.route('/shikakari/<ym>')
def shikakari_tsuki(ym):
    d = shikakari.hitotsuki(ym)
    if not d:
        abort(404)
    return render_template('shikakari_1.html', d=d, **_nav(None))


@app.route('/henkou')
def henkou_page():
    return render_template('henkou.html', d=henkou.ichiran(), **_nav(None))


@app.route('/henkou/<sb>')
def henkou_seiban(sb):
    d = henkou.hitotsu(sb)
    if not d:
        abort(404)
    return render_template('henkou_1.html', d=d, **_nav(None))


@app.route('/unit')
def unit_susumi():
    return render_template('unit.html', d=unit.susumi(), **_nav(None))


@app.route('/unit/<sb>')
def unit_seiban(sb):
    d = unit.hitotsu(sb)
    if not d:
        abort(404)
    return render_template('unit_seiban.html', d=d, **_nav(None))


@app.route('/kosu')
def kosu_page():
    return render_template('kosu.html', d=sekkei.kosu(), **_nav(None))


@app.route('/shokuba')
def shokuba_ichiran():
    return render_template('shokuba.html', d=sekkei.shokuba_ichiran(),
                           **_nav(None))


@app.route('/shokuba/<cd>')
def shokuba_hitotsu(cd):
    d = sekkei.shokuba_hitotsu(cd)
    if not d:
        abort(404)
    return render_template('shokuba_hito.html', d=d, **_nav(None))


# ------------------------------------------------------------ 仕入先カルテ
@app.route('/shiire')
def shiire_ichiran():
    return render_template('shiire.html', d=shiire.ichiran(), **_nav(None))


@app.route('/shiire/<cd>')
def shiire_hitotsu(cd):
    d = shiire.hitotsu(cd)
    if not d:
        abort(404)
    return render_template('shiire_hito.html', d=d, **_nav(None))


# ------------------------------------------------------------ 納期の見通し
@app.route('/nouki')
def nouki_ichiran():
    return render_template('nouki.html', d=nouki.tsuki_betsu(), **_nav(None))


@app.route('/nouki/<ym>')
def nouki_tsuki(ym):
    d = nouki.hitotsuki(ym, (request.args.get('u') or '').strip() or None)
    if not d:
        abort(404)
    return render_template('nouki_tsuki.html', d=d, **_nav(None))


# -------------------------------------------------------------- 担当者カルテ
@app.route('/tantou')
def tantou_ichiran():
    return render_template('tantou.html', dai=tantou.ichiran(), **_nav(None))


@app.route('/tantou/<busyo>/<tan>')
def tantou_hito(busyo, tan):
    d = tantou.motimono(busyo, tan)
    if not d['gyo']:
        abort(404)
    return render_template('tantou_hito.html', d=d, **_nav(None))


# ---------------------------------------------------------------- 製番カルテ
#   1つの製番を全部門ぶん1枚で見る。実データは製番で全部門がつながっている。
@app.route('/seiban')
def seiban_ichiran():
    q = (request.args.get('q') or '').strip()
    gyo, zen = seibanmod.ichiran(q)
    return render_template('seiban.html', gyo=gyo, zen=zen, sagasu=q, **_nav(None))


@app.route('/seiban/<sb>')
def seiban_karute(sb):
    d = seibanmod.karute(sb)
    if not d:
        abort(404)
    return render_template('seiban_ichi.html', d=d,
                           genka_aru=genka.aru(sb),
                           noki_aru=nokimod.aru(sb),
                           sakuzu_aru=sakuzumod.aru(sb), **_nav(None))


# ------------------------------------------------------------------ 帳票を出す
#   405工程のうち173が帳票で、工程を開いても「最後まで動きました」としか
#   出なかった（紙へ出す処理なので画面が無い）。帳票の中身は ＣＯＢＯＬ の
#   中に書かれているので、印刷ファイルへ書いた中身をそのまま見せる。
#   条件（日付・コードの範囲）は ＣＬ の `PARA` から拾って**人に入れてもらう**。
@app.route('/chouhyou/<int:no>', methods=['GET', 'POST'])
def chouhyou_page(no):
    p = koutei.get(no)
    if not p:
        abort(404)
    cl = p.get('cl') or ''
    hiki = chouhyou.hikisu(cl)
    ireta, r, byou = {}, None, 60
    if request.method == 'POST':
        for h in hiki:
            v = (request.form.get('h_' + h['na']) or '').strip()
            if v:
                ireta[h['na']] = v
        try:
            byou = max(10, min(240, int(request.form.get('byou') or 60)))
        except ValueError:
            byou = 60
        r = chouhyou.dasu(cl, ireta, byou=byou)
    return render_template('chouhyou.html', p=p, hiki=hiki, ireta=ireta,
                           r=r, byou=byou, dasu_na=_dasu_na(p),
                           cl_aru=chouhyou.cl_michi(cl) is not None,
                           **_nav(no))


# ------------------------------------------------------- 営業の流れ（見積→受注）
#   茂泉様ご指示（2026-12-19）「どんな感じでシステムが出来上がるのを我々として
#   一番興味があります」。工程を1本ずつ動かす /ugokasu は「1工程＝1画面」までで、
#   見積№や製番が次へ渡らない。ここは**1件の案件を見積から受注まで**並べる。
@app.route('/nagare')
def nagare_ichiran():
    q = (request.args.get('q') or '').strip()
    dake = request.args.get('j') == '1'
    gyo, kazu = nagare.ichiran(q, dake_jutyu=dake)
    return render_template('nagare.html', gyo=gyo, kazu=kazu, sagasu=q,
                           dake=dake, **_nav(None))


@app.route('/nagare/<mituno>')
def nagare_ichi(mituno):
    d = nagare.nagare(mituno)
    if not d:
        abort(404)
    return render_template('nagare_ichi.html', d=d, **_nav(None))


# ------------------------------------------------------------ 見積登録（鑑）
#   工程11-1 の子 A10040PO（鑑画面）を、実データで動かして見せる。
#   現行は「画面を書く→人が打つ→読む」の繰り返し。Web は要求ごとに
#   切れるので、**打った手だけをセッションに憶えて毎回はじめから再生**する
#   （詳しくは cim/mitsumori.py の註）。書き込みは必ず ROLLBACK。
@app.route('/caset/<int:no>', methods=['GET', 'POST'])
def caset_page(no):
    """ＣＡＳＥＴ仕様書から起こした分（マスタメンテ・カレンダー以外）。

       どれも**書き込みは必ず ROLLBACK**（お試し）。現データは変わらない。
    """
    j = casetmod.KOUTEI.get(no)
    if not j:
        abort(404)
    con = connect()
    try:
        d, kekka = None, None
        if j['pgm'] == 'M12000KB':
            d = {'ima': casetmod.unyo_yomu(con)}
            if request.method == 'POST':
                cimdb.tr_hajime(con)
                try:
                    kekka = casetmod.M12000KB(con, wsid='GAMEN')
                    kekka['ato_rec'] = casetmod.unyo_yomu(con)
                finally:
                    con.rollback()          # お試しなので必ず取り消す
        elif j['pgm'] == 'M30611KP':
            d = casetmod.M30611KP(con)
        elif j['pgm'] == 'C10010KO':
            #   工程335（ＣＬ ＣＣ１Ｚ００１０）。一覧→詳細（設計／生産）。
            ire = {}
            for na in ('seiban', 'komoku', 'wsid', 'mode', 'skomoku'):
                if na in request.values:
                    ire[na] = request.values.get(na)
            d = casetmod.C10010_gamen(con, ire)
        elif j['pgm'] == 'B11310KO':
            #   工程333（ＣＬ ＣＢ１Ｚ１３００）。一覧（20明細）→カーソル→詳細。
            ire = {}
            for na in ('seiban', 'kenmei', 'jcyucd', 'siyou1', 'siyou2',
                       'jyokbn', 'page', 'gyoban', 'shousai'):
                if na in request.values:
                    ire[na] = request.values.get(na)
            d = casetmod.B11310_gamen(con, ire)
        elif j['pgm'] == 'E20190KP':
            #   工程195（ＣＬ ＣＥ２Ｄ０１９０・パラメタ無し）
            d = {'cho': casetmod.E20190KP(con),
                 'rei': casetmod.E20190_rei(con),
                 'jkkbn': casetmod.E20190_JKKBN}
        elif j['pgm'] == 'D40070KO':
            #   工程84（ＣＬ ＣＤ４Ｚ００７０）。画面→送り状ファイル→帳票。
            ire = {}
            for na in ('seiban', 'skydat', 'adrs1', 'adrs2', 'name', 'tel',
                       'sadrs1', 'sadrs2', 'sname', 'hin1', 'hin2', 'hin3',
                       'jyuryo', 'kosu', 'handat', 'hantim', 'ampm1',
                       'ampm2', 'sya1', 'sya2', 'isakicd', 'isaki',
                       'unsocd', 'unso'):
                if na in request.values:
                    ire[na] = request.values.get(na)
            d = casetmod.D40070_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.D40070_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.D40070_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                        d['cho'] = casetmod.D40080KP(con)
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'D40050KO':
            #   工程83（ＣＬ ＣＤ４Ｚ００５０）。画面→出荷案内書ファイル→帳票。
            ire = {}
            for na in ('seiban', 'skjdat', 'kenmei', 'chumon', 'adrs1',
                       'adrs2', 'name', 'tel', 'nkosu', 'hanhh'):
                if na in request.values:
                    ire[na] = request.values.get(na)
            meisai = {}
            for kigo, na in (('k_', 'komoku'), ('h_', 'hkata'),
                             ('s_', 'suryo'), ('t_', 'tani')):
                for k, v in request.values.items():
                    if k.startswith(kigo):
                        meisai.setdefault(k[2:], {})[na] = v
            ire['meisai'] = meisai
            d = casetmod.D40050_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.D40050_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.D40050_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                        d['cho'] = casetmod.D40060KP(con)
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'E10080KP':
            #   工程49（ＣＬ ＣＥ１Ｄ００８０）。パラメタは無い。
            d = casetmod.E49_hitotoori(con)
        elif j['pgm'] == 'A20315KP':
            #   工程7（ＣＡ２Ｄ０３１０）／工程8（ＣＡ２Ｄ０３１２・部数指定）
            rei = casetmod.A20315_rei(con)
            moto = rei[0] if rei else {'bsyocd': '21', 'syubi': 0}
            bsyocd = request.values.get('bsyocd') or moto['bsyocd']
            syubi = request.values.get('syubi')
            if syubi in (None, ''):
                syubi = moto['syubi']
            busu = request.values.get('busu') or 1
            d = casetmod.A20315_hitotoori(con, bsyocd, syubi, busu)
        elif j['pgm'] == 'B11000KO':
            #   工程240 入金情報入力。
            ire = {'shori': request.values.get('shori') or '1',
                   'seiban': request.values.get('seiban') or '',
                   'nyuday': request.values.get('nyuday') or ''}
            d = casetmod.B11000_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.B11000_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.B11000_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                        kekka['ato'] = dict(casetmod.B11000_kami(
                            con, d['shirabe']['seiban']))
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'A20010KO':
            #   工程14 情報物件進捗登録（鑑）。
            #   画面から返ってきた欄だけを ire に入れる（無い欄は鑑の値を使う）。
            ire = {'mituno': request.values.get('mituno') or ''}
            for na in ('sinkbn', 'nanido', 'buhinm', 'mikei_h', 'mikei_s',
                       'jukei_h', 'jukei_s', 'juyote', 'nyusat', 'genset',
                       'juden', 'syunko', 'tanto', 'sesycd', 'sekecd',
                       'kengcd', 'ketden', 'gennam', 'genju1', 'genju2',
                       'bikou1', 'bikou2', 'htykbn', 'htyriy',
                       'meknam1', 'meknam2', 'meknam3', 'meknam4',
                       'meknam5', 'meknam6', 'meknam7', 'meknam8'):
                if na in request.values:
                    ire[na] = request.values.get(na)
            d = casetmod.A20010_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.A20010_shiraberu(con, ire, 'GAMEN')
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.A20010_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'D40040KO':
            ire = {'shori': request.values.get('shori') or '1',
                   'denpno': request.values.get('denpno') or '',
                   'seiban': request.values.get('seiban') or '',
                   'komoku': request.values.get('komoku') or '',
                   'skydat': request.values.get('skydat') or '',
                   'skjdat': request.values.get('skjdat') or '',
                   'adrs1': request.values.get('adrs1') or '',
                   'adrs2': request.values.get('adrs2') or '',
                   'name': request.values.get('name') or '',
                   'tel': request.values.get('tel') or '',
                   'nkosu': request.values.get('nkosu') or '',
                   'hanhh': request.values.get('hanhh') or '',
                   'keijo': request.values.get('keijo') or '1',
                   'suryo': request.values.get('suryo') or '1',
                   'sksyok': request.values.get('sksyok') or '',
                   'unyu': request.values.get('unyu') or '1'}
            for na, kigo in (('sentaku', 'u_'), ('riyu', 'r_')):
                ire[na] = dict((k[2:], v) for k, v in request.values.items()
                               if k.startswith(kigo))
            d = casetmod.D40040_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.D40040_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.D40040_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'D40030KO':
            ire = {'shori': request.values.get('shori') or '1',
                   'denpno': request.values.get('denpno') or '',
                   'seiban': request.values.get('seiban') or '',
                   'skydat': request.values.get('skydat') or '',
                   'skjdat': request.values.get('skjdat') or '',
                   'adrs1': request.values.get('adrs1') or '',
                   'adrs2': request.values.get('adrs2') or '',
                   'name': request.values.get('name') or '',
                   'tel': request.values.get('tel') or '',
                   'nkosu': request.values.get('nkosu') or '',
                   'hanhh': request.values.get('hanhh') or ''}
            #   明細は s_<項目> / q_<項目> / y_<項目>
            for na, kigo in (('sentaku', 's_'), ('suryo', 'q_'),
                             ('unyu', 'y_')):
                ire[na] = dict((k[2:], v) for k, v in request.values.items()
                               if k.startswith(kigo))
            d = casetmod.D40030_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.D40030_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.D40030_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'D40020KO':
            ire = {'shori': request.values.get('shori') or '1',
                   'torisi': request.values.get('torisi') or '2',
                   'seiban': request.values.get('seiban') or '',
                   'komoku': request.values.get('komoku') or '',
                   'skydat': request.values.get('skydat') or '',
                   'handat': request.values.get('handat') or '',
                   'hantim': request.values.get('hantim') or '',
                   'tacdat': request.values.get('tacdat') or '',
                   'tactim': request.values.get('tactim') or '',
                   'suryo': request.values.get('suryo') or '1',
                   'kmsyok': request.values.get('kmsyok') or ''}
            #   ユニットの選択欄は u_<ユニットコード> で来る
            ire['sentaku'] = dict(
                (k[2:], v) for k, v in request.values.items()
                if k.startswith('u_'))
            d = casetmod.D40020_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.D40020_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.D40020_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'D40010KO':
            ire = {'shori': request.values.get('shori') or '1',
                   'torisi': request.values.get('torisi') or '2',
                   'seiban': request.values.get('seiban') or '',
                   'skydat': request.values.get('skydat') or '',
                   'handat': request.values.get('handat') or '',
                   'hantim': request.values.get('hantim') or '',
                   'tacdat': request.values.get('tacdat') or '',
                   'tactim': request.values.get('tactim') or '',
                   'koshitei': request.values.get('koshitei') or '1',
                   'seq': request.values.get('seq') or '',
                   'suryo': request.values.get('suryo') or '1',
                   'miru_komoku': request.values.get('miru_komoku') or ''}
            kou = []
            for i in range(1, casetmod.D40010_SEQ + 1):
                kou.append({'kaishi': request.values.get('k%d' % i) or '',
                            'shuryo': request.values.get('s%d' % i) or ''})
            ire['kou'] = kou
            d = casetmod.D40010_gamen(con, ire)
            if request.method == 'POST':
                d['shirabe'] = casetmod.D40010_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.D40010_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'E20350KO':
            ire = {'saksno': request.values.get('saksno') or '',
                   'koshitei': request.values.get('koshitei') or '1',
                   'seq': request.values.get('seq') or ''}
            kou = []
            for i in range(1, casetmod.E20350_SEQ + 1):
                kou.append({'kaishi': request.values.get('k%d' % i) or '',
                            'shuryo': request.values.get('s%d' % i) or ''})
            ire['kou'] = kou
            d = casetmod.E20350_gamen(con, ire)
            d['puruufu'] = casetmod.E20360KP(con)
            if request.method == 'POST':
                d['shirabe'] = casetmod.E20350_shiraberu(con, ire)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.E20350_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                        #   取消したあとのプルーフリストも見せる
                        d['puruufu'] = casetmod.E20360KP(con)
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'E20030KO':
            ire = {'seiban': request.values.get('seiban') or '',
                   'komoku': request.values.get('komoku') or '',
                   'shori': request.values.get('shori') or '3',
                   'ushori': request.values.get('ushori') or '',
                   'sentaku': request.values.get('sentaku') or '',
                   'henkou': request.values.get('henkou') or '',
                   'daichu': request.values.get('daichu') or ''}
            for k in ('naisu1', 'naisu2', 'bankw', 'bankh', 'bankd',
                      'dct1w', 'dct1h', 'dct1d', 'dct2w', 'dct2h', 'dct2d',
                      'moku1w', 'moku1h', 'moku1d',
                      'moku2w', 'moku2h', 'moku2d',
                      'moku3w', 'moku3h', 'moku3d', 'moksyu'):
                ire[k] = request.values.get(k) or ''
            d = casetmod.E20030_gamen(con, ire)
            if request.method == 'POST':
                #   寸法欄が空のまま来たら、画面の初期値（技術寸法）を使う
                for k, v in (d.get('hatsu') or {}).items():
                    if k in ire and ire[k] == '':
                        ire[k] = v
                d['shirabe'] = casetmod.E20030_shiraberu(con, ire)
                d['tbl'] = d['shirabe']['tbl']
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.E20030_dasu(con, d['shirabe'],
                                                     'GAMEN')
                        kekka['ok'] = True
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'E20040KO':
            moto = (request.values.get('moto') or '').strip()
            if moto not in (casetmod.E20020_JOURNAL, casetmod.E20345_COPY):
                moto = casetmod.E20020_JOURNAL
            ire = {'shori': request.values.get('shori') or '1',
                   'eigcd': request.values.get('eigcd') or '',
                   'saksno': request.values.get('saksno') or '',
                   'jiskno': request.values.get('jiskno') or '',
                   'koire': request.values.get('koire') or '2',
                   'koshitei': request.values.get('koshitei') or '',
                   'kaishi_hi': request.values.get('kaishi_hi') or '',
                   'shuryo_hi': request.values.get('shuryo_hi') or '',
                   'jsyok': request.values.get('jsyok') or '',
                   'jkosu': request.values.get('jkosu') or ''}
            kou = []
            for i in range(1, casetmod.E20020_SEQ + 1):
                kou.append({'kaishi': request.values.get('k%d' % i) or '',
                            'shuryo': request.values.get('s%d' % i) or ''})
            ire['kou'] = kou
            d = casetmod.E20040_gamen(con, ire, moto)
            if request.method == 'POST':
                d['shirabe'] = casetmod.E20040_shiraberu(con, ire, moto)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.E20040_dasu(
                            con, d['shirabe'], ire['eigcd'], 'GAMEN', moto)
                        kekka['ok'] = True
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'E20020KO':
            moto = (request.values.get('moto') or '').strip()
            if moto not in (casetmod.E20020_JOURNAL, casetmod.E20345_COPY):
                moto = casetmod.E20020_JOURNAL
            ire = {'shori': request.values.get('shori') or '1',
                   'eigcd': request.values.get('eigcd') or '',
                   'jiskno': request.values.get('jiskno') or '',
                   'seiban': request.values.get('seiban') or '',
                   'workcd': request.values.get('workcd') or '',
                   'koshitei': request.values.get('koshitei') or '',
                   'kaishi_hi': request.values.get('kaishi_hi') or '',
                   'shuryo_hi': request.values.get('shuryo_hi') or '',
                   'jsyok': request.values.get('jsyok') or '',
                   'jkosu': request.values.get('jkosu') or ''}
            kou = []
            for i in range(1, casetmod.E20020_SEQ + 1):
                kou.append({'kaishi': request.values.get('k%d' % i) or '',
                            'shuryo': request.values.get('s%d' % i) or ''})
            ire['kou'] = kou
            d = casetmod.E20020_gamen(con, ire, moto)
            if request.method == 'POST':
                d['shirabe'] = casetmod.E20020_shiraberu(con, ire, moto)
                if (not d['shirabe']['ayamari']
                        and request.values.get('kakunin') == '1'):
                    cimdb.tr_hajime(con)
                    try:
                        kekka = casetmod.E20020_dasu(
                            con, d['shirabe'], ire['eigcd'], 'GAMEN', moto)
                        kekka['ok'] = True
                        kekka['ato'] = casetmod.E20020_yomu(
                            con, kekka.get('jiskno'), moto)
                    finally:
                        con.rollback()      # お試しなので必ず取り消す
        elif j['pgm'] == 'D20730KP':
            d = casetmod.D20730_hitotoori(con)
        elif j['pgm'] == 'D40210KP':
            d = casetmod.D40210_hitotoori(con)
        elif j['pgm'] == 'E20340KP':
            moto = (request.values.get('moto') or '').strip()
            if moto not in (casetmod.E20345_JOURNAL, casetmod.E20345_COPY):
                moto = casetmod.E20345_JOURNAL
            eig = (request.values.get('eigcd') or '').strip()
            d = casetmod.E20340_hitotoori(con, moto, eig)
            d['eigcd'] = eig
            d['eigyo'] = casetmod.E20345_eigyo(con, moto)
            d['honntai_kazu'] = cimdb.q1(
                con, 'SELECT COUNT(*) AS n FROM %s'
                % cimdb.Q(casetmod.E20345_JOURNAL))['n']
            d['copy_kazu'] = cimdb.q1(
                con, 'SELECT COUNT(*) AS n FROM %s'
                % cimdb.Q(casetmod.E20345_COPY))['n']
        elif j['pgm'] in ('D20700KB', 'D20710KP'):
            moto = (request.values.get('moto') or '').strip()
            if moto not in (casetmod.D20700_JOURNAL, casetmod.D20700_COPY):
                moto = casetmod.D20700_JOURNAL
            d = casetmod.D20700_hitotoori(con, moto)
            d['copy_kazu'] = cimdb.q1(
                con, 'SELECT COUNT(*) AS n FROM %s'
                % cimdb.Q(casetmod.D20700_COPY))['n']
            d['honntai_kazu'] = cimdb.q1(
                con, 'SELECT COUNT(*) AS n FROM %s'
                % cimdb.Q(casetmod.D20700_JOURNAL))['n']
        elif j['pgm'] == 'A20460KP':
            mit = (request.values.get('mituno') or '').strip()
            d = {'mituno': mit, 'rei': casetmod.A20460_rei(con)}
            if mit:
                d.update(casetmod.A20460_hitotoori(con, mit))
        elif j['pgm'] == 'E10040KB':
            r = casetmod.E10040KB(con)
            shiji = casetmod.E10040_shiji_file(r['gyo'])
            d = {'kazu': r['kazu'], 'shukei': r['gyo'], 'sakujo': r['sakujo'],
                 'shiji': shiji, 'awase': casetmod.E10040_awase(con, shiji),
                 'cho': casetmod.SYUSI2CP(con, shiji)}
        return render_template('caset.html', j=j, no=no, d=d, kekka=kekka,
                               **_nav(no))
    finally:
        con.close()


@app.route('/calendar', methods=['GET', 'POST'])
def calendar_page():
    """カレンダーマスタ（ＣＡＳＥＴ仕様書から起こした分）。

       工程371 カレンダマスタメンテ（M20050KO）＝月ごとに稼働フラグを直す
       工程370 カレンダマスタ作成・削除（M20040KB）＝1年分を作る／消す
       どちらも**書き込みは必ず ROLLBACK**（お試し）。現データは変わらない。
    """
    con = connect()
    try:
        toshi = calmod.aru_toshi(con)
        kyou = datetime.date.today()
        nen = int(request.values.get('nen') or
                  (kyou.year if kyou.year in toshi else (toshi[-1] if toshi else kyou.year)))
        tsuki = int(request.values.get('tsuki') or kyou.month)
        kekka = None
        if request.method == 'POST':
            cimdb.tr_hajime(con)
            try:
                if request.form.get('tsukuru'):
                    kekka = calmod.M20040KB(
                        con, request.form.get('nendo') or nen,
                        request.form.get('kubun') or '1', wsid='GAMEN')
                    kekka['nani'] = ('%d年を作りました（%d件）'
                                     % (kekka['nendo'], kekka.get('tsukutta', 0))
                                     if kekka['kubun'] == '1' else
                                     '%d年を消しました（%d件）'
                                     % (kekka['nendo'], kekka.get('keshita', 0)))
                else:
                    hata = {}
                    for k, v in request.form.items():
                        if k.startswith('f_'):
                            hata[int(k[2:])] = v
                    r = calmod.tsuki_kousin(con, nen, tsuki, hata, wsid='GAMEN')
                    kekka = {'nani': r['msg'] if not r['ok'] else
                             '%d年%d月の稼働フラグを %d日ぶん直しました'
                             % (nen, tsuki, r['naoshita']),
                             'ok': r['ok'], 'warui': r['warui']}
                kekka['miru'] = calmod.tsuki_yomu(con, nen, tsuki)
            except ValueError as e:
                kekka = {'nani': str(e), 'ok': False, 'warui': []}
            finally:
                con.rollback()          # お試しなので必ず取り消す
        d = (kekka or {}).get('miru') or calmod.tsuki_yomu(con, nen, tsuki)
        return render_template('calendar.html', d=d, nen=nen, tsuki=tsuki,
                               toshi=toshi, kekka=kekka,
                               youbi_na=calmod.YOUBI_NA, **_nav(None))
    finally:
        con.close()


@app.route('/sakuzu')
def sakuzu_ichiran():
    """作図指示ファイルの一覧。"""
    workcd = (request.args.get('workcd') or '').strip()
    seikbn = (request.args.get('seikbn') or '').strip()
    q = (request.args.get('q') or '').strip()
    keshita = (request.args.get('keshita') or '').strip()
    narabi = (request.args.get('narabi') or 'shiji').strip()
    d = sakuzumod.ichiran(workcd, seikbn, q, keshita, narabi)
    return render_template('sakuzu.html', d=d, workcd=workcd, seikbn=seikbn,
                           sagasu=q, narabi=narabi, **_nav(None))


@app.route('/sakuzu/sho/<sakusno>')
def sakuzu_shijisho(sakusno):
    """作図指示ＮＯ（指示書1枚）ぶん。"""
    d = sakuzumod.shijisho(sakusno)
    if not d:
        abort(404)
    return render_template('sakuzu_sho.html', d=d, **_nav(None))


@app.route('/sakuzu/<seiban>')
def sakuzu_hitotsu(seiban):
    """1製番の作図指示。"""
    d = sakuzumod.hitotsu(seiban)
    if not d:
        abort(404)
    return render_template('sakuzu_1.html', d=d, **_nav(None))


@app.route('/noki')
def noki_ichiran():
    """納期物件管理（５日締／２０締）の一覧。"""
    shime = (request.args.get('shime') or '5').strip()
    jyotai = (request.args.get('jyotai') or '').strip()
    q = (request.args.get('q') or '').strip()
    narabi = (request.args.get('narabi') or 'nouki').strip()
    d = nokimod.ichiran(shime, jyotai, q, narabi)
    return render_template('noki.html', d=d, shime_ichiran=nokimod.SHIME,
                           jyotai=jyotai, sagasu=q, narabi=narabi, **_nav(None))


@app.route('/noki/<seiban>')
def noki_hitotsu(seiban):
    """1製番の納期と出荷。"""
    d = nokimod.hitotsu(seiban)
    if not d:
        abort(404)
    return render_template('noki_1.html', d=d, **_nav(None))


@app.route('/syukka')
def syukka_ichiran():
    """出荷（指示・取消・実績）の一覧。"""
    mado = (request.args.get('mado') or 'jisseki').strip()
    q = (request.args.get('q') or '').strip()
    mirai = (request.args.get('mirai') or '').strip()
    d = nokimod.syukka(mado, q, mirai)
    return render_template('syukka.html', d=d, sagasu=q, **_nav(None))


@app.route('/genka')
def genka_ichiran():
    """原価（標準と実績）の一覧。"""
    q = (request.args.get('q') or '').strip()
    narabi = (request.args.get('narabi') or 'seiban').strip()
    gyo, zen = genka.ichiran(q, narabi)
    return render_template('genka.html', gyo=gyo, zen=zen, sagasu=q,
                           narabi=narabi, **_nav(None))


@app.route('/genka/<seiban>')
def genka_hitotsu(seiban):
    """1製番の原価を、項目ごと・費目ごとに出す。"""
    d = genka.hitotsu(seiban)
    if not d:
        abort(404)
    return render_template('genka_1.html', d=d, **_nav(None))


@app.route('/mitsumori')
def mitsumori_ichiran():
    q = (request.args.get('q') or '').strip()
    gyo, zen = mitsumori.ichiran(q)
    # ＿ｎａｖ が `q`（工程の絞り込み）を渡すので、こちらは別の名前にする
    return render_template('mitsumori.html', gyo=gyo, zen=zen, sagasu=q,
                           **_nav(None))


@app.route('/mitsumori/kagami', methods=['GET', 'POST'])
def mitsumori_kagami():
    """鑑画面。GET＝最初から。POST＝打った手を1つ足して進める。"""
    te_ra = session.get('mitsumori_te') or []
    if request.method == 'GET':
        if request.args.get('tsuzuki') != '1':
            te_ra = []              # はじめから
            # 一覧から「この見積を開く」で来たときは、処理区と番号を先に打つ
            no = (request.args.get('mituno') or '').strip()
            ku = (request.args.get('ku') or '').strip()
            tan = (request.args.get('tan') or '').strip()
            if no and ku:
                te_ra = [{'atai': {'処理区': ku}, 'func': 'E000'},
                         {'atai': {'見積なんば': no, '担当者ＣＤ': tan},
                          'func': 'E000'}]
    else:
        atai = {}
        for na, v in request.form.items():
            if not na.startswith('k_') or v == '':
                continue
            # ★画面の枠へ直接打てるようにした（2026-12-18）。枠には**いまの値**が
            #   入っているので、**変えたものだけ**を「打った」ことにする。
            #   `o_…` は、その枠に出していた値（隠しで一緒に送る）。
            #   打たなかった項目は画面の値がそのまま残る＝これまでと同じ決まり。
            if v == (request.form.get('o_' + na[2:]) or ''):
                continue
            atai[na[2:]] = v
        func = request.form.get('func') or 'E000'
        if request.form.get('modoru') == '1':
            te_ra = te_ra[:-1]      # 1手戻す
        else:
            te_ra = list(te_ra) + [{'atai': atai, 'func': func}]
    session['mitsumori_te'] = te_ra
    r = mitsumori.kagami(te_ra)
    # ★打てる項目と、出るだけの項目を分けて渡す（2026-12-18）
    #   以前は分けておらず、表示専用の欄（依頼先名・施主名・見積総額など）
    #   まで打てるように見えていた（茂泉様ご指摘）。
    zen = mitsumori.iri_koumoku(r.get('group'), zenbu=True)
    iri = [k for k in zen if k['iri']]
    deru = [k for k in zen if not k['iri']]
    g = mitsumori.kara_gamen()
    if r.get('rec'):
        g.rec_ireru(r['rec'])
    ima = {}
    for k in zen:
        try:
            ima[k['na']] = g.hyouji(k['na']).rstrip()
        except Exception:
            ima[k['na']] = ''
    uteru = {k['na'] for k in iri}        # 画面の枠を入力欄にする項目
    return render_template('mitsumori_kagami.html', r=r, iri=iri, deru=deru,
                           ima=ima, uteru=uteru, te=len(te_ra), **_nav(None))


@app.route('/mitsumori/koumoku/<mituno>')
def mitsumori_koumoku(mituno):
    """見積の項目一覧（ＡＪＢＫＦＰ）。**見るだけ**。

       項目登録 Ａ１００６０ＰＯ は画面レコードの組み立てがまだ合わない
       （ＸＭＤＬＩＢ のコピー原文が未入手）。鑑と同じ手書きの手当てが
       出来るまでは、実データを表から直に見せる。
    """
    atama = mitsumori.kagami_atama(mituno)
    if not atama:
        abort(404)
    gyo = mitsumori.koumoku(mituno)
    _m, zen = mitsumori.meisai(mituno, kagiri=1)
    return render_template('mitsumori_koumoku.html', atama=atama, gyo=gyo,
                           meisai_zen=zen, **_nav(None))


@app.route('/mitsumori/koumoku/<mituno>/gamen', methods=['GET', 'POST'])
def mitsumori_koumoku_gamen(mituno):
    """項目画面（Ａ１００６０ＰＯ）を実データで動かす。表示＋入力。

       作業ファイルへ写して（背景ジョブ Ａ１００３０ＰＢ にあたる分）から
       動かす。打った手は鑑と同じく session に積んで再生する。
       書き込みは必ず ROLLBACK。
    """
    atama = mitsumori.kagami_atama(mituno)
    if not atama:
        abort(404)
    kagi = 'koumoku_te_' + mituno
    te_ra = session.get(kagi) or []
    try:
        ichi = int(request.args.get('koban') or request.form.get('koban') or 0)
    except ValueError:
        ichi = 0
    if request.method == 'GET':
        if request.args.get('tsuzuki') != '1':
            te_ra = []                           # はじめから
    else:
        if request.form.get('modoru') == '1':
            te_ra = te_ra[:-1]                   # 1手戻す
        else:
            atai = {}
            for na in ('明細処理区分', '項番開始', '項番終了',
                       '指定項番', '複写回数'):
                v = (request.form.get('k_' + na) or '').strip()
                if v != '':
                    atai[na] = v
            te_ra = list(te_ra) + [{'atai': atai,
                                    'func': request.form.get('func') or 'E000'}]
    session[kagi] = te_ra
    r = mitsumori.koumoku_gamen(mituno, ichi, te_ra)
    return render_template('mitsumori_koumoku_gamen.html', atama=atama, r=r,
                           koban=ichi, te=len(te_ra), **_nav(None))


@app.route('/mitsumori/meisai/<mituno>')
@app.route('/mitsumori/meisai/<mituno>/<kouban>')
def mitsumori_meisai(mituno, kouban=None):
    """見積の明細（ＡＪＢＭＦＰ）。**見るだけ**。"""
    atama = mitsumori.kagami_atama(mituno)
    if not atama:
        abort(404)
    gyo, zen = mitsumori.meisai(mituno, kouban)
    return render_template('mitsumori_meisai.html', atama=atama, gyo=gyo,
                           zen=zen, kouban=kouban, **_nav(None))


@app.route('/mitsumori/meisai/<mituno>/<kouban>/gamen',
           methods=['GET', 'POST'])
def mitsumori_meisai_gamen(mituno, kouban):
    """明細画面（Ａ１００７０ＰＯ）を実データで動かす。表示＋入力。

       ここが**積算の実体**で、明細（部品）を1件ずつ読んで
       積算単価・工数・重量を積み上げる。
       作業ファイルへ写してから動かし、書き込みは必ず ROLLBACK。
    """
    atama = mitsumori.kagami_atama(mituno)
    if not atama:
        abort(404)
    try:
        kb = int(kouban)
    except ValueError:
        abort(404)
    try:
        page = int(request.args.get('page') or request.form.get('page') or 0)
    except ValueError:
        page = 0
    kagi = 'meisai_te_%s_%s' % (mituno, kb)
    te_ra = session.get(kagi) or []
    if request.method == 'GET':
        if request.args.get('tsuzuki') != '1':
            te_ra = []
    else:
        if request.form.get('modoru') == '1':
            te_ra = te_ra[:-1]
        else:
            atai = {}
            for na in ('明細処理区分', '明細区分', '行番開始', '行番終了',
                       '指定行番', '部品コード', '部品数量', '部品名',
                       '見積単価', '工数', '項目区分', '製品区分',
                       '単位区分', '数量', '掛率', '見積書用品名', '品名'):
                v = (request.form.get('k_' + na) or '').strip()
                if v != '':
                    atai[na] = v
            te_ra = list(te_ra) + [{'atai': atai,
                                    'func': request.form.get('func') or 'E000'}]
    session[kagi] = te_ra
    r = mitsumori.meisai_gamen(mituno, kb, page, te_ra)
    return render_template('mitsumori_meisai_gamen.html', atama=atama, r=r,
                           kouban=kb, page=page, te=len(te_ra), **_nav(None))


HAKOTAI_IRE = ['Ｄ中分類コード', 'Ｄ寸法Ｗ', 'Ｄ寸法Ｈ', 'Ｄ寸法Ｄ', 'Ｄ確認']


@app.route('/mitsumori/hakotai/<mituno>/<kouban>', methods=['GET', 'POST'])
def mitsumori_hakotai(mituno, kouban):
    """凾体画面（Ａ１００８０ＰＯ）を実データで動かす。

       中分類 → 寸法 → 確認 → 更新 の4つの番を、人の手を積んでなぞり直す。
       作業ファイルへ写してから動かし、書き込みは必ず ROLLBACK。
    """
    atama = mitsumori.kagami_atama(mituno)
    if not atama:
        abort(404)
    try:
        kb = int(kouban)
    except ValueError:
        abort(404)
    gyo = request.values.get('gyo') or '0'
    ret = (request.values.get('ret') or '0000').strip()
    kagi = 'hakotai_te_%s_%s_%s' % (mituno, kb, gyo)
    te_ra = session.get(kagi) or []
    if request.method == 'POST':
        if request.form.get('modoru'):
            te_ra = list(te_ra)[:-1]
        elif request.form.get('hajime'):
            te_ra = []
        else:
            atai = {}
            for na in HAKOTAI_IRE:
                v = (request.form.get('k_' + na) or '').strip()
                if v != '':
                    atai[na] = v
            te_ra = list(te_ra) + [{'atai': atai,
                                    'func': request.form.get('func') or 'E000'}]
    session[kagi] = te_ra
    r = mitsumori.hakotai_gamen(mituno, kb, gyo, ret, te_ra=te_ra)
    return render_template('mitsumori_hakotai.html', atama=atama, r=r,
                           kouban=kb, gyo=gyo, ret=ret, te=len(te_ra),
                           **_nav(None))


KAMOKU_IRE = (['科目名称１(%d)' % i for i in range(1, 5)]
              + ['科目名称２(%d)' % i for i in range(1, 6)]
              + ['科目金額１(%d)' % i for i in range(1, 5)]
              + ['科目金額２(%d)' % i for i in range(1, 6)]
              + ['科目出力Ｆ(%d)' % i for i in range(1, 6)])


@app.route('/mitsumori/kamoku/<mituno>/<kouban>', methods=['GET', 'POST'])
def mitsumori_kamoku(mituno, kouban):
    """科目調整画面（Ａ１００９０ＰＯ）を実データで動かす。

       原価を9つの科目（主材費・補材費・鈑金塗装費・組立費・検査費・
       設計費・工場経費・運賃・販管費）にばらし、人が直して確定する。
       項目・明細の画面と同じで、人の手をセッションに積んで毎回なぞり直す。
       作業ファイルへ写してから動かし、書き込みは必ず ROLLBACK。
    """
    atama = mitsumori.kagami_atama(mituno)
    if not atama:
        abort(404)
    try:
        kb = int(kouban)
    except ValueError:
        abort(404)
    kagi = 'kamoku_te_%s_%s' % (mituno, kb)
    te_ra = session.get(kagi) or []
    if request.method == 'POST':
        if request.form.get('modoru'):
            te_ra = list(te_ra)[:-1]
        elif request.form.get('hajime'):
            te_ra = []
        else:
            atai = {}
            for na in KAMOKU_IRE:
                v = (request.form.get('k_' + na) or '').strip()
                if v != '':
                    atai[na] = v
            te_ra = list(te_ra) + [{'atai': atai,
                                    'func': request.form.get('func') or 'E000'}]
    session[kagi] = te_ra
    r = mitsumori.kamoku_gamen(mituno, kb, te_ra)
    return render_template('mitsumori_kamoku.html', atama=atama, r=r,
                           kouban=kb, te=len(te_ra), ire=KAMOKU_IRE,
                           **_nav(None))


# ------------------------------------------------------------------ 営業日報
# ------------------------------- マスタ管理（ＣＡＳＥＴ仕様書から起こした分・2026-11-28）
#   村上様ご回答「上記は全て以前に提供したCASET仕様書をもとに作成してください。」
#   ＣＯＢＯＬ の原文が無いＭ系（マスタ管理サブシステム）を仕様書から作った分。
@app.route('/master/<int:no>')
def master_page(no):
    if not master.aru(no): abort(404)
    q = request.args.get('q', '').strip()
    con = connect()
    try:
        r = master.ichiran(con, no, joken=q or None)
    finally:
        con.close()
    if r is None: abort(404)
    return render_template('master.html', j=r['j'], retsu=r['retsu'], gyo=r['gyo'],
                           zenken=r['zenken'], kensaku=q, **_nav(no))


@app.route('/master/<int:no>/mente', methods=['GET', 'POST'])
def master_mente(no):
    if not master.aru(no): abort(404)
    j = master.joho(no)
    if not j or j.get('ichiran'): abort(404)
    kb = (request.form.get('kubun') or request.args.get('kubun') or '1').strip()
    kagi = {c: (request.form.get('k_' + c) or '').strip() for c in j['pk']}
    moto = {c: (request.form.get('m_' + c) or '').strip() for c in j['pk']}
    atai = {c: request.form.get('v_' + c) for c in j['cols']
            if request.form.get('v_' + c) is not None}
    ko = [c for c in j['cols'] if c not in j['pk'] and c not in master.KYOTU]
    rec, ok, msg = {}, True, ''
    con = connect()
    try:
        if request.method == 'POST' and request.form.get('go') == 'jikkou':
            ok, msg = master.kakikomi(con, no, kb, kagi, atai=atai,
                                      moto_kagi=moto if kb == '4' else None)
            if ok and kb != '3':
                rec = master.hitotsu(con, no, kagi) or {}
        else:
            if any(kagi.values()):
                rec = master.hitotsu(con, no, kagi) or {}
                if not rec and kb in ('2', '3'):
                    ok, msg = False, master.ERR['ERR003'] + '（ERR003）'
                elif rec and kb in ('1', '4'):
                    ok, msg = False, master.ERR['ERR002'] + '（ERR002）'
                elif rec:
                    msg = '呼び出しました'
            if atai:
                rec = dict(rec); rec.update({k: v for k, v in atai.items() if v != ''})
    finally:
        con.close()
    return render_template('master_mente.html', j=j, kb=kb, kubun=master.KUBUN,
                           kagi=kagi, moto=moto, ko=ko, rec=rec, ok=ok, msg=msg, **_nav(no))


@app.route('/nippou')
def nippou():
    adv = request.args.get('a') == '1'
    con = connect()
    try:
        d = repo.nippou(con)
    finally:
        con.close()
    nm = '営業日報（Ａ）照会' if adv else '営業日報照会'
    return render_template('nippou.html', d=d, adv=adv,
                           cl='CHK5S010.CL' if adv else 'CHK4S010.CL',
                           no=NO[nm], **_nav(NO[nm]))


@app.route('/sel')
def sel():
    """日報の拠点行の「選」に入れた J／Z／U を受ける。"""
    op = (request.args.get('op') or '').upper()
    busyo = request.args.get('busyo', '')
    a = request.args.get('a', '0')
    if op not in ('J', 'Z', 'U'):
        return redirect('/nippou?a=%s' % a)
    return redirect('/list/%s/%s?a=%s' % (op, busyo, a))


@app.route('/list/<kind>/<busyo>')
def lst(kind, busyo):
    if kind not in LIST_OPS: abort(404)
    adv = request.args.get('a') == '1'
    con = connect()
    try:
        nm = repo.busyo_nm(con, busyo)
        if kind == 'J':
            d = repo.jutyu_list(con, busyo); any_ = any(b['rows'] for b in d['blocks'])
        elif kind == 'Z':
            d = repo.syutsuzu_list(con, busyo); any_ = bool(d['rows'])
        else:
            d = repo.uriage_list(con, busyo); any_ = bool(d['rows'])
    finally:
        con.close()
    ops = LIST_OPS[kind] if adv else 'J'
    help_ = '／'.join('%s（%s）' % (o, OPLBL[o]) for o in ops)
    kno = NO['営業日報（Ａ）照会' if adv else '営業日報照会']
    return render_template('list.html', kind=kind, d=d, adv=adv, busyo_cd=busyo, busyo_nm=nm,
                           title=LIST_TITLE[kind], sel_label=LIST_SEL[kind], ops=ops, oplbl=OPLBL,
                           ops_help=help_, rows_any=any_, **_nav(kno))


@app.route('/sel2')
def sel2():
    """一覧の製番行の「選」に入れた J／G／S／K を受ける。"""
    op = (request.args.get('op') or '').upper()
    seiban = request.args.get('seiban', '')
    kind = request.args.get('kind', 'J')
    busyo = request.args.get('busyo', '')
    a = request.args.get('a', '0')
    allowed = LIST_OPS.get(kind, 'J') if a == '1' else 'J'
    if op not in allowed:
        return redirect('/list/%s/%s?a=%s' % (kind, busyo, a))
    return redirect('/go/%s/%s?kind=%s&busyo=%s&a=%s' % (op, seiban, kind, busyo, a))


@app.route('/go/<op>/<seiban>')
def go(op, seiban):
    kind = request.args.get('kind', '')
    busyo = request.args.get('busyo', '')
    a = request.args.get('a', '0')
    adv = a == '1'
    back = '/list/%s/%s?a=%s' % (kind, busyo, a) if kind and busyo else ''
    kno = NO['営業日報（Ａ）照会' if adv else '営業日報照会']
    con = connect()
    try:
        info = repo.seiban_info(con, seiban)
        kenmei = info['kenmei'] if info else ''
        if op == 'J':
            d = repo.jutyuhyo(con, seiban)
            return render_template('jutyuhyo.html', d=d, seiban=seiban, back=back, adv=adv, **_nav(kno))
        if op == 'G':
            # COBOL と同じ判定：物件検討ファイルに該当製番があるか
            if repo.has_bukken(con, seiban):
                d = repo.bukken(con, seiban)
                return render_template('bukken.html', d=d, seiban=seiban, back=back, adv=adv, **_nav(kno))
            d = repo.yosan(con, seiban)
            return render_template('yosan.html', d=d, seiban=seiban, back=back, adv=adv,
                                   has_bukken=False, **_nav(kno))
        if op == 'S':
            d = repo.sinchoku(con, seiban)
            return render_template('sinchoku.html', d=d, seiban=seiban, kenmei=kenmei,
                                   back=back, adv=adv, **_nav(kno))
        if op == 'K':
            d = repo.uchiawase(con, seiban)
            return render_template('uchiawase.html', d=d, seiban=seiban, kenmei=kenmei,
                                   back=back, adv=adv, **_nav(kno))
    finally:
        con.close()
    abort(404)


@app.route('/jutyuhyo/<seiban>')
def jutyuhyo(seiban):
    adv = request.args.get('a') == '1'
    con = connect()
    try:
        d = repo.jutyuhyo(con, seiban)
    finally:
        con.close()
    kno = NO['営業日報（Ａ）照会' if adv else '営業日報照会']
    return render_template('jutyuhyo.html', d=d, seiban=seiban, back='', adv=adv, **_nav(kno))


# ------------------------------------------------------------------ 目標メンテ
@app.route('/mokuhyo', methods=['GET', 'POST'])
def mokuhyo():
    nendo = int(request.values.get('nendo') or 2026)
    saved = 0
    con = connect()
    try:
        if request.method == 'POST':
            pairs = []
            for cd in [r['cd'] for r in repo.mokuhyo_list(con, nendo)]:
                v = (request.form.get('g_' + cd) or '').replace(',', '').strip()
                if v:
                    pairs.append((cd, int(v)))
            saved = repo.mokuhyo_save(con, nendo, pairs)
        rows = repo.mokuhyo_list(con, nendo)
    finally:
        con.close()
    no = NO['営業日報マスタ（目標）メンテナス']
    return render_template('mokuhyo.html', rows=rows, nendo=nendo, saved=saved, no=no, **_nav(no))


# ------------------------------------------------------------------ 聞き取り
@app.route('/hearing')
def hearing_list():
    dai = request.args.get('dai', '')
    han = request.args.get('hantei', '')
    word = request.args.get('word', '')
    con = connect()
    try:
        sm = hearing.summary(con)
        rows = hearing.all_rows(con, dai, han, word)
    finally:
        con.close()
    dais = []
    for p in koutei.all():
        if p['dai'] not in dais: dais.append(p['dai'])
    return render_template('hearing_list.html', sm=sm, rows=rows, dai=dai, hantei=han, word=word,
                           dai_list=dais, hantei_list=hearing.HANTEI,
                           total=len(koutei.all()), **_nav(None))


@app.route('/hearing/<int:no>', methods=['GET', 'POST'])
def hearing_page(no):
    p = koutei.get(no)
    if not p: abort(404)
    qs = hearing.questions(p['kind'])
    saved = 0
    con = connect()
    try:
        if request.method == 'POST':
            pairs = []
            for i in range(len(qs)):
                s_ = request.form.get('q%d' % i, '')
                a_ = request.form.get('a%d' % i, '')
                if s_: pairs.append((s_, a_))
            saved = hearing.save(con, p,
                                 request.form.get('bumon', ''), request.form.get('hito', ''),
                                 request.form.get('kiki_bi', ''), pairs,
                                 request.form.get('hantei', ''), request.form.get('memo', ''))
        rows = hearing.by_koutei(con, no)
        bumons = [r['bumon'] for r in hearing.all_rows(con) if r['bumon']]
    finally:
        con.close()
    seen, blist = set(), []
    for b in bumons:
        if b not in seen: seen.add(b); blist.append(b)
    # 部署・お名前は、このブラウザで前に入れた値を初期値にする。
    # 共用サーバで何人も同時に使うため、他の人が入れた値を引っぱらない。
    last = {'bumon': request.cookies.get('cim_bumon', ''),
            'hito':  request.cookies.get('cim_hito', ''),
            'kiki_bi': ''}
    body = render_template('hearing.html', p=p, questions=qs, rows=rows, saved=saved,
                           last=last, bumon_list=blist, hantei_list=hearing.HANTEI,
                           today=datetime.date.today().isoformat(),
                           kensu=len(rows), **_nav(no))
    resp = make_response(body)
    if request.method == 'POST':
        for k, v in (('cim_bumon', request.form.get('bumon', '')),
                     ('cim_hito',  request.form.get('hito', ''))):
            if v: resp.set_cookie(k, v, max_age=60*60*24*90, samesite='Lax')
    return resp


@app.route('/hearing.csv')
def hearing_csv():
    con = connect()
    try:
        rows = hearing.all_rows(con, request.args.get('dai', ''),
                                request.args.get('hantei', ''), request.args.get('word', ''))
    finally:
        con.close()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(['工程No','工程名','大分類','中分類','部署','お名前','聞いた日','設問','答え','判定','メモ','記録日時'])
    for r in rows:
        w.writerow([r['koutei_no'], r['koutei_nm'], r['dai'], r['chu'], r['bumon'], r['hito'],
                    r['kiki_bi'], r['shitsumon'], r['kotae'], r['hantei'], r['memo'], r['created']])
    # Excel でそのまま開けるよう BOM 付き
    data = '\ufeff' + buf.getvalue()
    return Response(data, mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="hearing.csv"'})


@app.route('/tables')
def tables():
    """現行ファイルに合わせたテーブルの一覧（IT部門の確認用）。"""
    from .schema_gen import TABLES
    from .db import q, Q, kagiri_sql
    con = connect()
    tabs = []
    try:
        for name, t in sorted(TABLES.items()):
            try:
                n = q(con, 'SELECT COUNT(*) AS n FROM %s' % name)[0]['n']
            except Exception:
                n = 0
            tabs.append({'name': name, 'nm': t['nm'], 'n': n,
                         'lib': t.get('lib', ''), 'ronri': '／'.join(t.get('ronri', [])),
                         'src': t.get('src', ''),
                         # 列名は現行の英名。日本語の項目名は見出し用に添えるだけ
                         'cols': [{'nm': cname, 'ty': ty, 'ja': ja, 'pic': pic,
                                   'pk': cname in t['pk']}
                                  for cname, ty, ja, pic in t['cols']]})
    finally:
        con.close()
    return render_template('tables.html', tabs=tabs,
                           ncol=sum(len(x['cols']) for x in tabs), **_nav(None))
