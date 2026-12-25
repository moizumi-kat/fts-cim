# -*- coding: utf-8 -*-
"""画面定義体が**無い**画面を、ＣＯＢＯＬの項目の並びから起こす。

■ なぜ要るか（2026-12-25 実測）
  画面ファイル（`ASSIGN TO 01-GS-DSPF`）を持つ原文は 188本あり、
  そのうち **179本は画面定義体（COPY 〜 OF XMDLIB）を持つ**ので
  `/ugokasu/` が定義体の行・桁どおりに画面を出せる。
  残る9本は定義体を持たず、画面レコードの形を

    ・ＦＺＳＬＩＢ のコピー原文 … SYMED001／SYMED002／YAMAMED1
    ・原文の中の 01 集団項目   … SYMED003／SYMED004／SYHMED01／EGNIPSY1

  で持っている。そのため `gamen_mochi()` が偽になり、
      224 日報連携確認照会（二日町）  EGNIP01S
      313 山積金額ダイレクト修正 入力  SYHEN01S
      314 山積金額変動（総括）照会    SYKAI01S
      315 山積金額変動（明細）照会    SYKAI02S
      316 山積金額ダイレクト修正 照会  SYKAI03S
      323 山積変動リスト合計金額入力   YAMA010S
  の6工程だけ**画面が真っ暗**だった（原文は動く・ＤＳＰＦへ1件書いている）。

■ できること／できないこと（はっきり分けておく）
  できる   … 項目の名前・バイト位置・長さ・種類（数／英数／全角）。
             よって**書かれた値を項目名つきで出せる**。
  できない … 画面の**行・桁**（どこに置くか）。これは定義体（.SMD）だけが
             持っており、コピー原文には無い。したがってこの6工程は
             「現行そっくりの絵」ではなく**項目の一覧**で出す。
             茂泉様のご指示（2026-11-26）
               「画面の細かい仕様は現行に合わせなくてよい
                 （必要なデータ項目が表示されれば良い）」
             に沿う。推測で桁を置いて**それらしく見せることはしない**
             （方針1-3「迷ったら安全側」）。

■ 読み方は変換器と同じものを使う
  `cob2py.data.yomu()` をそのまま使う。独自に PIC を数え直すと
  変換器とずれる（ずれたら画面の値が1バイト欠ける。2026-12-13 の反省）。
"""
import pathlib
import re

_KOKO = pathlib.Path(__file__).resolve().parent

_MI = {}          # 原文名 → 画面集団の名前の並び（覚え）
_KUMI = {}        # 原文名 → {集団名: 項目の並び}（覚え）


def _moto(na):
    from . import jikkou
    return jikkou._MOTO / ('%s.COB' % na.upper())


def _hon(t):
    """注記・デバッグ行を落とした本文（継続行をまたいで探せるように）。"""
    return '\n'.join(ln[1:67] for ln in t.splitlines()
                     if ln and ln[0] not in '*/Dd')


def _dspf_fd(hon):
    """画面ファイルの ＦＤ 名（`ASSIGN TO 〜GS-DSPF` の SELECT から）。"""
    out = []
    for m in re.finditer(r'SELECT\s+(\S+)\s+ASSIGN\s+TO\s+[0-9]*-?GS-DSPF',
                         hon, re.I):
        out.append(m.group(1).rstrip('.'))
    return out


def _fd_rec(hon, fd):
    """その ＦＤ の下に書いてある 01 レコード名と COPY 名。"""
    rec, cp = [], []
    m = re.search(r'\bFD\s+%s\s*\.' % re.escape(fd), hon, re.I)
    if not m:
        return rec, cp
    ato = hon[m.end():]
    owari = re.search(r'\n\s*(FD|SD|WORKING-STORAGE|LINKAGE|PROCEDURE)\b',
                      ato, re.I)
    naka = ato[:owari.start()] if owari else ato
    for mm in re.finditer(r'COPY\s+([A-Z0-9]+)\s+OF\s+[A-Z0-9]+', naka, re.I):
        cp.append(mm.group(1).upper())
    for mm in re.finditer(r'^\s*01\s+(\S+)', naka, re.M):
        rec.append(mm.group(1).rstrip('.'))
    return rec, cp


def gamen_mei(na):
    """その原文が使う「画面レコードの集団項目」の名前。

       ①画面ＦＤの下の 01／COPY と、②その 01 へ MOVE される 01 集団。
    """
    if na in _MI:
        return _MI[na]
    f = _moto(na)
    if not f.exists():
        _MI[na] = []
        return []
    hon = _hon(f.read_text(encoding='utf-8', errors='replace'))
    out, recs = [], []
    for fd in _dspf_fd(hon):
        rec, cp = _fd_rec(hon, fd)
        recs += rec
        # COPY 名は、コピー原文の 01 名（＝ふつう同名）をそのまま使う
        out += [x for x in cp if _moto(x).exists() or x in _ws_mei(hon)]
        # 01 が「X(3500) の一枚板」なら、そこへ MOVE される集団を拾う
        for r in rec:
            if _hitomai(hon, r):
                for mm in re.finditer(
                        r'MOVE\s+([A-Z0-9][A-Z0-9-]*)\s+TO\s+%s\b'
                        % re.escape(r), hon, re.I):
                    g = mm.group(1).upper()
                    if g in ('SPACE', 'SPACES', 'ZERO', 'ZEROS', 'ZEROES',
                             'LOW-VALUE', 'LOW-VALUES', 'HIGH-VALUE',
                             'HIGH-VALUES', 'ALL'):
                        continue
                    if g not in out:
                        out.append(g)
            else:
                if r not in out:
                    out.append(r)
    # 重複を消して、原文に定義がある分だけ
    mi, mita = [], set()
    for x in out:
        u = x.upper()
        if u in mita:
            continue
        mita.add(u)
        if _teigi_moto(na, u) is not None:
            mi.append(u)
    _MI[na] = mi
    return mi


def _ws_mei(hon):
    return {m.group(1).rstrip('.').upper()
            for m in re.finditer(r'^\s*01\s+(\S+)', hon, re.M)}


def _hitomai(hon, rec):
    """`01 DSP-REC PIC X(3500).` のような一枚板か。"""
    m = re.search(r'^\s*01\s+%s\s+PIC\s' % re.escape(rec), hon, re.M | re.I)
    return m is not None


def _teigi_moto(na, gun):
    """集団項目 `gun` の定義が書いてある原文（自分かコピー原文）を返す。"""
    f = _moto(na)
    if f.exists():
        hon = _hon(f.read_text(encoding='utf-8', errors='replace'))
        if re.search(r'^\s*01\s+%s\s*\.' % re.escape(gun), hon, re.M | re.I):
            return ('naka', f)
    g = _moto(gun)
    if g.exists():
        return ('copy', g)
    return None


def _kiridasu(hon, gun):
    """本文から `01 gun.` の段落だけを切り出す。"""
    m = re.search(r'^\s*01\s+%s\s*\.' % re.escape(gun), hon, re.M | re.I)
    if not m:
        return ''
    ato = hon[m.start():]
    owari = re.search(r'\n\s*(01|77|FD|SD|WORKING-STORAGE|LINKAGE|PROCEDURE)\b',
                      ato[m.end() - m.start():], re.I)
    return ato[:(m.end() - m.start()) + owari.start()] if owari else ato


def _yomu(src):
    """ＣＯＢＯＬの字面 → 項目の木（変換器と同じ読み方）。"""
    from cob2py import ji, data
    go = ji.waru(src)
    return data.yomu(go, 0, len(go), {})


def _hiraku(k, zure=0, soe=''):
    """繰返しを展開して、**末端の項目だけ**を平らに並べる。"""
    out = []
    kai = max(1, k.occurs or 1)
    for i in range(kai):
        z = zure + i * (k.naga if k.occurs else 0)
        s = soe + ('(%d)' % (i + 1) if k.occurs else '')
        if k.ko:
            for c in k.ko:
                if c.level == 88 or c.redefines:
                    continue
                out += _hiraku(c, z, s)
        else:
            nm = (k.na or '').upper()
            if not nm or nm == 'FILLER' or k.naga <= 0:
                continue        # ＦＩＬＬＥＲ＝画面の属性バイト。場所だけ取る
            out.append({'nm': k.na + s, 'ichi': k.ichi + z, 'naga': k.naga,
                        'kata': k.kata or 'X', 'pic': k.pic or ''})
    return out


def kumi(na):
    """原文名 → {画面集団名: 末端項目の並び}。"""
    if na in _KUMI:
        return _KUMI[na]
    out = {}
    f = _moto(na)
    hon = _hon(f.read_text(encoding='utf-8', errors='replace')) if f.exists() else ''
    for gun in gamen_mei(na):
        mo = _teigi_moto(na, gun)
        if not mo:
            continue
        src = (_kiridasu(hon, gun) if mo[0] == 'naka'
               else mo[1].read_text(encoding='utf-8', errors='replace'))
        try:
            ne = _yomu(src)
        except Exception:
            continue
        ko = []
        for k in ne:
            if (k.na or '').upper() == gun or len(ne) == 1:
                ko += _hiraku(k)
        if ko:
            out[gun] = ko
    _KUMI[na] = out
    return out


def _atai(b, k):
    """書かれたレコードから、項目1つを切り出して文字にする。

       ★`jikkou._kiri` と同じ数え方（0から数える・1を引かない）。
    """
    a, n = k['ichi'], k['naga']
    if b is None or a < 0 or n <= 0 or a + n > len(b):
        return ''
    return b[a:a + n].decode('cp932', 'replace')


def hyo(na, rec=None):
    """画面（項目の一覧）。定義体が無いので行・桁は出さない。"""
    out = []
    for gun, ko in kumi(na).items():
        gyo = [{'nm': k['nm'], 'pic': k['pic'], 'ichi': k['ichi'],
                'naga': k['naga'], 'atai': _atai(rec, k)} for k in ko]
        out.append({'na': gun, 'gyo': gyo,
                    'naga': max((k['ichi'] + k['naga']) for k in ko)})
    return out
