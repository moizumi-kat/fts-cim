# -*- coding: utf-8 -*-
"""ＳＱＬ Ｓｅｒｖｅｒ（pyodbc）の**見かけだけ**をまねて、呼び方と文法を検める。

    python3 -I 点検/mssql_mane.py

■ なぜ要るか（2026-12-03）
  ＳＦＬの取り込みが `con.executemany(...)` を直接呼んでいた。
  `sqlite3.Connection` にはこの近道があるが、**`pyodbc.Connection`
  には無い**。そのため村上様の社内サーバ（ＳＱＬ Ｓｅｒｖｅｒ 2019）で
      AttributeError: 'pyodbc.Connection' object has no attribute 'executemany'
  が **746表すべて**で出て、取り込みが丸ごと0件になっていた。
  こちらはＳＱＬｉｔｅで試していたので、現地に出るまで気づけなかった。

  同じ取りこぼしを二度やらないための道具。3段構え。
    1. 呼び方 … ＳＱＬｉｔｅ の近道を取り上げた接続で、経路を実際に通す
    2. 文法   … 組み立てたＳＱＬが Ｔ-ＳＱＬ として通るか（sqlglot）
    3. 原文   … ＳＱＬｉｔｅ専用の書き方が残っていないか全ファイル走査

  ★ＳＱＬ Ｓｅｒｖｅｒ そのものは要らない。
    ただし分かるのは**呼び方・文法・書き方**まで。実際の性能や
    大きい表での壁（タイムアウト等）は現地でしか分からない。
"""
import os, re, sys, pathlib, sqlite3, tempfile

ここ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ここ))
for _b in (ここ.parent / 'bin', ここ.parent / 'fts-cim-repo' / 'bin'):
    if _b.exists():
        sys.path.insert(0, str(_b))
try:
    sys.stdout.reconfigure(errors='replace', line_buffering=True)
except Exception:
    pass


# ---------------------------------------------------------------- 1. 呼び方
class ProgrammingError(Exception):
    """pyodbc.ProgrammingError のかわり。"""


class ManeCursor:
    """pyodbc のカーソルが持っているものだけを見せる。"""
    def __init__(self, cur):
        self._c = cur

    def execute(self, sql, *a):
        hiki = a[0] if len(a) == 1 and isinstance(a[0], (tuple, list)) else a
        self._c.execute(sql, tuple(hiki))
        return self

    def executemany(self, sql, tama):
        # ■ pyodbc は**最初の行で小数の桁を決めて使い回す**（2026-12-07）
        #   そのため、同じ列で位取りが混ざると途中で
        #     ProgrammingError: ('42000', '[42000] [Microsoft][ODBC Driver 18 …')
        #   になる。村上様の社内サーバで ＡＢＵＨＭＰ がこれで落ちた
        #   （JYURYO・KUKOSU・SEKOSU が 小数1桁と整数の混在。
        #     ＡＳＥＴＭＰ は全列一定だったので通った）。
        #   ＳＱＬｉｔｅ はこれを通してしまうので、ここで**同じ縛り**を
        #   かけて、こちらで気づけるようにする。
        from decimal import Decimal
        tama = [tuple(x) for x in tama]
        if tama:
            kijun = [v.as_tuple().exponent if isinstance(v, Decimal) else None
                     for v in tama[0]]
            for gi, gyo in enumerate(tama[1:], 2):
                for i, v in enumerate(gyo):
                    if not isinstance(v, Decimal):
                        continue
                    if kijun[i] is None:
                        kijun[i] = v.as_tuple().exponent
                        continue
                    if v.as_tuple().exponent != kijun[i]:
                        raise ProgrammingError(
                            "('42000', '[42000] [Microsoft][ODBC Driver 18 for "
                            "SQL Server] 小数の桁が行ごとに変わっています："
                            "%d列目 1行目=10^%d ／ %d行目=%s (10^%d)。"
                            "db.keta_soroe／keta_naosu で列の定義どおりに"
                            "そろえてください')"
                            % (i + 1, kijun[i], gi, v, v.as_tuple().exponent))
        self._c.executemany(sql, tama)
        return self

    def fetchone(self):       return self._c.fetchone()
    def fetchall(self):       return self._c.fetchall()
    def fetchmany(self, n=1): return self._c.fetchmany(n)
    def close(self):          return self._c.close()
    def __iter__(self):       return iter(self._c)

    @property
    def description(self): return self._c.description
    @property
    def rowcount(self):    return self._c.rowcount


class ManeConnection:
    """**pyodbc の Connection が持っているものだけ**を見せる。

       持っている : cursor() commit() rollback() close() execute() autocommit
       持っていない: executemany() row_factory set_trace_callback()
                     create_function()  …ほか ＳＱＬｉｔｅ 固有のもの
    """
    def __init__(self, path):
        # ＳＱＬｉｔｅ は Decimal をそのままでは書けない。db.connect() が
        # やっているのと同じ用意をここでもする（検め道具側の都合）。
        from decimal import Decimal
        sqlite3.register_adapter(Decimal, str)
        self._con = sqlite3.connect(path)
        self._con.row_factory = sqlite3.Row
        self.autocommit = False

    def cursor(self):   return ManeCursor(self._con.cursor())
    def commit(self):   return self._con.commit()
    def rollback(self): return self._con.rollback()
    def close(self):    return self._con.close()

    def execute(self, sql, *a):
        # pyodbc の Connection.execute は、毎回新しいカーソルを作って返す
        return ManeCursor(self._con.cursor()).execute(sql, *a)

    # executemany は**置かない**（pyodbc に無いので）
    def __getattr__(self, na):
        raise AttributeError(
            "'pyodbc.Connection' object has no attribute %r"
            "（ＳＱＬ Ｓｅｒｖｅｒ では使えません。db.py の道具を通してください）"
            % na)


def yobikata():
    from cim import db
    kari = pathlib.Path(tempfile.mkdtemp()) / 'mane.db'
    hon = db.connect
    db.connect = lambda: ManeConnection(str(kari))

    con = db.connect()
    db.init(con, 'sqlite')
    con.commit()

    ii, dame = [], []

    def tameshi(na, f):
        try:
            f(con)
            ii.append(na)
            print('   [OK]   %s' % na)
        except AttributeError as e:
            dame.append((na, 'AttributeError: %s' % str(e)[:90]))
            print('   [NG]   %-36s %s' % (na, str(e)[:66]))
        except Exception as e:
            ii.append('%s（%s は対象外）' % (na, type(e).__name__))
            print('   [--]   %-36s %s は対象外' % (na, type(e).__name__))

    print('■ 1. pyodbc に無いものを呼んでいないか（経路を実際に通す）')

    def _exm(c):
        db.exm(c, 'INSERT INTO Z_ASOF(key_nm,val) VALUES(?,?)',
               [('a', '1'), ('b', '2')])
        c.rollback()
    tameshi('db.exm（ＳＦＬ取り込みの一括ＩＮＳＥＲＴ）', _exm)

    def _ex(c):
        db.ex(c, 'DELETE FROM Z_ASOF')
        c.rollback()
    tameshi('db.ex（取り込み前に空にする）', _ex)

    def _tr(c):
        db.tr_hajime(c, 'mssql')     # ＳＱＬ Ｓｖ のつもり＝何もしないはず
        db.tr_hajime(c, 'sqlite')
        c.rollback()
    tameshi('db.tr_hajime（取引の開始）', _tr)

    def _retsu(c):
        assert db.retsu_mei(c, 'Z_ASOF', 'sqlite'), '列が取れない'
    tameshi('db.retsu_mei（列名を取る）', _retsu)

    def _kagiri(c):
        db.q(c, db.kagiri_sql('SELECT * FROM Z_ASOF', 10, 0, 'sqlite'))
    tameshi('db.kagiri_sql（件数を絞る）', _kagiri)

    def _master(c):
        from cim import master
        master.ichiran(c, 346, kagiri=5)
    tameshi('マスタ一覧（工程346）', _master)

    def _keta(c):
        """小数の桁が混ざった一括ＩＮＳＥＲＴは弾かれる。
           db.keta_soroe／keta_naosu を通せば通る。"""
        from decimal import Decimal
        from cim.db import exm, keta_soroe, keta_naosu
        cols = (('key_nm', 'char(10)', 'キー', 'X(10)'),
                ('val', 'decimal(5,1)', '値', 'S9(04)V9(01)'))
        bun = 'INSERT INTO Z_ASOF(key_nm,val) VALUES(?,?)'
        nama = [('a', Decimal('0.1')), ('b', Decimal('2'))]   # 桁が混ざっている
        try:
            exm(c, bun, nama)
            c.rollback()
            raise AssertionError('桁の混在が弾かれなかった（検めが効いていない）')
        except ProgrammingError:
            c.rollback()
        keta = keta_soroe(cols)
        naoshi = [(k, keta_naosu(v, keta['val'])) for k, v in nama]
        exm(c, bun, naoshi)
        c.rollback()
    tameshi('小数の桁そろえ（db.keta_soroe）', _keta)

    def _seed(c):
        from cim import seed
        seed.run()
    tameshi('現物サンプルの投入（seed）', _seed)

    db.connect = hon
    try:
        con.close()
    except Exception:
        pass
    return ii, dame


# ---------------------------------------------------------------- 2. 文法
def bunpou():
    print()
    print('■ 2. 組み立てたＳＱＬが Ｔ-ＳＱＬ として通るか（sqlglot）')
    try:
        import sqlglot
    except ImportError:
        print('   sqlglot が無いので省略（pip install sqlglot）')
        return [], []
    from cim.db import kagiri_sql, index_bun
    ii, dame = [], []
    for na, x in (
        ('件数を絞る（並び順なし）', kagiri_sql('SELECT * FROM [A]', 50, 100, 'mssql')),
        ('件数を絞る（並び順あり）',
         kagiri_sql('SELECT * FROM [A] ORDER BY [B]', 50, 0, 'mssql')),
        ('索引を張る', index_bun('IX_A_1', 'A', '[B], [C]', 'mssql')),
        ('列名を取る',
         'SELECT c.name FROM sys.columns c WHERE c.object_id = OBJECT_ID(?)'),
    ):
        try:
            sqlglot.parse(x, read='tsql')
            ii.append(na)
            print('   [OK]   %-26s %s' % (na, x.replace('\n', ' ')[:62]))
        except Exception as e:
            dame.append((na, str(e)[:80]))
            print('   [NG]   %-26s %s' % (na, str(e)[:62]))
    return ii, dame


# ---------------------------------------------------------------- 3. 原文
#   呼び方の検め（1.）は、通した経路しか見られない。
#   **原文そのものを走査**して、ＳＱＬｉｔｅ専用の書き方が残っていないか見る。
#   今回の AttributeError は、これなら一発で見つかっていた。
SQLITE_DAKE = [
    (r'\bcon\.executemany\(|\bself\.con\.executemany\(',
     'Connection.executemany は pyodbc に無い → db.exm'),
    (r"""execute\(\s*['"]BEGIN['"]\s*\)""",
     '裸の BEGIN は Ｔ-ＳＱＬ では取引の開始でない → db.tr_hajime'),
    (r'\bPRAGMA\s+table_info',
     'PRAGMA は ＳＱＬｉｔｅ だけ → db.retsu_mei'),
    (r"""['"][^'"]*\bLIMIT\s+(?:%d|[0-9])""",
     'LIMIT は Ｔ-ＳＱＬ に無い → db.kagiri_sql'),
    (r'\.row_factory\b',
     'row_factory は ＳＱＬｉｔｅ だけ（db.q が辞書に直している）'),
    (r'\.set_trace_callback\(|\.create_function\(',
     'ＳＱＬｉｔｅ だけの機能'),
]
# 検め道具そのものと、ＳＱＬｉｔｅ側だと分かっている場所は見ない
MINAI = ('点検/', 'cim/db.py')


def genbun():
    print()
    print('■ 3. 原文に ＳＱＬｉｔｅ 専用の書き方が残っていないか')
    dame, kazu = [], 0
    for p in sorted(ここ.rglob('*.py')):
        rel = str(p.relative_to(ここ)).replace(os.sep, '/')
        if any(rel.startswith(x) or rel == x for x in MINAI):
            continue
        if '__pycache__' in rel:
            continue
        try:
            t = p.read_text(encoding='utf-8')
        except Exception:
            continue
        kazu += 1
        for i, l in enumerate(t.splitlines(), 1):
            if l.lstrip().startswith('#'):
                continue
            for pat, naze in SQLITE_DAKE:
                if re.search(pat, l):
                    dame.append(('%s:%d' % (rel, i), naze, l.strip()[:60]))
    if dame:
        for ba, naze, l in dame:
            print('   [NG]   %-30s %s' % (ba, naze))
            print('             %s' % l)
    else:
        print('   [OK]   %d本の原文に、ＳＱＬｉｔｅ専用の書き方は見つかりません'
              % kazu)
    return ([] if dame else ['原文の走査']), [(b, n) for b, n, _ in dame]


def main():
    print('=' * 64)
    print(' ＳＱＬ Ｓｅｒｖｅｒ のふりをして、呼び方と文法を検める')
    print('=' * 64)
    print()
    i1, d1 = yobikata()
    i2, d2 = bunpou()
    i3, d3 = genbun()
    dame = d1 + d2 + d3
    print()
    print('=' * 64)
    if dame:
        print('★ＳＱＬ Ｓｅｒｖｅｒ で通らないところ %d件' % len(dame))
        for na, e in dame:
            print('   ・%-34s %s' % (na, e))
        print('=' * 64)
        return 1
    print('通った %d件。ＳＱＬ Ｓｅｒｖｅｒ で通らない呼び方・文法・書き方は'
          '見つかりませんでした。' % (len(i1) + len(i2) + len(i3)))
    print('=' * 64)
    return 0


if __name__ == '__main__':
    sys.exit(main())
