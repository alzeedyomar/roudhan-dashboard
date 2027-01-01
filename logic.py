import datetime as dt
import pandas as pd
import db
from i18n import tr

# key: (label, kind, fund, group)
CATS = {
 'members': ('اشتراك عضو', 'in', 'farm', 'دخل تشغيلي'),
 'rent': ('إيجار سكن المزرعة', 'in', 'farm', 'دخل تشغيلي'),
 'gas': ('إيجار محل الغاز', 'in', 'farm', 'دخل تشغيلي'),
 'grass': ('دخل الحشيش', 'in', 'farm', 'دخل تشغيلي'),
 'water': ('إيجار ماء العزب', 'in', 'farm', 'دخل تشغيلي'),
 'ford_in': ('قسط فورد من الوالد', 'in', 'farm', 'دخل تشغيلي'),
 'refund': ('مستردات وتعويض مساهمات', 'in', 'farm', 'دخل تشغيلي'),
 'misc': ('دخل متفرق', 'in', 'farm', 'دخل تشغيلي'),
 'interest': ('فوائد بنكية', 'in', 'farm', 'دخل تشغيلي'),
 'cow_in': ('بيع أبقار (رأس مال)', 'in', 'cow', 'أبقار'),
 'refund_proj': ('مسترد لصندوق المشاريع', 'in', 'projects', 'مشاريع'),
 'invest_in': ('سيولة الجمعية المالية (المستثمر)', 'in', 'farm', 'مشاريع'),
 'pass_in': ('تمرير / أمانة (ليس دخلاً)', 'in', 'farm', 'تمرير'),
 'wage': ('رواتب العمال', 'out', 'farm', 'ثوابت'),
 'mom': ('راتب الوالدة', 'out', 'farm', 'ثوابت'),
 'jam': ('قسط الجمعية المالية', 'out', 'farm', 'ثوابت'),
 'mg': ('قسط MG', 'out', 'farm', 'ثوابت'),
 'ford': ('قسط فورد', 'out', 'farm', 'ثوابت'),
 'elec': ('كهرباء المزرعة', 'out', 'farm', 'ثوابت'),
 'farm': ('مصاريف المزرعة', 'out', 'farm', 'مزرعة'),
 'wh': ('سكن العمال', 'out', 'farm', 'مزرعة'),
 'small': ('مبالغ صغيرة', 'out', 'farm', 'مزرعة'),
 'unk': ('غير محدد', 'out', 'farm', 'مزرعة'),
 'home': ('دعم البيت / الوالد', 'out', 'home', 'بيت وخيرية'),
 'event': ('مناسبة عائلية', 'out', 'home', 'بيت وخيرية'),
 'char': ('مساعدات وخيرية', 'out', 'charity', 'بيت وخيرية'),
 'gh': ('مشروع البيت المحمي', 'out', 'projects', 'مشاريع'),
 'mango': ('مشروع المانجو', 'out', 'projects', 'مشاريع'),
 'sup': ('إشراف وتدريب العمال', 'out', 'projects', 'مشاريع'),
 'cow_out': ('مشروع الأبقار (أعلاف وفحص)', 'out', 'cow', 'أبقار'),
 'pass_out': ('تمرير / اكتتاب (ليس مصروفاً)', 'out', 'farm', 'تمرير'),
}
FUNDS = {'farm': 'صندوق المزرعة', 'home': 'صندوق البيت', 'charity': 'صندوق الخيرية', 'projects': 'صندوق المشاريع', 'emergency': 'صندوق الطوارئ', 'cow': 'صندوق الأبقار'}
MON = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
def mlabel(ym): y, m = ym.split('-'); return f'{MON[int(m)-1]} {y}'
def cat_label(k): return CATS.get(k, (k,))[0]
def months_between(a, b):
    return [str(p) for p in pd.period_range(a, b, freq='M')]
def cur_month(today=None): return (today or dt.date.today()).strftime('%Y-%m')
def n3(x): return f'{x:,.3f}'.rstrip('0').rstrip('.') if abs(x) % 1 else f'{x:,.0f}'
def n1(x): return f'{x:,.1f}'

DEFAULTS = {'home_alloc': 50, 'charity_alloc': 20, 'fund_base_date': '2026-03-01',
            'fund_base': {'home': 161, 'charity': 140, 'projects': 7010, 'emergency': 3000, 'cow': 0, 'farm': 711.5},
            'opening_bank': 11783.039, 'reminder_days': '1,10,20', 'due_day': 30, 'overdue_from': '2027-01'}
def S(k): return db.get_setting(k, DEFAULTS.get(k))

def signed(df):
    d = df.copy()
    d['fund'] = d['category'].map(lambda c: CATS.get(c, ('', '', 'farm'))[2])
    d['eff'] = d.apply(lambda r: r['amount'] if r['kind'] == 'in' else -r['amount'], axis=1)
    return d

def y25():
    return db.get_setting('y2025')

def bank_open(ym, tx):
    """رصيد الحساب أول الشهر. عند دمج 2025: 2025 يبدأ من رصيد إكسل، و2026 يبدأ من رصيد البنك الفعلي."""
    y = y25()
    if y:
        base_d, base = ('2025-01', y['opening']) if ym < '2026-01' else ('2026-01', y['bank_open_2026'])
        prev = tx[(tx.tdate.str[:7] >= base_d) & (tx.tdate.str[:7] < ym)]
        if ym >= '2026-03': base += y.get('bank_adj', 0.0)
    else:
        base, prev = S('opening_bank'), tx[tx.tdate.str[:7] < ym]
    return base + prev[prev.kind == 'in'].amount.sum() - prev[prev.kind == 'out'].amount.sum()

def bank_balance(tx=None):
    tx = db.txns() if tx is None else tx
    if y25(): tx = tx[tx.tdate >= '2026-01-01']
    return float((y25()['bank_open_2026'] + y25().get('bank_adj', 0.0) if y25() else S('opening_bank')) + tx.loc[tx.kind == 'in', 'amount'].sum() - tx.loc[tx.kind == 'out', 'amount'].sum())

def funds(tx=None, today=None):
    tx = db.txns() if tx is None else tx
    base = S('fund_base'); bd = S('fund_base_date')
    d = signed(tx); d = d[d.tdate >= bd]
    mv = d.groupby('fund')['eff'].sum().to_dict()
    n = len(months_between(bd[:7], cur_month(today)))
    f = {'home': base['home'] + mv.get('home', 0) + n * S('home_alloc'),
         'charity': base['charity'] + mv.get('charity', 0) + n * S('charity_alloc'),
         'projects': base['projects'] + mv.get('projects', 0),
         'cow': base['cow'] + mv.get('cow', 0),
         'farm': base['farm'] + mv.get('farm', 0) - n * (S('home_alloc') + S('charity_alloc'))}
    eadj = 0.0
    tr = db.transfers(); tr = tr[tr.tdate >= bd]
    for r in tr.itertuples():
        for fd, sg in ((r.from_fund, -1), (r.to_fund, 1)):
            if fd == 'emergency': eadj += sg * r.amount
            else: f[fd] += sg * r.amount
    f['emergency_base'] = base['emergency'] + eadj
    f['covered'] = max(0.0, -f['farm'])
    f['emergency'] = base['emergency'] + eadj - f['covered']
    f['bank'] = bank_balance(tx)
    f['alloc_months'] = n
    return {k: round(v, 3) for k, v in f.items()}

def farm_monthly(tx=None):
    tx = db.txns() if tx is None else tx
    bd = S('fund_base_date'); d = signed(tx); d = d[(d.tdate >= bd) & (d.fund == 'farm')].copy()
    d['ym'] = d.tdate.str[:7]; d['grp'] = d.category.map(lambda c: CATS[c][3])
    rows = []
    run = S('fund_base')['farm']; trs = db.transfers(); trs = trs[trs.tdate >= bd]
    for ym in months_between(bd[:7], cur_month()):
        x = d[d.ym == ym]
        inc = x[(x.kind == 'in') & (x.grp == 'دخل تشغيلي')].amount.sum()
        out = x[(x.kind == 'out') & (x.grp != 'تمرير')].amount.sum() + S('home_alloc') + S('charity_alloc')
        pas = x[(x.grp == 'تمرير')].eff.sum()
        sup = 0.0
        for r in trs[trs.tdate.str[:7] == ym].itertuples():
            sup += (r.amount if r.to_fund == 'farm' else 0) - (r.amount if r.from_fund == 'farm' else 0)
        run += inc - out + pas + sup
        rows.append({'ym': ym, 'income': inc, 'outflow': out, 'pass': pas, 'support': sup, 'balance': run})
    return pd.DataFrame(rows)

# ---------- members
def due_date(ym):
    """آخر موعد لسداد مساهمة الشهر والمصروف الثابت: اليوم 30 (أو آخر يوم في الشهر الأقصر)."""
    y, m = map(int, ym.split('-')); import calendar
    return dt.date(y, m, min(int(S('due_day') or 30), calendar.monthrange(y, m)[1]))

def last_due_month(today=None):
    """آخر شهر حلّ موعد استحقاقه. شهر لم يبلغ يوم 30 بعد لا يُعدّ متأخراً."""
    t = today or dt.date.today(); ym = cur_month(t)
    return ym if t >= due_date(ym) else str(pd.Period(ym, 'M') - 1)

def overdue_fixed(today=None, tx=None):
    """بنود ثابتة حلّ موعدها ولم تُسجَّل في أي تحديث: (شهر، بند)."""
    import recur
    tx = db.txns() if tx is None else tx; today = today or dt.date.today(); last = last_due_month(today); start = S('overdue_from'); out = []
    if last < start: return out
    for ym in months_between(start, last):
        d = tx[tx.tdate.str[:7] == ym]; done = {(x.category, x.party) for x in d.itertuples()}
        for kind in ('in', 'out'):
            for i in recur.due(ym, kind):
                if float(i['amount']) > 0 and (i['cat'], i.get('party') or i['name']) not in done:
                    out.append(dict(month=ym, item=i, kind=kind))
    return out

def member_status(as_of=None, tx=None, mem=None):
    tx = db.txns() if tx is None else tx; mem = db.members() if mem is None else mem
    as_of = as_of or last_due_month()
    pay = tx[tx.category == 'members'].groupby('member')['amount'].sum().to_dict()
    rows = []
    for m in mem.itertuples():
        em = m.end_month if isinstance(m.end_month, str) and m.end_month else None
        end = min(em or as_of, as_of)
        nm = len(months_between(m.start_month, end)) if m.start_month <= end else 0
        due = m.monthly * nm; paid = pay.get(m.name, 0.0) + m.opening_credit
        rows.append({'name': m.name, 'monthly': m.monthly, 'months': nm, 'due': due, 'paid': paid, 'balance': paid - due,
                     'hist2025': m.hist2025, 'total': paid + m.hist2025, 'phone': m.phone if isinstance(m.phone, str) else '', 'active': (em is None) or (em >= as_of)})
    return pd.DataFrame(rows)

def member_matrix(year, tx=None):
    tx = db.txns() if tx is None else tx
    d = tx[(tx.category == 'members') & (tx.tdate.str[:4] == str(year))].copy(); d['m'] = d.tdate.str[5:7].astype(int)
    return d.pivot_table(index='member', columns='m', values='amount', aggfunc='sum', fill_value=0)

def reminder_text(name, monthly, balance, ym):
    parts = [tr(f'السلام عليكم {name}، تذكير بمساهمة شركة روضان الشهرية لشهر {mlabel(ym)} بقيمة {n3(monthly)} ر.ع.')]
    if balance < -0.0005: parts.append(tr(f' المتأخر حتى الآن {n3(-balance)} ر.ع. نرجو التحويل لحساب الشركة وإرسال الإيصال في الجروب.'))
    else: parts.append(tr(' نرجو التحويل لحساب الشركة وإرسال الإيصال في الجروب.'))
    parts.append(tr(' جزاك الله خيراً.'))
    return ''.join(parts)

# ---------- monthly summary
def month_summary(ym, tx=None):
    tx = db.txns() if tx is None else tx
    d = tx[tx.tdate.str[:7] == ym].copy(); d['grp'] = d.category.map(lambda c: CATS[c][3]); d['label'] = d.category.map(cat_label)
    inc = d[(d.kind == 'in') & (d.grp != 'تمرير')]; out = d[(d.kind == 'out') & (d.grp != 'تمرير')]
    pas_in = d[(d.kind == 'in') & (d.grp == 'تمرير')].amount.sum(); pas_out = d[(d.kind == 'out') & (d.grp == 'تمرير')].amount.sum()
    open_bal = bank_open(ym, tx)
    close_bal = open_bal + d[d.kind == 'in'].amount.sum() - d[d.kind == 'out'].amount.sum()
    ops_in = inc[inc.grp == 'دخل تشغيلي'].amount.sum(); ops_out = out[out.grp.isin(['ثوابت', 'مزرعة', 'بيت وخيرية'])].amount.sum()
    return dict(ym=ym, inc=inc.groupby('label').amount.sum().sort_values(ascending=False), out=out.groupby('label').amount.sum().sort_values(ascending=False),
                income=inc.amount.sum(), expense=out.amount.sum(), ops_in=ops_in, ops_out=ops_out, pass_in=pas_in, pass_out=pas_out,
                open=open_bal, close=close_bal, n=len(d),
                projects=out[out.grp == 'مشاريع'].amount.sum(), fixed=out[out.grp == 'ثوابت'].amount.sum())

def summary_text(s, mem_status=None):
    t = [f'ملخص شركة روضان — {mlabel(s["ym"])}', f'الدخل: {n1(s["income"])} ر.ع', f'المصروف: {n1(s["expense"])} ر.ع (ثوابت {n1(s["fixed"])}، مشاريع {n1(s["projects"])})',
         f'الصافي: {n1(s["income"]-s["expense"])} ر.ع', f'رصيد الحساب: {n1(s["open"])} ← {n1(s["close"])} ر.ع']
    if mem_status is not None:
        late = mem_status[mem_status.balance < -0.0005]
        if len(late): t.append('متأخرات المساهمات: ' + '، '.join(f'{r.name} {n3(-r.balance)}' for r in late.itertuples()))
        else: t.append('لا متأخرات في المساهمات')
    return '\n'.join(t)

# ---------- projection
def workers():
    """العمال الحاليون = بنود الرواتب (wage) الفعّالة في البنود الشهرية الثابتة؛ الاسم والمبلغ قابلان للتعديل."""
    import recur
    cur = cur_month()
    return {(i['party'] or i['name']): float(i['amount']) for i in recur.items() if i['cat'] == 'wage' and i['kind'] == 'out' and float(i['amount']) > 0 and (not i.get('end') or i['end'] >= cur)}
PDEF = dict(collection=1.0, increase=0.0, inc_start='2027-02', n_members=8, commit=525.0,
            gas=125.0, gas_end='2027-06', grass=222.5, water=135.0, rent=0.0, rent_start='2027-04',
            workers=None, wage_cut=0.0, change_start='2027-02',
            mom=100.0, mg=100.0, mg_end='2030-08', jam=400.0, jam_end='2028-12', elec=135.0, farm=82.4, alloc=70.0,
            extra_in=0.0, extra_out=0.0, horizon='2030-12')

def project(p, start, bank0, free0):
    p = {**PDEF, **p}; rows = []; bank = bank0; free = free0
    if p['workers'] is None: p['workers'] = list(workers())
    for ym in months_between(start, p['horizon']):
        chg = ym >= p['change_start']
        members_in = p['commit'] * p['collection'] + (p['n_members'] * p['increase'] * p['collection'] if ym >= p['inc_start'] else 0)
        gas = p['gas'] if ym <= p['gas_end'] else 0
        rent = p['rent'] if ym >= p['rent_start'] else 0
        inc = members_in + gas + p['grass'] + p['water'] + rent + p['extra_in']
        sal = sum(workers().get(w, 0) for w in p['workers']) if chg else sum(workers().values())
        sal = sal * (1 - p['wage_cut']) if chg else sal
        jam = p['jam'] if ym <= p['jam_end'] else 0; mg = p['mg'] if ym <= p['mg_end'] else 0
        out = sal + p['mom'] + jam + mg + p['elec'] + p['farm'] + p['alloc'] + p['extra_out']
        net = inc - out; bank += net; free += net
        rows.append(dict(ym=ym, members=members_in, other_in=inc - members_in, income=inc, wages=sal, jam=jam, mg=mg, other_out=out - sal - jam - mg, outflow=out, net=net, bank=bank, free=free))
    return pd.DataFrame(rows)

def metrics(df):
    z = df[df.bank < 0]
    f = lambda ym: float(df[df.ym == ym].bank.iloc[0]) if (df.ym == ym).any() else None
    fr = lambda ym: float(df[df.ym == ym].free.iloc[0]) if (df.ym == ym).any() else None
    pos = df[df.free >= 3000]
    return dict(zero=(z.ym.iloc[0] if len(z) else None), min_bank=float(df.bank.min()),
                bank_2027=f('2027-12'), bank_2028=f('2028-12'), bank_2030=f('2030-12'),
                free_2028=fr('2028-12'), free_2030=fr('2030-12'), reserve_ok=(pos.ym.iloc[0] if len(pos) else None),
                net_2027=float(df[df.ym.str[:4] == '2027'].net.mean()), net_2029=float(df[df.ym.str[:4] == '2029'].net.mean()) if (df.ym.str[:4] == '2029').any() else None)

def solve_increase(p, start, bank0, free0, goal='nonneg'):
    def ok(x):
        df = project({**p, 'increase': x}, start, bank0, free0)
        if goal == 'nonneg': return df.bank.min() >= 0
        return df.bank.min() >= 0 and float(df[df.ym == '2028-12'].free.iloc[0]) >= 3000
    if ok(0): return 0.0
    lo, hi = 0.0, 500.0
    if not ok(hi): return None
    for _ in range(40):
        mid = (lo + hi) / 2
        if ok(mid): hi = mid
        else: lo = mid
    return hi

def start_state(today=None):
    tx = db.txns(); f = funds(tx, today)
    free0 = f['emergency'] + min(f['home'], 0)   # فائض/عجز الطوارئ بعد تغطية المزرعة (دون غير الموزع)
    return f, f['bank'], free0

def collection_rate(tx=None):
    st = member_status(); d = st[st.due > 0]
    return float(d.paid.sum() / d.due.sum()) if len(d) else 1.0


# ---------- fund ledger (حركة الصندوق)
F5 = ['home', 'farm', 'charity', 'projects', 'emergency']
TRANSFER_KINDS = ('xfer', 'bridge', 'cover')
TT = {'support': 'دعم', 'repay': 'سداد', 'move': 'تحويل'}

def _x2025(tx, y):
    """فرق كل صندوق كل شهر بين حركاته ورصيده في إكسل = تحويلات بين الصناديق. كل الدخل يدخل المزرعة أولاً ثم توزّعه."""
    d = signed(tx); out = {}; prev = {f: (y['opening'] if f == 'home' else 0.0) for f in F5}
    for b in y['balances'] + y.get('bal2026', []):
        ym = b['month']; m = d[d.tdate.str[:7] == ym]
        for f in F5:
            out[(ym, f)] = b.get(f, 0.0) - prev[f] - m[m.fund == f].eff.sum(); prev[f] = b.get(f, 0.0)
    return out, prev

def fund_ledger(fund, tx=None, today=None):
    """كل ما دخل الصندوق وخرج منه، شاملاً دعم الطوارئ للمزرعة شهرياً (kind='cover')."""
    df = _core(fund, tx, today)
    if fund in ('farm', 'emergency'):
        es = emergency_support(tx, today)
        rows = []
        for r in es.itertuples():
            if abs(r.support) < .0005: continue
            dd = r.ym + '-28'
            if fund == 'farm': c, e = ('دعم من صندوق الطوارئ' if r.support > 0 else 'إعادة للطوارئ'), r.support
            else: c, e = ('دعم للمزرعة' if r.support > 0 else 'استرداد من المزرعة'), -r.support
            rows.append(dict(date=dd, ym=r.ym, key='cover', cat=c, party='', note='تغطية عجز المزرعة تلقائياً', eff=float(e), kind='cover', pre=False))
        if rows:
            df = pd.concat([df, pd.DataFrame(rows)]).sort_values(['date', 'kind'], ascending=[False, True]).reset_index(drop=True)
    return df

def _core(fund, tx=None, today=None):
    """كل ما دخل الصندوق وخرج منه. كل دخل الشركة يدخل صندوق المزرعة ثم يُحوَّل منه إلى الصناديق (kind='xfer').
    مع دمج 2025 يبدأ السجل من 1 يناير 2025 برصيد إكسل. pre=True لحركات قبل الرصيد الافتتاحي (تُستعمل فقط دون دمج 2025)."""
    tx = db.txns() if tx is None else tx
    bd = S('fund_base_date'); base = S('fund_base'); y = y25()
    d = signed(tx); d = d[d.fund == fund]
    rows = [dict(date=r.tdate, ym=r.tdate[:7], key=r.category, cat=cat_label(r.category), party=(r.party or r.member or ''), note=(r.note or ''), eff=float(r.eff), kind='txn', pre=(r.tdate < bd) and not y)
            for r in d.itertuples()]
    def xr(date, key, cat, eff, note='', kind='xfer'):
        rows.append(dict(date=date, ym=date[:7], key=key, cat=cat, party='', note=note, eff=float(eff), kind=kind, pre=False))
    if y:
        xs, last = _x2025(tx, y)
        if fund == 'home' and y['opening']:
            rows.append(dict(date='2025-01-01', ym='2025-01', key='base', cat='الرصيد الافتتاحي', party='', note='رصيد 1 يناير 2025 (إكسل)', eff=float(y['opening']), kind='base', pre=False))
        for b in y['balances'] + y.get('bal2026', []):
            ym = b['month']; dd = ym + '-28'
            if fund == 'farm':
                oth = 0.0
                for f in F5:
                    if f != 'farm' and abs(xs[(ym, f)]) > .0005:
                        oth += xs[(ym, f)]
                        xr(dd, 'xfer_' + f, ('تحويل إلى ' if xs[(ym, f)] > 0 else 'تحويل من ') + FUNDS[f], -xs[(ym, f)], 'توزيع من صندوق المزرعة (مطابقة مع إكسل)')
                un = xs[(ym, 'farm')] + oth
                if abs(un) > .0005:
                    xr(dd, 'unexpl', 'فرق غير مفسَّر بين الحركات وإكسل', un, 'حركات الشهر في السجلات لا تطابق إكسل', 'bridge')
            elif fund in F5 and abs(xs[(ym, fund)]) > .0005:
                xr(dd, 'xfer_farm', ('تحويل من ' if xs[(ym, fund)] > 0 else 'تحويل إلى ') + FUNDS['farm'], xs[(ym, fund)], 'توزيع من صندوق المزرعة (مطابقة مع إكسل)')
        mid = 0.0 if y.get('bal2026') else d[(d.tdate >= '2026-01-01') & (d.tdate < bd)].eff.sum()
        br = float(base.get(fund, 0)) - (last.get(fund, 0.0) + mid)
        if abs(br) > .0005:
            eod = (dt.date.fromisoformat(bd) - dt.timedelta(days=1)).isoformat()
            xr(eod, 'bridge', 'فرق مطابقة مع رصيد ' + bd, br, 'بين رصيد إكسل نهاية 2025 وحركات يناير وفبراير 2026 ورصيد التطبيق الافتتاحي', 'bridge')
    ha, ca = S('home_alloc'), S('charity_alloc')
    for ym in months_between(bd[:7], cur_month(today)):
        if fund == 'home': xr(ym + '-01', 'xfer_farm', 'تحويل من ' + FUNDS['farm'] + ' (تغذية شهرية)', ha)
        elif fund == 'charity': xr(ym + '-01', 'xfer_farm', 'تحويل من ' + FUNDS['farm'] + ' (تغذية شهرية)', ca)
        elif fund == 'farm':
            xr(ym + '-01', 'xfer_home', 'تحويل إلى ' + FUNDS['home'] + ' (تغذية شهرية)', -ha)
            xr(ym + '-01', 'xfer_charity', 'تحويل إلى ' + FUNDS['charity'] + ' (تغذية شهرية)', -ca)
    tr = db.transfers(); tr = tr[tr.tdate >= bd]
    for r in tr.itertuples():
        lb = TT.get(r.ttype, 'تحويل')
        if r.from_fund == fund: xr(r.tdate, 'xm_' + r.to_fund, f'{lb} إلى ' + FUNDS[r.to_fund], -r.amount, r.reason or '')
        if r.to_fund == fund: xr(r.tdate, 'xm_' + r.from_fund, f'{lb} من ' + FUNDS[r.from_fund], r.amount, r.reason or '')
    if not y:
        rows.append(dict(date=bd, ym=bd[:7], key='base', cat='الرصيد الافتتاحي', party='', note='رصيد ' + bd, eff=float(base.get(fund, 0)), kind='base', pre=False))
    if not rows:
        rows.append(dict(date=bd, ym=bd[:7], key='base', cat='الرصيد الافتتاحي', party='', note='', eff=0.0, kind='base', pre=False))
    return pd.DataFrame(rows).sort_values(['date', 'kind'], ascending=[False, True]).reset_index(drop=True)


def emergency_support(tx=None, today=None):
    """شهرياً: رصيد المزرعة، وكم غطّاه صندوق الطوارئ (العجز التراكمي) وكم بقي فيه."""
    fl = _core('farm', tx, today); el = _core('emergency', tx, today)
    if fl.empty: return pd.DataFrame()
    ms = months_between(fl.ym.min(), cur_month(today)); rows = []; prev_def = 0.0
    for ym in ms:
        bal = float(fl[fl.ym <= ym].eff.sum()); em = float(el[el.ym <= ym].eff.sum()); deficit = max(0.0, -bal)
        rows.append(dict(ym=ym, farm=bal, support=deficit - prev_def, cumulative=deficit, emergency_left=em - deficit)); prev_def = deficit
    return pd.DataFrame(rows)


def farm_flow(tx=None, today=None):
    """شهرياً: دخل حساب روضان → ما وُزّع على الصناديق → المتبقي للمزرعة → مصروف المزرعة → دعم الطوارئ → رصيد المزرعة."""
    fl = fund_ledger('farm', tx, today)
    if fl.empty: return pd.DataFrame()
    bal = 0.0; rows = []
    for ym in months_between(fl.ym.min(), cur_month(today)):
        m = fl[fl.ym == ym]; t = m[m.kind == 'txn']
        inn = float(t[t.eff > 0].eff.sum()); out = float(-t[t.eff < 0].eff.sum())
        dist = float(-m[m.kind == 'xfer'].eff.sum()); un = float(m[m.kind == 'bridge'].eff.sum()); cov = float(m[m.kind == 'cover'].eff.sum())
        base = float(m[m.kind == 'base'].eff.sum())
        bal += inn - out - dist + un + cov + base
        rows.append(dict(ym=ym, inn=inn, dist=dist, left=inn - dist, out=out, unexpl=un, cover=cov, balance=bal))
    return pd.DataFrame(rows)

def distributed_to(tx=None, today=None):
    """إجمالي ما وُزّع من صندوق المزرعة إلى كل صندوق (صافي)."""
    fl = fund_ledger('farm', tx, today); x = fl[fl.kind == 'xfer']
    return {f: float(-x[x.key == 'xfer_' + f].eff.sum()) for f in F5 if f != 'farm'}

def cashflow(tx=None):
    """التدفق النقدي الكلي للشركة شهرياً (الدخل والمصروف الفعلي دون التحويلات بين الصناديق)."""
    tx = db.txns() if tx is None else tx
    start = '2025-01' if y25() else '2026-01'; rows = []
    for ym in months_between(start, max(cur_month(), tx.tdate.max()[:7])):
        s = month_summary(ym, tx)
        rows.append(dict(ym=ym, open=s['open'], income=s['income'], expense=s['expense'], ops_in=s['ops_in'], pass_in=s['pass_in'], pass_out=s['pass_out'], net=s['income'] - s['expense'], close=s['close']))
    return pd.DataFrame(rows)

FUND_ORDER = ['projects', 'farm', 'emergency', 'home', 'charity', 'cow']
