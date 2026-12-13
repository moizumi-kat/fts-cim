# -*- coding: utf-8 -*-
"""見積登録（工程11-1）の鑑を、実データで画面に出す。

■ 何を動かしているか
  現行 A10040PO.COB（5,159行）を写した `cim/cobol/a10040po.py`（手書き）。
  変換版ではなく手書き版を使う。変換版は親（A10010PO）からの受渡しが
  無いと「鑑画面死亡」で止まるため（実測 2026-12-13）。

■ 画面のやりとりをどう作ったか（入力の再生）
  現行は「画面を書く→人が打つ→読む」を繰り返す。Web は要求ごとに
  切れるので、**打った内容を順に積んでおき、毎回はじめから再生する**。
  入力が尽きたところで `GamenDeta` を投げて止め、最後に書かれた画面を見せる。
  試験用の操作役 `vld.Kioku` が同じ考え（`yomaseru` の待ち行列）なので、
  それに合わせた。状態を持たないので、どの要求がどの順で来ても壊れない。

■ 書き込みは必ず取り消す
  確かめるだけで現データを汚さないため、終わりに必ず ROLLBACK する。
"""
import traceback

from . import db as cimdb
from . import jikkou
from .cobol import vld
from .cobol.hashiru import GamenDeta

GAMEN_MEI = 'A10040D1'


# ── 見積の一覧（鑑ファイル AJBGFP・実データ 12,955件）──────────
def ichiran(q='', kagiri=50):
    """見積ナンバー・件名で探す。件名は部分一致。"""
    con = cimdb.connect()
    try:
        retsu = ('MITUNO', 'KENME1', 'KENME2', 'CRTBSY', 'CRTKKR', 'UPDCNT')
        hon = 'SELECT %s FROM AJBGFP' % ', '.join(cimdb.Q(x) for x in retsu)
        hiki = ()
        q = (q or '').strip()
        if q:
            hon += (' WHERE %s LIKE ? OR %s LIKE ? OR %s LIKE ?'
                    % (cimdb.Q('MITUNO'), cimdb.Q('KENME1'), cimdb.Q('KNMEIK')))
            hiki = ('%' + q + '%',) * 3
        hon += ' ORDER BY %s DESC' % cimdb.Q('MITUNO')
        hon = cimdb.kagiri_sql(hon, kagiri)
        gyo = [dict(r) for r in cimdb.q(con, hon, hiki)]
        zen = cimdb.q1(con, 'SELECT COUNT(*) AS n FROM AJBGFP')['n']
        return gyo, zen
    finally:
        con.close()


# ── 画面の操作役（入力を再生する）────────────────────────
class _Sousa:
    """積んだ入力を順に返し、尽きたら画面待ちで止める操作役。

       1件（手） = {'atai': {項目名: 値}, 'func': 'E000'}

       ■ なぜレコードそのものを積まないか
         画面レコードは1,123バイト。何手も憶えると Flask のセッション
         （クッキー・約4KB）に入らない。**人が打った項目だけ**を憶え、
         再生のたびに「いまの画面＋打った値」でレコードを組み直す。
         現行と同じで、打っていない項目は画面に出ている値がそのまま残る。
    """

    def __init__(self, te_ra=()):
        self.te_ra = list(te_ra or ())
        self.kaita = []            # [(群, レコード)]
        self.func = ''
        self.matsu_group = None    # 入力待ちになった群
        self.yonda = 0

    def kaku(self, rec, group):
        self.kaita.append((group, rec))
        return vld.SEIJOU

    def yomu(self, group, mode):
        if self.te_ra:
            te = self.te_ra.pop(0)
            ima = self.kaita[-1][1] if self.kaita else None
            self.func = (te.get('func') or '') if isinstance(te, dict) else ''
            atai = te.get('atai') if isinstance(te, dict) else None
            self.yonda += 1
            return rec_tsukuru(ima, atai), vld.NYURYOKU
        # 入力が尽きた＝ここが人の番。画面を見せるために止める。
        self.matsu_group = group
        raise GamenDeta()


def kara_gamen():
    """空の画面レコード（入力を組み立てる土台）。"""
    from .cobol import gamen_a10040d1 as teigi
    return vld.Gamen(teigi)


def rec_tsukuru(moto_rec, atai):
    """いまの画面レコードに、人が打った値を入れて新しいレコードを作る。

       atai = {項目名: 文字列}
    """
    g = kara_gamen()
    if moto_rec:
        g.rec_ireru(moto_rec)
    for na, v in (atai or {}).items():
        try:
            g.ireru(na, v)
        except KeyError:
            pass          # 画面に無い項目名は捨てる（送られてきても落ちない）
    return g.rec()


# ── 鑑を動かす ────────────────────────────────────
def kagami(te_ra=()):
    """打った手を順に再生して鑑を動かし、画面と状態を返す。

       te_ra = [{'atai': {項目名: 値}, 'func': 'E000'}, …]
    """
    from .cobol.a10040po import A10040PO, 未実装, StopRun, Abend
    from .cobol.a10010po import Linkage

    kekka = {'na': GAMEN_MEI, 'gyo': [], 'rec': None, 'group': None,
             'tomatta': None, 'ato': None, 'owatta': False,
             'mijissou': None, 'kaita': 0, 'link': None}
    con = cimdb.connect()
    try:
        try:
            cimdb.tr_hajime(con)
        except Exception:
            pass
        so = _Sousa(te_ra)
        p = A10040PO(con=con, sousa=so, db=cimdb, kyou=None)
        link = Linkage()
        try:
            p.実行(link)
            kekka['owatta'] = True
        except GamenDeta:
            kekka['group'] = so.matsu_group
        except 未実装 as e:
            # **黙って素通りさせない。** どの段落が未実装かを画面に出す。
            kekka['mijissou'] = str(e)
        except (StopRun, Abend) as e:
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
        except BaseException as e:               # noqa: BLE001
            # メッセージは切らない（原因は後ろに書いてあることが多い）
            kekka['tomatta'] = '%s: %s' % (type(e).__name__, e)
            kekka['ato'] = traceback.format_exc()[-1500:]
        kekka['kaita'] = len(so.kaita)
        if so.kaita:
            kekka['rec'] = so.kaita[-1][1]
            if kekka['group'] is None:
                kekka['group'] = so.kaita[-1][0]
        kekka['link'] = repr(link)
        # 定義体どおりの位置に並べる（既存の仕組みを使う）
        try:
            g = jikkou.teigitai()
            if GAMEN_MEI in g:
                kekka['gyo'] = jikkou.gamen_hyo(g[GAMEN_MEI], kekka['rec'])
        except Exception as e:
            kekka['tomatta'] = kekka['tomatta'] or (
                '画面定義体が読めません: %s: %s' % (type(e).__name__, e))
        return kekka
    finally:
        try:
            con.rollback()
        except Exception:
            pass
        con.close()


# ── 入力できる項目（画面定義から）──────────────────────
def iri_koumoku(group=None):
    """人が打てる項目の一覧。group を渡すとその群だけ。"""
    from .cobol import gamen_a10040d1 as teigi
    out = []
    for na, ko, gyo, keta, hyo, nag, ichi, kata, gun in teigi.KOUMOKU:
        if not kata:                 # 消去段落に出てこない＝表示専用
            continue
        if group and gun and ('GRPA%02d' % gun) != group:
            continue
        out.append({'na': ko, 'gyo': gyo, 'keta': keta, 'naga': nag,
                    'kata': kata, 'gun': gun})
    return out
