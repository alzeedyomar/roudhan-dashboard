"""تقرير شامل بالحالة الحالية: يُنزَّل من «البيانات» ويُسلَّم لاحقاً لبناء ميزات جديدة على آخر ما أُدخل في اللوحة."""
import datetime as dt, io
import pandas as pd
import db, logic as lg, recur


def build():
    tx = db.txns(True); f = lg.funds(); ym = lg.cur_month()
    sheets = {}
    sheets['ملخص'] = pd.DataFrame([
        ('تاريخ إنشاء التقرير', dt.datetime.now().strftime('%Y-%m-%d %H:%M (UTC)')), ('رصيد الحساب', round(f['bank'], 3)), *[(lg.FUNDS[k], round(f[k], 3)) for k in lg.FUND_ORDER],
        ('عدد الحركات', int((tx.cancelled.fillna(0) == 0).sum())), ('عدد الحركات الملغاة', int((tx.cancelled.fillna(0) != 0).sum())), ('آخر حركة', tx.tdate.max() if len(tx) else ''),
        ('ملاحظة', 'هذا الملف يصف حالة اللوحة الحية. لبناء ميزة جديدة سلّم هذا الملف مع نسخة JSON الاحتياطية.')], columns=['البند', 'القيمة'])
    t = tx.copy(); t['التصنيف'] = t.category.map(lg.cat_label); t['الصندوق'] = t.category.map(lambda c: lg.FUNDS[lg.CATS.get(c, ('', '', 'farm'))[2]])
    cols = [c for c in ['id', 'tdate', 'kind', 'amount', 'التصنيف', 'الصندوق', 'member', 'party', 'note', 'source', 'cancelled', 'created_by', 'created_at'] if c in t.columns]
    sheets['الحركات'] = t[cols].rename(columns={'id': 'الرقم', 'tdate': 'التاريخ', 'kind': 'النوع', 'amount': 'المبلغ', 'member': 'العضو', 'party': 'الطرف', 'note': 'ملاحظة', 'source': 'المصدر', 'cancelled': 'ملغاة', 'created_by': 'أدخله', 'created_at': 'وقت الإدخال'})
    act = tx[tx.cancelled.fillna(0) == 0]
    rows = []
    for m in lg.months_between(act.tdate.str[:7].min(), ym) if len(act) else []:
        s = lg.month_summary(m, act)
        rows.append(dict(الشهر=m, الدخل=round(s['income'], 3), المصروف=round(s['expense'], 3), الصافي=round(s['income'] - s['expense'], 3), رصيد_أول_الشهر=round(s['open'], 3), رصيد_آخر_الشهر=round(s['close'], 3)))
    sheets['ملخص الأشهر'] = pd.DataFrame(rows)
    st = lg.member_status(ym, tx=act); sheets['الأعضاء'] = st.drop(columns=[c for c in ('active',) if c in st.columns])
    led = [lg.fund_ledger(k).assign(fund=lg.FUNDS[k]) for k in lg.FUND_ORDER]
    sheets['حركة الصناديق'] = pd.concat(led).drop(columns=['pre', 'ym'], errors='ignore').rename(columns={'date': 'التاريخ', 'key': 'المفتاح', 'cat': 'البند', 'party': 'الطرف', 'note': 'ملاحظة', 'eff': 'الأثر على الصندوق', 'kind': 'النوع', 'fund': 'الصندوق'})
    sheets['البنود الثابتة'] = pd.DataFrame(recur.items())
    sheets['التحديثات'] = db.q('SELECT udate AS التاريخ, month AS الشهر, note AS ملاحظات, bank_balance AS رصيد_البنك, n_rows AS عدد_الحركات, created_by AS بواسطة FROM updates ORDER BY id')
    sheets['الإجراءات'] = db.q('SELECT title AS العنوان, detail AS التفاصيل, due AS الموعد, status AS الحالة, created_by AS أضافه, created_at AS وقت_الإضافة, done_at AS وقت_الإنجاز FROM actions ORDER BY id')
    sheets['تحويلات الصناديق'] = db.transfers(True).drop(columns=['id'])
    sheets['سجل التغييرات'] = db.q('SELECT at AS الوقت, who AS من, what AS ماذا FROM change_history ORDER BY id DESC LIMIT 500')
    h = db.get_setting('history') or {}
    hr = [dict(السنة=y, الشهر=m['month'], الحساب=m['total'], البيت=m['home'], المزرعة=m['farm'], الخيرية=m['charity'], المشاريع=m['projects'], الطوارئ=m['emergency'], الدخل=m['income'], الخصومات=m['deductions'], ملاحظات=m['note']) for y, ms in h.items() for m in ms]
    if hr: sheets['سجل السنوات السابقة'] = pd.DataFrame(hr)
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine='openpyxl') as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name[:31], index=False)
            ws = w.sheets[name[:31]]; ws.sheet_view.rightToLeft = True
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(48, max(10, max(len(str(c.value or '')) for c in col[:60]) + 2))
    bio.seek(0)
    return bio
