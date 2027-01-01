"""صفحات يراها كل الأعضاء."""
import datetime as dt
import urllib.parse
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import dcc, html
import i18n, db, logic as lg, recur, actions, fundview, history, treasury
from ui import AQUA, BLUE, GREEN, GREY, ORANGE, RED, cards, chart, gain, grid, line, note, omr, page, section, signed, table

n3 = lg.n3


def _fm(v): return omr(v, 1)


def home(user):
    tx = db.txns(); f = lg.funds(tx); st = lg.member_status(tx=tx); late = st[(st.balance < -0.0005) & st.active]
    ym = lg.cur_month(); fm = lg.farm_monthly(tx)
    lk = lambda k: '/fund/' + k
    kp = [('رصيد الحساب (بنك مسقط)', _fm(f['bank']), 'التدفق النقدي الكلي', '', '/cashflow'),
          ('صندوق المزرعة', _fm(f['farm']), 'عجز' if f['farm'] < 0 else 'سليم', 'bad' if f['farm'] < 0 else 'ok', lk('farm')),
          ('الطوارئ بعد التغطية', _fm(f['emergency']), 'من 3,000', 'bad' if f['emergency'] < 3000 else 'ok', lk('emergency')),
          ('صندوق المشاريع', _fm(f['projects']), 'اضغط للتفاصيل', '', lk('projects')), ('صندوق الأبقار', _fm(f['cow']), 'اضغط للتفاصيل', '', lk('cow')),
          ('صندوق البيت', _fm(f['home']), 'بالسالب' if f['home'] < 0 else 'اضغط للتفاصيل', 'bad' if f['home'] < 0 else '', lk('home')), ('صندوق الخيرية', _fm(f['charity']), 'اضغط للتفاصيل', '', lk('charity'))]
    x = [lg.mlabel(m) for m in fm.ym]
    fig = go.Figure([go.Bar(x=x, y=fm.income, name='دخل تشغيلي', marker_color=GREEN), go.Bar(x=x, y=fm.outflow, name='مصروف', marker_color=RED), line(x, fm.balance, 'رصيد المزرعة', BLUE)])
    fig.update_layout(barmode='group')
    todo = [[r.name, f'{n3(-r.balance)}', n3(r.monthly)] for r in late.itertuples()]
    recent = tx.sort_values(['tdate', 'id'], ascending=False).head(10)
    rows = [[r.tdate, lg.cat_label(r.category), ('+' if r.kind == 'in' else '−') + n3(r.amount), r.party or r.member or '', r.note or ''] for r in recent.itertuples()]
    notes = []
    upd = db.q('SELECT udate,note,n_rows,created_by FROM updates ORDER BY udate DESC, id DESC LIMIT 3')
    openact = db.q("SELECT title,due FROM actions WHERE status='open' ORDER BY CASE WHEN due='' OR due IS NULL THEN '9999' ELSE due END, id").head(5) if True else None
    auto = actions.auto_actions()
    todo_items = [html.Div([html.Span(a['title'])], className='mini') for a in auto[:4]] + [html.Div([html.Span(r.title), html.Span(r.due or '', className='mini-d')], className='mini') for r in openact.itertuples()]
    return page('الرئيسية', f'كل المبالغ بالريال العُماني. السجلات مكتملة حتى {lg.mlabel(tx.tdate.max()[:7])}.', cards(kp), *notes,
                section('أداء المزرعة شهرياً', chart(fig, ['الشهر', 'دخل', 'مصروف', 'الرصيد'], [[lg.mlabel(a), _fm(b), _fm(c), _fm(d)] for a, b, c, d in zip(fm.ym, fm.income, fm.outflow, fm.balance)], height=330, label='أداء المزرعة')),
                section('آخر التحديثات والملاحظات', *([html.Div([html.Div([html.B(r.udate), html.Span(f'{int(r.n_rows)} حركة · {r.created_by}', className='mini-d')], className='mini'), html.Div(r.note, className='act-detail') if isinstance(r.note, str) and r.note else None]) for r in upd.itertuples()] or [dmc.Text('لا تحديثات بعد.', c='dimmed')])),
                section('إجراءات تحتاج متابعة', *(todo_items or [dmc.Text('لا شيء.', c='dimmed')]), dcc.Link('كل الإجراءات ←', href='/actions', className='more')),
                section('أين ذهب مال الشهر الماضي حسب الصندوق', fund_out_table(tx)),
                html.Div([section('مطلوب هذا الشهر', table(['العضو', 'المتأخر', 'الالتزام'], todo, left=1) if todo else dmc.Text('لا متأخرات.')),
                          section('آخر المعاملات', table(['التاريخ', 'التصنيف', 'المبلغ', 'الطرف', 'ملاحظة'], rows, left=(0, 1, 3, 4)))], className='two'))


def fund_out_table(tx, ym=None):
    """المصروف حسب الصندوق لشهر معين (افتراضياً آخر شهر فيه حركة)، مع رابط لكل صندوق."""
    d = lg.signed(tx); d = d[d.eff < 0]
    ym = ym or (d.tdate.str[:7].max() if len(d) else lg.cur_month()); d = d[d.tdate.str[:7] == ym]
    tot = -d.eff.sum() or 1
    rows = [html.Div([dcc.Link(lg.FUNDS[k], href='/fund/' + k, className='fo-name'), html.Span(_fm(-v), className='fo-v'), html.Div(html.Div(style={'width': f'{-v / tot * 100:.0f}%'}, className='bk-fill'), className='bk-bar')], className='fo') for k, v in d.groupby('fund').eff.sum().sort_values().items()]
    return html.Div([dmc.Text(lg.mlabel(ym), size='sm', c='dimmed', mb=6), *(rows or [dmc.Text('لا مصروف.', c='dimmed')])])


def money(user):
    t = db.txns(True).sort_values(['tdate', 'id'], ascending=False)
    data = [dict(id=int(r.id), tdate=r.tdate, cat=lg.cat_label(r.category), kind='دخل' if r.kind == 'in' else 'صرف', fund=lg.FUNDS.get(lg.CATS[r.category][2], ''), amount=r.amount,
                 who=r.party or r.member or '', note=r.note, state='ملغاة' if r.cancelled else '') for r in t.itertuples()]
    num = {'type': 'rightAligned', 'valueFormatter': {'function': "d3.format(',.3f')(params.value)"}, 'filter': 'agNumberColumnFilter'}
    cols = [dict(field='tdate', headerName='التاريخ', width=115), dict(field='cat', headerName='التصنيف', width=190), dict(field='kind', headerName='النوع', width=90), dict(field='fund', headerName='الصندوق', width=140),
            dict(field='amount', headerName='المبلغ', width=120, **num), dict(field='who', headerName='الطرف', width=150), dict(field='state', headerName='الحالة', width=90), dict(field='note', headerName='ملاحظة', flex=1, minWidth=240, tooltipField='note')]
    return page('الحركات', 'كل حركة في حساب الشركة. الحركات الملغاة تبقى ظاهرة ولا تُحتسب.',
                html.Div([dmc.TextInput(id='money-search', placeholder='ابحث في الحركات', style={'flex': 1}, **{'aria-label': 'بحث'}), dmc.Button('تنزيل CSV', id='money-csv', variant='default')], style={'display': 'flex', 'gap': 8, 'marginBottom': 10}, className='noprint'),
                grid('money-grid', cols, data, csvExportParams={'fileName': 'roudhan-records.csv'}))


def members(user):
    tx = db.txns(); ym = lg.cur_month(); st = lg.member_status(ym, tx)
    rows = [[r.name, n3(r.monthly), str(r.months), n3(r.due), n3(r.paid), gain(r.balance, signed(r.balance, 1) if abs(r.balance) > .0005 else 'مسدّد'), n3(r.hist2025), n3(r.total)] for r in st.itertuples()]
    mx = lg.member_matrix(2026, tx).reindex(columns=range(1, 13), fill_value=0)
    mrows = [[n] + ['' if v == 0 else n3(v) for v in r] for n, r in mx.iterrows()]
    late = st[(st.balance < -0.0005) & st.active]; grp, _ = __import__('notify').reminders_text()
    items = []
    for r in late.itertuples():
        msg = lg.reminder_text(r.name, r.monthly, r.balance, ym); ph = ''.join(c for c in r.phone if c.isdigit())
        items.append(html.Div([html.B(f'{r.name} — متأخر {n3(-r.balance)} ر.ع'), html.Pre(msg, className='msg'),
                               html.A('إرسال واتساب', href=f'https://wa.me/{ph}?text={urllib.parse.quote(i18n.tr(msg))}', target='_blank', rel='noopener noreferrer', className='wa') if ph else dmc.Text('أضف رقم الواتساب في «الأعضاء والقواعد».', size='sm', c='dimmed')], className='card', style={'margin': '6px 0'}))
    return page('المساهمات', f'الاستحقاق شهري. المتأخر = المسدد − المستحق (حتى {lg.mlabel(ym)}).',
                cards([('الالتزام الشهري', n3(st[st.active].monthly.sum()), f'{int(st.active.sum())} أعضاء نشطين'), ('المتأخرات', n3(-late.balance.sum()) if len(late) else '0', ', '.join(late.name) or None, 'bad' if len(late) else 'ok'),
                       ('نسبة التحصيل', f'{lg.collection_rate():.0%}', 'منذ 2026'), ('التراكمي (2025+2026)', n3(st.total.sum()), None)]),
                section('حالة كل عضو', table(['العضو', 'الالتزام', 'أشهر', 'المستحق', 'المسدد', 'الرصيد', '2025', 'التراكمي'], rows, left=1)),
                section('جدول الاستلام 2026', table(['العضو'] + lg.MON, mrows, left=1)),
                section('رسالة الجروب', html.Pre(grp, className='msg', id='grp-msg'), html.Div([dcc.Clipboard(target_id='grp-msg', title='نسخ', style={'display': 'inline-block', 'fontSize': 22, 'margin': '0 6px'}),
                        html.A('فتح واتساب', href='https://wa.me/?text=' + urllib.parse.quote(i18n.tr(grp)), target='_blank', rel='noopener noreferrer', className='wa')]), helper='انسخ الرسالة أو افتح واتساب مباشرة.'),
                section('تذكير فردي', *(items or [dmc.Text('لا متأخرات حالياً.', c='dimmed')])))


def summary(user):
    ms = [m for m in lg.months_between('2025-01' if lg.y25() else '2026-01', lg.cur_month())][::-1]
    return page('الملخص الشهري', 'دخل ومصروف ورصيد حساب الشركة لأي شهر، مع نص جاهز للمشاركة.',
                dmc.Select(id='s-month', data=[{'value': m, 'label': lg.mlabel(m)} for m in ms], value=ms[1] if len(ms) > 1 else ms[0], allowDeselect=False, w=220, mb='md'),
                html.Div(id='s-body'))


def summary_body(ym):
    tx = db.txns(); s = lg.month_summary(ym, tx); st = lg.member_status(ym, tx); net = s['income'] - s['expense']
    fig = go.Figure(go.Bar(x=['الدخل', 'المصروف', 'الصافي'], y=[s['income'], s['expense'], net], marker_color=[GREEN, RED, BLUE]))
    mm = tx[(tx.category == 'members') & (tx.tdate.str[:7] == ym)]; paid = mm.groupby('member').amount.sum().to_dict()
    tb = lambda ser: [[a, n3(b)] for a, b in ser.items()]
    txt = lg.summary_text(s, st)
    return [cards([('الدخل', _fm(s['income']), None), ('المصروف', _fm(s['expense']), f'ثوابت {_fm(s["fixed"])} — مشاريع {_fm(s["projects"])}'), ('الصافي', _fm(net), None, 'ok' if net >= 0 else 'bad'), ('رصيد الحساب آخر الشهر', _fm(s['close']), f'أول الشهر {_fm(s["open"])}')]),
            html.Div([section('الدخل حسب البند', table(['البند', 'ر.ع'], tb(s['inc']))), section('المصروف حسب البند', table(['البند', 'ر.ع'], tb(s['out'])))], className='two'),
            html.Div([section('توزيع الصناديق الآن', table(['الصندوق', 'الرصيد'], [[lg.FUNDS[k], _fm(v)] for k, v in ((k, lg.funds(tx).get(k, 0)) for k in lg.FUND_ORDER)]), helper=f'رصيد الحساب: {_fm(lg.funds(tx)["bank"])}'), section('المصروف حسب الصندوق', fund_out_table(tx, ym))], className='two'),
            section('مساهمات الشهر', table(['العضو', 'الالتزام', 'المدفوع هذا الشهر', 'الحالة'], [[r.name, n3(r.monthly), n3(paid.get(r.name, 0)), 'مسدّد' if paid.get(r.name, 0) + 1e-9 >= r.monthly else 'لم يسدّد'] for r in st[st.active & (st.monthly > 0)].itertuples()], left=(0, 3))),
            section('الشهر في رسم', chart(fig, ['', 'ر.ع'], [['الدخل', _fm(s['income'])], ['المصروف', _fm(s['expense'])], ['الصافي', _fm(net)]], height=240, label='ملخص الشهر')),
            section('نص للمشاركة', html.Pre(txt, className='msg', id='s-msg'), html.Div([dcc.Clipboard(target_id='s-msg', title='نسخ', style={'display': 'inline-block', 'fontSize': 22, 'margin': '0 6px'}),
                    html.A('فتح واتساب', href='https://wa.me/?text=' + urllib.parse.quote(i18n.tr(txt)), target='_blank', rel='noopener noreferrer', className='wa')]))]


def funds(user):
    tx = db.txns(); f = lg.funds(tx)
    desc = {'farm': 'دخل تشغيلي − ثوابت − مصروف المزرعة − تغذية البيت والخيرية 70 شهرياً', 'emergency': '3,000 − ما سُحب لتغطية عجز المزرعة', 'projects': 'البيت المحمي والمانجو وإشراف الخال علي (مؤقت)',
            'cow': 'رأس مال بيع الأبقار − أعلاف وفحص', 'home': '+50 شهرياً − مصاريف البيت والمناسبات', 'charity': '+20 شهرياً − المساعدات'}
    rows = [[lg.FUNDS[k], gain(f[k] if k != 'emergency' else f[k] - 3000, _fm(f[k])), desc[k]] for k in ('farm', 'emergency', 'projects', 'cow', 'home', 'charity')]
    fm = lg.farm_monthly(tx); x = [lg.mlabel(m) for m in fm.ym]
    f1 = go.Figure([go.Bar(x=x, y=fm.income, name='دخل تشغيلي', marker_color=GREEN), go.Bar(x=x, y=fm.outflow, name='مصروف', marker_color=RED), line(x, fm.income - fm.outflow, 'صافي الشهر', ORANGE)]); f1.update_layout(barmode='group')
    f2 = go.Figure([go.Scatter(x=x, y=fm.balance, fill='tozeroy', name='رصيد المزرعة', line=dict(color=BLUE, width=3))])
    d = lg.signed(tx); d = d[(d.tdate >= lg.S('fund_base_date')) & (d.fund == 'farm') & (d.kind == 'out')]; d = d[d.category.map(lambda c: lg.CATS[c][3]) != 'تمرير']
    br = d.groupby('category').amount.sum().sort_values(); f3 = go.Figure(go.Bar(x=br.values, y=[lg.cat_label(c) for c in br.index], orientation='h', marker_color=RED)); f3.update_layout(hovermode='closest')
    return page('الصناديق والعجز', 'صحة الصناديق الخمسة وصندوق الأبقار، وكيف تراكم عجز المزرعة.',
                section('الأرصدة', table(['الصندوق', 'الرصيد', 'كيف يُحسب'], rows, left=(0, 2)), helper=f'عجز المزرعة {_fm(f["farm"])} يُغطّى من الطوارئ. الفرق النقدي غير الموزع مستبعد بقرارك.'),
                section('الدخل والمصروف شهرياً', chart(f1, ['الشهر', 'دخل', 'مصروف'], [[lg.mlabel(a), _fm(b), _fm(c)] for a, b, c in zip(fm.ym, fm.income, fm.outflow)], 320, 'دخل ومصروف المزرعة')),
                section('تراكم العجز', chart(f2, ['الشهر', 'الرصيد'], [[lg.mlabel(a), _fm(b)] for a, b in zip(fm.ym, fm.balance)], 300, 'رصيد المزرعة')),
                section('أين ذهب مصروف المزرعة (من مارس)', chart(f3, ['البند', 'ر.ع'], [[lg.cat_label(c), _fm(v)] for c, v in br.items()], 380, 'مصروف المزرعة حسب البند')))


# ---------- التصور
PRESETS = {'nothing': 'بدون أي إجراء (الالتزام الحالي)', 'enforce': 'التزام كامل بالمساهمات', 'rent': '+ تأجير السكن', 'workers': '+ تقليل عامل', 'custom': 'مخصص'}


def preset_params(key, rate):
    p = {'collection': 1.0, 'increase': 0.0, 'rent': 0.0, 'workers': list(lg.workers()), 'wage_cut': 0.0}
    if key == 'nothing': p['collection'] = rate
    if key in ('rent', 'workers'): p['rent'] = 350.0
    if key == 'workers':
        w = lg.workers(); p['workers'] = [n for n in w if n != min(w, key=w.get)] if len(w) > 1 else list(w)
    return p


def start_month(): return (lg.pd.Period(lg.cur_month(), 'M') + 1).strftime('%Y-%m')


def plan(user):
    rate = lg.collection_rate(); f, bank0, free0 = lg.start_state(); sm = start_month(); rows = []
    for key in ('nothing', 'enforce', 'rent', 'workers'):
        p = preset_params(key, rate); m = lg.metrics(lg.project(p, sm, bank0, free0)); need = lg.solve_increase(p, sm, bank0, free0, 'reserve')
        rows.append([PRESETS[key], lg.mlabel(m['zero']) if m['zero'] else 'لا يصفّر', omr(m['bank_2027']), omr(m['bank_2028']), omr(m['bank_2030']), '—' if need is None else n3(round(need, 1))])
    months = [{'value': m, 'label': lg.mlabel(m)} for m in lg.months_between(sm, '2029-12')]
    num = lambda k, label, v, **kw: dmc.NumberInput(id={'type': 'pj', 'k': k}, label=label, value=v, **{'thousandSeparator': ',', 'debounce': 400, **kw})
    sel = lambda k, label, v, data, **kw: dmc.Select(id={'type': 'pj', 'k': k}, label=label, value=v, data=data, allowDeselect=False, **kw)
    return page('تصور سداد العجز', f'«إذا ما عملنا شيء، متى يصفّر الحساب؟» تقدير يبدأ من أرصدة اليوم ({lg.mlabel(sm)} وما بعده). غيّر أي مدخل وتتبعه الأرقام.',
        section('مقارنة السيناريوهات', table(['السيناريو', 'يصفّر الحساب في', 'الرصيد 12-2027', 'الرصيد 12-2028', 'الرصيد 12-2030', 'زيادة كل عضو لاستعادة الطوارئ'], rows, left=1),
                helper='الأساس: اشتراكات 525، حشيش 222.5، ماء العزب 135، إيجار الغاز 125 حتى 6-2027. المصروف: رواتب 590، جمعية 400 حتى 12-2028، MG 100 حتى 8-2030، والدة 100، كهرباء 135، مزرعة 82، تغذية البيت والخيرية 70.'),
        section('جرّب خطتك', dmc.SegmentedControl(id='pj-preset', value='nothing', data=[{'value': k, 'label': v} for k, v in PRESETS.items()], mb='md', fullWidth=True),
                dmc.SimpleGrid([num('collection', 'نسبة التزام الأعضاء %', round(rate * 100), min=0, max=100, step=1), num('increase', 'زيادة كل عضو شهرياً', 0, min=0, max=500, step=5),
                                sel('inc_start', 'تبدأ الزيادة من', '2027-02', months), num('rent', 'إيجار السكن شهرياً', 0, min=0, max=3000, step=10), sel('rent_start', 'يبدأ التأجير من', '2027-04', months),
                                dmc.MultiSelect(id={'type': 'pj', 'k': 'workers'}, label='العمال المستمرون', value=list(lg.workers()), data=[{'value': n, 'label': n} for n in lg.workers()]), num('wage_cut', 'تخفيض الرواتب %', 0, min=0, max=50, step=5),
                                sel('gas_end', 'آخر شهر لإيجار الغاز', (recur.by_id('gas') or {}).get('end') or '2027-06', months), num('grass', 'دخل الحشيش شهرياً', 222.5, min=0, max=3000, step=10)], cols={'base': 1, 'sm': 3}), html.Div(id='pj-out')),
        section('سيناريوهات محفوظة', html.Div([dmc.TextInput(id='scenario-name', placeholder='الاسم، مثل: تأجير السكن + 40 لكل عضو', style={'flex': 1}, **{'aria-label': 'اسم السيناريو'}),
                dmc.Button('احفظ هذا السيناريو', id='scenario-save', variant='default')], style={'display': 'flex', 'gap': 8}, className='noprint') if user.role == 'admin' else None,
                html.Div(id='scenario-list', style={'marginTop': 12}), helper='يُحفظ حتى ثلاثة للمقارنة في اجتماع الشركة.'))


def params_from(values, rate):
    g = lambda k, d: values.get(k) if values.get(k) not in (None, '') else d
    st = lg.member_status(); a = st[st.active]
    return dict(collection=min(1.0, max(0.0, float(g('collection', rate * 100)) / 100)), increase=max(0.0, float(g('increase', 0))), inc_start=g('inc_start', '2027-02'), rent=max(0.0, float(g('rent', 0))),
                rent_start=g('rent_start', '2027-04'), workers=[w for w in (values.get('workers') or []) if w in lg.workers()], wage_cut=min(.5, max(0.0, float(g('wage_cut', 0)) / 100)), gas_end=g('gas_end', (recur.by_id('gas') or {}).get('end') or '2027-06'),
                grass=max(0.0, float(g('grass', 222.5))), commit=float(a.monthly.sum()), n_members=int((a.monthly > 0).sum()))


def plan_result(p):
    f, bank0, free0 = lg.start_state(); sm = start_month(); df = lg.project(p, sm, bank0, free0); m = lg.metrics(df)
    base = {**p, 'increase': 0}; n0, n1 = lg.solve_increase(base, sm, bank0, free0, 'nonneg'), lg.solve_increase(base, sm, bank0, free0, 'reserve')
    x = [lg.mlabel(v) for v in df.ym]; fig = go.Figure([line(x, df.bank, 'رصيد الحساب', BLUE), line(x, df.free, 'الطوارئ بعد التغطية (الهدف 3,000)', ORANGE, dash='dot')])
    fig.add_hline(y=0, line=dict(color=GREY, width=1)); fig.add_hline(y=3000, line=dict(color=GREEN, width=1, dash='dash'))
    fig2 = go.Figure([go.Bar(x=x, y=df.income, name='الدخل', marker_color=GREEN), go.Bar(x=x, y=df.outflow, name='المصروف', marker_color=RED), line(x, df.net, 'الصافي', ORANGE)]); fig2.update_layout(barmode='group')
    z = lg.mlabel(m['zero']) if m['zero'] else 'لا يصفّر'
    return html.Div([html.Div(cards([('يصفّر الحساب في', z, None, 'bad' if m['zero'] else 'ok'), ('أدنى رصيد', omr(m['min_bank']), 'ر.ع', 'bad' if m['min_bank'] < 0 else 'ok'), ('رصيد 12-2027', omr(m['bank_2027']), None), ('رصيد 12-2028', omr(m['bank_2028']), None),
                                    ('رصيد 12-2030', omr(m['bank_2030']), None), ('عودة الطوارئ 3,000', lg.mlabel(m['reserve_ok']) if m['reserve_ok'] else 'لا تعود', None, '' if m['reserve_ok'] else 'bad')]), style={'marginTop': 20}),
        note(f'لعدم نزول الحساب تحت الصفر حتى 2030: زيادة {"—" if n0 is None else n3(round(n0, 1))} ر.ع شهرياً لكل عضو ({p["n_members"]} أعضاء) من {lg.mlabel(p["inc_start"])}. ولاستعادة الطوارئ إلى 3,000 بحلول 12-2028: {"—" if n1 is None else n3(round(n1, 1))} ر.ع.', 'blue', 'كم نزيد؟'),
        section('رصيد الحساب شهرياً', chart(fig, ['الشهر', 'الحساب', 'الطوارئ'], [[a, omr(b), omr(c)] for a, b, c in zip(x, df.bank, df.free)], 340, 'توقع الرصيد')),
        section('الدخل والمصروف', chart(fig2, ['الشهر', 'دخل', 'مصروف'], [[a, omr(b), omr(c)] for a, b, c in zip(x, df.income, df.outflow)], 300, 'دخل ومصروف متوقع'))])


PAGES = {'/': ('🏠 الرئيسية', home), '/actions': ('✅ الإجراءات', actions.page_actions), '/fund': ('🗂️ حركة الصناديق', fundview.page_fund), '/history': ('🗃️ سجل 2025', history.page_history), '/money': ('📒 الحركات', money), '/members': ('👥 المساهمات', members), '/summary': ('📊 الملخص الشهري', summary), '/cashflow': ('💵 التدفق النقدي', treasury.cashflow), '/funds': ('⚖️ الصناديق والعجز', funds), '/support': ('🤝 دعم الصناديق', treasury.support), '/plan': ('🔮 تصور سداد العجز', plan)}
