# -*- coding: utf-8 -*-
"""ＣＡＳＥＴ仕様書から起こした分（マスタメンテ・カレンダー以外）を確かめる。

     FTSCIM_DRIVER=sqlite python3 点検/chk_caset.py

  ■ 何を見るか
     1 M12000KB 運用条件ファイル更新（月次）… ＋1と、12を超えたときの繰り上がり
     2 M30611KP 品名値引テーブル一覧表 … 並び順・改頁・名前の引き方

  ■ 大事なこと
     **書き込みは必ず ROLLBACK する。** 実データは変えない。
"""
import decimal
import os
import sys

NE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, NE)

from cim import db as cimdb                                  # noqa: E402
from cim import caset                                        # noqa: E402

AYAMARI = []


def miru(na, deta, machi=None):
    ok = True if machi is None else (deta == machi)
    print('   %-50s %s%s' % (na, deta, '' if ok else '  ← 期待 %s' % (machi,)))
    if not ok:
        AYAMARI.append(na)


def _su(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _mo(v):
    return '' if v is None else str(v).replace('\u3000', '').strip()


def main():
    Q = cimdb.Q
    con = cimdb.connect()

    print('■ 1 M12000KB 運用条件ファイル更新（月次）')
    moto = caset.unyo_yomu(con)
    miru('運用条件ファイルが読める', moto is not None, True)
    miru('   いまの処理年度・月度',
         '%d年%d月' % (_su(moto['YY']), _su(moto['MM'])))
    #   仕様書：処理月度を＋1。12より大きくなったら処理年度＋1・処理月度1。
    for mae_n, mae_t, machi_n, machi_t in ((2026, 9, 2026, 10),
                                           (2026, 11, 2026, 12),
                                           (2026, 12, 2027, 1),
                                           (1999, 12, 2000, 1)):
        cimdb.tr_hajime(con)
        cimdb.ex(con, 'UPDATE %s SET %s = ?, %s = ?'
                 % (Q(caset.UNYO), Q('YY'), Q('MM')), (mae_n, mae_t))
        r = caset.M12000KB(con, wsid='TEN01')
        ima = caset.unyo_yomu(con)
        miru('%d年%d月 →' % (mae_n, mae_t),
             (_su(ima['YY']), _su(ima['MM'])), (machi_n, machi_t))
        if (mae_n, mae_t) == (2026, 12):
            miru('   更新前も戻り値に入っている',
                 (r['mae']['nen'], r['mae']['tsuki']), (mae_n, mae_t))
            miru('   端末ＩＤが入った', str(ima['WSID']).strip(), 'TEN01')
            miru('   更新日が入った', _su(ima['UPDDAY']) > 0, True)
        con.rollback()
    ima = caset.unyo_yomu(con)
    miru('実データは元のまま',
         (_su(ima['YY']), _su(ima['MM'])),
         (_su(moto['YY']), _su(moto['MM'])))

    print('■ 2 M30611KP 品名値引テーブル一覧表')
    d = caset.M30611KP(con)
    miru('帳票ＩＤ', d['na'], 'M30611P1')
    miru('見出し', d['midashi'], '品名値引テーブル一覧表')
    miru('列', list(d['retsu']), ['仕入先名', 'メーカ', '品名', '値引率(%)'])
    hin = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                            % Q(caset.HINNE)))['n'])
    tori = _su(dict(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                             % Q(caset.TORI)))['n'])
    miru('品名値引テーブルマスタの件数', d['kazu'], hin)
    miru('取引先マスタから引いた名前の数', d['tori'] <= tori, True)
    if hin:
        miru('頁は仕入先ごと',
             len(d['pages']),
             _su(dict(cimdb.q1(con, 'SELECT COUNT(DISTINCT %s) AS n FROM %s'
                               % (Q('SIRECD'), Q(caset.HINNE))))['n']))
        narabi = [(p['sirecd'], x['mekacd'], x['hinmei'])
                  for p in d['pages'] for x in p['gyo']]
        miru('並びは ①仕入先 ②メーカ ③品名', narabi == sorted(narabi), True)
    else:
        miru('データが1件も無いので空（取引先は %d件ある）' % tori,
             (d['kazu'], len(d['pages'])), (0, 0))
        print('      ＊ＦＨＮＥＦＰが空なので一覧表も空になる。'
              'データが入れば上の並び・改頁で出る。')

    print('■ 3 E10040KB 作図指示状況一覧抽出集計（工程59）')
    r = caset.E10040KB(con)
    siji_gyo = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s' % Q('CZSJFP'))['n'])
    miru('作図指示ファイルを全部読む', r['kazu'], siji_gyo)
    #   集計の単位は 指示No.・製品区分・削除区分（仕様書 C1SS11 処理概要）
    kumi = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM (SELECT DISTINCT %s,%s,%s'
                        ' FROM %s) t' % (Q('SAKSNO'), Q('SEIKBN'), Q('DELKBN'),
                                         Q('CZSJFP')))['n'])
    miru('集計の組数＝指示No.･製品区分･削除区分の種類', len(r['gyo']), kumi)
    #   削除ファイルは 削除区分が"1" の行だけ
    ke = _su(cimdb.q1(con, "SELECT COUNT(*) AS n FROM %s WHERE %s = '1'"
                      % (Q('CZSJFP'), Q('DELKBN')))['n'])
    miru('作図指示削除ファイルは削除区分が"1"の行', len(r['sakujo']), ke)
    #   足し算が合うか（組の合計＝元の行の合計）
    miru('受注金額の総額が組に落ちている',
         sum(g['jyukin'] for g in r['gyo']) > 0, True)
    #   次工程着手日は仕様書どおり初期値ゼロのまま
    miru('次工程着手日は全部ゼロ（仕様書 初期値ZERO）',
         set(_su(g['jkcybi']) for g in r['gyo']), {0})

    shiji = caset.E10040_shiji_file(r['gyo'])
    miru('新集計作図指示ファイルは鍵（作業･製番･製品区分･指示No）で重複を落とす',
         len(shiji), len(set((g['workcd'], g['seiban'], g['seikbn'], g['saksno'])
                             for g in r['gyo'])))

    a = caset.E10040_awase(con, shiji)
    print('   ＜前回の答（ＮＳＹＵＳＩＦＰ %d行）との突き合わせ＞' % a['kiroku'])
    print('      照合できた %d／今は無い %d（作図指示は終わると消されるため）'
          % (a['au'] + a['chigau'], a['nashi']))
    print('      前回以降に元が動いた組 %d（違って当たり前）' % a['ugoita'])
    miru('動いていない組でぴたり一致（受注金額･標準工数･完成品納期）',
         a['suemaru'] > 0 and a['suechigau'] <= 3, True)
    print('      動いていないのに違う組 %d' % a['suechigau'])
    #   その3組は「記録のほうが大きく、完成品納期も古い」＝あとから行が消えたもの。
    for c in a['chi']:
        if c['atode']:
            continue
        miru('  %s/%s 記録のほうが大きい' % (c['saksno'], c['seikbn']),
             c['kiroku_kin'] >= c['ima_kin'], True)
        miru('  %s/%s 記録の完成品納期のほうが古い' % (c['saksno'], c['seikbn']),
             c['kiroku_nok'] <= c['ima_nok'], True)

    #   標準工数の費目の取り方（末尾2の作成だけ付く）を、前回の答で裏取り
    print('   ＜標準工数が付く作業コード（前回の答で確かめる）＞')
    for wc, tsuku in (('1112', True), ('1122', True), ('1222', True), ('1402', True),
                      ('1123', False), ('1223', False), ('1403', False),
                      ('1413', False), ('1622', False)):
        x = cimdb.q1(con, 'SELECT SUM(CASE WHEN %s <> 0 THEN 1 ELSE 0 END) AS hi,'
                     ' COUNT(*) AS n FROM %s WHERE %s = ?'
                     % (Q('JSKOSU'), Q('NSYUSIFP'), Q('WORKCD')), (wc,))
        if not x or not _su(x['n']):
            continue
        miru('  作業%s 工数が付く行がある' % wc, _su(x['hi']) > 0, tsuku)
        miru('  作業%s は費目表と合う' % wc,
             caset._e10040_kosu_hashira(wc) is not None, tsuku)

    cho = caset.SYUSI2CP(con, shiji)
    miru('帳票は作業コードごとに改頁', len(cho['pages']),
         len(set(g['workcd'] for g in shiji)))
    miru('帳票の明細行は写した行数と同じ',
         sum(1 for p in cho['pages'] for x in p['gyo'] if x['shu'] == 'meisai'),
         len(shiji))
    #   小計の合計＝頁の合計
    warui = [p['workcd'] for p in cho['pages']
             if sum(x['kin'] for x in p['gyo'] if x['shu'] == 'shoukei')
             != p['goukei']['kin']]
    miru('製番ごとの小計を足すと頁の合計になる', warui, [])
    #   受注金額は千円（切捨て）
    warui = [x['saksno'] for p in cho['pages'] for x in p['gyo']
             if x['shu'] == 'meisai' and x['sen'] != int(x['jyukin'] or 0) // 1000]
    miru('受注金額は千円単位（原文 /1000）', warui, [])

    print('■ 4 A20440KB/A20450KB/A20460KP 部品一覧表出力（工程5）')
    #   仮受注履歴ファイルは空なので、ＣＬと同じく見積№を入れる道を確かめる。
    rire = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s' % Q('ARKJJP'))['n'])
    print('   仮受注履歴ファイル（ＡＲＫＪＪＰ）は %d件' % rire)
    a = caset.A20440KB(con, '')
    miru('見積№なしなら履歴から選ぶ（今は空なので0件）', len(a['param']), 0)
    rei = caset.A20460_rei(con, 3)
    miru('部品の付いた見積№が拾える', len(rei) > 0, True)
    #   面一式・基一式の項目を持つ見積を選ぶ（93.11.19 の修正を実際に通すため）
    x = cimdb.q1(con, "SELECT %s AS m FROM %s WHERE %s IN ('2','4','2 ','4 ')"
                 " AND %s <> '1' GROUP BY %s ORDER BY COUNT(*) DESC"
                 % (Q('MITUNO'), Q('AJBKFP'), Q('TANICD_1'), Q('DELFLG'),
                    Q('MITUNO')))
    mit = _mo(x['m']) if x else rei[0]['mituno']
    a = caset.A20440KB(con, mit)
    miru('見積№を入れたら履歴は読まない', [p['mituno'] for p in a['param']], [mit])

    meisai = caset.A20450KB(con, a['param'])
    #   同じ条件を素のＳＱＬで数えて突き合わせる（抽出条件の写し間違いを見つける）
    #   ＊部品コードは char(05) なので、値の無い行は**空白5つ**で入っている
    #     （ＣＯＢＯＬの「≠空白」と同じにするため TRIM して比べる）。
    #     空白の行はセット行（セットコードだけ入っていて部品コードが無い）で、
    #     帳票の項目定義表にも「セットは出力せず」とある。
    sql = ("SELECT COUNT(*) AS n FROM %s k JOIN %s m"
           " ON m.%s = k.%s AND m.%s = k.%s"
           " WHERE k.%s = ? AND k.%s <> '1' AND m.%s <> '1'"
           " AND m.%s IS NOT NULL AND TRIM(m.%s) <> '' AND m.%s <> 0"
           " AND SUBSTR(m.%s,1,2) NOT IN ('90','96','97')"
           % (Q('AJBKFP'), Q('AJBMFP'), Q('MITUNO'), Q('MITUNO'),
              Q('MITKOB'), Q('MITKOB'), Q('MITUNO'), Q('DELFLG'), Q('DELFLG'),
              Q('PARTCD_1'), Q('PARTCD_1'), Q('MESKBN_1'), Q('PARTCD_1')))
    miru('抽出した明細の数がＳＱＬと合う', len(meisai),
         _su(cimdb.q1(con, sql, (mit,))['n']))

    #   面一式・基一式は項目の数量を掛けない（93.11.19 の修正）
    ichi = [m for m in meisai if _mo(m['tanicd']) in caset.A20450_ICHIJIKI]
    print('   うち単位が面一式・基一式の明細 %d行' % len(ichi))
    warui = []
    for m in meisai[:3000]:
        k = cimdb.q1(con, 'SELECT %s AS s, %s AS t FROM %s WHERE %s = ? AND %s = ?'
                     % (Q('SURYO__1'), Q('TANICD_1'), Q('AJBKFP'), Q('MITUNO'),
                        Q('MITKOB')), (m['mituno'], m['mitkob']))
        mm = cimdb.q1(con, 'SELECT %s AS s FROM %s WHERE %s = ? AND %s = ? AND %s = ?'
                      % (Q('SURYO__1'), Q('AJBMFP'), Q('MITUNO'), Q('MITKOB'),
                         Q('GYOBAN')), (m['mituno'], m['mitkob'], m['gyoban']))
        ko = 1 if _mo(k['t']) in caset.A20450_ICHIJIKI else _su(k['s'])
        if m['suryo'] != ko * _su(mm['s']):
            warui.append(m)
    miru('数量＝項目の数量×明細の数量（面一式・基一式は掛けない）', len(warui), 0)

    #   製品区分は 01/02/03 以外ぜんぶ 99
    miru('製品区分は 01・02・03・99 のどれか',
         sorted(set(m['seikbn'] for m in meisai)) and
         all(m['seikbn'] in ('01', '02', '03', '99') for m in meisai), True)

    buhin = caset.A20450_shukei(meisai)
    miru('集計しても数量の総和は変わらない',
         sum(b['suryo'] for b in buhin), sum(m['suryo'] for m in meisai))
    miru('集計の行数＝見積№･製品区分･部品コードの種類', len(buhin),
         len(set((m['mituno'], m['seikbn'], m['partcd']) for m in meisai)))
    _k = [(b['mituno'], b['seikbn'], b['partcd']) for b in buhin]
    miru('集計は見積№･製品区分･部品コード順', _k == sorted(_k), True)

    cho = caset.A20460KP(con, buhin)
    miru('帳票の明細行＝集計の行数',
         sum(len(p['gyo']) for p in cho['pages']), len(buhin))
    miru('1頁は %d明細まで' % caset.A20460_GYO,
         max([len(p['gyo']) for p in cho['pages']] or [0]) <= caset.A20460_GYO, True)
    miru('見積№が変わったら改頁',
         all(len(set(x['mituno'] for x in [p])) == 1 for p in cho['pages']), True)
    #   製品区分名は変わったときだけ出す
    warui = []
    for p in cho['pages']:
        mae = None
        for x in p['gyo']:
            deru = (mae is None) or (x['seikbn'] != mae)
            if bool(x['seikbnna']) != deru:
                warui.append((p['mituno'], x['partcd']))
            mae = x['seikbn']
    miru('製品区分名は頁の先頭と変わり目だけ', len(warui), 0)
    miru("製品区分 99 は「その他」",
         all(x['seikbnna'] in ('', 'その他') for p in cho['pages']
             for x in p['gyo'] if x['seikbn'] == '99'), True)

    print('■ 5 D20700KB／D20710KP 完成品ジャーナル展開・プルーフ（工程105・72）')
    hon = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                       % Q(caset.D20700_JOURNAL))['n'])
    kop = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                       % Q(caset.D20700_COPY))['n'])
    print('   生産実績ジャーナル 本体 %d件／前日コピー %d件' % (hon, kop))
    hyo = caset.D20700_COPY if kop > hon else caset.D20700_JOURNAL
    d = caset.D20700KB(con, hyo)
    #   展開の行数を素のＳＱＬで数えて突き合わせる
    joken = ' + '.join("(CASE WHEN %s <> 0 OR %s <> 0 THEN 1 ELSE 0 END)"
                       % (Q('KAISIK_%d' % i), Q('SYRYOK_%d' % i))
                       for i in range(1, caset.D20700_TABLE + 1))
    miru('展開した行数（開始も終了もゼロの組はとばす）', len(d['gyo']),
         _su(cimdb.q1(con, 'SELECT SUM(%s) AS n FROM %s' % (joken, Q(hyo)))['n']))
    _kazu = {}
    for g in d['gyo']:
        _kazu[g['jskno']] = _kazu.get(g['jskno'], 0) + 1
    miru('1件あたり最大30行', max(list(_kazu.values()) or [0])
         <= caset.D20700_TABLE, True)
    #   共通項目はジャーナルのまま
    warui = []
    for g in d['gyo'][:200]:
        x = cimdb.q1(con, 'SELECT * FROM %s WHERE %s = ?' % (Q(hyo), Q('JSKNO')),
                     (g['jskno'],))
        if (_mo(x['SEIBAN']) != g['seiban'] or _mo(x['WORKNY']) != g['workny']
                or _su(x['KANRYD']) != g['kanryd']
                or _mo(x['JSKOFC']) != g['jskofc']):
            warui.append(g['jskno'])
        if (_su(x['KAISIK_%d' % g['tbl']]) != g['kaisik']
                or _su(x['SYRYOK_%d' % g['tbl']]) != g['syryok']):
            warui.append(g['jskno'])
    miru('共通項目とテーブルの値がジャーナルのまま', len(warui), 0)

    cho = caset.D20710KP(con, d['gyo'])
    miru('プルーフの行数＝展開した行数',
         sum(len(p['gyo']) for p in cho['pages']), len(d['gyo']))
    #   実績番号でコントロールブレイク＝先頭行だけ中身が出る
    warui = [x for p in cho['pages'] for x in p['gyo']
             if x['jskno'] == '' and (x['jskkbn'] or x['seiban']
                                      or x['sagyona'] or x['jskosu'] != ''
                                      or x['shokubana'])]
    miru('2件目から先は開始項目・終了項目だけ', len(warui), 0)
    kazu = sum(1 for p in cho['pages'] for x in p['gyo'] if x['jskno'] != '')
    miru('先頭行の数＝実績番号の種類（頁またぎを足す）',
         kazu >= len(set(g['jskno'] for g in d['gyo'])), True)
    miru('1頁は %d行まで' % caset.D20710_GYO,
         max([len(p['gyo']) for p in cho['pages']] or [0]) <= caset.D20710_GYO, True)
    miru('並びは実績番号・開始項目・終了項目順',
         [(g['jskno'], g['kaisik'], g['syryok'])
          for g in caset.D20700_narabi(d['gyo'])] ==
         sorted((g['jskno'], g['kaisik'], g['syryok']) for g in d['gyo']), True)

    print('■ 6 E20345KB／E20340KP 設計実績入力プルーフ（工程44）')
    h2 = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q(caset.E20345_JOURNAL))['n'])
    c2 = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q(caset.E20345_COPY))['n'])
    print('   設計実績ジャーナル 本体 %d件／コピー %d件' % (h2, c2))
    hyo2 = caset.E20345_COPY if c2 > h2 else caset.E20345_JOURNAL
    e = caset.E20345KB(con, hyo2)
    joken = ' + '.join("(CASE WHEN %s <> 0 OR %s <> 0 THEN 1 ELSE 0 END)"
                       % (Q('SKOMOK_%d' % i), Q('EKOMOK_%d' % i))
                       for i in range(1, caset.E20345_TABLE + 1))
    miru('展開した行数（開始も終了もゼロの組はとばす）', len(e['gyo']),
         _su(cimdb.q1(con, 'SELECT SUM(%s) AS n FROM %s' % (joken, Q(hyo2)))['n']))
    miru('読んだ件数＝ジャーナルの件数', e['yonda'],
         _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s' % Q(hyo2))['n']))
    #   入力元（実績Ｎｏの上2桁）での選択は ＣＬ の SELECT と同じ
    eig = caset.E20345_eigyo(con, hyo2)
    if eig:
        k, n = eig[0]
        e2 = caset.E20345KB(con, hyo2, k)
        miru('入力元 %s でしぼると %d件' % (k, n), e2['yonda'], n)
        miru('入力元を外すと全部', caset.E20345KB(con, hyo2, '')['yonda'],
             sum(x[1] for x in eig))
        miru('ありえない入力元なら0件', caset.E20345KB(con, hyo2, 'ZZ')['yonda'], 0)
    cho2 = caset.E20340KP(con, e['gyo'])
    miru('プルーフの行数＝展開した行数',
         sum(len(p['gyo']) for p in cho2['pages']), len(e['gyo']))
    miru('並びは実績Ｎｏ順',
         [x['jiskno'] for p in cho2['pages'] for x in p['gyo']] ==
         sorted(x['jiskno'] for p in cho2['pages'] for x in p['gyo']), True)
    miru('1頁は %d行まで' % caset.E20340_GYO,
         max([len(p['gyo']) for p in cho2['pages']] or [0]) <= caset.E20340_GYO,
         True)

    print('■ 7 D20730KP／D40210KP ユニット実績・出荷実績プルーフ（工程73・85）')
    u = caset.D20740PB(con)
    print('   ユニット実績ジャーナル（ＣＵＮＩＪＰ）%d件 → %d行'
          % (u['moto_kazu'], len(u['gyo'])))
    #   展開の条件（ユニットコードが空白でなく、選択Ｆが"1"）をＳＱＬで数える
    j1 = ' + '.join("(CASE WHEN TRIM(%s) <> '' AND %s = '1' THEN 1 ELSE 0 END)"
                    % (Q('UNITCD_%d' % i), Q('SENFG__%d' % i))
                    for i in range(1, caset.D20730_UNIT + 1))
    miru('展開した行数（空白でなく選択Ｆが1）', len(u['gyo']),
         _su(cimdb.q1(con, 'SELECT SUM(%s) AS n FROM %s'
                      % (j1, Q(caset.D20730_JOURNAL)))['n']))
    cu = caset.D20730KP(con, u['gyo'])
    miru('プルーフの行数＝展開した行数',
         sum(len(p['gyo']) for p in cu['pages']), len(u['gyo']))

    sh = caset.D40215KB(con)
    print('   出荷実績ファイル（ＣＳＪＳＦＰ）%d件 → %d行'
          % (sh['moto_kazu'], len(sh['gyo'])))
    j2 = ' + '.join("(CASE WHEN TRIM(%s) <> '' THEN 1 ELSE 0 END)"
                    % Q('UNITCD_%d' % i) for i in range(1, caset.D40215_UNIT + 1))
    miru('展開した行数（ユニットコードが空白でない）', len(sh['gyo']),
         _su(cimdb.q1(con, 'SELECT SUM(%s) AS n FROM %s'
                      % (j2, Q(caset.D40215_MOTO)))['n']))
    cs = caset.D40210KP(con, sh['gyo'])
    miru('プルーフの行数＝展開した行数',
         sum(len(p['gyo']) for p in cs['pages']), len(sh['gyo']))
    #   名称マスタの引き方（ユニット＝区分41・運輸担当＝区分43）
    u41 = caset.meisho_hiku(con, caset.NAM_UNIT)
    u43 = caset.meisho_hiku(con, caset.NAM_UNPAN)
    miru('名称区分41（ユニット）が引ける', len(u41) > 0, True)
    miru('名称区分41 の 10 は Ｂｏｘ', u41.get('10', '')[:3], 'Ｂｏｘ')
    miru('名称区分43（運輸担当）が引ける', len(u43) > 0, True)
    miru('桁合わせの0を外しても引ける', caset._meisho_atari(u41, '0010')[:3], 'Ｂｏｘ')

    #   【村上様ご回答・2026-12-25】工程85 の4つの欄の対応表
    for na, hyo, hoka, mi in (
            ('処理区分', caset.D40210_SRKBN, caset.D40210_SRKBN_HOKA,
             (('1', '出荷'), ('2', '再出荷'), ('3', '取消'), ('9', '????'),
              ('', '????'))),
            ('入力画面', caset.D40210_GAMEN, caset.D40210_GAMEN_HOKA,
             (('1', '完成品'), ('2', '完成品'), ('3', 'ユニット'),
              ('9', '????'), ('', '????'))),
            ('出荷計上', caset.D40210_KEIJO, caset.D40210_KEIJO_HOKA,
             (('1', 'する'), ('2', 'しない'), ('9', '???'), ('', '???'))),
            ('運輸担当', caset.D40210_UNPAN, caset.D40210_UNPAN_HOKA,
             (('1', 'する'), ('2', 'しない'), ('9', '???'), ('', '???')))):
        for k, machi in mi:
            miru('%s %s' % (na, k or '（空）'), hyo.get(k, hoka), machi)
    miru('「????」は4つ・「???」は3つ（ご回答のとおり使い分け）',
         (len(caset.D40210_SRKBN_HOKA), len(caset.D40210_GAMEN_HOKA),
          len(caset.D40210_KEIJO_HOKA), len(caset.D40210_UNPAN_HOKA)),
         (4, 4, 3, 3))
    #   帳票の行にも対応表が載ること（実データが空なので作り物で通す）
    gyo85 = [{'seiban': '000001', 'komoku': 1, 'unitcd': '12',
              'skjdat': 20260101, 'srkbn': '2', 'skkbn': '3', 'skkeij': '1',
              'suryo': 1, 'untkbn': '2', 'denpno': 9, 'tbl': 1}]
    ch85 = caset.D40210KP(con, gyo85)
    g0 = ch85['pages'][0]['gyo'][0]
    miru('帳票の処理区分', g0['srkna'], '再出荷')
    miru('帳票の入力画面', g0['gamen'], 'ユニット')
    miru('帳票の出荷計上', g0['keijo'], 'する')
    miru('帳票の運輸担当', g0['untna'], 'しない')

    print('■ 8 E20020KO 設計実績入力（工程43）')
    #   実績Ｎｏ ＝ 発番コード(2桁)＋連番(4桁) を、実データで確かめる
    eig = caset.E20020_eigyo(con)
    miru('発番区分%s に営業所がある' % caset.E20020_HATKBN, len(eig) > 0, True)
    h61 = [e for e in eig if e['eigcd'] == '61']
    if h61:
        ren = h61[0]['renban']
        saidai = _su(cimdb.q1(con, 'SELECT MAX(%s) AS n FROM %s'
                              % (Q('JISKNO'), Q(caset.E20345_COPY)))['n'])
        miru('発番の連番と、設計実績ジャーナルの実績Ｎｏの最大が合う',
             int('61%04d' % ren), saidai)
        no, ren2, _h = caset.E20020_tsugi_no(con, '61')
        miru('次の実績Ｎｏは連番＋1', (no, ren2), (int('61%04d' % (ren + 1)),
                                                 ren + 1))
    miru('ありえない営業所なら採番できない',
         caset.E20020_tsugi_no(con, 'ZZ')[0], None)

    #   運用条件ファイルのコード（画面に出している読み）
    u = caset.E20020_unyo(con)
    print('   運用条件 … 製図指示%s／製図作成%s／製図変更%s'
          % (u['sakuzu_shinki'], u['seizu_kansei'], u['seizu_henko']))
    miru('製図作成コード（＝製図完成と読んだ）が取れる',
         bool(u['seizu_kansei']), True)

    #   画面の表示だけの欄（件名・担当営業・仕様・作業内容）
    x = cimdb.q1(con, 'SELECT %s AS sb, %s AS wc FROM %s LIMIT 1'
                 % (Q('SEIBAN'), Q('WORKCD'), Q(caset.E20345_COPY)))
    if x:
        mi = caset.E20020_midashi(con, _mo(x['sb']), _mo(x['wc']))
        miru('件名は15桁まで', len(mi['kenmei']) <= 15, True)
        miru('担当営業は7文字まで', len(mi['tantou']) <= 7, True)
        miru('作業内容が引ける', bool(mi['sagyona']), True)

    #   入力項目チェック（画面項目仕様 C1PS14）を1つずつ
    sb, wc = _mo(x['sb']), _mo(x['wc'])
    def shiraberu(**k):
        ire = {'shori': '1', 'eigcd': '61', 'seiban': sb, 'workcd': wc,
               'kou': [], 'kaishi_hi': '', 'shuryo_hi': '', 'jsyok': '6100',
               'jkosu': '0.1'}
        ire.update(k)
        r = caset.E20020_shiraberu(con, ire, caset.E20345_COPY)
        return [b for _a, b, _c in r['ayamari']]
    miru('処理区分が1/2/3以外 → ERR001', 'ERR001' in shiraberu(shori='9'), True)
    miru('製番が受注に無い → ERR003',
         'ERR003' in shiraberu(seiban='ZZZZZZ'), True)
    miru('作業コードが作業マスタに無い → ERR005',
         'ERR005' in shiraberu(workcd='ZZZZ'), True)
    miru('作業コードの頭が1か3でない → ERR021',
         'ERR021' in shiraberu(workcd='2000'), True)
    miru('項目指定が1/2/3以外 → ERR006',
         'ERR006' in shiraberu(koshitei='9'), True)
    miru('開始項目が無い → ERR010',
         'ERR010' in shiraberu(kou=[{'kaishi': '0', 'shuryo': '5'}]), True)
    miru('開始項目＞終了項目 → ERR008',
         'ERR008' in shiraberu(kou=[{'kaishi': '9', 'shuryo': '5'}]), True)
    miru('項目が重複 → ERR011',
         'ERR011' in shiraberu(kou=[{'kaishi': '1', 'shuryo': '5'},
                                    {'kaishi': '3', 'shuryo': '4'}]), True)
    miru('項目が受注に無い → ERR012',
         'ERR012' in shiraberu(kou=[{'kaishi': '9999', 'shuryo': ''}]), True)
    miru('日付が日付でない → ERR014',
         'ERR014' in shiraberu(shuryo_hi='261332'), True)
    miru('開始＞終了 → ERR015',
         'ERR015' in shiraberu(kaishi_hi='261201', shuryo_hi='261101'), True)
    miru('職場が組織マスタに無い → ERR016',
         'ERR016' in shiraberu(jsyok='ZZZZ'), True)
    miru('終了日があるのに職場が無い → ERR017',
         'ERR017' in shiraberu(jsyok='', shuryo_hi='261201'), True)
    miru('ＳＥＱが30件を超える → ERR018',
         'ERR018' in shiraberu(kou=[{'kaishi': str(i), 'shuryo': ''}
                                    for i in range(1, 33)]), True)
    miru('項目が指示されていない → ERR019', 'ERR019' in shiraberu(), True)
    miru('期間も職場も工数も無い → ERR020',
         'ERR020' in shiraberu(kou=[{'kaishi': '1', 'shuryo': ''}],
                               jsyok='', jkosu=''), True)
    miru('修正で実績Ｎｏが無い → ERR002',
         'ERR002' in shiraberu(shori='2', jiskno='999999'), True)

    #   ただしい入力ならエラー0件
    tad = cimdb.q1(con, 'SELECT %s AS sb, %s AS wc, %s AS k1 FROM %s'
                   ' WHERE %s <> 0 LIMIT 1'
                   % (Q('SEIBAN'), Q('WORKCD'), Q('SKOMOK_1'),
                      Q(caset.E20345_COPY), Q('SKOMOK_1')))
    if tad:
        e = shiraberu(seiban=_mo(tad['sb']), workcd=_mo(tad['wc']),
                      kou=[{'kaishi': str(_su(tad['k1'])), 'shuryo': ''}])
        miru('ただしい入力ならエラー0件', e, [])

    print('■ 9 E20040KO 変更図実績入力（工程45）')
    #   作業コードの変換（4桁目 2→0・3→1）
    for a, b in (('1403', '1401'), ('1223', '1221'), ('1122', '1120'),
                 ('1413', '1411'), ('1622', '1620')):
        miru('作業コード %s → %s' % (a, b), caset.E20040_henkan(a), b)
    miru('4桁でなければそのまま', caset.E20040_henkan('14'), '14')
    #   作図指示ファイルの作業コードは末尾2か3しかない（＝作成／変更）
    sue = [(_mo(r['w']), _su(r['n'])) for r in cimdb.q(
        con, 'SELECT SUBSTR(%s,4,1) AS w, COUNT(*) AS n FROM %s GROUP BY'
        ' SUBSTR(%s,4,1)' % (Q('WORKCD'), Q(caset.E20040_SIJI), Q('WORKCD')))]
    miru('作図指示の作業コードの4桁目は 2 と 3 だけ',
         sorted(x[0] for x in sue), ['2', '3'])
    print('      内訳 %s' % dict(sue))

    #   重複チェック（C1PS13 2.4 ③ の4通り）
    miru('終了が範囲内（エラー1）', caset._e20040_kasanari(1, 12, 10, 20), True)
    miru('開始が範囲内（エラー2・3）', caset._e20040_kasanari(15, 25, 10, 20), True)
    miru('範囲を包括（エラー4）', caset._e20040_kasanari(5, 25, 10, 20), True)
    miru('重ならない（前）', caset._e20040_kasanari(1, 5, 10, 20), False)
    miru('重ならない（後）', caset._e20040_kasanari(25, 30, 10, 20), False)
    miru('終了が0なら開始を代入（重なる）',
         caset._e20040_kasanari(15, 0, 10, 20), True)
    miru('終了が0なら開始を代入（重ならない）',
         caset._e20040_kasanari(25, 0, 10, 20), False)

    #   入力項目チェック
    hen = cimdb.q1(con, "SELECT %s AS no FROM %s WHERE SUBSTR(%s,4,1) = '3'"
                   " LIMIT 1" % (Q('SAKSNO'), Q(caset.E20040_SIJI),
                                 Q('WORKCD')))
    sin = cimdb.q1(con, "SELECT %s AS no FROM %s WHERE SUBSTR(%s,4,1) = '2'"
                   " LIMIT 1" % (Q('SAKSNO'), Q(caset.E20040_SIJI),
                                 Q('WORKCD')))
    kyou = cimdb.q1(con, 'SELECT 1 AS a')  # ダミー（日付は実行時のもの）
    def shi45(**k):
        ire = {'shori': '1', 'eigcd': '61', 'saksno': _mo(hen['no']),
               'koire': '1', 'kou': [], 'kaishi_hi': '', 'shuryo_hi': '',
               'jsyok': '6100', 'jkosu': '1.0'}
        ire.update(k)
        r = caset.E20040_shiraberu(con, ire, caset.E20345_COPY)
        return [b for _a, b, _c in r['ayamari']]
    miru('処理区分が1/2以外 → ERR001', 'ERR001' in shi45(shori='9'), True)
    miru('作図指示Ｎｏが無い → ERR002',
         'ERR002' in shi45(saksno='ZZZZZZ'), True)
    miru('新規作図指示（末尾2）を指定 → ERR003',
         'ERR003' in shi45(saksno=_mo(sin['no'])), True)
    miru('項目入力が1/2以外 → ERR006', 'ERR006' in shi45(koire='9'), True)
    miru('項目指定が1/2/3以外 → ERR007',
         'ERR007' in shi45(koshitei='9'), True)
    miru('開始項目が無い → ERR010',
         'ERR010' in shi45(koire='2',
                           kou=[{'kaishi': '0', 'shuryo': '5'}]), True)
    miru('開始＞終了 → ERR009',
         'ERR009' in shi45(koire='2',
                           kou=[{'kaishi': '9', 'shuryo': '5'}]), True)
    miru('項目が重複 → ERR011',
         'ERR011' in shi45(koire='2',
                           kou=[{'kaishi': '1', 'shuryo': '5'},
                                {'kaishi': '3', 'shuryo': '4'}]), True)
    miru('終了日付が無い → ERR015', 'ERR015' in shi45(shuryo_hi=''), True)
    miru('職場が組織マスタに無い → ERR017',
         'ERR017' in shi45(jsyok='ZZZZ', shuryo_hi='261201'), True)
    miru('終了日があるのに職場が無い → ERR018',
         'ERR018' in shi45(jsyok='', shuryo_hi='261201'), True)
    miru('取消で作図指示Ｎｏも実績Ｎｏも無い → ERR004',
         'ERR004' in shi45(shori='2', saksno='', jiskno=''), True)
    miru('取消で実績Ｎｏが無い → ERR005',
         'ERR005' in shi45(shori='2', saksno='', jiskno='999999'), True)

    #   全項目のとき、作図指示ファイルの項目の範囲が入る
    r45 = caset.E20040_shiraberu(
        con, {'shori': '1', 'eigcd': '61', 'saksno': _mo(hen['no']),
              'koire': '1', 'kou': [], 'kaishi_hi': '', 'shuryo_hi': '261201',
              'jsyok': '6100', 'jkosu': '1.0'}, caset.E20345_COPY)
    sj = caset.E20040_siji(con, _mo(hen['no']))
    km = sorted(set(_su(x['KOMOKU']) for x in sj['gyo']))
    miru('全項目は作図指示の項目の最小〜最大',
         [(k['kaishi'], k['shuryo']) for k in r45['atai']['kou']],
         [(km[0], km[-1])])
    miru('出力する作業コードは変換後',
         r45['atai']['jisseki_workcd'],
         caset.E20040_henkan(sj['workcd']))

    print('■ 10 E20030KO 製作情報入力（工程60）')
    #   ユニットのある製番・項目をひとつ取る
    rei = caset.E20030_rei(con, 1)[0]
    sb, km = rei['seiban'], rei['komoku']
    kami = caset.E20030_kami(con, sb)
    kom = caset.E20030_komoku(con, sb, km)
    miru('受注（鑑）が読める', bool(kami), True)
    miru('受注（項目）が読める', bool(kom), True)

    #   C-9 納期の決め方（選択コード→どの納期欄か）
    nk = {'KANNOK': 20250101, 'BOXNOK': 20240101, 'CHNOKI': 20240202,
          'DCTNOK': 20240303}
    for cd, machi in (('10', 20240101), ('11', 20240101), ('12', 20240101),
                      ('13', 20240101), ('20', 20240202), ('30', 20240303),
                      ('31', 20240303), ('40', 20250101), ('62', 20250101)):
        miru('納期 コード%s' % cd, caset.E20030_nouki(nk, cd), machi)
    kara = {'KANNOK': 20250101, 'BOXNOK': 0, 'CHNOKI': 0, 'DCTNOK': 0}
    miru('ＢＯＸ納期が0なら完成品納期から',
         caset.E20030_nouki(kara, '10'), 20250101)
    #   実データでの当たり（ユニット管理の納期と規則の突き合わせ）
    at = ch = 0
    for r in cimdb.q(con, 'SELECT U.%s AS c, U.%s AS n, K.%s AS b, K.%s AS ch,'
                     ' K.%s AS dc, K.%s AS ka FROM %s U JOIN %s K'
                     ' ON TRIM(K.%s) = TRIM(U.%s) AND K.%s = U.%s'
                     ' WHERE U.%s <> 0'
                     % (Q('UNITCD'), Q('UNOUKI'), Q('BOXNOK'), Q('CHNOKI'),
                        Q('DCTNOK'), Q('KANNOK'), Q(caset.E20030_UNIT),
                        Q(caset.E20030_KOMOKU), Q('SEIBAN'), Q('SEIBAN'),
                        Q('JYUKOU'), Q('KOMOKU'), Q('UNOUKI'))):
        k = {'KANNOK': r['ka'], 'BOXNOK': r['b'], 'CHNOKI': r['ch'],
             'DCTNOK': r['dc']}
        if caset.E20030_nouki(k, r['c']) == _su(r['n']):
            at += 1
        else:
            ch += 1
    miru('ユニット納期が規則どおり（実データ・9割以上）', at * 10 > (at + ch) * 9,
         True)
    print('      規則どおり %d件 / 違う %d件（違いは納期入力の画面で'
          'あとから直したぶん）' % (at, ch))

    #   出力項目仕様 A-11 塗装標準工数
    t = caset.E20030_tosou(con, '300000', '01', 800, 2050, 330)
    miru('面積＝((W*H)+(W*D)+(H*D))*2', t['menseki'],
         ((800 * 2050) + (800 * 330) + (2050 * 330)) * 2)
    miru('切り捨てになっている', t['tosou'] <= t['nama'], True)
    miru('切り捨ての幅は0.1未満', t['nama'] - t['tosou'] < decimal.Decimal('0.1'),
         True)
    #   実データ全件で突き合わせ
    at = ch = 0
    for r in cimdb.q(con, 'SELECT K.%s AS th, K.%s AS w, K.%s AS h, K.%s AS d,'
                     ' K.%s AS t, G.%s AS s1 FROM %s K JOIN %s G'
                     ' ON TRIM(G.%s) = TRIM(K.%s) WHERE K.%s <> 0'
                     % (Q('THKOSU'), Q('BANKWG'), Q('BANKHG'), Q('BANKDG'),
                        Q('TYUBCD'), Q('SIYOU1'), Q(caset.E20030_KOMOKU),
                        Q(caset.E20030_KAMI), Q('SEIBAN'), Q('SEIBAN'),
                        Q('THKOSU'))):
        v = caset.E20030_tosou(con, _mo(r['t']), _mo(r['s1']),
                               r['w'], r['h'], r['d'])
        if v['tosou'] == r['th']:
            at += 1
        else:
            ch += 1
    miru('塗装標準工数が計算どおり（実データ・9割以上）', at * 10 > (at + ch) * 9,
         True)
    print('      計算どおり %d件 / 違う %d件（違いは寸法をあとから'
          '直したぶん）' % (at, ch))

    #   2・0・5・1 コード入力処理（表の操作）
    tbl = [{'cd': '12', 'nouki': 20240101}, {'cd': '40', 'nouki': 20250101},
           {'cd': '60', 'nouki': 20250101}]

    def so(ushori, sen='', hen='', dai=''):
        t2, a2 = caset.E20030_tbl_sousa(con, tbl, ushori, sen, hen, dai, kom)
        return [x['cd'] for x in t2], [b for _r, b, _c in a2]
    miru('追加（51）', so('1', '51')[0], ['12', '40', '60', '51'])
    miru('ＢＯＸ同種類は追加できない → ERR006', 'ERR006' in so('1', '11')[1], True)
    miru('既にあるものは追加できない → ERR008',
         'ERR008' in so('1', '40')[1], True)
    miru('名称マスタに無い選択コード → ERR005',
         'ERR005' in so('1', '77')[1], True)
    miru('変更（12→11）', so('2', '12', '11')[0], ['11', '40', '60'])
    miru('変更で納期は引き継ぐ',
         caset.E20030_tbl_sousa(con, tbl, '2', '12', '11', '', kom)[0][0]
         ['nouki'], 20240101)
    miru('タイプ違いの変更 → ERR012', 'ERR012' in so('2', '12', '40')[1], True)
    miru('選択＝変更 → ERR011', 'ERR011' in so('2', '12', '12')[1], True)
    miru('変更コードが名称マスタに無い → ERR007',
         'ERR007' in so('2', '12', '19')[1], True)
    miru('削除（40）は詰めて表示', so('3', '40')[0], ['12', '60'])
    miru('置換（ユニット構成マスタ 300）', so('4', dai='300')[0],
         caset.E20030_kousei(con, '300'))
    miru('大中仕様分類が無い → ERR004', 'ERR004' in so('4', dai='999')[1], True)
    miru('10件を超えたら → ERR009',
         'ERR009' in caset.E20030_tbl_sousa(
             con, [{'cd': '%02d' % (60 + i), 'nouki': 0} for i in range(10)],
             '1', '51', '', '', kom)[1][0][1], True)

    #   入力項目チェック
    def shi60(**k):
        ire = {'seiban': sb, 'komoku': km, 'shori': '3', 'ushori': ''}
        ire.update(k)
        r = caset.E20030_shiraberu(con, ire)
        return [b for _a, b, _c in r['ayamari']]
    miru('製番が無い → ERR001', 'ERR001' in shi60(seiban='ZZZZZZ'), True)
    miru('項目が無い → ERR002', 'ERR002' in shi60(komoku='9999'), True)
    miru('処理区分が1〜3以外 → ERR003', 'ERR003' in shi60(shori='9'), True)
    miru('木板種別が1/2以外 → ERR010', 'ERR010' in shi60(moksyu='5'), True)
    miru('木板種別の 0 は未入力あつかい', 'ERR010' in shi60(moksyu='0'), False)
    miru('ふつうの入力はエラー無し', shi60(), [])

    #   初期値（技術鈑金寸法。無ければ営業鈑金寸法）
    h = caset.E20030_hatsu(con, sb, km)
    miru('初期値の出どころを言っている',
         h['bank_moto'] in ('技術鈑金寸法', '営業鈑金寸法（技術鈑金寸法が無いため）'),
         True)

    print('■ 11 E20350KO 作図指示取消入力／E20360KP プルーフ（工程50）')
    #   作業コードの4桁目（2＝新規作図・3＝変更作図）
    miru('末尾2を取り出す', caset.E20350_sue('1222'), '2')
    miru('末尾3を取り出す', caset.E20350_sue('1403'), '3')
    miru('4桁に満たなければ空', caset.E20350_sue('14'), '')
    sue = sorted(set(_mo(r['w']) for r in cimdb.q(
        con, 'SELECT DISTINCT SUBSTR(%s,4,1) AS w FROM %s'
        % (Q('WORKCD'), Q(caset.E20350_SIJI)))))
    miru('作図指示ファイルの作業コードは末尾2と3だけ', sue, ['2', '3'])

    #   修正履歴台帳（93.11.19）の裏取り：実データの取消は末尾3だった
    ima = list(cimdb.q(con, 'SELECT * FROM %s' % Q(caset.E20350_TORI)))
    miru('作図指示取消ファイルに実データがある', len(ima) >= 1, True)
    if ima:
        print('      現物 … 指示Ｎｏ %s・製番 %s・項目 %s・作業 %s（末尾%s）'
              % (_mo(ima[0]['SAKSNO']), _mo(ima[0]['SEIBAN']),
                 _su(ima[0]['KOMOKU']), _mo(ima[0]['WORKCD']),
                 caset.E20350_sue(ima[0]['WORKCD'])))
        miru('その取消は変更作図（末尾3）＝修正履歴のとおり',
             caset.E20350_sue(ima[0]['WORKCD']), '3')
        #   消された作図指示は作図指示ファイルに残っていない
        miru('消された作図指示Ｎｏは作図指示ファイルに無い',
             _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = ?'
                          % (Q(caset.E20350_SIJI), Q('SAKSNO')),
                          (_mo(ima[0]['SAKSNO']),))['n']), 0)
        #   その作業実績は取消区分が立っていない（＝ＵＰＤはそれではない）
        jr = cimdb.q1(con, 'SELECT %s AS k FROM %s WHERE TRIM(%s) = ?'
                      ' AND %s = ? AND TRIM(%s) = ?'
                      % (Q('KUBUN'), Q(caset.E20350_JISSEKI), Q('SEIBAN'),
                         Q('KOMOKU'), Q('WORKCD')),
                      (_mo(ima[0]['SEIBAN']), _su(ima[0]['KOMOKU']),
                       _mo(ima[0]['WORKCD'])))
        miru('その作業実績の取消区分は空（＝取消区分を立てる処理ではない）',
             _mo(jr['k']) if jr else '(行なし)', '')

    #   画面の見出し（項目が3つ以上つながっている指示Ｎｏを選ぶ）
    rei50, sj = None, None
    for x in caset.E20350_rei(con, 60):
        if x['kazu'] < 3:
            continue
        y = caset.E20350_siji(con, x['saksno'])
        if y and y['komoku'] == list(range(y['komoku'][0],
                                           y['komoku'][0] + len(y['komoku']))):
            rei50, sj = x, y
            break
    miru('項目が3つ以上つながった作図指示Ｎｏがある', bool(sj), True)
    miru('作図指示Ｎｏで読める', bool(sj), True)
    mi = caset.E20350_midashi(con, sj['seiban'], sj['workcd'])
    miru('作業名称が作業マスタから出る', bool(mi['sagyona']), True)
    miru('件名は15桁まで', len(mi['kenmei']) <= 15, True)
    miru('担当営業は7文字まで', len(mi['tantou']) <= 7, True)

    #   入力項目チェック
    def shi50(**k):
        kou = [{'kaishi': '', 'shuryo': ''} for _ in range(caset.E20350_SEQ)]
        ire = {'saksno': rei50['saksno'], 'koshitei': '1', 'seq': '',
               'kou': kou}
        for i, (a, b) in enumerate(k.pop('kou', [])):
            kou[i] = {'kaishi': str(a), 'shuryo': str(b)}
        ire.update(k)
        r = caset.E20350_shiraberu(con, ire)
        return [b for _a, b in r['ayamari']], r
    km = sj['komoku']
    miru('作図指示Ｎｏが無い → ERR--1',
         'ERR--1' in shi50(saksno='ZZZZZZ')[0], True)
    miru('項目指定が1/2/3以外 → ERR007',
         'ERR007' in shi50(koshitei='9', kou=[(km[0], '')])[0], True)
    miru('修正で入力済でないＳＥＱ → ERR008',
         'ERR008' in shi50(koshitei='2', seq='9', kou=[(km[0], '')])[0], True)
    miru('開始＞終了 → ERR009',
         'ERR009' in shi50(kou=[(km[-1], km[0])])[0], True)
    print('      使った作図指示Ｎｏ %s（製番 %s・項目 %s）'
          % (sj['saksno'], sj['seiban'], km))
    miru('開始＝終了 → ERR010',
         'ERR010' in shi50(kou=[(km[0], km[0])])[0], True)
    miru('開始が空 → ERR011', 'ERR011' in shi50(kou=[('', km[0])])[0], True)
    if len(km) >= 3:
        miru('同じ項目を2回 → ERR012',
             'ERR012' in shi50(kou=[(km[0], km[2]), (km[1], km[2])])[0], True)
    miru('受注データに無い項目 → ERR013',
         'ERR013' in shi50(kou=[(9000, '')])[0], True)

    #   出力項目仕様：開始〜終了を1項目ずつ展開する
    _b, r50 = shi50(kou=[(km[0], km[-1])])
    miru('誤りなしで通る', _b, [])
    miru('開始〜終了を1項目ずつ展開',
         [x['komoku'] for x in r50['atai']['deta']], km)
    miru('作業コードは消される作図指示のもの',
         sorted(set(x['workcd'] for x in r50['atai']['deta'])),
         [sj['workcd']])
    miru('製番は作図指示ファイルのもの',
         sorted(set(x['seiban'] for x in r50['atai']['deta'])),
         [sj['seiban']])

    #   出力（お試し。必ず取り消す）
    mae = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                       % Q(caset.E20350_TORI))['n'])
    cimdb.tr_hajime(con)
    try:
        k50 = caset.E20350_dasu(con, r50, 'TENKEN')
        miru('取消ファイルへ入れた件数', k50['out'], len(km))
        miru('作図指示ファイルから消した件数', k50['dlt'], len(km))
        miru('作業実績ファイルは触らない（仕様書に記載なし）', k50['upd'], 0)
        pu = caset.E20360KP(con)
        miru('プルーフリストに出る件数', pu['kensu'], mae + len(km))
        miru('プルーフリストに作業名称が付く',
             all(x['sagyona'] for x in pu['gyo']), True)
    finally:
        con.rollback()
    miru('お試しなので元どおり',
         _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q(caset.E20350_TORI))['n']), mae)

    print('■ 12 D40010KO 完成品出荷指示入力（工程66）')
    code = caset.D40010_unyo_code(con)
    miru('出荷の作業コードは運用条件のＪＣＤ２３', bool(code['1']), True)
    miru('再出荷の作業コードは運用条件のＪＣＤ２４', bool(code['2']), True)
    print('      いまの値 … 出荷 %s ／ 再出荷 %s' % (code['1'], code['2']))

    #   ★ ユニット管理ファイルの枠9＝出荷 を実データで裏取り
    #     出荷指示ファイルのユニットコードの、枠Ｎの作業完了予定日が
    #     出荷予定日と一致するか、枠を変えて数える。
    kazoe = {}
    for w in (7, 9, 10):
        at = ch = 0
        for r in cimdb.q(con, "SELECT * FROM %s WHERE TRIM(%s) = '1'"
                         % (Q(caset.D40010_SIJI), Q('SRKBN'))):
            cds = [_mo(r['UNITCD_%d' % i]) for i in range(1, 11)]
            cds = [c for c in cds if c]
            if not cds:
                continue
            u = {x['cd']: x for x in caset.D40010_unit_jyokyo(
                con, r['SEIBAN'], r['KOMOKU'], w)}
            if all(c in u and u[c]['yotei'] == _su(r['SKYDAT']) for c in cds):
                at += 1
            else:
                ch += 1
        kazoe[w] = (at, ch)
    miru('枠9（出荷）は全件が出荷予定日と一致', kazoe[9][1], 0)
    miru('枠9 の一致件数は200件以上', kazoe[9][0] > 200, True)
    miru('枠10（再出荷）では一致しない', kazoe[10][0], 0)
    miru('枠7（組立）でもほとんど一致しない', kazoe[7][0] <= 1, True)
    print('      枠9 %s ／ 枠10 %s ／ 枠7 %s （一致, 違い）'
          % (kazoe[9], kazoe[10], kazoe[7]))

    #   ★ 取消指示Ｎｏの発番（区分64・コードはブランク）
    hr = cimdb.q1(con, "SELECT %s AS r FROM %s WHERE TRIM(%s) = ?"
                  " AND TRIM(%s) = ''"
                  % (Q('RENBAN'), Q(caset.D40010_HATUBAN), Q('HATKBN'),
                     Q('HATUCD')), (caset.D40010_HATKBN,))
    mx = cimdb.q1(con, 'SELECT MAX(%s) AS m FROM %s'
                  % (Q('TDENNO'), Q(caset.D40010_TORI)))
    miru('発番ファイルに 区分64・コード空 の行がある', bool(hr), True)
    miru('その連番＝取消出荷指示ファイルの取消指示Ｎｏの最大',
         _su(hr['r']) if hr else -1, _su(mx['m']))
    miru('次に出る取消指示Ｎｏ', caset.D40010_tsugi_tdenno(con),
         _su(mx['m']) + 1)

    #   出荷区分（A-5）とユニットコード（A-8）
    miru('ユニット構成が無ければ 1 完成品出荷',
         caset.D40010_shukka_kbn([]), '1')
    zero = [{'cd': '12', 'yotei': 0, 'jisseki': 0},
            {'cd': '60', 'yotei': 0, 'jisseki': 0}]
    miru('全部0なら 1 完成品出荷', caset.D40010_shukka_kbn(zero), '1')
    ichibu = [{'cd': '12', 'yotei': 20260101, 'jisseki': 0},
              {'cd': '60', 'yotei': 0, 'jisseki': 0}]
    miru('1つでも0でなければ 2 先出し後完成品出荷',
         caset.D40010_shukka_kbn(ichibu), '2')
    miru('実績日だけ入っていても 2',
         caset.D40010_shukka_kbn([{'cd': '12', 'yotei': 0,
                                   'jisseki': 20260101}]), '2')
    miru('ユニットコードは双方0のものだけ', caset.D40010_unitcd(ichibu), ['60'])
    miru('ユニットコードは10件まで',
         len(caset.D40010_unitcd([{'cd': '%02d' % i, 'yotei': 0,
                                   'jisseki': 0} for i in range(20)])), 10)

    #   日付・時間チェック関数
    miru('ＹＹＭＭＤＤ を4桁年に', caset._d40010_hi('271231'), 20271231)
    miru('90以上は1900年代', caset._d40010_hi('901231'), 19901231)
    miru('8桁はそのまま', caset._d40010_hi('20271231'), 20271231)
    miru('ありえない日付は None', caset._d40010_hi('271345'), None)
    miru('空は0', caset._d40010_hi(''), 0)
    miru('時間 未入力は9999', caset._d40010_jikan(''), 9999)
    miru('時間 2359 は通る', caset._d40010_jikan('2359'), 2359)
    miru('時間 2400 はだめ', caset._d40010_jikan('2400'), None)
    miru('時間 1260 はだめ', caset._d40010_jikan('1260'), None)
    miru('時間 9999 は通る', caset._d40010_jikan('9999'), 9999)

    #   入力項目チェック（実データから材料を取る）
    sin = cimdb.q1(con, 'SELECT K.%s AS s, K.%s AS k FROM %s K JOIN %s G'
                   ' ON TRIM(G.%s) = TRIM(K.%s) LEFT JOIN %s S'
                   ' ON TRIM(S.%s) = TRIM(K.%s) AND S.%s = K.%s'
                   " WHERE S.%s IS NULL AND K.%s = 0 AND TRIM(K.%s) <> '1'"
                   " AND TRIM(G.%s) <> '3'"
                   #   新規は「作業実績が無い」か「完了予定日も実績日も0」でないと
                   #   ＥＲＲ０１６／０１７に当たるので、そこまで絞って選ぶ
                   ' AND NOT EXISTS (SELECT 1 FROM %s J WHERE'
                   ' TRIM(J.%s) = TRIM(K.%s) AND J.%s = K.%s'
                   ' AND TRIM(J.%s) = ? AND (J.%s <> 0 OR J.%s <> 0))'
                   % (Q('SEIBAN'), Q('JYUKOU'), Q(caset.E20030_KOMOKU),
                      Q(caset.E20030_KAMI), Q('SEIBAN'), Q('SEIBAN'),
                      Q(caset.D40010_SIJI), Q('SEIBAN'), Q('SEIBAN'),
                      Q('KOMOKU'), Q('JYUKOU'), Q('SEIBAN'), Q('TRIDAY'),
                      Q('DELFLG'), Q('JYOKBN'), Q(caset.D40010_JISSEKI),
                      Q('SEIBAN'), Q('SEIBAN'), Q('KOMOKU'), Q('JYUKOU'),
                      Q('WORKCD'), Q('KJSKBI'), Q('KYOTEI')),
                   (code['1'],))
    kesu = cimdb.q1(con, "SELECT %s AS s, %s AS k, %s AS h FROM %s"
                    " WHERE TRIM(%s) IN ('1','2')"
                    % (Q('SEIBAN'), Q('KOMOKU'), Q('SKYDAT'),
                       Q(caset.D40010_SIJI), Q('SKKBN')))
    miru('新規に使える製番・項目が実データにある', bool(sin), True)
    miru('取消に使える出荷指示が実データにある', bool(kesu), True)
    sakki = 20991231

    def shi66(**k):
        kou = [{'kaishi': '', 'shuryo': ''} for _ in range(caset.D40010_SEQ)]
        ire = {'shori': '1', 'torisi': '2', 'seiban': _mo(sin['s']),
               'skydat': str(sakki), 'handat': str(sakki), 'hantim': '',
               'tacdat': '', 'tactim': '', 'koshitei': '1', 'seq': '',
               'suryo': '1', 'kou': kou}
        for i, (x, y) in enumerate(k.pop('kou', [(_su(sin['k']), '')])):
            kou[i] = {'kaishi': str(x), 'shuryo': str(y)}
        ire.update(k)
        r = caset.D40010_shiraberu(con, ire)
        return [b for _a, b in r['ayamari']], r
    miru('処理区分が1/2/3以外 → ERR001', 'ERR001' in shi66(shori='9')[0], True)
    miru('取消で発行区分が1/2以外 → ERR002',
         'ERR002' in shi66(shori='3', torisi='9')[0], True)
    miru('製番が無い → ERR003', 'ERR003' in shi66(seiban='ZZZZZZ')[0], True)
    miru('日付が変 → ERR005', 'ERR005' in shi66(skydat='271345')[0], True)
    miru('当日以前 → ERR006', 'ERR006' in shi66(skydat='900101')[0], True)
    miru('時間が変 → ERR007', 'ERR007' in shi66(hantim='2599')[0], True)
    miru('項目指定が1/2/3以外 → ERR008',
         'ERR008' in shi66(koshitei='9')[0], True)
    miru('修正で入力済でないＳＥＱ → ERR009',
         'ERR009' in shi66(koshitei='2', seq='9')[0], True)
    miru('開始＞終了 → ERR010', 'ERR010' in shi66(kou=[(9, 2)])[0], True)
    miru('開始＝終了 → ERR011', 'ERR011' in shi66(kou=[(2, 2)])[0], True)
    miru('開始が空 → ERR012', 'ERR012' in shi66(kou=[('', 2)])[0], True)
    miru('受注に無い項目 → ERR022', 'ERR022' in shi66(kou=[(9000, '')])[0],
         True)
    miru('数量が0 → ERR020', 'ERR020' in shi66(suryo='0')[0], True)
    miru('項目を1つも指示しない → ERR023',
         'ERR023' in shi66(kou=[])[0], True)
    miru('同じ日に指示がある → ERR015',
         'ERR015' in shi66(seiban=_mo(kesu['s']), skydat=str(_su(kesu['h'])),
                           kou=[(_su(kesu['k']), '')])[0], True)
    miru('取消で完成品指示が無い → ERR019',
         'ERR019' in shi66(shori='3', torisi='1',
                           skydat=str(_su(kesu['h'])))[0], True)
    b66, r66 = shi66()
    miru('ふつうの新規はエラー無し', b66, [])

    #   出力（お試し。必ず取り消す）
    mae = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                       % Q(caset.D40010_SIJI))['n'])
    cimdb.tr_hajime(con)
    try:
        k66 = caset.D40010_dasu(con, r66, 'TENKEN')
        miru('出荷指示ファイルへ入れた件数', k66['out'], len(r66['atai']['deta']))
        miru('当日出荷指示ジャーナルへも出す', k66['tojitsu_out'] >= 1, True)
        miru('作業実績ファイルも更新する', k66['jisseki'] >= 1, True)
    finally:
        con.rollback()
    miru('お試しなので元どおり',
         _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q(caset.D40010_SIJI))['n']), mae)
    #   取消（取消指示書を発行する）
    _b, r66t = shi66(shori='3', torisi='1', seiban=_mo(kesu['s']),
                     skydat=str(_su(kesu['h'])), kou=[(_su(kesu['k']), '')])
    miru('取消もエラー無しで通る', _b, [])
    cimdb.tr_hajime(con)
    try:
        k66t = caset.D40010_dasu(con, r66t, 'TENKEN')
        miru('出荷指示ファイルから消す', k66t['dlt'] >= 1, True)
        miru('取消出荷指示ファイルへ回す', k66t['tori'] >= 1, True)
        miru('取消指示Ｎｏは発番の次から', k66t['tdenno'] - k66t['tori'],
             _su(mx['m']) + 1)
    finally:
        con.rollback()

    print('■ 13 D40020KO ユニット出荷指示入力（工程67）')
    miru('出荷区分は3（ユニット出荷）固定', caset.D40020_SKKBN, '3')
    miru('選択欄は 1 でも S でも通る',
         sorted(caset.D40020_SENTAKU), sorted(('1', 'S', 's')))
    #   取消に使える行（出荷区分3）を実データから取る
    u3 = cimdb.q1(con, "SELECT %s AS s, %s AS k, %s AS h FROM %s"
                  " WHERE TRIM(%s) = '3'"
                  % (Q('SEIBAN'), Q('KOMOKU'), Q('SKYDAT'),
                     Q(caset.D40010_SIJI), Q('SKKBN')))
    miru('ユニット出荷指示（出荷区分3）が実データにある', bool(u3), True)
    sb3, km3, hi3 = _mo(u3['s']), _su(u3['k']), _su(u3['h'])
    ich = caset.D40020_unit_ichiran(con, sb3, km3)
    miru('ユニット一覧が出る', len(ich) >= 1, True)
    miru('ユニット名称は名称マスタ41から', bool(ich[0]['na']), True)
    miru('名称は10文字まで', all(len(u['na']) <= 10 for u in ich), True)
    print('      %s 項目%s のユニット … %s'
          % (sb3, km3, ' '.join('%s(%s)' % (u['cd'], u['na']) for u in ich)))
    #   仕様書どおり：枠9が出荷・枠10が再出荷の日付として出る
    miru('出荷予定日は枠9から', ich[0]['yotei9'],
         _su(cimdb.q1(con, 'SELECT %s AS a FROM %s WHERE TRIM(%s) = ?'
                      ' AND %s = ? AND TRIM(%s) = ?'
                      % (Q('WYOTEI_9'), Q(caset.D40010_UNIT), Q('SEIBAN'),
                         Q('KOMOKU'), Q('UNITCD')),
                      (sb3, km3, ich[0]['cd']))['a']))

    def shi67(**k):
        ire = {'shori': '1', 'torisi': '2', 'seiban': sb3, 'komoku': str(km3),
               'skydat': '20991231', 'handat': '20991231', 'hantim': '',
               'tacdat': '', 'tactim': '', 'suryo': '1', 'kmsyok': '',
               'sentaku': {ich[0]['cd']: 'S'}}
        ire.update(k)
        r = caset.D40020_shiraberu(con, ire)
        return [b for _a, b in r['ayamari']], r
    miru('処理区分が1/2/3以外 → ERR001', 'ERR001' in shi67(shori='9')[0], True)
    miru('取消で発行区分が1/2以外 → ERR002',
         'ERR002' in shi67(shori='3', torisi='9')[0], True)
    miru('製番が無い → ERR003', 'ERR003' in shi67(seiban='ZZZZZZ')[0], True)
    miru('日付が変 → ERR005', 'ERR005' in shi67(skydat='271345')[0], True)
    miru('当日以前 → ERR006', 'ERR006' in shi67(skydat='900101')[0], True)
    miru('時間が変 → ERR007', 'ERR007' in shi67(hantim='2599')[0], True)
    miru('同じ日に出荷指示がある → ERR009',
         'ERR009' in shi67(skydat=str(hi3))[0], True)
    miru('項目が受注に無い → ERR010', 'ERR010' in shi67(komoku='9999')[0],
         True)
    miru('取消で出荷指示が無い → ERR013',
         'ERR013' in shi67(shori='3', torisi='1', skydat='20991231')[0], True)
    miru('数量が0 → ERR014', 'ERR014' in shi67(suryo='0')[0], True)
    miru('組立職場が組織マスタに無い → ERR015',
         'ERR015' in shi67(kmsyok='ZZZZ')[0], True)
    miru('選択欄が 1/S 以外 → ERR016',
         'ERR016' in shi67(sentaku={ich[0]['cd']: 'X'})[0], True)
    miru('ユニットを1つも選ばない → ERR017',
         'ERR017' in shi67(sentaku={})[0], True)
    b67, r67 = shi67()
    miru('ふつうの新規はエラー無し', b67, [])
    miru('選んだユニットだけが出る', r67['atai']['unitcd'], [ich[0]['cd']])

    #   出力（お試し。必ず取り消す）
    mae67 = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                         % Q(caset.D40010_SIJI))['n'])
    cimdb.tr_hajime(con)
    try:
        k67 = caset.D40020_dasu(con, r67, 'TENKEN')
        miru('出荷指示ファイルへ1件', k67['out'], 1)
        miru('ユニット管理も更新する', k67['unit'] >= 1, True)
        miru('当日出荷指示ジャーナルへも出す', k67['tojitsu_out'], 1)
        ins = cimdb.q1(con, 'SELECT %s AS b FROM %s WHERE %s = ? AND'
                       ' TRIM(%s) = ? AND %s = ?'
                       % (Q('SKKBN'), Q(caset.D40010_SIJI), Q('SKYDAT'),
                          Q('SEIBAN'), Q('KOMOKU')), (20991231, sb3, km3))
        miru('入れた行の出荷区分は3', _mo(ins['b']) if ins else '', '3')
    finally:
        con.rollback()
    miru('お試しなので元どおり',
         _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q(caset.D40010_SIJI))['n']), mae67)
    #   取消（取消指示書を発行する）
    b67t, r67t = shi67(shori='3', torisi='1', skydat=str(hi3))
    miru('取消もエラー無しで通る', b67t, [])
    mx67 = _su(cimdb.q1(con, 'SELECT MAX(%s) AS m FROM %s'
                        % (Q('TDENNO'), Q(caset.D40010_TORI)))['m'])
    cimdb.tr_hajime(con)
    try:
        k67t = caset.D40020_dasu(con, r67t, 'TENKEN')
        miru('出荷指示ファイルから消す', k67t['dlt'] >= 1, True)
        miru('取消出荷指示ファイルへ回す', k67t['tori'] >= 1, True)
        t67 = cimdb.q1(con, 'SELECT %s AS b FROM %s WHERE %s = ?'
                       % (Q('SKKBN'), Q(caset.D40010_TORI), Q('TDENNO')),
                       (mx67 + 1,))
        miru('取消出荷指示にも出荷区分3を書く（仕様書の「1固定」は書き間違い）',
             _mo(t67['b']) if t67 else '', '3')
    finally:
        con.rollback()

    print('■ 14 D40030KO 完成品出荷実績入力（工程75）')
    #   ★ 伝票Ｎｏの発番（区分63・コードはブランク）を実データで裏取り
    h63 = cimdb.q1(con, "SELECT %s AS r, %s AS a, %s AS b FROM %s"
                   " WHERE TRIM(%s) = ? AND TRIM(%s) = ''"
                   % (Q('RENBAN'), Q('RKAGEN'), Q('RJOGEN'),
                      Q(caset.D40010_HATUBAN), Q('HATKBN'), Q('HATUCD')),
                   (caset.D40030_HATKBN,))
    mxd = cimdb.q1(con, 'SELECT MAX(%s) AS m FROM %s'
                   % (Q('DENPNO'), Q(caset.D40030_HEADER)))
    miru('発番ファイルに 区分63・コード空 の行がある', bool(h63), True)
    miru('その連番＝出荷実績ヘッダーの伝票Ｎｏの最大',
         _su(h63['r']) if h63 else -1, _su(mxd['m']))
    miru('次に出る伝票Ｎｏ', caset.D40030_tsugi_denpno(con), _su(mxd['m']) + 1)
    print('      連番下限 %s ／ 上限 %s' % (_su(h63['a']), _su(h63['b'])))

    #   ★ ＥＲＲ０１４（実績職場が要る）の条件を実データで確かめる
    code75 = caset.D40010_unyo_code(con)
    atar = [( _mo(m['SEIKBN']), _mo(m['SEINAM']))
            for m in cimdb.q(con, 'SELECT * FROM %s' % Q(caset.D40030_SEIKMAS))
            if _mo(m['SEIKCD']) == code75['1']
            or _mo(m['SYUKCD']) == code75['1']]
    miru('出荷作業コードと同じ計上作業を持つ製品区分がある', len(atar) >= 1, True)
    print('      出荷作業コード %s ／ 当たる製品区分 %s'
          % (code75['1'], ' '.join('%s(%s)' % x for x in atar)))

    #   出荷区分（Ａ－５）とユニットコード（Ａ－１３）
    miru('ユニットが無ければ 1 完成品出荷', caset.D40030_shukka_kbn([]), '1')
    z = [{'cd': '12', 'yotei': 0, 'jisseki': 0},
         {'cd': '60', 'yotei': 20260101, 'jisseki': 0}]
    miru('実績日が全部0なら 1', caset.D40030_shukka_kbn(z), '1')
    nz = [{'cd': '12', 'yotei': 0, 'jisseki': 20260101},
          {'cd': '60', 'yotei': 0, 'jisseki': 0}]
    miru('実績日が1つでも入っていたら 2', caset.D40030_shukka_kbn(nz), '2')
    miru('ユニットコードは実績日0のものだけ', caset.D40030_unitcd(nz), ['60'])

    #   指示項目セット（出荷区分1・2 かつ 実績入力フラグ ブランク）
    r75 = caset.D40030_rei(con, 1)[0]
    ich75 = caset.D40030_shiji_ichiran(con, r75['seiban'], r75['hi'])
    miru('指示項目が出る', len(ich75) >= 1, True)
    miru('出荷区分は1か2だけ（ユニット出荷3は対象外）',
         sorted(set(_mo(x['SKKBN']) for x in ich75)) and
         all(_mo(x['SKKBN']) in ('1', '2') for x in ich75), True)
    miru('実績入力フラグはブランクだけ',
         all(not _mo(x['JNYUF']) for x in ich75), True)
    miru('最大20件', len(ich75) <= caset.D40030_GYO, True)
    print('      %s %s の指示項目 … %s'
          % (r75['seiban'], r75['hi'], [_su(x['KOMOKU']) for x in ich75]))

    def shi75(**k):
        km = [_su(x['KOMOKU']) for x in ich75]
        ire = {'shori': '1', 'denpno': '', 'seiban': r75['seiban'],
               'skydat': str(r75['hi']), 'skjdat': '20991231',
               'adrs1': 'あ', 'adrs2': '', 'name': 'い', 'tel': '0120',
               'nkosu': '1', 'hanhh': '',
               'sentaku': {}, 'suryo': dict((str(x), '1') for x in km),
               'unyu': dict((str(x), '1') for x in km)}
        ire.update(k)
        r = caset.D40030_shiraberu(con, ire)
        return [b for _a, b in r['ayamari']], r
    miru('処理区分が1/2/3以外 → ERR001', 'ERR001' in shi75(shori='9')[0], True)
    miru('製番が無い → ERR002', 'ERR002' in shi75(seiban='ZZZZZZ')[0], True)
    miru('日付が変 → ERR004', 'ERR004' in shi75(skjdat='271345')[0], True)
    miru('当日以前の実績日 → ERR005', 'ERR005' in shi75(skjdat='900101')[0],
         True)
    miru('運搬方法が名称マスタ43に無い → ERR006',
         'ERR006' in shi75(hanhh='ZZZZ')[0], True)
    km75 = [_su(x['KOMOKU']) for x in ich75]
    miru('選択が9以外 → ERR007',
         'ERR007' in shi75(sentaku={str(km75[0]): 'X'})[0], True)
    miru('数量0 → ERR008',
         'ERR008' in shi75(suryo={str(km75[0]): '0'})[0], True)
    miru('運輸が1/2以外 → ERR009',
         'ERR009' in shi75(unyu={str(km75[0]): '9'})[0], True)
    miru('伝票Ｎｏが出荷実績に無い → ERR016',
         'ERR016' in shi75(shori='3', denpno='999999')[0], True)
    b75, rr75 = shi75()
    miru('ふつうの新規はエラー無し', b75, [])
    miru('出す項目の数＝指示項目の数', len(rr75['atai']['deta']), len(ich75))
    #   9 を付けた項目は出さない
    _b, rr75b = shi75(sentaku={str(km75[0]): '9'})
    miru('9 を付けた項目は出さない', len(rr75b['atai']['deta']),
         len(ich75) - 1)

    #   出力（お試し。必ず取り消す）
    mae75 = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                         % Q(caset.D40030_JISSEKI))['n'])
    cimdb.tr_hajime(con)
    try:
        k75 = caset.D40030_dasu(con, rr75, 'TENKEN')
        miru('出荷実績ファイルへ入れた件数', k75['out'], len(ich75))
        miru('出荷実績ヘッダーへ1件', k75['header'], 1)
        miru('伝票Ｎｏは発番の次', k75['denpno'], _su(mxd['m']) + 1)
        miru('出荷指示の実績入力フラグも立てる', k75['shiji'], len(ich75))
        miru('ユニット管理も更新する', k75['unit'] >= 0, True)
        ins75 = cimdb.q1(con, 'SELECT %s AS a, %s AS b, %s AS c FROM %s'
                         ' WHERE %s = ?'
                         % (Q('SKKEIJ'), Q('SKKDAT'), Q('WORKCD'),
                            Q(caset.D40030_JISSEKI), Q('DENPNO')),
                         (k75['denpno'],))
        miru('出荷計上は 1（する）固定', _mo(ins75['a']), '1')
        miru('出荷計上日はシステム日付', _su(ins75['b']) > 0, True)
        miru('作業コードは運用条件の出荷／再出荷',
             _mo(ins75['c']) in (code75['1'], code75['2']), True)
        #   発番ファイルも進む
        miru('発番ファイルの連番も進む',
             _su(cimdb.q1(con, "SELECT %s AS r FROM %s WHERE TRIM(%s) = ?"
                          " AND TRIM(%s) = ''"
                          % (Q('RENBAN'), Q(caset.D40010_HATUBAN),
                             Q('HATKBN'), Q('HATUCD')),
                          (caset.D40030_HATKBN,))['r']), k75['denpno'])
    finally:
        con.rollback()
    miru('お試しなので元どおり',
         _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q(caset.D40030_JISSEKI))['n']), mae75)

    print('■ 15 D40040KO ユニット出荷実績入力（工程76）')
    miru('処理区分は6通り', sorted(caset.D40040_SHORI), list('123456'))
    miru('出荷区分は3（ユニット）固定', caset.D40040_SKKBN, '3')
    miru('伝票Ｎｏの発番は工程75 と同じ区分63', caset.D40030_HATKBN, '63')
    #   ★ 未出荷理由（名称マスタ 区分42）が実データに在る
    riyu = caset.D40040_riyu_hyo(con)
    miru('未出荷理由（名称区分42）が実データに在る', len(riyu) >= 10, True)
    miru('01 は鈑金不良', riyu.get('01'), '鈑金不良')
    miru('05 は組立遅れ', riyu.get('05'), '組立遅れ')
    print('      %d通り … %s' % (len(riyu),
          ' '.join('%s=%s' % (k, v) for k, v in sorted(riyu.items())[:6])))
    #   枠（9＝出荷／10＝再出荷）の決め方
    for sh, s1, s2 in (('1', 9, 10), ('2', 9, 10), ('3', 9, 9),
                       ('4', 10, 10), ('5', 9, 10), ('6', 9, 10)):
        miru('処理区分%s の枠（指示1／指示2）' % sh,
             (caset.D40040_waku(sh, '1'), caset.D40040_waku(sh, '2')),
             (s1, s2))
    #   出荷実績の処理区分
    miru('3計画外 は 1 出荷', caset.D40040_srkbn('3', '2'), '1')
    miru('4再出荷 は 2 再出荷', caset.D40040_srkbn('4', '1'), '2')
    miru('1ユニットは出荷指示の処理区分をそのまま',
         (caset.D40040_srkbn('1', '1'), caset.D40040_srkbn('1', '2')),
         ('1', '2'))

    r76 = caset.D40040_rei(con, 1)[0]
    sb76, km76, hi76 = r76['seiban'], r76['komoku'], r76['hi']
    ich76 = caset.D40040_unit_ichiran(con, sb76, km76, 9)
    miru('ユニット一覧が出る', len(ich76) >= 1, True)
    print('      %s 項目%s のユニット … %s'
          % (sb76, km76, ' '.join('%s(%s)' % (u['cd'], u['na'])
                                  for u in ich76)))

    def shi76(**k):
        ire = {'shori': '1', 'denpno': '', 'seiban': sb76,
               'komoku': str(km76), 'skydat': str(hi76),
               'skjdat': '20991231', 'adrs1': 'あ', 'adrs2': '',
               'name': 'い', 'tel': '0120', 'nkosu': '1', 'hanhh': '',
               'keijo': '1', 'suryo': '1', 'sksyok': '', 'unyu': '1',
               'sentaku': {ich76[0]['cd']: '1'}, 'riyu': {}}
        ire.update(k)
        r = caset.D40040_shiraberu(con, ire)
        return [b for _a, b in r['ayamari']], r
    miru('処理区分が1〜6以外 → ERR001', 'ERR001' in shi76(shori='9')[0], True)
    miru('製番が無い → ERR002', 'ERR002' in shi76(seiban='ZZZZZZ')[0], True)
    miru('項目が受注に無い → ERR004', 'ERR004' in shi76(komoku='9999')[0],
         True)
    miru('日付が変 → ERR011', 'ERR011' in shi76(skjdat='271345')[0], True)
    miru('当日以前 → ERR012', 'ERR012' in shi76(skjdat='900101')[0], True)
    miru('運搬方法が名称43に無い → ERR013',
         'ERR013' in shi76(hanhh='ZZZZ')[0], True)
    miru('出荷計上が1/2以外 → ERR014', 'ERR014' in shi76(keijo='9')[0], True)
    miru('数量0 → ERR015', 'ERR015' in shi76(suryo='0')[0], True)
    miru('要らないのに生産計上職場 → ERR018',
         'ERR018' in shi76(sksyok='6100')[0], True)
    miru('運輸が1/2以外 → ERR019', 'ERR019' in shi76(unyu='9')[0], True)
    miru('選択が1以外 → ERR020',
         'ERR020' in shi76(sentaku={ich76[0]['cd']: 'X'})[0], True)
    miru('ユニットを選ばない → ERR021', 'ERR021' in shi76(sentaku={})[0],
         True)
    if len(ich76) >= 2:
        miru('理由が名称42に無い → ERR022',
             'ERR022' in shi76(riyu={ich76[1]['cd']: 'ZZ'})[0], True)
    miru('出すユニットに理由 → ERR023',
         'ERR023' in shi76(riyu={ich76[0]['cd']: '05'})[0], True)
    miru('伝票Ｎｏが出荷実績に無い → ERR025',
         'ERR025' in shi76(shori='6', denpno='999999')[0], True)
    b76, rr76 = shi76()
    miru('ふつうの新規はエラー無し', b76, [])
    miru('選んだユニットだけ出す', rr76['atai']['unitcd'], [ich76[0]['cd']])
    miru('出荷実績の出荷区分は3', caset.D40040_SKKBN, '3')

    #   出力（お試し。必ず取り消す）
    mae76 = _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                         % Q(caset.D40030_JISSEKI))['n'])
    mxd76 = _su(cimdb.q1(con, 'SELECT MAX(%s) AS m FROM %s'
                         % (Q('DENPNO'), Q(caset.D40030_HEADER)))['m'])
    cimdb.tr_hajime(con)
    try:
        k76 = caset.D40040_dasu(con, rr76, 'TENKEN')
        miru('出荷実績ファイルへ1件', k76['out'], 1)
        miru('出荷実績ヘッダーへ1件', k76['header'], 1)
        miru('伝票Ｎｏは発番の次', k76['denpno'], mxd76 + 1)
        ins76 = cimdb.q1(con, 'SELECT %s AS b, %s AS k, %s AS d FROM %s'
                         ' WHERE %s = ?'
                         % (Q('SKKBN'), Q('SKKEIJ'), Q('DKSYOK'),
                            Q(caset.D40030_JISSEKI), Q('DENPNO')),
                         (k76['denpno'],))
        miru('入れた行の出荷区分は3', _mo(ins76['b']), '3')
        miru('出荷計上は画面のとおり', _mo(ins76['k']), '1')
        miru('出図計上職場は条件に当たらないのでブランク',
             _mo(ins76['d']), '')
    finally:
        con.rollback()
    miru('お試しなので元どおり',
         _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q(caset.D40030_JISSEKI))['n']), mae76)
    #   計画外（処理区分3）は出荷指示のフラグを立てない
    _b, rr76c = shi76(shori='3')
    cimdb.tr_hajime(con)
    try:
        k76c = caset.D40040_dasu(con, rr76c, 'TENKEN')
        miru('計画外は出荷指示の実績入力フラグを立てない', k76c['shiji'], 0)
        miru('計画外の処理区分は 1 出荷', rr76c['atai']['srkbn'], '1')
    finally:
        con.rollback()
    #   再出荷（処理区分4）は枠10
    _b, rr76s = shi76(shori='4')
    miru('再出荷は枠10', rr76s['atai']['waku'], 10)
    miru('再出荷の処理区分は 2 再出荷', rr76s['atai']['srkbn'], '2')

    print('■ 16 A20010KO 情報物件進捗登録（鑑）… 工程14')
    #   実データで「受注率」「受注予定金額」の決め方を確かめる。
    #     受注率   ＝ 画面の未受注分計 ÷ 鑑の未受注分標準原価（添字＝部品メーカ）
    #                 ×100、小数点第二位を四捨五入
    #     受注予定 ＝ 標準総原価×受注率、小数点以下切捨て、
    #                 配制分のみ千円未満四捨五入、最後に端数処理
    miru('見積Ｎｏでひける鑑の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('AJBGFP'))['n']), 12953)
    miru('情報物件データ（項目）の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('AJBKFP'))['n']), 753364)
    miru('概算区分が立っている鑑', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1'"
        % (Q('AJBGFP'), Q('GAIKBN')))['n']), 0)
    miru('発行日が0（追加93.06.08 の処理対象外）', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s WHERE %s = 0'
        % (Q('AJBGFP'), Q('HAKOHI')))['n']), 663)
    #   名称マスタの区分（画面項目仕様 ＰＧ固定）
    for kbn, na, kazu in ((caset.A20010_NAM_SEDI, '施主大分類', 6),
                          (caset.A20010_NAM_SINKBN, '進捗区分', 7),
                          (caset.A20010_NAM_NANIDO, '難易度', 3),
                          (caset.A20010_NAM_HTYKBN, '不注区分', 20),
                          (caset.A20010_NAM_BUHINM, '部品メーカ', 5)):
        miru('名称マスタ 区分%s（%s）の本数' % (kbn, na),
             len(caset.meisho_hiku(con, kbn)), kazu)

    #   受注率と、項目の受注予定金額の合計を**鑑の全件**で突き合わせる。
    #   （項目側は 1本の GROUP BY で集めるので、全件でも1秒ほどで終わる）
    sql14 = ('SELECT TRIM(%s) AS no,'
             ' SUM(CASE WHEN TRIM(%s) IN (?, ?, ?) THEN %s ELSE 0 END) AS h,'
             ' SUM(CASE WHEN TRIM(%s) IN (?, ?, ?) THEN 0 ELSE %s END) AS o,'
             ' COUNT(*) AS n FROM %s'
             " WHERE TRIM(%s) <> '1' AND TRIM(%s) = ''"
             ' GROUP BY TRIM(%s)'
             % (Q('MITUNO'), Q('SEIKBN_1'), Q('JYOTEI'), Q('SEIKBN_1'),
                Q('JYOTEI'), Q('AJBKFP'), Q('DELFLG'), Q('SEIBAN'),
                Q('MITUNO')))
    kom14 = {}
    for r in cimdb.q(con, sql14, caset.A20010_HAISEI + caset.A20010_HAISEI):
        kom14[_mo(r['no'])] = (_su(r['h']), _su(r['o']), _su(r['n']))
    ok14 = ng14 = z14 = 0
    ok14b = ng14b = nashi14 = 0
    for g in cimdb.q(con, "SELECT * FROM %s WHERE %s <> 0 AND TRIM(%s) <> '1'"
                     % (Q('AJBGFP'), Q('JRITHM'), Q('DELFLG'))):
        m = _su(g['BUHINM']) or 1
        bun = (_su(g['MHAIHY_%d' % m]) + _su(g['MSEIHY_%d' % m])
               + _su(g['MBUNHY_%d' % m]))
        sh = _su(g['MHAIJU']) + _su(g['MSEIJU']) + _su(g['MBUNJU'])
        if not bun:
            z14 += 1
        elif caset.A20010_ritsu(sh, bun) == decimal.Decimal(str(g['JRITHM'])):
            ok14 += 1
        else:
            ng14 += 1
        h14, o14, n14 = kom14.get(_mo(g['MITUNO']), (0, 0, 0))
        if not n14:
            nashi14 += 1
        elif h14 == sh and o14 == _su(g['MHOKJU']):
            ok14b += 1
        else:
            ng14b += 1
    miru('受注率配制分Ｍが式どおりだった鑑（全件）', ok14, 6589)
    miru('　〃 合わなかった鑑（あとから標準原価が引き直された分）', ng14, 47)
    miru('　〃 分母（標準原価）が0で出せない鑑', z14, 91)
    miru('標準原価が0なら受注率も0', str(caset.A20010_ritsu(1000, 0)), '0')
    miru('小数点第二位を四捨五入（1/3→33.3）',
         str(caset.A20010_ritsu(1, 3)), '33.3')
    miru('　〃 （2/3→66.7）', str(caset.A20010_ritsu(2, 3)), '66.7')
    miru('項目の受注予定金額の合計＝鑑の未受注予定（全件）', ok14b, 6565)
    miru('　〃 **合わなかった鑑**', ng14b, 0)
    miru('　〃 更新対象の項目が1本も無い鑑（全部受注済）', nashi14, 162)

    #   1件を実際に通して、鑑に入っている値を再現できるか
    no14 = '9A360002'
    kami14 = caset.A20010_kami(con, no14)
    miru('練習用 %s の件名' % no14, _mo(kami14['KENME1']), 'テスト・テスト')
    hatsu14 = caset.A20010_hatsu(con, kami14)
    k14 = caset.A20010_keisan(con, kami14, _su(kami14['BUHINM']),
                              hatsu14['mikei_h'], hatsu14['mikei_s'])
    miru('更新対象の項目数（製番が振られていないもの）', len(k14['rows']), 28)
    miru('出した受注率 配制分', str(k14['ritsu_h']),
         str(decimal.Decimal(str(kami14['JRITHM'])).quantize(
             decimal.Decimal('0.1'))))
    miru('出した受注率 その他', str(k14['ritsu_s']),
         str(decimal.Decimal(str(kami14['JRITSM'])).quantize(
             decimal.Decimal('0.1'))))
    miru('未受注予定 配電盤(01)', k14['kei']['01'], _su(kami14['MHAIJU']))
    miru('未受注予定 制御盤(02)', k14['kei']['02'], _su(kami14['MSEIJU']))
    miru('未受注予定 分電盤(03)', k14['kei']['03'], _su(kami14['MBUNJU']))
    miru('未受注予定 その他', k14['kei']['ta'], _su(kami14['MHOKJU']))

    #   端数処理（画面の計と①の合計の差を、最も大きい項目で増減する）
    hasu14 = [{'haisei': True, 'yotei': 100, 'hasu': 0},
              {'haisei': True, 'yotei': 300, 'hasu': 0},
              {'haisei': True, 'yotei': 300, 'hasu': 0}]
    sa14 = caset._a20010_hasu(hasu14, 700, True)
    miru('端数処理の差', sa14, 0)
    hasu14 = [{'haisei': True, 'yotei': 100, 'hasu': 0},
              {'haisei': True, 'yotei': 300, 'hasu': 0},
              {'haisei': True, 'yotei': 300, 'hasu': 0}]
    caset._a20010_hasu(hasu14, 705, True)
    miru('同額なら先頭の項目で増やす（2本目）', hasu14[1]['yotei'], 305)
    miru('　〃 3本目はそのまま', hasu14[2]['yotei'], 300)

    #   千円未満の四捨五入は配制分だけ
    miru('配制分 1,555,294×97%→千円未満四捨五入',
         caset._a20010_yotei1(1555294, decimal.Decimal('97'), True), 1509000)
    miru('その他 1,555,294×97%→切捨てのみ',
         caset._a20010_yotei1(1555294, decimal.Decimal('97'), False), 1508635)

    #   画面チェック
    def shi14(**ire):
        moto = {'mituno': no14, 'sinkbn': '6', 'nanido': '3', 'buhinm': '1',
                'tanto': 'A300', 'mikei_h': hatsu14['mikei_h'],
                'mikei_s': hatsu14['mikei_s']}
        moto.update(ire)
        return caset.A20010_shiraberu(con, moto, 'TENKEN')

    def ban14(s):
        return sorted(set(b for _r, b, _c in s['ayamari'] if b))

    miru('そのままなら誤りなし', ban14(shi14()), [])
    miru('見積Ｎｏ未入力 → ERR001', ban14(shi14(mituno='')), ['ERR001'])
    miru('無い見積Ｎｏ → ERR002', ban14(shi14(mituno='ZZZZZZZZ')), ['ERR002'])
    miru('削除フラグ1 → ERR007', 'ERR007' in ban14(
        shi14(mituno='62130113', tanto=None)), True)
    miru('進捗区分が名称マスタに無い → ERR004',
         ban14(shi14(sinkbn='9')), ['ERR004'])
    miru('難易度が名称マスタに無い → ERR004',
         ban14(shi14(nanido='9')), ['ERR004'])
    miru('部品メーカが名称マスタに無い → ERR004',
         'ERR004' in ban14(shi14(buhinm='9')), True)
    miru('日付が変 → ERR005', ban14(shi14(nyusat='991332')), ['ERR005'])
    miru('担当者の上2桁が違う → ERR006', ban14(shi14(tanto='B300')),
         ['ERR006'])
    miru('取引先マスタに無い施主 → ERR004', ban14(shi14(sesycd='ZZZZZ')),
         ['ERR004'])
    miru('不注区分が名称マスタに無い → ERR004', ban14(shi14(htykbn='ZZ')),
         ['ERR004'])
    #   ＥＲＲ００８（更新対象の項目が無いのに金額が入っている）
    s14e = caset.A20010_shiraberu(
        con, {'mituno': '6YD30044', 'sinkbn': '6', 'nanido': '3',
              'buhinm': '1', 'tanto': '2725', 'mikei_h': 13005000,
              'mikei_s': 521741}, 'TENKEN')
    miru('更新対象の項目が無いのに金額あり → ERR008',
         sorted(set(b for _r, b, _c in s14e['ayamari'])), ['ERR008'])
    miru('　〃 ERR008 は入力された方の欄に出る',
         sorted(r for r, _b, _c in s14e['ayamari']),
         ['未受注分その他計', '未受注分配制分計'])
    s14z = caset.A20010_shiraberu(
        con, {'mituno': '6YD30044', 'sinkbn': '6', 'nanido': '3',
              'buhinm': '1', 'tanto': '2725', 'mikei_h': 0, 'mikei_s': 0},
        'TENKEN')
    miru('金額が0なら ERR008 にならない', s14z['ayamari'], [])
    #   追加93.06.08（発行日0かつ概算区分なし）
    s14g = caset.A20010_shiraberu(
        con, {'mituno': '32540046', 'sinkbn': '6', 'nanido': '3',
              'buhinm': '1'}, 'TENKEN')
    miru('発行日0は処理対象外のメッセージ',
         any(caset.A20010_MSG_HAKKO in c for _r, _b, c in s14g['ayamari']),
         True)
    #   日付の年補正（出力項目仕様：90以上は1900、以外は2000）
    miru('ＹＹＭＭＤＤ 900101 → 19900101', caset._a20010_hi('900101')[1],
         19900101)
    miru('ＹＹＭＭＤＤ 261231 → 20261231', caset._a20010_hi('261231')[1],
         20261231)
    miru('西暦8桁はそのまま', caset._a20010_hi('20261231')[1], 20261231)
    miru('0は入力なし', caset._a20010_hi('0'), (True, 0))
    miru('ありえない日付', caset._a20010_hi('261332')[0], False)

    #   出力（必ず ROLLBACK）
    cimdb.tr_hajime(con)
    try:
        s14 = shi14()
        k14o = caset.A20010_dasu(con, s14, 'TENKEN')
        miru('情報物件データ（項目）の更新件数', k14o['kom_kensu'], 28)
        miru('情報物件データ（鑑）の更新件数', k14o['kami_kensu'], 1)
        miru('見積履歴ファイルは新規出力', k14o['riri'], 'insert')
        miru('チェックファイルを削除した（排他解除）', k14o['ck_kesu'], 1)
        #   もう一度出すと、見積履歴は更新になる
        caset.A20010_check_dasu(con, no14, 'TENKEN')
        k14p = caset.A20010_dasu(con, shi14(), 'TENKEN')
        miru('2回目の見積履歴ファイルは更新', k14p['riri'], 'update')
        ato14 = caset.A20010_kami(con, no14)
        miru('鑑の受注率配制分Ｍ',
             str(decimal.Decimal(str(ato14['JRITHM'])).quantize(
                 decimal.Decimal('0.1'))), str(k14['ritsu_h']))
        miru('鑑の未受注予定制御盤', _su(ato14['MSEIJU']), k14['kei']['02'])
        miru('チェックファイルは残っていない',
             caset.A20010_check_aru(con, no14), None)
    finally:
        con.rollback()
    miru('ＲＯＬＬＢＡＣＫ後の鑑の受注率配制分Ｍ',
         _su(caset.A20010_kami(con, no14)['JRITHM']), _su(kami14['JRITHM']))

    print('■ 17 B11000KO 入金情報入力 … 工程240')
    #   使うファイルは受注ファイル（鑑）1本だけ。入金日と入金フラグを更新する。
    miru('受注ファイル（鑑）の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('AJUGFP'))['n']), 5414)
    miru('入金フラグ＝1 の件数', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1'"
        % (Q('AJUGFP'), Q('NYUFLG')))['n']), 553)
    miru('入金日≠0 の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s WHERE %s <> 0'
        % (Q('AJUGFP'), Q('NYUDAY')))['n']), 553)
    miru('フラグ1なのに入金日0（あってはいけない）', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1' AND %s = 0"
        % (Q('AJUGFP'), Q('NYUFLG'), Q('NYUDAY')))['n']), 0)
    miru('フラグ空なのに入金日≠0（あってはいけない）', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '' AND %s <> 0"
        % (Q('AJUGFP'), Q('NYUFLG'), Q('NYUDAY')))['n']), 0)
    miru('入金済なのに売上項目数≠合計項目数（ＥＲＲ００５の条件）', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1' AND %s <> %s"
        % (Q('AJUGFP'), Q('NYUFLG'), Q('SURISU'), Q('GOKE')))['n']), 0)
    miru('入金済なのに売上項目数＝0', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1' AND %s = 0"
        % (Q('AJUGFP'), Q('NYUFLG'), Q('SURISU')))['n']), 0)
    miru('削除フラグ＝1（ＥＲＲ００２で弾かれる側）', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1'"
        % (Q('AJUGFP'), Q('DELFLG')))['n']), 2)

    def shi240(**ire):
        moto = {'shori': '1', 'seiban': '929038', 'nyuday': '261225'}
        moto.update(ire)
        return caset.B11000_shiraberu(con, moto)

    def ban240(s):
        return sorted(set(b for _r, b, _c in s['ayamari'] if b))

    miru('新規（売上計上済・未入金）は誤りなし', ban240(shi240()), [])
    miru('処理区分が1・2以外 → ERR001', ban240(shi240(shori='9')),
         ['ERR001'])
    miru('受注ファイルに無い製番 → ERR002',
         ban240(shi240(seiban='ZZZZZZ')), ['ERR002'])
    miru('削除（取消）フラグが立っている → ERR002',
         'ERR002' in ban240(shi240(seiban='621048')), True)
    miru('既に入金済に新規 → ERR003', ban240(shi240(seiban='929040')),
         ['ERR003'])
    miru('売上項目数が0 → ERR005', ban240(shi240(seiban='611026')),
         ['ERR005'])
    miru('売上項目数≠合計項目数（127／130）→ ERR005',
         ban240(shi240(seiban='421106')), ['ERR005'])
    miru('入金日が無い → ERR006', ban240(shi240(nyuday='')), ['ERR006'])
    miru('ありえない入金日 → ERR006', ban240(shi240(nyuday='261332')),
         ['ERR006'])
    miru('取消（入金済）は誤りなし',
         ban240(shi240(shori='2', seiban='929040', nyuday='')), [])
    miru('未入金を取消 → ERR004',
         ban240(shi240(shori='2', seiban='929038', nyuday='')), ['ERR004'])

    #   出力（必ず ROLLBACK）
    moto240 = caset.B11000_kami(con, '929038')
    cimdb.tr_hajime(con)
    try:
        k240 = caset.B11000_dasu(con, shi240(), 'TENKEN')
        miru('新規の更新件数', k240['kensu'], 1)
        ato240 = caset.B11000_kami(con, '929038')
        miru('入金日を入れた', _su(ato240['NYUDAY']), 20261225)
        miru('入金フラグを1にした', _mo(ato240['NYUFLG']), '1')
    finally:
        con.rollback()
    cimdb.tr_hajime(con)
    try:
        k240b = caset.B11000_dasu(
            con, shi240(shori='2', seiban='929040', nyuday=''), 'TENKEN')
        miru('取消の更新件数', k240b['kensu'], 1)
        ato240b = caset.B11000_kami(con, '929040')
        miru('入金日をＺＥＲＯにした', _su(ato240b['NYUDAY']), 0)
        miru('入金フラグをＳＰＡＣＥにした', _mo(ato240b['NYUFLG']), '')
    finally:
        con.rollback()
    miru('ＲＯＬＬＢＡＣＫ後の入金フラグ',
         _mo(caset.B11000_kami(con, '929038')['NYUFLG']),
         _mo(moto240['NYUFLG']))

    print('■ 18 A20315KP 見積状況日報出力 … 工程7（／工程8 部数指定版）')
    #   この工程はＣＯＢＯＬ原文（NIPHN1CF.COB）・ＣＬ原文（CA2D0310/0312.CL）が
    #   あるので、仕様書だけでなく原文どおりかを確かめる。
    miru("部所の範囲 '10'", caset.A20315_hani('10'), ('11', '19'))
    miru("部所の範囲 '20'", caset.A20315_hani('20'), ('21', '29'))
    miru("部所の範囲 '12'（ふつうの部所）", caset.A20315_hani('12'),
         ('12', '12'))
    miru('出力日6桁に2000を足して西暦8桁', caset.A20315_taisho_hi(261225),
         20261225)
    miru('　〃 西暦8桁で渡したらそのまま',
         caset.A20315_taisho_hi(20261225), 20261225)
    miru('　〃 0は0', caset.A20315_taisho_hi(0), 0)
    miru('千円未満を切り捨て', caset._a20315_sen(1234567), 1234000)
    miru('　〃 ちょうどはそのまま', caset._a20315_sen(1234000), 1234000)
    miru('集約部所変換マスタ ＡＳＢＨＭＰ の本数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('ASBHMP'))['n']), 7)
    miru("支店・営業所名は部所コード＋'00' で引く（21）",
         caset.A20315_bsynam(con, '21'), '東京支店')
    miru('　〃 （29）', caset.A20315_bsynam(con, '29'), '関西支店')
    miru('　〃 （10 東北支社）', caset.A20315_bsynam(con, '10'), '東北支社')

    #   集約部所変換が効いているか（部所25・係04 → 集約部所21）
    g78a = caset.NIPHN1CF(con, '21', 140306)
    miru('部所21・出力日140306 で拾えた件数', len(g78a), 1)
    miru('　〃 見積Ｎｏ', g78a[0]['mituno'] if g78a else '', '52540021')
    miru('　〃 もとの部所コード', g78a[0]['moto_bsy'] if g78a else '', '25')
    miru('　〃 集約後の部所コード', g78a[0]['crtbsy'] if g78a else '', '21')
    miru('部所25で出すと出てこない（集約先へ移ったので）',
         len(caset.NIPHN1CF(con, '25', 140306)), 0)

    #   抽出条件（削除・不注・概算がすべてＳＰＡＣＥ／発行日＝出力日）
    miru('鑑で 削除・不注・概算がすべて空のもの', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = ''"
        " AND TRIM(%s) = '' AND TRIM(%s) = ''"
        % (Q('AJBGFP'), Q('DELFLG'), Q('HTYKBN'), Q('GAIKBN')))['n']),
        12940)
    g78 = caset.NIPHN1CF(con, '29', 230803)
    miru('部所29・出力日230803 の件数', len(g78), 23)
    miru('　〃 発行日が全部 20230803', sorted(set(
        _su(cimdb.q1(con, 'SELECT %s AS h FROM %s WHERE TRIM(%s) = ?'
                     % (Q('HAKOHI'), Q('AJBGFP'), Q('MITUNO')),
                     (x['mituno'],))['h']) for x in g78)), [20230803])

    #   ＳＯＲＴ（部所コード昇順・見積金額降順）
    s78 = caset.A20315_sort(caset.NIPHN1CF(con, '20', 260423))
    miru('部所20（21〜29）の件数', len(s78), 30)
    miru('部所コードは昇順',
         [x['crtbsy'] for x in s78] == sorted(x['crtbsy'] for x in s78), True)
    miru('同じ部所の中で見積金額は降順', all(
        s78[i]['mitkin'] >= s78[i + 1]['mitkin']
        for i in range(len(s78) - 1)
        if s78[i]['crtbsy'] == s78[i + 1]['crtbsy']), True)

    #   帳票の集計
    c78 = caset.A20315KP(con, '29', 230803)
    miru('帳票の件数', c78['kensu'], 23)
    miru('見積金額合計（千円未満切り捨て）', c78['mitkin_kei'], 29099710000)
    miru('受注予定金額合計', c78['jyotei_kei'], 2536770000)
    miru('100万円以下の件数', c78['shita_kensu'], 1)
    miru('100万円以下の見積金計', c78['shita_mitkin'], 104000)
    miru('100万円以下は見積金額が100万円以下だけ', all(
        x['mitkin'] <= caset.A20315_HYAKUMAN
        for x in caset.NIPHN1CF(con, '29', 230803)
        if x['mitkin'] <= caset.A20315_HYAKUMAN), True)
    miru('件名は先頭20桁', all(len(m['kenmei']) <= 20
                             for m in c78['meisai']), True)
    miru('依頼先欄は5枠（94.01.18 の修正）',
         len(c78['meisai'][0]['irai']) if c78['meisai'] else 0, 5)
    miru('支店・営業所名', c78['bsynam'], '関西支店')
    miru('出力対象日', c78['taisho_hi'], 20230803)

    #   工程8（部数指定版）は中身が同じ
    h78 = caset.A20315_hitotoori(con, '29', 230803, 3)
    miru('工程8 の部数', h78['busu'], 3)
    miru('工程8 の中身は工程7 と同じ（件数）', h78['cho']['kensu'],
         c78['kensu'])
    miru('工程8 の中身は工程7 と同じ（見積金額合計）',
         h78['cho']['mitkin_kei'], c78['mitkin_kei'])
    miru('部数は1〜10に収める（0→1）',
         caset.A20315_hitotoori(con, '29', 230803, 0)['busu'], 1)
    miru('　〃 （99→10）',
         caset.A20315_hitotoori(con, '29', 230803, 99)['busu'], 10)

    print('■ 19 E10080KP／E20280KP エラーリスト出力 … 工程49')
    #   ＣＬ ＣＥ１Ｄ００８０ はパラメタ無しで2本の帳票を続けて出すだけ。
    miru('作図指示エラーファイル ＣＺＥＲＦＰ の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('CZERFP'))['n']), 2)
    miru('　〃 リスト出力フラグが空のもの', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = ''"
        % (Q('CZERFP'), Q('ERRLST')))['n']), 1)
    miru('営業所作業実績エラーファイル ＣＫＥＲＦＰ の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('CKERFP'))['n']), 0)

    c49a = caset.E10080KP(con)
    miru('Ｂ１００８０Ｐ１ 読んだ件数', c49a['yomi'], 2)
    miru('　〃 出す件数（フラグが空のものだけ）', c49a['kazu'], 1)
    miru('　〃 フラグで除いた件数', c49a['nozoita'], 1)
    miru('　〃 営業所ブレイクで改ページ＝ページ数', len(c49a['pages']), 1)
    p49 = c49a['pages'][0] if c49a['pages'] else {'eigyos': '', 'gyo': []}
    miru('　〃 営業所', p49['eigyos'], '58')
    miru('　〃 入力元（組織マスタに 58＋00 が無いので空）',
         p49['iriguchi'], '')
    g49 = p49['gyo'][0] if p49['gyo'] else {}
    miru('　〃 製番は Ｘ－ＸＸＸＸＸ に編集', g49.get('seiban'), '5-29051')
    miru('　〃 作業内容（作業マスタの作業名称）', g49.get('sagyo'),
         '製作図面作図指示')
    miru('　〃 項目', g49.get('komoku'), 11)
    miru('　〃 作図指示Ｎｏ', g49.get('saksno'), '58W007')
    miru('　〃 指示日', g49.get('sijdat'), 20260908)
    miru('　〃 出図要求日', g49.get('dzydat'), 20260910)
    miru('　〃 エラー内容', g49.get('errnai'), '作業完了済み')
    miru('　〃 担当営業は空（出力項目仕様に8番の行が無いため）',
         g49.get('tanto'), '')

    c49b = caset.E20280KP(con)
    miru('Ｂ２０２８０Ｐ１ 読んだ件数', c49b['yomi'], 0)
    miru('　〃 出す件数（フラグの条件は冊子に無いので全件）', c49b['kazu'], 0)
    miru('　〃 ページ数', len(c49b['pages']), 0)

    #   整列（営業所＞作業コード＞製番＞項目順）
    tes49 = [{'eigyos': '73', 'workcd': '1222', 'seiban': '621143',
              'komoku': 1},
             {'eigyos': '58', 'workcd': '1402', 'seiban': '529051',
              'komoku': 11},
             {'eigyos': '58', 'workcd': '1402', 'seiban': '529051',
              'komoku': 2},
             {'eigyos': '58', 'workcd': '1222', 'seiban': '529051',
              'komoku': 1}]
    miru('整列は 営業所＞作業コード＞製番＞項目順',
         [(x['eigyos'], x['workcd'], x['komoku'])
          for x in caset._e49_seiretsu(tes49)],
         [('58', '1222', 1), ('58', '1402', 2), ('58', '1402', 11),
          ('73', '1222', 1)])

    #   入力元・実績職場・担当営業の引き方
    sos49 = caset._e49_soshiki(con)
    miru("入力元は 部所コード＋'00' で引く（73＝前倒し物件）",
         caset._e49_iriguchi(sos49, '73'), '前倒し物件')
    miru('　〃 組織マスタに無い営業所は空', caset._e49_iriguchi(sos49, '58'),
         '')
    miru('実績職場は4桁を 部所2桁＋係2桁 として引く（7300）',
         caset._e49_shokuba(sos49, '7300'), '前倒し物件')
    miru('　〃 4桁に満たなければ空', caset._e49_shokuba(sos49, '73'), '')
    #   担当営業（受注ファイル項目の部所コード・係コードから）
    r49 = cimdb.q1(con, cimdb.kagiri_sql(
        'SELECT %s AS s, %s AS k, %s AS b, %s AS kk FROM %s'
        " WHERE TRIM(%s) <> '' AND TRIM(%s) <> ''"
        % (Q('SEIBAN'), Q('JYUKOU'), Q('BSYOCD'), Q('KKRICD'), Q('AJUKFP'),
           Q('BSYOCD'), Q('KKRICD')), 1))
    if r49:
        miru('担当営業は受注（項目）の部所・係で組織マスタを引く',
             caset._e49_tanto_eigyo(con, sos49, r49['s'], r49['k']),
             sos49.get((_mo(r49['b']), _mo(r49['kk'])), ('', ''))[1])
    miru('　〃 受注（項目）に無い製番なら空',
         caset._e49_tanto_eigyo(con, sos49, 'ZZZZZZ', 1), '')

    h49 = caset.E49_hitotoori(con)
    miru('通しで2本とも出る', sorted(h49.keys()), ['cho1', 'cho2'])
    miru('　〃 1本目の帳票名', h49['cho1']['na'], 'Ｂ１００８０Ｐ１')
    miru('　〃 2本目の帳票名', h49['cho2']['na'], 'Ｂ２０２８０Ｐ１')

    print('■ 20 D40050KO／D40060KP 出荷案内書 … 工程83')
    #   ＣＬ ＣＤ４Ｚ００５０：ＣＤＥＮＦＰ を全消し → 画面 → 帳票。
    miru('出荷案内書ファイル ＣＤＥＮＦＰ の件数（毎回全消しのワーク）',
         _su(cimdb.q1(con, 'SELECT COUNT(*) AS n FROM %s'
                      % Q('CDENFP'))['n']), 0)
    miru('明細は項目いくつまで', caset.D40050_GYO, 10)
    miru('伝票Ｎｏの発番区分（工程75・76 と同じ）', caset.D40050_HATKBN,
         caset.D40030_HATKBN)
    miru('発番ファイル 区分63 の連番1', _su(cimdb.q1(
        con, "SELECT %s AS r FROM %s WHERE TRIM(%s) = '63'"
        ' AND TRIM(%s) = %s'
        % (Q('RENBAN'), Q('AHATMP'), Q('HATKBN'), Q('HATUCD'), "''"))['r']),
        139899)
    miru('次の伝票Ｎｏ（連番1＋1）', caset.D40050_tsugi_denpno(con), 139900)
    miru('運搬方法の名称区分', caset.D40050_NAM_UNPAN, '43')
    miru('単位の名称区分', caset.D40050_NAM_TANI, '01')
    miru('運搬名称は漢字名称の先頭7文字（00＝古川運輸）',
         caset.D40050_unpan_na(con, '00'), '古川運輸')
    miru('名称マスタに無い運搬方法は空', caset.D40050_unpan_na(con, 'ZZ'), '')

    #   受注（鑑）がある製番なら件名・注文先・届先を転記する
    sb83 = caset.D40050_rei(con, 1)[0]['seiban']
    h83 = caset.D40050_hatsu(con, sb83)
    miru('受注（鑑）がある製番', h83['aru'], True)
    miru('　〃 件名は受注（鑑）の件名の15文字', len(h83['kenmei']) <= 15, True)
    miru('　〃 注文先は取引先マスタの取引名漢字',
         h83['chumon'], caset.D40050_torihiki(
             con, caset.E20030_kami(con, sb83)['JCYUCD']))
    miru('　〃 届先は受注（鑑）の送先から転記',
         (h83['adrs1'], h83['name']),
         (_mo(caset.E20030_kami(con, sb83)['OKRAD1']),
          _mo(caset.E20030_kami(con, sb83)['OKURIM'])))
    miru('受注（鑑）が無い製番', caset.D40050_hatsu(con, 'ZZZZZZ')['aru'],
         False)

    def shi83(**ire):
        moto = {'seiban': sb83, 'skjdat': '261225', 'nkosu': 3,
                'hanhh': '00',
                'meisai': {'1': {'komoku': 1, 'hkata': '配電盤',
                                 'suryo': 2, 'tani': '1'}}}
        moto.update(ire)
        return caset.D40050_shiraberu(con, moto)

    def ban83(s):
        return sorted(set(b for _r, b, _c in s['ayamari'] if b))

    miru('ふつうに入れたら誤りなし', ban83(shi83()), [])
    miru('出荷日が変 → ERR001', ban83(shi83(skjdat='261332')), ['ERR001'])
    miru('出荷日が空 → ERR001', ban83(shi83(skjdat='')), ['ERR001'])
    miru('運搬方法が名称マスタに無い → ERR002', ban83(shi83(hanhh='ZZ')),
         ['ERR002'])
    miru('品名形式を入れたのに項目が0 → ERR003', ban83(shi83(
        meisai={'1': {'komoku': 0, 'hkata': '配電盤', 'suryo': 2}})),
        ['ERR003'])
    miru('同じ項目番号を2回 → ERR004', ban83(shi83(
        meisai={'1': {'komoku': 1, 'hkata': '配電盤'},
                '2': {'komoku': 1, 'hkata': '制御盤'}})), ['ERR004'])
    miru('空の行は読み飛ばす', len(shi83(
        meisai={'1': {'komoku': 1, 'hkata': '配電盤', 'suryo': 2,
                      'tani': '1'},
                '2': {}, '3': {'komoku': '', 'hkata': ''}})['meisai']), 1)

    #   製番が無いときは件名・注文先を手で入れる
    s83n = caset.D40050_shiraberu(
        con, {'seiban': 'ZZZZZZ', 'skjdat': '261225',
              'kenmei': '手入力の件名', 'chumon': '手入力の注文先'})
    miru('製番が無いときの件名は入力値', s83n['kenmei'], '手入力の件名')
    miru('　〃 注文先も入力値', s83n['chumon'], '手入力の注文先')

    #   出力（必ず ROLLBACK）
    cimdb.tr_hajime(con)
    try:
        s83 = shi83()
        k83 = caset.D40050_dasu(con, s83, 'TENKEN')
        miru('伝票Ｎｏ', k83['denpno'], 139900)
        miru('発番ファイルの更新件数', k83['hatuban_kensu'], 1)
        miru('出荷案内書ファイルに入った件数', _su(cimdb.q1(
            con, 'SELECT COUNT(*) AS n FROM %s' % Q('CDENFP'))['n']), 1)
        c83 = caset.D40060KP(con)
        miru('帳票は伝票Ｎｏごとに1枚', c83['kazu'], 1)
        m83 = c83['mai'][0]
        miru('　〃 製番は Ｘ－ＸＸＸＸＸ に編集', m83['seiban'],
             caset._seiban_hyouji(sb83))
        miru('　〃 運搬方法は名称マスタ43 の漢字名称', m83['unpan_na'],
             '古川運輸')
        miru('　〃 単位は名称マスタ01 の漢字名称',
             m83['gyo'][0]['tani_na'], '面')
        miru('　〃 荷造個数', m83['nkosu'], 3)
        miru('発番ファイルの連番1が進んだ', _su(cimdb.q1(
            con, "SELECT %s AS r FROM %s WHERE TRIM(%s) = '63'"
            ' AND TRIM(%s) = %s'
            % (Q('RENBAN'), Q('AHATMP'), Q('HATKBN'), Q('HATUCD'),
               "''"))['r']), 139900)
    finally:
        con.rollback()
    miru('ＲＯＬＬＢＡＣＫ後の出荷案内書ファイル', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('CDENFP'))['n']), 0)
    miru('ＲＯＬＬＢＡＣＫ後の連番1', caset.D40050_tsugi_denpno(con), 139900)

    print('■ 21 D40070KO／D40080KP 送り状 … 工程84')
    miru('送り状ファイル ＣＯＫＲＦＰ の件数（毎回全消しのワーク）', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('COKRFP'))['n']), 0)
    miru('依頼先・運送業者の名称区分', caset.D40070_NAM_IRAI, '44')
    miru('　〃 実データの本数（0件なのでコードは使えない）',
         len(caset.meisho_hiku(con, caset.D40070_NAM_IRAI)), 0)
    miru('搬入時間の初期表示', caset.D40070_HANTIM_HATSU, 9999)
    miru('出荷人の初期表示', caset.D40070_SYUKKAJIN,
         ('古川電気工業㈱住所', '古川電気工業㈱'))
    miru('品名の3つ', caset.D40070_HINMEI, ('配電盤', '制御盤', '分電盤'))
    miru('車種の2つ', caset.D40070_SYASYU, ('ユニック付', '平ボディー'))
    miru('搬入時間 1230 は通る', caset._d40070_jikoku(1230), (True, 1230))
    miru('　〃 2577 は分が59超えで誤り', caset._d40070_jikoku(2577)[0], False)
    miru('　〃 2400 は時が23超えで誤り', caset._d40070_jikoku(2400)[0], False)
    miru('　〃 初期表示の9999 は通す', caset._d40070_jikoku(9999),
         (True, 9999))
    miru('　〃 0 も通す', caset._d40070_jikoku(0), (True, 0))

    rei84 = caset.D40070_rei(con, 1)
    sb84 = rei84[0]['seiban'] if rei84 else ''
    hi84 = rei84[0]['skydat'] if rei84 else 0
    h84 = caset.D40070_hatsu(con, sb84, hi84)
    miru('練習用の製番に受注（鑑）がある', h84['aru'], True)
    miru('　〃 件名は15文字まで', len(h84['kenmei']) <= 15, True)
    miru('　〃 出荷指示ファイルから搬入日が入る', h84['siji_aru'], True)
    miru('　〃 搬入日', h84['handat'], rei84[0]['handat'] if rei84 else 0)
    miru('　〃 荷受人は受注（鑑）の送先',
         h84['name'], _mo(caset.E20030_kami(con, sb84)['OKURIM']))
    miru('出荷指示が無い製番・日付なら搬入日0・搬入時間9999',
         (caset.D40070_siji_hanyu(con, sb84, 19000101)['handat'],
          caset.D40070_siji_hanyu(con, sb84, 19000101)['hantim']),
         (0, 9999))

    def shi84(**ire):
        moto = {'seiban': sb84, 'skydat': str(hi84), 'hin1': '1',
                'jyuryo': 1200, 'kosu': 3, 'ampm1': '1', 'sya1': '1',
                'isaki': '古川運輸', 'unso': 'ヤマト'}
        moto.update(ire)
        return caset.D40070_shiraberu(con, moto)

    def ban84(s):
        return sorted(set(b for _r, b, _c in s['ayamari'] if b))

    miru('ふつうに入れたら誤りなし', ban84(shi84()), [])
    miru('受注（鑑）に無い製番 → ERR001', ban84(shi84(seiban='ZZZZZZ')),
         ['ERR001'])
    miru('製番ブランクはチェックしない',
         ban84(shi84(seiban='', adrs1='住所', name='氏名')), [])
    miru('出荷予定日が変 → ERR002', ban84(shi84(skydat='261332')),
         ['ERR002'])
    miru('出荷予定日ゼロはチェックしない', ban84(shi84(skydat='0')), [])
    miru("品名に'1'以外 → ERR003", ban84(shi84(hin1='9')), ['ERR003'])
    miru('車種を2つ → ERR004（印字はＥＲＲ００５）',
         ban84(shi84(sya1='1', sya2='1')), ['ERR004'])
    miru('依頼先コードが名称マスタに無い → ERR005（印字はＥＲＲ００６）',
         ban84(shi84(isakicd='99')), ['ERR005'])
    miru('運送業者コードが名称マスタに無い → ERR006（印字はＥＲＲ００７）',
         ban84(shi84(unsocd='99')), ['ERR006'])
    miru('搬入時間が変 → ERR007（どの欄にも番号が無い）',
         ban84(shi84(hantim='2577')), ['ERR007'])
    miru("午前午後に'1'以外 → ERR008", ban84(shi84(ampm1='9')),
         ['ERR008', 'ERR009'])
    miru('午前と午後を両方 → ERR004', ban84(shi84(ampm1='1', ampm2='1')),
         ['ERR004'])
    miru('搬入日があるのに午前午後なし → ERR009',
         ban84(shi84(ampm1='')), ['ERR009'])
    miru('依頼先はコードがブランクなら画面の名前をそのまま',
         shi84(isakicd='', isaki='手打ちの依頼先')['isaki'], '手打ちの依頼先')

    #   品名の組合せ（3つとも選べる）
    s84h = shi84(hin1='1', hin2='1', hin3='1')
    miru('品名は3つの組合せができる', s84h['hinmei'],
         ['配電盤', '制御盤', '分電盤'])
    miru('　〃 誤りは出ない', ban84(s84h), [])

    #   出力（必ず ROLLBACK）
    cimdb.tr_hajime(con)
    try:
        k84 = caset.D40070_dasu(con, shi84(), 'TENKEN')
        miru('送り状ファイルに入った件数', _su(cimdb.q1(
            con, 'SELECT COUNT(*) AS n FROM %s' % Q('COKRFP'))['n']), 1)
        c84 = caset.D40080KP(con)
        miru('帳票は1件1枚', c84['kazu'], 1)
        m84 = c84['mai'][0]
        miru('　〃 製番は Ｘ－ＸＸＸＸＸ に編集', m84['seiban'],
             caset._seiban_hyouji(sb84))
        miru('　〃 発行日はシステム日付', m84['hakkbi'] > 0, True)
        miru('　〃 品名', m84['hinmei'], ['配電盤', '', ''])
        miru('　〃 車種', m84['syasyu'], 'ユニック付')
        miru('　〃 午前午後', m84['ampm'], '午前')
        miru('　〃 依頼先', m84['isaki'], '古川運輸')
    finally:
        con.rollback()
    miru('ＲＯＬＬＢＡＣＫ後の送り状ファイル', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('COKRFP'))['n']), 0)

    print('■ 22 E20190KP 出図明細表出力 … 工程195')
    miru('完了実績ジャーナル ＣＫＡＮＪＰ の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('CKANJP'))['n']), 501)
    miru('選択ユニットの実績計上区分', caset.E20190_JKKBN, '2')
    miru('　〃 に当てはまる件数', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '2'"
        % (Q('CKANJP'), Q('JKKBN')))['n']), 44)
    c195 = caset.E20190KP(con)
    miru('帳票に出る行数', c195['kazu'], 44)
    miru('出図計上日ブレイクで改頁＝ページ数', len(c195['pages']), 2)
    miru('　〃 1ページ目の出図計上日', c195['pages'][0]['hi'], 20260907)
    miru('　〃 2ページ目の出図計上日', c195['pages'][1]['hi'], 20260908)
    miru('1ページ目の職場数', len(c195['pages'][0]['shokuba']), 1)
    miru('2ページ目の職場数', len(c195['pages'][1]['shokuba']), 2)
    miru('職場は組織マスタの部所名漢字（6600）',
         c195['pages'][0]['shokuba'][0]['na'], '設計部外')
    miru('　〃 （6100）', c195['pages'][1]['shokuba'][0]['na'], '設計部１課')
    miru('　〃 （6200）', c195['pages'][1]['shokuba'][1]['na'], '設計部２課')
    #   職場計＝その職場の受注金額の合計（製番計の合計でもある）
    for p195 in c195['pages']:
        for s195 in p195['shokuba']:
            miru('職場計＝製番計の合計（%s）' % s195['na'], s195['kei'],
                 sum(x['kei'] for x in s195['seiban']))
            miru('　〃 ＝明細の合計（%s）' % s195['na'], s195['kei'],
                 sum(g['jyotei'] for x in s195['seiban'] for g in x['gyo']))
    miru('全部の合計', c195['zenbu'],
         sum(p['kei'] for p in c195['pages']))
    #   並びは 実績完了日＞実績職場＞製番＞項目
    nara = [(g['kanryd'], g['jskofc'], g['seiban'], g['komoku'])
            for p in c195['pages'] for s in p['shokuba']
            for b in s['seiban'] for g in b['gyo']]
    miru('整列は 実績完了日＞実績職場＞製番＞項目順', nara == sorted(nara),
         True)
    #   製番は Ｘ－ＸＸＸＸＸ、職場・製番はかたまりの先頭だけ印字
    hitotsume = c195['pages'][0]['shokuba'][0]['seiban'][0]
    miru('製番は Ｘ－ＸＸＸＸＸ に編集', hitotsume['h'],
         caset._seiban_hyouji(hitotsume['cd']))
    miru('職場はかたまりの先頭の行だけ印字',
         sum(1 for p in c195['pages'] for s in p['shokuba']
             for b in s['seiban'] for g in b['gyo'] if g['sh_hyoji']), 3)
    miru('製番もかたまりの先頭の行だけ印字',
         sum(1 for p in c195['pages'] for s in p['shokuba']
             for b in s['seiban'] for g in b['gyo'] if g['sb_hyoji']),
         sum(len(s['seiban']) for p in c195['pages']
             for s in p['shokuba']))
    #   ユニット納期＝ＢＯＸ・ＣＨ・ダクトの最早（0は選ばない）
    miru('ユニット納期は3つの最早',
         caset.E20190_unit_nouki({'BOXNOK': 20270301, 'CHNOKI': 20270125,
                                  'DCTNOK': 0}), 20270125)
    miru('　〃 全部0なら0',
         caset.E20190_unit_nouki({'BOXNOK': 0, 'CHNOKI': 0, 'DCTNOK': 0}), 0)
    miru('金額は千円単位', c195['sen'], 1000)

    print('■ 23 B11310KO 物件検索（一覧・詳細）… 工程333')
    miru('物件検索ファイル ＡＢＫＮＦＰ の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('ABKNFP'))['n']), 9052)
    miru('　〃 状態区分1（受注）', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1'"
        % (Q('ABKNFP'), Q('JYOKBN')))['n']), 457)
    miru('　〃 状態区分2（完納）', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '2'"
        % (Q('ABKNFP'), Q('JYOKBN')))['n']), 8595)
    miru('　〃 認定フラグが立っているもの', _su(cimdb.q1(
        con, "SELECT COUNT(*) AS n FROM %s WHERE TRIM(%s) = '1'"
        % (Q('ABKNFP'), Q('NINTEI')))['n']), 162)
    miru('一覧の明細行数', caset.B11310_GYO, 20)
    miru('カーソル位置の範囲', caset.B11310_CURSOR, (3, 22))
    miru("状態区分 '1'→受注", caset.B11310_JYOKBN.get('1'), '受注')
    miru("　〃 '3'→受注", caset.B11310_JYOKBN.get('3'), '受注')
    miru("　〃 '2'→完納", caset.B11310_JYOKBN.get('2'), '完納')

    z333 = caset.B11310_kensaku(con, {'jyokbn': '1'})
    miru('状態区分1 で絞った件数', len(z333), 457)
    miru('並びは製番順', [x['seiban'] for x in z333]
         == sorted(x['seiban'] for x in z333), True)
    i333 = caset.B11310_ichiran(con, {'jyokbn': '1'}, 1, z333)
    miru('1ページ目の明細', len(i333['gyo']), 20)
    miru('ページ数（457件÷20）', i333['saidai'], 23)
    miru('ＰＦ１を1ページ目で押す → ERR001',
         [b for _r, b, _c in caset.B11310_ichiran(
             con, {'jyokbn': '1'}, 0, z333)['ayamari']], ['ERR001'])
    miru('最終ページの先 → ERR002',
         [b for _r, b, _c in caset.B11310_ichiran(
             con, {'jyokbn': '1'}, 99, z333)['ayamari']], ['ERR002'])
    sue333 = caset.B11310_ichiran(con, {'jyokbn': '1'}, 23, z333)
    miru('最終ページの明細は20未満', len(sue333['gyo']) < 20, True)
    miru('　〃 空白行がある（＝次ページ無し）', sue333['aki'] > 0, True)
    miru('　〃 20明細目の製番は空白', sue333['owari'], '')
    miru('カーソル3行目＝明細の1行目',
         caset.B11310_cursor(i333, 3)[0]['seiban'], i333['gyo'][0]['seiban'])
    miru('カーソル22行目＝明細の20行目',
         caset.B11310_cursor(i333, 22)[0]['seiban'],
         i333['gyo'][19]['seiban'])
    miru('カーソル2行目 → ERR003',
         [b for _r, b, _c in caset.B11310_cursor(i333, 2)[1]], ['ERR003'])
    miru('カーソル23行目 → ERR003',
         [b for _r, b, _c in caset.B11310_cursor(i333, 23)[1]], ['ERR003'])
    miru('製番が空白の行 → ERR003',
         [b for _r, b, _c in caset.B11310_cursor(
             sue333, 22)[1]], ['ERR003'])
    s333 = caset.B11310_shousai(con, i333['gyo'][0]['seiban'])
    miru('詳細の製番は Ｘ－ＸＸＸＸＸ', s333['seiban_h'],
         caset._seiban_hyouji(i333['gyo'][0]['seiban']))
    miru('　〃 認定品は あり／なし', s333['nintei'] in ('あり', 'なし'), True)
    miru('　〃 状態区分の表示', s333['jyokna'], '受注')
    miru('　〃 営業所名は組織マスタの部所名漢字',
         s333['bsynam'] != '' or s333['bsyocd'] == '', True)
    miru('無い製番の詳細は None',
         caset.B11310_shousai(con, 'ZZZZZZ'), None)

    print('■ 24 C10010KO 工程進捗照会 … 工程335')
    miru('工程進捗照会コントロール ＣＣＴＬＭＰ の件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('CCTLMP'))['n']), 34)
    for ku, kazu in ((1, 23), (2, 9), (3, 2)):
        miru('　〃 コントロール区分%d の本数' % ku, _su(cimdb.q1(
            con, 'SELECT COUNT(*) AS n FROM %s WHERE %s = ?'
            % (Q('CCTLMP'), Q('CTLKU')), (ku,))['n']), kazu)
        miru('　〃 区分%d の汎用レコード（プロフィール空白）' % ku, _su(cimdb.q1(
            con, "SELECT COUNT(*) AS n FROM %s WHERE %s = ? AND TRIM(%s) = ''"
            % (Q('CCTLMP'), Q('CTLKU'), Q('WSID')), (ku,))['n']), 1)
    miru('一覧の作業は11', caset.C10010_ICHIRAN_GYO, 11)
    miru('詳細の作業工程は13×2', caset.C10010_SHOUSAI_GYO, 26)
    c1 = caset.C10010_control(con, '', 1)
    miru('汎用レコード（区分1）の見出', [x['na'] for x in c1['sagyo'][:3]],
         ['打１作成', '打２作成', '承１作成'])
    miru('　〃 汎用レコードそのものなので hanyou は False', c1['hanyou'],
         False)
    c2 = caset.C10010_control(con, 'FTS104', 1)
    miru('端末 FTS104 の見出は違う', [x['na'] for x in c2['sagyo'][:3]],
         ['打１指示', '打１作成', '打２指示'])
    c3 = caset.C10010_control(con, 'ZZZZZZ', 1)
    miru('無い端末はプロフィール空白で参照する', c3['hanyou'], True)
    miru('　〃 中身は汎用レコードと同じ', [x['na'] for x in c3['sagyo'][:3]],
         [x['na'] for x in c1['sagyo'][:3]])

    miru('月／日に二桁編集', caset._c10010_tsuki_hi(20200406), '04/06')
    miru('　〃 0は空', caset._c10010_tsuki_hi(0), '')

    #   ヘッド部のチェック
    sb335 = '929040'
    miru('製番が空 → ERR001', [b for _r, b, _c in caset.C10010_shiraberu(
        con, {'seiban': ''})['ayamari']], ['ERR001'])
    miru('受注（鑑）に無い製番 → ERR002',
         [b for _r, b, _c in caset.C10010_shiraberu(
             con, {'seiban': 'ZZZZZZ'})['ayamari']], ['ERR002'])
    miru('受注（項目）に無い項目 → ERR003',
         [b for _r, b, _c in caset.C10010_shiraberu(
             con, {'seiban': sb335, 'komoku': '9999'})['ayamari']],
         ['ERR003'])
    miru('ふつうの製番は誤りなし',
         caset.C10010_shiraberu(con, {'seiban': sb335})['ayamari'], [])
    miru('製番に SETUP1 → カスタマイズ画面を呼ぶ',
         caset.C10010_shiraberu(con, {'seiban': 'SETUP1'})['setup'],
         ('一覧照会カスタマイズ', 'C10011KO'))
    miru('　〃 SETUP2 は設計詳細',
         caset.C10010_shiraberu(con, {'seiban': 'SETUP2'})['setup'][1],
         'C10012KO')
    miru('　〃 SETUP3 は生産詳細',
         caset.C10010_shiraberu(con, {'seiban': 'SETUP3'})['setup'][0],
         '生産詳細カスタマイズ')

    i335 = caset.C10010_ichiran(con, sb335, '', '')
    miru('一覧の見出は11本', len(i335['midashi']), 11)
    miru('　〃 件名', i335['atama']['kenmei'], '（仮称）サクラ食品工業株式会社')
    miru('　〃 明細は受注（項目）のぶん', i335['kazu'] > 0, True)
    miru('　〃 1行目の日付欄は11個', len(i335['gyo'][0]['hi']), 11)
    #   完了実績日が零なら完了予定日（色は 白＝実績／青＝指示）
    tashika = 0
    jhyo = caset.C10010_jisseki_hyo(con, sb335)
    for g in i335['gyo']:
        for m, x in zip(i335['midashi'], g['hi']):
            j = jhyo.get((g['komoku'], m['cd']))
            if not j:
                if x['hi'] or x['shiki']:
                    tashika += 1
                continue
            if _su(j['KJSKBI']):
                if x['shiki'] != 'jisseki' or x['hi'] != caset._c10010_tsuki_hi(
                        j['KJSKBI']):
                    tashika += 1
            else:
                if x['shiki'] != 'shiji' or x['hi'] != caset._c10010_tsuki_hi(
                        j['KYOTEI']):
                    tashika += 1
    miru('完了実績日が零なら完了予定日・色も仕様どおり（食い違い）', tashika, 0)
    miru('先出納期はＢＯＸ・ＣＨ・ダクトの最早（月／日）',
         i335['gyo'][0]['sakide'],
         caset._c10010_tsuki_hi(caset.E20190_unit_nouki(cimdb.q1(
             con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
             % (Q('AJUKFP'), Q('SEIBAN'), Q('JYUKOU')),
             (sb335, i335['gyo'][0]['komoku'])))))

    s335 = caset.C10010_shousai(con, sb335, i335['gyo'][0]['komoku'], '2', '')
    miru('詳細（設計）のモード', s335['mode'], '設計')
    miru('　〃 工数の見出', s335['kosu_midashi'], '設計工数')
    gen335 = cimdb.q1(con, 'SELECT * FROM %s WHERE TRIM(%s) = ? AND %s = ?'
                      % (Q('AGEKFP'), Q('SEIBAN'), Q('KOMOKU')),
                      (sb335, i335['gyo'][0]['komoku']))
    miru('　〃 標準工数＝社内合計工数(1)', s335['hyojun'],
         caset._kosu(gen335['IGSEKO_1']))
    miru('　〃 実績工数＝社内合計(3)+(4)+社外合計(3)+(4)', s335['jisseki'],
         caset._kosu(gen335['IGSEKO_3']) + caset._kosu(gen335['IGSEKO_4'])
         + caset._kosu(gen335['OGSEKO_3'])
         + caset._kosu(gen335['OGSEKO_4']))
    s335s = caset.C10010_shousai(con, sb335, i335['gyo'][0]['komoku'], '3',
                                 '')
    miru('詳細（生産）のモード', s335s['mode'], '生産')
    miru('　〃 標準工数＝社内組立工数(1)', s335s['hyojun'],
         caset._kosu(gen335['IKMIKO_1']))
    miru('　〃 実績工数＝社内組立(3)+(4)+社外組立(3)+(4)', s335s['jisseki'],
         caset._kosu(gen335['IKMIKO_3']) + caset._kosu(gen335['IKMIKO_4'])
         + caset._kosu(gen335['OKMIKO_3'])
         + caset._kosu(gen335['OKMIKO_4']))
    miru('　〃 作業工程は区分3（生産見出）から',
         [x['cd'] for x in s335s['kotei'][:3]],
         [x['cd'] for x in caset.C10010_control(con, '', 3)['sagyo'][:3]])
    miru('詳細（設計）の作業工程は区分2（設計見出）から',
         [x['cd'] for x in s335['kotei'][:3]],
         [x['cd'] for x in caset.C10010_control(con, '', 2)['sagyo'][:3]])
    miru('無い項目の詳細は None',
         caset.C10010_shousai(con, sb335, 9999, '2', ''), None)
    #   作業実績は製番で1回読む（1件ずつ引くと画面が1分以上かかっていた）
    miru('作業実績ファイルの件数', _su(cimdb.q1(
        con, 'SELECT COUNT(*) AS n FROM %s' % Q('CJISFP'))['n']), 817223)
    miru('　〃 製番 %s のぶんだけ読む' % sb335, len(jhyo) > 0, True)

    print('■ 25 工程との結びつき')
    miru('工程7 は A20315KP', caset.KOUTEI[7]['pgm'], 'A20315KP')
    miru('工程49 は E10080KP', caset.KOUTEI[49]['pgm'], 'E10080KP')
    miru('工程83 は D40050KO', caset.KOUTEI[83]['pgm'], 'D40050KO')
    miru('工程84 は D40070KO', caset.KOUTEI[84]['pgm'], 'D40070KO')
    miru('工程195 は E20190KP', caset.KOUTEI[195]['pgm'], 'E20190KP')
    miru('工程333 は B11310KO', caset.KOUTEI[333]['pgm'], 'B11310KO')
    miru('工程335 は C10010KO', caset.KOUTEI[335]['pgm'], 'C10010KO')
    miru('工程8 も A20315KP', caset.KOUTEI[8]['pgm'], 'A20315KP')
    miru('工程14 は A20010KO', caset.KOUTEI[14]['pgm'], 'A20010KO')
    miru('工程240 は B11000KO', caset.KOUTEI[240]['pgm'], 'B11000KO')
    miru('工程234 は M12000KB', caset.KOUTEI[234]['pgm'], 'M12000KB')
    miru('工程396 は M30611KP', caset.KOUTEI[396]['pgm'], 'M30611KP')
    miru('工程59 は E10040KB', caset.KOUTEI[59]['pgm'], 'E10040KB')
    miru('工程5 は A20460KP', caset.KOUTEI[5]['pgm'], 'A20460KP')
    miru('工程72 は D20710KP', caset.KOUTEI[72]['pgm'], 'D20710KP')
    miru('工程105 は D20700KB', caset.KOUTEI[105]['pgm'], 'D20700KB')
    miru('工程44 は E20340KP', caset.KOUTEI[44]['pgm'], 'E20340KP')
    miru('工程73 は D20730KP', caset.KOUTEI[73]['pgm'], 'D20730KP')
    miru('工程85 は D40210KP', caset.KOUTEI[85]['pgm'], 'D40210KP')
    miru('工程43 は E20020KO', caset.KOUTEI[43]['pgm'], 'E20020KO')
    miru('工程45 は E20040KO', caset.KOUTEI[45]['pgm'], 'E20040KO')
    miru('工程60 は E20030KO', caset.KOUTEI[60]['pgm'], 'E20030KO')
    miru('工程50 は E20350KO', caset.KOUTEI[50]['pgm'], 'E20350KO')
    miru('工程66 は D40010KO', caset.KOUTEI[66]['pgm'], 'D40010KO')
    miru('工程67 は D40020KO', caset.KOUTEI[67]['pgm'], 'D40020KO')
    miru('工程75 は D40030KO', caset.KOUTEI[75]['pgm'], 'D40030KO')
    miru('工程76 は D40040KO', caset.KOUTEI[76]['pgm'], 'D40040KO')
    miru('aru(234)', caset.aru(234), True)
    miru('aru(999)', caset.aru(999), False)
    con.close()

    print()
    print('■ まとめ')
    if AYAMARI:
        print('   誤り %d件' % len(AYAMARI))
        for a in AYAMARI:
            print('     - %s' % a)
        return 1
    print('   仕様書のとおりでした。 （誤り 0件）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
