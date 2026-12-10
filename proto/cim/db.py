# -*- coding: utf-8 -*-
"""接続と表の定義。

**テーブルも列名も現行システムのファイル定義そのものです**（村上様ご指示・2026-10-16）。

  src='rep'  データベースサーバへ**レプリケーションしている**ファイル。
             村上様よりお送りいただいた定義体（DDL）を一字一句そのまま使う。
             列名・型・桁・NOT NULL・既定値・主キー・並び順まで同じ。
             CAD・営業支援システム等の周辺ソフトが同じ定義を見ているため、
             ここを変えると周辺ソフト全部の改修になってしまう。
             → 点検/rep_same.py で定義体と突き合わせて確かめられる。

  src='conv' レプリケーションしていないファイル。
             「COBOLファイル定義からSQL Serverテーブル定義への
               フィールド名変換仕様書」（村上様ご提供）に従って
             現行のレコードリストの PIC から機械的に生成する。
             繰返し（OCCURS）は英名を _ で6文字に詰めて _1, _2 … と水平展開。

  テーブル名 ＝ 現行の**物理**ファイル名    例）NIPSYOFP（営業日報照会マスタ）
                COBOL が COPY する NIPSYOL2 などは論理ファイル（キー順違い）なので、
                実体である物理ファイル1本につき1表にしています。論理名も保持（ronri）。
  列名      ＝ 現行の COBOL 英名（英大文字）例）EGJMOK（受注目標額）
                日本語の項目名は画面の見出し用に別に持っています。

★ レプリケーション対象の表は**本番の表と名前が同じ**です。
   試作は必ず別のデータベース（例 FTSCIM_PROTO）でお使いください。
   dbcheck.py / cleanup_old.py に、取り違いを止める歯止めを入れてあります。

定義は cim/schema_gen.py。gen_schema.py が機械的に生成しており、
こちらで名前・桁を考えたものはありません。

SQLite と SQL Server のどちらでも通る書き方にしてあります。
"""
import sqlite3, re
from decimal import Decimal
from . import config
from .schema_gen import TABLES

# ---------------------------------------------------------------- 値の型をそろえる
#   SQL Server（pyodbc）は numeric の列を decimal.Decimal で返し、
#   SQLite は float で返します。同じコードが両方で同じように動くよう、
#   取り出した時点で **Decimal にそろえます**（COBOL も10進で計算するため、
#   Decimal のほうが現行に近い）。float のまま混ぜると
#   「Decimal と float は掛けられない」で止まります。
def _val(v):
    if isinstance(v, float):
        return Decimal(str(v))
    if isinstance(v, str):
        # SQL Server は char／nchar の値を、桁いっぱいまで**半角の空白で埋めて**
        # 返します（SQLite は埋めません）。埋めぶんは現行ファイルの桁合わせで
        # あって中身ではないので、ここで落として両方をそろえます。
        # 落とすのは半角の空白だけです。全角の空白は中身の一部（例「　総合計　」）
        # ですので残します。
        return v.rstrip(' ')
    return v

# ---------------------------------------------------------------- 接続
def connect():
    if config.DRIVER == 'mssql':                      # 本番（SQL Server）
        import pyodbc
        return pyodbc.connect(config.MSSQL_DSN)
    # SQLite は Decimal をそのままでは書けません（SQL Server は書けます）。
    # 文字にして渡すと、numeric の列には数として入ります。
    sqlite3.register_adapter(Decimal, str)
    con = sqlite3.connect(config.SQLITE_PATH)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con

def q(con, sql, args=()):
    cur = con.cursor()                                # pyodbc も sqlite3 も同じ
    cur.execute(sql, args)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, [_val(v) for v in r])) for r in cur.fetchall()]

def q1(con, sql, args=()):
    """1件だけ取る。

       ■ 全件を読んでいた（2026-11-26 実測）
         これまで `q()` を呼んでいたので、**合致する行を全部** Python の
         dict に移してから先頭1件を返していた。ＣＯＢＯＬ の
         READ／START は1件取るだけなので、
             START AJBKFL1 KEY >= …   → AJBKFP 753,364件を全部読む
         になり、1回の START で10秒を超えていた（A30120PP ほか12本）。
         `fetchone()` に変えると、ＳＱＬ側が1件見つけたところで止まる。
         返す形（{列名: 値} か None）は前と同じ。
    """
    cur = con.cursor()
    cur.execute(sql, args)
    r = cur.fetchone()
    if r is None:
        return None
    cols = [d[0] for d in cur.description]
    return dict(zip(cols, [_val(v) for v in r]))

def ex(con, sql, args=()):
    cur = con.cursor()
    cur.execute(sql, args)
    return cur

def exm(con, sql, tama, hayai=False, driver=None):
    """同じ文を、値の組をまとめて流す（ＩＮＳＥＲＴ の一括）。

    ■ `con.executemany(...)` は **ＳＱＬｉｔｅ だけ**の近道（2026-12-03）
      `sqlite3.Connection` には executemany があるが、
      **`pyodbc.Connection` には無い**。
          AttributeError: 'pyodbc.Connection' object has no attribute 'executemany'
      ＳＦＬの取り込みがこれを直接呼んでいたため、ＳＱＬ Ｓｅｒｖｅｒ では
      **746表すべてが失敗して0件**になっていた（村上様の社内サーバで実測。
      `実データ（ＳＦＬ）を取り込むの結果.txt` 2026-12-03）。
      こちらはＳＱＬｉｔｅで試していたので気づけなかった。
      カーソルの executemany は**両方にある**ので、必ずこちらを通す。
    """
    cur = con.cursor()
    if hayai and (driver or config.DRIVER) == 'mssql':
        # ■ **まとめ送り**（2026-12-10 実測）
        #   pyodbc は既定で「1行ずつサーバへ往復」する。列が多い表では
        #   これが取り込みの速さを決めてしまう。ＡＪＢＫＦＰ は333列あり、
        #   実測 **84件/秒**（1.6GB のファイル1本で10時間を超える）。
        #   `fast_executemany` で配列ごと送ると、同じ環境で桁違いに速い
        #   （4列の試験で 4,752件/秒 → 58,040件/秒）。
        #
        #   ★ただし、まとめ送りは **1行目で型・桁を決めて使い回す**ので、
        #     同じ列で小数の桁が混ざると弾かれる（db.keta_soroe の注記）。
        #     取り込みは keta_naosu で桁をそろえてから渡しているので
        #     そろっているが、万一落ちたときは呼び手（load_sfl_zip）が
        #     **その表をまるごと巻き戻して1行ずつで入れ直す**。
        #     黙って諦めたり、中途半端に入れたままにはしない。
        try:
            cur.fast_executemany = True
        except Exception:
            pass
    cur.executemany(sql, tama)
    return cur


def keta_soroe(cols):
    """列ごとに「小数点以下を何桁にそろえるか」の目安を作る。

       cols は schema_gen の ('列名','decimal(5,1)','重量','S9(04)V9(01)') の並び。
       返すのは {列名: Decimal('0.1')} の形（数でない列は入れない）。

    ■ 行ごとに桁が変わると ＳＱＬ Ｓｅｒｖｅｒ が弾く（2026-12-07 実測）
      pyodbc は **最初の行で parameter の精度・位取りを決めて使い回す**。
      そのため、同じ列で
          1行目 Decimal('0.1')  （位取り1）
          途中  Decimal('2')    （位取り0）
      のように混ざると、途中で
          ProgrammingError: ('42000', '[42000] [Microsoft][ODBC Driver 18 ...')
      になる。村上様の社内サーバで ＡＢＵＨＭＰ がこれで落ちた
      （JYURYO・KUKOSU・SEKOSU の3列が、小数1桁と整数で混在。
        ＡＳＥＴＭＰ は全列で桁が一定だったので通った）。
      ＳＱＬｉｔｅ は型をゆるく見るので、こちらでは出なかった。

      → **列の定義どおりの桁にそろえて**渡す。定義が decimal(5,1) なら
        どの行も位取り1にする。値そのものは変わらない（0.1 は 0.1、
        2 は 2.0）。現行ファイルの桁がそのまま入る形なので、
        定義に合わせるのが正しい。
    """
    from decimal import Decimal
    out = {}
    for c in cols:
        m = re.match(r'(?:decimal|numeric)\(\s*\d+\s*,\s*(\d+)\s*\)',
                     str(c[1]), re.I)
        if m:
            s2 = int(m.group(1))
            out[c[0]] = Decimal(1).scaleb(-s2)   # 0 → 1, 1 → 0.1, 2 → 0.01
    return out


def keta_naosu(v, q):
    """値 v を、桁 q（keta_soroe の返り値の1つ）にそろえる。"""
    from decimal import Decimal, InvalidOperation
    if q is None or not isinstance(v, Decimal):
        return v
    try:
        return v.quantize(q)
    except (InvalidOperation, ValueError):
        # そろえられない値（桁あふれ等）は、そのまま渡して
        # ＳＱＬ側の判断に任せる（黙って丸めない）
        return v


def kagiri_sql(sql, kazu, tobasu=0, driver=None):
    """件数を絞る文を足す。`LIMIT` は **ＳＱＬｉｔｅ だけ**の書き方。

       kazu   取る件数
       tobasu 先頭から飛ばす件数

    ■ Ｔ-ＳＱＬ に LIMIT は無い（2026-12-03）
      `OFFSET … ROWS FETCH NEXT … ROWS ONLY` を使う。ただしこれは
      **ＯＲＤＥＲ ＢＹ が必須**なので、無ければ `(SELECT NULL)` を入れる
      （並び順を指定しない、という意味の決まった書き方）。
      これが無いと、マスタ管理25工程の一覧・表の中身を見る画面が
      ＳＱＬ Ｓｅｒｖｅｒ で開けない。
    """
    d = driver or config.DRIVER
    kazu, tobasu = int(kazu), int(tobasu)
    if d != 'mssql':
        s = sql + ' LIMIT %d' % kazu
        return s + (' OFFSET %d' % tobasu if tobasu else '')
    if not re.search(r'\bORDER\s+BY\b', sql, re.I):
        sql += ' ORDER BY (SELECT NULL)'
    return sql + (' OFFSET %d ROWS FETCH NEXT %d ROWS ONLY' % (tobasu, kazu))


def tr_hajime(con, driver=None):
    """トランザクションを始める。

    ■ ＳＱＬ Ｓｅｒｖｅｒ では**何もしない**のが正しい（2026-12-03）
      ＳＱＬｉｔｅ は `BEGIN` を明に出さないと1文ごとに確定してしまい、
      あとの ＲＯＬＬＢＡＣＫ が効かない。
      pyodbc は既定で autocommit=False ＝ **最初から取引の中**なので
      `BEGIN` は要らない。しかも Ｔ-ＳＱＬ の `BEGIN` は文の塊の始まりで
      取引の開始ではない（取引なら `BEGIN TRANSACTION`）ため、
      そのまま送ると構文エラーになる。
    """
    if (driver or config.DRIVER) == 'mssql':
        return
    con.execute('BEGIN')


def retsu_mei(con, hyo, driver=None):
    """表の列名を取る。`PRAGMA table_info` は **ＳＱＬｉｔｅ だけ**。"""
    if (driver or config.DRIVER) == 'mssql':
        return [r['name'] for r in q(con,
                'SELECT c.name FROM sys.columns c '
                'WHERE c.object_id = OBJECT_ID(?)', (hyo,))]
    return [r['name'] for r in q(con, 'PRAGMA table_info(%s)' % hyo)]


def Q(name):
    """日本語を含む名前を囲む。SQLite も SQL Server も [ ] を受ける。"""
    return '[%s]' % name


def index_bun(ix, hyo, cols, driver=None):
    """索引を張る文を作る。**書き方がＳＱＬ Ｓｅｒｖｅｒと違う**ので1か所にまとめる。

       ix   索引の名前（例 IX_ABUHMP_1）
       hyo  表の名前（囲んでいない素のもの）
       cols 列の並び（既に組んだ文字列。例 "[PARTCD], [HINCD]"）

    ■ ＳＱＬ Ｓｅｒｖｅｒ に `IF NOT EXISTS` は無い（2026-12-02）
      `sakuin.py` が `CREATE INDEX IF NOT EXISTS` を**そのまま**送っていた。
      ＳＱＬｉｔｅ では通るが、**ＳＱＬ Ｓｅｒｖｅｒ では構文エラー**で
      索引が1本も張れない。読み替えは `ddl()` の中にしか入っておらず、
      そこは db.py の静的ＤＤＬだけを通る作りだった。
      同じ書き分けが2か所にあると必ずずれるので、ここに1つだけ置く。
    """
    d = driver or config.DRIVER
    if d == 'mssql':
        return ("IF INDEXPROPERTY(OBJECT_ID(N'%s'), N'%s', 'IndexID') IS NULL\n"
                "CREATE INDEX %s ON %s(%s)" % (hyo, ix, ix, Q(hyo), cols))
    return 'CREATE INDEX IF NOT EXISTS %s ON %s(%s)' % (ix, Q(hyo), cols)

# ---------------------------------------------------------------- 本システム独自の表
#   現行システムには無い、このプロトタイプだけの表。名前が現行と混ざらないよう接頭辞をつける。
LOCAL = """
-- 現場での聞き取り（ヒアリング）の記録。現行システムには無い、このプロトタイプ独自の表。
CREATE TABLE IF NOT EXISTS Z_HEARING(
  id        INT IDENTITY PRIMARY KEY,
  koutei_no INT NOT NULL,
  koutei_nm NVARCHAR(120),
  dai       NVARCHAR(40), chu NVARCHAR(40),
  bumon     NVARCHAR(60), hito NVARCHAR(60), kiki_bi NVARCHAR(20),
  shitsumon NVARCHAR(200), kotae NVARCHAR(4000),
  hantei    NVARCHAR(30), memo NVARCHAR(4000), created NVARCHAR(20)
);
CREATE INDEX IF NOT EXISTS ix_z_hearing ON Z_HEARING(koutei_no);

-- 営業日報の「現在時点」。現行は日次更新で上書きするが、
-- 試作では現物サンプルの時点（26年9月30日現在）を持たせるために使う。
CREATE TABLE IF NOT EXISTS Z_ASOF(
  key_nm    NVARCHAR(20) NOT NULL PRIMARY KEY,
  val       NVARCHAR(60)
);
"""

def _default(expr, driver):
    """定義体の既定値を、つなぎ先のデータベースで通る書き方に直す。

    SQL Server は N'　' や (0.) を受けるが、SQLite は受けない。
    値そのものは変えない（空白は空白、0 は 0）。
    """
    e = expr.strip()
    if driver == 'mssql':
        return e
    if e.startswith("N'"):          # N'　' → '　'
        e = e[1:]
    if re.match(r'^\(\s*\d+\.\s*\)$', e):     # (0.) → (0.0)
        e = e[:-1].rstrip() + '0)'
    return e

_MOJI = re.compile(r'^\s*(?:char|varchar)\((\d+)\)\s*$', re.I)


def _moji_kata(ty, driver):
    """文字の列の型を、つなぎ先に合わせて決める。

    ■ ＳＱＬ Ｓｅｒｖｅｒ では char/varchar を **nvarchar** にする（2026-12-10）
      定義体の X(32) は「32**バイト**」。ＳＦＬ を読むときの桁数計算は
      これで正しい（sfl.naga）。ところが ＳＱＬ Ｓｅｒｖｅｒ の
      char(32) は **照合順序によって意味が変わる**。

        ・日本語の照合順序 … 32**バイト**。日本語は1文字2バイトなので
          32文字ぶんの値が入らず、取り込みが
              ProgrammingError: ('42000', ... String or binary data would be
              truncated in table 'ABUHMP', column 'PARTNA'
          で落ちる。**村上様の社内サーバで ＡＢＵＨＭＰ が落ちたのはこれ**
          （2026-12-10 に実機で同じエラーを再現）。
        ・Latin-1 の照合順序 … 32文字ぶん入るが、**日本語が全部 `?` に
          化ける**（'普通角' → '???'。実測）。エラーは出ないので
          気づかないまま壊れる方が怖い。

      nvarchar(32) は **32文字**で、文字はＵｎｉｃｏｄｅのまま入る。
      ＳＦＬ の32バイトを解くと必ず32文字以下なので、取りこぼさない。
      サーバの照合順序に左右されないので、**村上様がデータベースを
      作り直す必要も無い**。ＳＱＬｉｔｅ側は従来どおり（回帰ゼロ）。
    """
    if driver != 'mssql':
        return ty
    m = _MOJI.match(str(ty))
    return 'nvarchar(%s)' % m.group(1) if m else ty


def _ddl_table(name, t, driver):
    # 列は (列名, SQLの型, 現行の日本語項目名, 現行のPIC)
    nn   = set(t.get('notnull') or [])
    dflt = t.get('default') or {}
    cols = []
    for c, ty, ja, pic in t['cols']:
        s = '  %-14s %s' % (Q(c), _moji_kata(ty, driver))
        if c in nn:   s += ' NOT NULL'
        if c in dflt: s += ' DEFAULT %s' % _default(dflt[c], driver)
        cols.append(s)
    if t['pk']:
        cols.append('  PRIMARY KEY(%s)' % ', '.join(Q(c) for c in t['pk']))
    return 'CREATE TABLE IF NOT EXISTS %s(\n%s\n)' % (name, ',\n'.join(cols))

def _strip_comments(s):
    return re.sub(r'--[^\n]*', '', s)

def ddl(driver=None):
    """CREATE 文を、つなぎ先のデータベースに合わせて組み立てて返す。"""
    driver = driver or config.DRIVER
    stmts = [_ddl_table(n, t, driver) for n, t in sorted(TABLES.items())]
    stmts += [s.strip() for s in _strip_comments(LOCAL).split(';') if s.strip()]
    out = []
    for stmt in stmts:
        stmt = _strip_comments(stmt).strip()
        if driver == 'mssql':
            m = re.match(r'CREATE TABLE IF NOT EXISTS\s+(\w+)\s*\((.*)\)\s*$', stmt, re.S | re.I)
            if m:
                nm, body = m.group(1), m.group(2)
                body = body.replace('INT IDENTITY PRIMARY KEY', 'INT IDENTITY(1,1) PRIMARY KEY')
                out.append("IF OBJECT_ID(N'%s', N'U') IS NULL\nCREATE TABLE %s(%s)" % (nm, nm, body))
                continue
            m = re.match(r'CREATE INDEX IF NOT EXISTS\s+(\w+)\s+ON\s+(\w+)\s*\((.*)\)\s*$', stmt, re.S | re.I)
            if m:
                ix, tbl, cols = m.groups()
                out.append(index_bun(ix, tbl, cols, 'mssql'))
                continue
            out.append(stmt)
        else:
            out.append(stmt.replace('INT IDENTITY PRIMARY KEY', 'INTEGER PRIMARY KEY'))
    return out

def init(con, driver=None):
    for stmt in ddl(driver):
        con.execute(stmt)
    con.commit()

def table_list():
    """現行ファイル一覧（画面で出すため）。"""
    return [(n, t['nm'], len(t['cols'])) for n, t in sorted(TABLES.items())]
