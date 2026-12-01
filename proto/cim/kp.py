# -*- coding: utf-8 -*-
"""原文の無い帳票を、ＣＡＳＥＴ仕様書から起こしたもの。

 村上様ご指示（2026-11-28）
   「上記は全て以前に提供したCASET仕様書をもとに作成してください。」

 ■ Ｅ２０１９０ＫＰ 出図明細表（工程195）
   仕様書（ＣＡＳＥＴ仕様書/E2_設計工程管理サブシステム/E20190KP.pdf 全6ページ）
   を読んで、そのとおりに作ったもの。根拠を項目ごとに書き残す。

   〔ＣＡＰＥユニット定義〕
     選択     完了実績ジャーナル（ＣＫＡＮＪＰ）から **実績計上区分＝2** を選ぶ
     整列     実績完了日・実績職場・製番・項目 の順に並べる
     集計表印刷 順に読んで印刷する。**職場ブレイク時に職場計**を出力し、
              **出図計上日ブレイク時に改頁**する。
     （さらに「プログラム修正履歴管理台帳」93.12.1 で
       **製番計を出力するよう修正**されている）

   〔出力項目仕様〕
     1 月日     ＝ 完了実績ジャーナルの実績完了日
     2 職場     ＝ 実績職場で組織マスタを引き、**部所名称**を出す
     3 製番     ＝ 製番を **上1桁と下5桁をハイフンで編集**（Ｘ－ＸＸＸＸＸ）
     4 件名     ＝ 製番で受注ファイル鑑を引き、件名を出す
     5 項目     ＝ ジャーナルの項目
     6 製品名   ＝ 製番・項目で受注ファイル項目を引き、製品名を出す
     7 受注金額 ＝ 同じ行の受注予定金額
   〔項目定義表〕
     完成品納期 ＝ 受注（項目）ファイル
     ユニット納期＝ **ＢＯＸ納期・ＣＨ納期・ダクト納期の最早**
     金額       ＝ **千円単位**

 ■ 安全側
   仕様書に書いていないことは足していない。引けなかったものは空欄にして
   数えておき、あとで人が見られるようにしている。
"""
from decimal import Decimal

from . import db


def _seiban(s):
    """製番の編集 Ｘ－ＸＸＸＸＸ（仕様書 出力項目仕様 3）。"""
    s = (s or '').strip()
    return '%s-%s' % (s[0], s[1:]) if len(s) >= 2 else s


def _hiduke(v):
    """納期・日付の編集 Ｚ９.Ｚ９.Ｚ９（ＹＹＭＭＤＤ）。0 は空欄。"""
    try:
        n = int(v or 0)
    except (TypeError, ValueError):
        return ''
    if not n:
        return ''
    s = '%08d' % n if n > 999999 else '%06d' % n
    s = s[-6:]
    return '%s.%s.%s' % (s[0:2], s[2:4], s[4:6])


def _sen(v):
    """金額は千円単位（帳票レイアウト「金額: 千円単位」）。"""
    try:
        return int(Decimal(str(v or 0)) / 1000)
    except Exception:
        return 0


def e20190kp(con, hizuke=None):
    """出図明細表を作る。hizuke を渡すとその実績完了日だけに絞る。

       戻り値 {'gyo': [行…], 'hikenai': {…}}
         行は {'kubun': '明細'|'製番計'|'職場計', …}
    """
    # ── 選択＋整列（仕様書のユニット定義どおり）
    sql = ("SELECT KANRYD, JSKOFC, SEIBAN, KOMOKU FROM %s "
           "WHERE JKKBN = ?" % db.Q('CKANJP'))
    hiki = ['2']
    if hizuke:
        sql += ' AND KANRYD = ?'
        hiki.append(int(hizuke))
    sql += ' ORDER BY KANRYD, JSKOFC, SEIBAN, KOMOKU'
    moto = db.q(con, sql, tuple(hiki))

    hikenai = {'組織': 0, '受注鑑': 0, '受注項目': 0}
    gyo = []
    ima_ba = ima_sei = ima_hi = None
    sei_kei = ba_kei = 0

    def shimeru(made_ba, made_sei, owari=False):
        """製番・職場の切れ目で計を出す。"""
        nonlocal sei_kei, ba_kei
        if made_sei and sei_kei is not None:
            gyo.append({'kubun': '製番計', 'kingaku': sei_kei})
            sei_kei = 0
        if made_ba:
            gyo.append({'kubun': '職場計', 'kingaku': ba_kei})
            ba_kei = 0

    for r in moto:
        hi, ba, sei, ko = r['KANRYD'], r['JSKOFC'], r['SEIBAN'], r['KOMOKU']
        if ima_hi is not None and (hi != ima_hi or ba != ima_ba):
            shimeru(True, True)
        elif ima_sei is not None and sei != ima_sei:
            shimeru(False, True)
        if hi != ima_hi:
            gyo.append({'kubun': '改頁', 'hiduke': hi})
        # ── 組織マスタ（実績職場 ＝ 部所2桁＋担当2桁）
        b = (ba or '').strip()
        so = db.q1(con, 'SELECT BSYNAM FROM %s WHERE BSYOCD=? AND TANCD=?'
                   % db.Q('ASOSMP'), (b[:2].ljust(2), b[2:4].ljust(2)))
        if so is None:
            hikenai['組織'] += 1
        # ── 受注ファイル鑑（件名）
        ju = db.q1(con, 'SELECT KENMEI FROM %s WHERE SEIBAN=?'
                   % db.Q('AJUGFP'), ((sei or '').ljust(6),))
        if ju is None:
            hikenai['受注鑑'] += 1
        # ── 受注ファイル項目（製品名・受注予定金額・納期）
        ko_r = db.q1(con,
                     'SELECT SEIMEI, JYOTEI, KANNOK, BOXNOK, CHNOKI, DCTNOK '
                     'FROM %s WHERE SEIBAN=? AND JYUKOU=?'
                     % db.Q('AJUKFP'), ((sei or '').ljust(6), ko))
        if ko_r is None:
            hikenai['受注項目'] += 1
            ko_r = {}
        nouki = [int(ko_r.get(x) or 0) for x in ('BOXNOK', 'CHNOKI', 'DCTNOK')]
        nouki = [x for x in nouki if x]
        kin = _sen(ko_r.get('JYOTEI'))
        gyo.append({
            'kubun': '明細',
            'hiduke': hi,
            'shokuba': (so or {}).get('BSYNAM', '') or '',
            'seiban': _seiban(sei),
            'kenmei': (ju or {}).get('KENMEI', '') or '',
            'komoku': int(ko or 0),
            'seimei': ko_r.get('SEIMEI', '') or '',
            'kingaku': kin,
            'kannoki': _hiduke(ko_r.get('KANNOK')),
            'unitnoki': _hiduke(min(nouki)) if nouki else '',
        })
        sei_kei += kin
        ba_kei += kin
        ima_hi, ima_ba, ima_sei = hi, ba, sei
    if ima_hi is not None:
        shimeru(True, True, owari=True)
    return {'gyo': gyo, 'hikenai': hikenai}


def e20190kp_moji(kekka):
    """帳票レイアウトの並びで文字にする（紙と見比べる用）。"""
    out = []
    for g in kekka['gyo']:
        if g['kubun'] == '改頁':
            s = '%d' % int(g['hiduke'] or 0)
            out.append('')
            out.append('%s月%s日分' % (s[4:6].lstrip('0'), s[6:8].lstrip('0')))
            out.append('%-12s %-8s %-30s %4s %-30s %9s %10s %10s'
                       % ('職場', '製番', '件名', '項目', '製品名',
                          '受注金額', '完成品納期', 'ユニット納期'))
        elif g['kubun'] == '明細':
            out.append('%-12s %-8s %-30s %4d %-30s %9s %10s %10s'
                       % (g['shokuba'], g['seiban'], g['kenmei'], g['komoku'],
                          g['seimei'], '{:,}'.format(g['kingaku']),
                          g['kannoki'], g['unitnoki']))
        else:
            out.append('%57s %9s' % ('【%s】' % g['kubun'],
                                     '{:,}'.format(g['kingaku'])))
    return '\n'.join(out)
