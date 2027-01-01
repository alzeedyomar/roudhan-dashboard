"""صفحات المدير: التحديث الشهري، تصحيح حركة، الأعضاء والقواعد، الدخول، البيانات."""
import base64, datetime as dt, json, secrets
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update
from flask_login import current_user
import auth, db, logic as lg, notify
from ui import cards, grid, note, omr, page, section, table

CATS_ENTRY = [k for k in lg.CATS if k != 'members']
LABELS = {k: v[0] for k, v in lg.CATS.items()}
import i18n
BY_LABEL = {v: k for k, v in LABELS.items()}
BY_LABEL.update({i18n._one(v): k for k, v in LABELS.items()})


def money(v):
    try:
        d = Decimal(str(v).replace(',', '').strip())
    except InvalidOperation as exc:
        raise ValueError(f"'{v}' ليس رقماً") from exc
    if not d.is_finite():
        raise ValueError(f"'{v}' ليس رقماً")
    return d.quantize(Decimal('0.001'), ROUND_HALF_UP)


def parse_month(t):
    try:
        return dt.datetime.strptime((t or '').strip(), '%Y-%m').strftime('%Y-%m')
    except ValueError as exc:
        raise ValueError('اكتب الشهر هكذا: 2027-01') from exc


def last_month():
    t = db.txns(True)
    return t.tdate.str[:7].max() if len(t) else lg.cur_month()


def next_month():
    return (lg.pd.Period(last_month(), 'M') + 1).strftime('%Y-%m')


def select_col(field, name, values, **kw):
    return dict(field=field, headerName=name, editable=True, cellEditor='agSelectCellEditor', cellEditorParams={'values': values}, filter=False, sortable=False, **kw)


def blank():
    return dict(category=i18n.tr(LABELS['farm']), day='', member='', party='', amount=None, note='')


# ---------------------------------------------------------------- التحديث الشهري
import recur


def tick(kind, key, name, sub, amount, checked, hint=None):
    """صف قابل للتأشير: خانة + اسم + مبلغ قابل للتعديل."""
    return html.Div([dmc.Checkbox(id={'type': kind + '-on', 'k': key}, checked=checked, size='lg'),
                     html.Div([html.Div(name, className='tk-name'), html.Div(hint or sub, className='tk-sub')], className='tk-main'),
                     dmc.NumberInput(id={'type': kind + '-amt', 'k': key}, value=amount, min=0, decimalScale=3, hideControls=True, w=104, suffix=' ر.ع')], className='tick' + ('' if checked else ' off'))


def update(user):
    month = next_month(); a = lg.member_status(month)
    act = a[a.active & (a.monthly > 0)]
    mrows = [tick('mp', r.name, r.name, (f'التزام {lg.n3(r.monthly)} · متأخر {lg.n3(-r.balance)}' if r.balance < -0.0005 else f'التزام {lg.n3(r.monthly)}'), float(r.monthly), True) for r in act.itertuples()]
    fin = recur.due(month, 'in'); fout = recur.due(month, 'out')
    irows = [tick('fi', i['id'], i['name'], i.get('note') or '', float(i['amount']), float(i['amount']) > 0, hint=('متوقف حالياً' if float(i['amount']) == 0 else i.get('note'))) for i in fin]
    orows = [tick('fo', i['id'], i['name'], i.get('note') or '', float(i['amount']), float(i['amount']) > 0) for i in fout]
    mem = db.members()
    edit = dict(editable=True, filter=False, sortable=False)
    small = dict(options={'pagination': False, 'domLayout': 'autoHeight', 'singleClickEdit': True, 'stopEditingWhenCellsLoseFocus': True}, style={'width': '100%', 'height': None})
    return page('التحديث الشهري', 'أؤشر ما دُفع وما استُلم، راجع الملخص ثم انشر. لا يُحفظ شيء قبل النشر.',
        html.Div([dmc.TextInput(id='mu-month', label='الشهر (سنة-شهر)', value=month, w=170), html.Div(id='mu-live', className='live')], className='mu-top'),
        section('1. مساهمات الأعضاء', html.Div(mrows, className='ticks'), helper='ألغِ التأشير عمّن لم يدفع. عدّل المبلغ إن اختلف.'),
        section('2. الدخل الثابت', html.Div(irows or [dmc.Text('لا بنود.', c='dimmed')], className='ticks'), helper='مثل إيجار الغاز. إيجار السكن متوقف (صفر) حتى تضع له مبلغاً في الإعدادات.'),
        section('3. المصروف الثابت', html.Div(orows or [dmc.Text('لا بنود.', c='dimmed')], className='ticks'), helper='رواتب العمال والكهرباء والأقساط. عدّل الكهرباء حسب الفاتورة، وأزل التأشير عمّا لم يُدفع.'),
        section('4. دخل أو مصروف آخر', grid('mu-entries', [select_col('category', 'البند', [i18n.tr(LABELS[k]) for k in CATS_ENTRY], width=230), dict(field='day', headerName='اليوم', width=80, **edit), select_col('member', 'العضو (اختياري)', [''] + list(mem.name), width=140),
                                  dict(field='party', headerName='الطرف / المستفيد', width=170, **edit), dict(field='amount', headerName='المبلغ', width=120, **edit), dict(field='note', headerName='ملاحظة', flex=1, minWidth=200, **edit)], [blank()], **small),
                dmc.Button('أضف سطراً', id='mu-add', variant='default', mt='sm'), helper='للمشاريع والخيرية والبيت والمصاريف غير المعتادة. الصندوق يتحدد من البند. اترك المبلغ فارغاً لتخطي السطر.'),
        section('5. مطابقة البنك', dmc.NumberInput(id='mu-bank', label='رصيد تطبيق البنك (ر.ع)', value=None, decimalScale=3, thousandSeparator=',', w=260), dmc.TextInput(id='mu-reason', label='السبب، فقط إن اختلف البنك عن السجلات', mt='sm')),
        section('6. المراجعة والنشر', dmc.Group([dmc.Button('افحص هذا الشهر', id='mu-check', size='md'), dmc.Button('انشر', id='mu-publish', color='green', disabled=True, size='md')]), html.Div(id='mu-review', style={'marginTop': 14})))


def prepare(month_text, mp_on, mp_k, mp_amt, fi_on, fi_k, fi_amt, fo_on, fo_k, fo_amt, entries, bank, reason):
    errors, warnings, rows = [], [], []
    try:
        month = parse_month(month_text)
    except ValueError as exc:
        return dict(errors=[str(exc)], warnings=[], rows=[], month=None, cash=None, bank=None)
    m = db.one('SELECT locked FROM months WHERE month=:m', m=month)
    if m and m[0]:
        errors.append(f'{lg.mlabel(month)} منشور ومقفل. أعد فتحه من «البيانات» أولاً.')
    elif month > next_month():
        errors.append(f'{lg.mlabel(next_month())} لم يُنشر بعد. انشر الأشهر بالترتيب.')

    def add(cat, amount, **k):
        label = LABELS.get(cat, cat)
        try:
            a = money(amount if amount not in (None, '') else 0)
        except ValueError as exc:
            errors.append(f'{label}: {exc}.'); return
        if a < 0:
            errors.append(f'{label}: المبلغ لا يقل عن صفر.')
        elif a:
            rows.append(dict(tdate=f'{month}-{k.get("day") or "01"}', kind=lg.CATS[cat][1], category=cat, amount=a, member=k.get('member') or '', party=k.get('party') or '', note=(k.get('note') or '').strip()[:1000]))
    mem = set(db.members().name)
    for on, k, a in zip(mp_on or [], mp_k or [], mp_amt or []):
        name = k['k']
        if name not in mem:
            errors.append('تغيّرت قائمة الأعضاء. أعد تحميل الصفحة.'); continue
        if on:
            add('members', a, member=name, party=name)
        else:
            warnings.append(f'{name} غير مؤشّر كمسدّد.')
    fixed = {i['id']: i for i in recur.items()}
    for kind, ons, ks, amts in (('in', fi_on, fi_k, fi_amt), ('out', fo_on, fo_k, fo_amt)):
        for on, k, a in zip(ons or [], ks or [], amts or []):
            it = fixed.get(k['k'])
            if not it:
                errors.append('تغيّرت البنود الثابتة. أعد تحميل الصفحة.'); continue
            if on:
                add(it['cat'], a, party=it.get('party') or it['name'], note=f'{it["name"]} — {lg.mlabel(month)}')
            elif float(it['amount']) > 0:
                warnings.append(f'«{it["name"]}» غير مؤشّر: ' + ('لم يُستلم هذا الشهر.' if kind == 'in' else 'لم يُدفع هذا الشهر.'))
    already = db.txns(); already = already[already.tdate.str[:7] == month]
    for r in rows:
        dup = already[(already.category == r['category']) & ((already.member == r['member']) if r['category'] == 'members' else (already.party == r['party']))]
        if len(dup):
            errors.append(f'«{r["party"] or r["member"]}» لديه {LABELS[r["category"]]} مسجّل في {lg.mlabel(month)}. ألغِ تأشيره.')
    for e in entries or []:
        if e.get('amount') in (None, ''):
            continue
        cat = BY_LABEL.get(e.get('category'))
        if not cat or cat == 'members':
            errors.append(f"'{e.get('category')}' بند غير معروف."); continue
        day = str(e.get('day') or '').strip()
        if day and not (day.isdigit() and 1 <= int(day) <= 28):
            errors.append('اليوم يكون بين 1 و28.'); continue
        add(cat, e['amount'], member=e.get('member'), party=e.get('party'), note=e.get('note'), day=day.zfill(2) if day else None)
        if not (e.get('note') or '').strip() and cat in ('char', 'home', 'event', 'unk', 'small'):
            warnings.append(f'«{LABELS[cat]}» بلا ملاحظة.')
    cash = Decimal(str(round(lg.bank_balance(), 3))) + sum((r['amount'] if r['kind'] == 'in' else -r['amount']) for r in rows)
    if cash < 0:
        warnings.append('رصيد الحساب سيصبح بالسالب.')
    if bank in (None, ''):
        errors.append('اكتب رصيد البنك في الخطوة 5.'); bank = None
    else:
        bank = money(bank)
        if bank != cash and not (reason or '').strip():
            errors.append(f'البنك يُظهر {omr(bank, 3)} والسجلات تعطي {omr(cash, 3)}. صحّح الفرق {omr(bank - cash, 3)} أو اكتب السبب في الخطوة 5.')
    return dict(errors=list(dict.fromkeys(errors)), warnings=list(dict.fromkeys(warnings)), rows=rows, month=month, cash=cash, bank=bank)


FORM = [State('mu-month', 'value'), State({'type': 'mp-on', 'k': ALL}, 'checked'), State({'type': 'mp-on', 'k': ALL}, 'id'), State({'type': 'mp-amt', 'k': ALL}, 'value'),
        State({'type': 'fi-on', 'k': ALL}, 'checked'), State({'type': 'fi-on', 'k': ALL}, 'id'), State({'type': 'fi-amt', 'k': ALL}, 'value'),
        State({'type': 'fo-on', 'k': ALL}, 'checked'), State({'type': 'fo-on', 'k': ALL}, 'id'), State({'type': 'fo-amt', 'k': ALL}, 'value'),
        State('mu-entries', 'rowData'), State('mu-bank', 'value'), State('mu-reason', 'value')]


@callback(Output('mu-live', 'children'), Input({'type': 'mp-on', 'k': ALL}, 'checked'), Input({'type': 'mp-amt', 'k': ALL}, 'value'), Input({'type': 'fi-on', 'k': ALL}, 'checked'), Input({'type': 'fi-amt', 'k': ALL}, 'value'),
          Input({'type': 'fo-on', 'k': ALL}, 'checked'), Input({'type': 'fo-amt', 'k': ALL}, 'value'))
def live_totals(mo, ma, io, ia, oo, oa):
    tot = lambda on, am: sum(float(a or 0) for o, a in zip(on or [], am or []) if o)
    i, o = tot(mo, ma) + tot(io, ia), tot(oo, oa)
    return [html.Div([html.Span('دخل'), html.B(omr(i, 1))], className='lv in'), html.Div([html.Span('مصروف'), html.B(omr(o, 1))], className='lv out'), html.Div([html.Span('الصافي'), html.B(omr(i - o, 1))], className='lv ' + ('in' if i >= o else 'out'))]


@callback(Output('mu-entries', 'rowData'), Input('mu-add', 'n_clicks'), State('mu-entries', 'rowData'), prevent_initial_call=True)
@auth.admin_only
def add_line(_, rows):
    return (rows or []) + [blank()]


@callback(Output('mu-review', 'children'), Output('mu-publish', 'disabled'), Input('mu-check', 'n_clicks'), *FORM, prevent_initial_call=True)
@auth.admin_only
def check(_, *form):
    r = prepare(*form); out = []
    if r['errors']:
        out.append(note(html.Ul([html.Li(e) for e in r['errors']]), 'red', 'صحّح هذا أولاً'))
    if r['warnings']:
        out.append(note(html.Ul([html.Li(w) for w in r['warnings']]), 'yellow', 'راجع من فضلك'))
    if r['month']:
        cash0 = lg.bank_balance(); into = sum(x['amount'] for x in r['rows'] if x['kind'] == 'in'); gone = sum(x['amount'] for x in r['rows'] if x['kind'] == 'out')
        out += [cards([('الرصيد قبل', omr(cash0, 3), None), ('دخل', omr(into, 3), None), ('صرف', omr(gone, 3), None), ('الرصيد بعد', omr(r['cash'], 3), f'البنك: {omr(r["bank"], 3)}' if r['bank'] is not None else 'لم يُكتب رصيد البنك')]),
                table(['البند', 'الصندوق', 'الطرف', 'المبلغ', 'ملاحظة'], [[LABELS[x['category']], lg.FUNDS[lg.CATS[x['category']][2]], x['member'] or x['party'] or '', ('+' if x['kind'] == 'in' else '−') + omr(x['amount'], 3), x['note'] or ''] for x in r['rows']], left=(0, 1, 2, 4))]
        if not r['errors']:
            out.append(dmc.Text(f'النشر يقفل {lg.mlabel(r["month"])} ويراه كل الأعضاء.', mt='sm'))
    return out, bool(r['errors'])


@callback(Output('mu-review', 'children', allow_duplicate=True), Output('mu-publish', 'disabled', allow_duplicate=True), Input('mu-publish', 'n_clicks'), *FORM, prevent_initial_call=True)
@auth.admin_only
def publish(_, *form):
    r = prepare(*form)
    if r['errors']:
        return note(html.Ul([html.Li(e) for e in r['errors']]), 'red', 'لم يُنشر'), True
    who, m = current_user.username, r['month']
    with db.engine.begin() as c:
        from sqlalchemy import text
        for x in r['rows']:
            c.execute(text("INSERT INTO transactions (tdate,kind,amount,category,member,party,note,source,cancelled,created_by,created_at) VALUES (:tdate,:kind,:amount,:category,:member,:party,:note,'تحديث شهري',0,:by,:t)"),
                      {**x, 'amount': float(x['amount']), 'by': who, 't': db.now()})
        c.execute(text('DELETE FROM months WHERE month=:m'), {'m': m})
        c.execute(text('INSERT INTO months (month,locked,bank_balance,note) VALUES (:m,1,:b,:n)'), {'m': m, 'b': float(r['bank']), 'n': (form[-1] or '').strip()[:300] or None})
    db.log(who, f'نشر {lg.mlabel(m)}: {len(r["rows"])} حركة، الرصيد {omr(r["cash"], 3)}، البنك {omr(r["bank"], 3)}')
    return note(f'نُشر {lg.mlabel(m)} وقُفل.', 'green', 'تم'), True


# ---------------------------------------------------------------- تصحيح حركة
def records(user):
    t = db.txns(True).sort_values(['tdate', 'id'], ascending=False)
    data = [dict(id=int(r.id), tdate=r.tdate, cat=lg.cat_label(r.category), who=r.party or r.member or '', amount=r.amount, state='ملغاة' if r.cancelled else '', note=r.note) for r in t.itertuples()]
    cols = [dict(field='id', headerName='الرقم', width=110, checkboxSelection=True), dict(field='tdate', headerName='التاريخ', width=115), dict(field='cat', headerName='البند', width=190), dict(field='who', headerName='الطرف', width=140),
            dict(field='amount', headerName='ر.ع', width=110, type='rightAligned'), dict(field='state', headerName='الحالة', width=100), dict(field='note', headerName='ملاحظة', flex=1, minWidth=220)]
    return page('تصحيح حركة', 'لا تُحذف الحركات. تُلغى الخاطئة بسبب، ثم تُضاف الصحيحة من التحديث الشهري. تبقى الملغاة في سجل التغييرات.',
                grid('rec-grid', cols, data, options={'rowSelection': 'single'}),
                html.Div([dmc.TextInput(id='rec-reason', placeholder='سبب إلغاء الحركة المحددة', style={'flex': 1}, **{'aria-label': 'السبب'}), dmc.Button('إلغاء الحركة', id='rec-cancel', color='red', variant='light')], style={'display': 'flex', 'gap': 8, 'marginTop': 12}), html.Div(id='rec-out'))


@callback(Output('rec-out', 'children'), Input('rec-cancel', 'n_clicks'), State('rec-grid', 'selectedRows'), State('rec-reason', 'value'), prevent_initial_call=True)
@auth.admin_only
def cancel(_, chosen, reason):
    if not chosen or not (reason or '').strip():
        return note('اختر حركة واكتب السبب.')
    r = db.one('SELECT tdate,category,amount,COALESCE(cancelled,0) FROM transactions WHERE id=:i', i=int(chosen[0]['id']))
    if not r:
        return note('الحركة غير موجودة.')
    if r[3]:
        return note('هذه الحركة ملغاة مسبقاً.')
    m = db.one('SELECT locked FROM months WHERE month=:m', m=r[0][:7])
    if m and m[0]:
        return note(f'{lg.mlabel(r[0][:7])} مقفل. أعد فتحه من «البيانات» أولاً.')
    db.cancel_txn(chosen[0]['id'])
    db.log(current_user.username, f'إلغاء الحركة {chosen[0]["id"]}: {r[0]}، {lg.cat_label(r[1])}، {r[2]}. السبب: {reason.strip()}')
    return note('أُلغيت الحركة. أعد تحميل الصفحة لرؤية الأرقام الجديدة.', 'green')


# ---------------------------------------------------------------- الأعضاء والقواعد
def people(user):
    m = db.members(); m['end_month'] = m['end_month'].fillna('').astype(str); m['phone'] = m['phone'].fillna('').astype(str)
    edit = dict(editable=True, filter=False, sortable=False)
    cols = [dict(field='name', headerName='العضو', width=130), dict(field='monthly', headerName='الالتزام الشهري', width=150, **edit), dict(field='start_month', headerName='يبدأ (سنة-شهر)', width=150, **edit),
            dict(field='end_month', headerName='ينتهي (سنة-شهر)', width=150, **edit), dict(field='opening_credit', headerName='رصيد افتتاحي', width=140, **edit), dict(field='phone', headerName='واتساب مع رمز الدولة', flex=1, minWidth=190, **edit)]
    return page('الأعضاء والقواعد', 'غيّر الالتزام أو أضف رقم واتساب. التغيير يسري على الحسابات فوراً.',
        section('الأعضاء', grid('mem-grid', cols, m[['name', 'monthly', 'start_month', 'end_month', 'opening_credit', 'phone']].to_dict('records'), options={'pagination': False, 'domLayout': 'autoHeight', 'singleClickEdit': True}, style={'height': None}),
                dmc.Button('احفظ الأعضاء', id='mem-save', mt='sm'), html.Div(id='mem-out'), helper='اترك «ينتهي» فارغاً للعضو المستمر. أرقام الواتساب بصيغة 968XXXXXXXX.'),
        section('البنود الشهرية الثابتة', grid('rc-grid', rc_cols(), recur.items(), options={'pagination': False, 'domLayout': 'autoHeight', 'singleClickEdit': True}, style={'height': None}),
                dmc.Group([dmc.Button('احفظ البنود', id='rc-save'), dmc.Button('أضف بنداً', id='rc-add', variant='default'), dmc.Button('أضف عاملاً', id='rc-add-w', variant='default')], mt='sm'), html.Div(id='rc-out'),
                helper='تظهر هذه البنود مؤشَّرة في التحديث الشهري. المبلغ صفر = متوقف (مثل إيجار السكن). «ينتهي» فارغ = مستمر. النوع: in دخل، out مصروف. التصنيف مفتاح البند (wage, mom, elec, mg, jam, gas, rent...).'),
        section('عضو جديد', dmc.SimpleGrid([dmc.TextInput(id='nm-name', label='الاسم'), dmc.NumberInput(id='nm-monthly', label='الالتزام الشهري', min=0), dmc.TextInput(id='nm-start', label='يبدأ من', value=lg.cur_month())], cols={'base': 1, 'sm': 3}), dmc.Button('أضف', id='nm-add', mt='sm', variant='default'), html.Div(id='nm-out')),
        section('فرضيات', dmc.SimpleGrid([dmc.NumberInput(id='as-home', label='تغذية صندوق البيت شهرياً', value=lg.S('home_alloc'), min=0), dmc.NumberInput(id='as-char', label='تغذية صندوق الخيرية شهرياً', value=lg.S('charity_alloc'), min=0),
                dmc.TextInput(id='as-days', label='أيام التذكير من الشهر', value=str(lg.S('reminder_days')))], cols={'base': 1, 'sm': 3}), dmc.Button('احفظ', id='as-save', mt='sm'), html.Div(id='as-out')))


def rc_cols():
    e = dict(editable=True, filter=False, sortable=False)
    return [dict(field='name', headerName='البند', width=200, **e), dict(field='kind', headerName='النوع', width=90, cellEditor='agSelectCellEditor', cellEditorParams={'values': ['in', 'out']}, **e), dict(field='cat', headerName='التصنيف', width=110, **e),
            dict(field='amount', headerName='المبلغ', width=110, **e), dict(field='party', headerName='الطرف', width=140, **e), dict(field='start', headerName='يبدأ', width=110, **e), dict(field='end', headerName='ينتهي', width=110, **e), dict(field='note', headerName='ملاحظة', flex=1, minWidth=200, **e)]


@callback(Output('rc-grid', 'rowData'), Input('rc-add', 'n_clicks'), Input('rc-add-w', 'n_clicks'), State('rc-grid', 'rowData'), prevent_initial_call=True)
@auth.admin_only
def rc_add(_, __, rows):
    w = ctx.triggered_id == 'rc-add-w'
    return (rows or []) + [dict(id=('w_' if w else 'n') + secrets.token_hex(3), name='راتب عامل جديد' if w else 'بند جديد', kind='out', cat='wage' if w else 'small', amount=0, party='اسم العامل' if w else '', start=lg.cur_month(), end='', note='')]


@callback(Output('rc-out', 'children'), Input('rc-save', 'n_clicks'), State('rc-grid', 'rowData'), prevent_initial_call=True)
@auth.admin_only
def rc_save(_, rows):
    out = []
    try:
        for r in rows or []:
            k = r.get('kind')
            if k not in ('in', 'out') or r.get('cat') not in lg.CATS or lg.CATS[r['cat']][1] != k or r['cat'] == 'members':
                raise ValueError(f"«{r.get('name')}»: نوع أو تصنيف غير صحيح")
            a = float(money(r.get('amount') or 0))
            if a < 0:
                raise ValueError(f"«{r.get('name')}»: المبلغ سالب")
            st = parse_month(r.get('start')); en = parse_month(r['end']) if (r.get('end') or '').strip() else ''
            out.append(dict(id=str(r.get('id') or 'n' + secrets.token_hex(3)), name=str(r.get('name') or '').strip()[:80] or 'بند', kind=k, cat=r['cat'], amount=a, party=str(r.get('party') or '').strip()[:80], start=st, end=en, note=str(r.get('note') or '').strip()[:200]))
    except (ValueError, TypeError) as exc:
        return note(str(exc))
    recur.save(out)
    db.log(current_user.username, f'تعديل البنود الثابتة ({len(out)} بنداً)')
    return note('تم الحفظ. أعد تحميل صفحة التحديث الشهري.', 'green')


@callback(Output('mem-out', 'children'), Input('mem-save', 'n_clicks'), State('mem-grid', 'rowData'), prevent_initial_call=True)
@auth.admin_only
def save_members(_, rows):
    try:
        for r in rows or []:
            if r.get('start_month'):
                parse_month(r['start_month'])
            if r.get('end_month'):
                parse_month(r['end_month'])
            db.run('UPDATE members SET monthly=:a,start_month=:b,end_month=:c,opening_credit=:d,phone=:e WHERE name=:n', a=float(r.get('monthly') or 0), b=r.get('start_month'), c=(r.get('end_month') or None),
                   d=float(r.get('opening_credit') or 0), e=''.join(ch for ch in str(r.get('phone') or '') if ch.isdigit() or ch == '+')[:20], n=r['name'])
    except (ValueError, TypeError) as exc:
        return note(str(exc))
    db.log(current_user.username, 'تعديل بيانات الأعضاء')
    return note('تم الحفظ.', 'green')


@callback(Output('nm-out', 'children'), Input('nm-add', 'n_clicks'), State('nm-name', 'value'), State('nm-monthly', 'value'), State('nm-start', 'value'), prevent_initial_call=True)
@auth.admin_only
def add_member(_, name, monthly, start):
    name = (name or '').strip()
    try:
        s = parse_month(start)
    except ValueError as exc:
        return note(str(exc))
    if not name or db.one('SELECT 1 FROM members WHERE name=:n', n=name):
        return note('اكتب اسماً جديداً.')
    db.run("INSERT INTO members (name,monthly,start_month,end_month,opening_credit,hist2025,phone) VALUES (:n,:m,:s,NULL,0,0,'')", n=name, m=float(monthly or 0), s=s)
    db.log(current_user.username, f'إضافة العضو {name}')
    return note('أُضيف العضو. أعد تحميل الصفحة.', 'green')


@callback(Output('as-out', 'children'), Input('as-save', 'n_clicks'), State('as-home', 'value'), State('as-char', 'value'), State('as-days', 'value'), prevent_initial_call=True)
@auth.admin_only
def save_assump(_, h, c, d):
    days = ','.join(x.strip() for x in (d or '').split(',') if x.strip().isdigit() and 1 <= int(x) <= 28)
    if h is None or c is None or not days:
        return note('اكتب القيم وأياماً بين 1 و28.')
    db.set_setting('home_alloc', float(h)); db.set_setting('charity_alloc', float(c)); db.set_setting('reminder_days', days)
    db.log(current_user.username, f'فرضيات: بيت {h}، خيرية {c}، تذكير {days}')
    return note('تم الحفظ.', 'green')


# ---------------------------------------------------------------- الدخول
def users(user):
    rows = [[r.username, auth.ROLES.get(r.role, r.role), 'يعمل' if r.active else 'متوقف', 'عليه اختيار كلمة مرور' if r.must_change else ''] for r in db.q('SELECT username,role,active,must_change FROM users ORDER BY username').itertuples()]
    return page('حسابات الدخول', 'المدير وحده ينشئ حساباً. الحساب الجديد يأخذ كلمة مرور أولى تظهر مرة واحدة، ويغيّرها صاحبها عند أول دخول.',
        table(['المستخدم', 'الدور', 'الدخول', ''], rows, left=4),
        section('إضافة حساب أو كلمة مرور أولى جديدة', dmc.SimpleGrid([dmc.TextInput(id='user-name', label='اسم المستخدم'), dmc.Select(id='user-role', allowDeselect=False, label='الدور', value='member',
                data=[{'value': 'member', 'label': 'عضو: يرى كل الصفحات'}, {'value': 'viewer', 'label': 'مطّلع: الرئيسية والصناديق والتصور فقط'}, {'value': 'admin', 'label': 'مدير: يعدّل السجلات'}])], cols={'base': 1, 'sm': 2}),
                dmc.Group([dmc.Button('إنشاء أو إعادة ضبط', id='user-save'), dmc.Button('إيقاف الدخول', id='user-off', variant='default')], mt='sm'), html.Div(id='user-out')))


@callback(Output('user-out', 'children'), Input('user-save', 'n_clicks'), Input('user-off', 'n_clicks'), State('user-name', 'value'), State('user-role', 'value'), prevent_initial_call=True)
@auth.admin_only
def save_user(_a, _b, name, role):
    name = (name or '').strip().lower()
    if not name or role not in auth.ROLES:
        return note('اكتب اسم المستخدم واختر الدور.')
    if name == current_user.username:
        return note('غيّر كلمة مرورك من القائمة. لا يمكن تغيير دورك هنا.')
    u = db.one('SELECT id FROM users WHERE username=:u', u=name)
    if ctx.triggered_id == 'user-off':
        if not u:
            return note('لا يوجد حساب بهذا الاسم.')
        db.run('UPDATE users SET active=0, session_key=:s WHERE id=:i', s=secrets.token_hex(8), i=u[0])
        db.log(current_user.username, f'إيقاف حساب {name}')
        return note(f'{name} لم يعد يستطيع الدخول.', 'green')
    first = '-'.join(secrets.token_hex(2) for _ in range(4))
    if not u:
        db.run("INSERT INTO users (username,password_hash,role,active,must_change,session_key) VALUES (:u,'',:r,1,1,'')", u=name, r=role)
        u = db.one('SELECT id FROM users WHERE username=:u', u=name)
    db.run('UPDATE users SET role=:r, active=1 WHERE id=:i', r=role, i=u[0])
    auth.set_password(u[0], first, True)
    db.log(current_user.username, f'إنشاء أو إعادة ضبط حساب {name} ({auth.ROLES[role]})')
    return note(html.Div([html.Div('سلّم كلمة المرور الأولى لصاحبها بشكل خاص. لن تظهر مرة أخرى.'), html.Code(first, style={'fontSize': 17})]), 'green', name)


# ---------------------------------------------------------------- البيانات والسجل
def data(user):
    rows = [[(dt.datetime.fromisoformat(h.at) + dt.timedelta(hours=4)).strftime('%d-%m-%Y %H:%M'), h.who, h.what] for h in db.q('SELECT at,who,what FROM change_history ORDER BY id DESC LIMIT 200').itertuples()]
    has = db.has_data(); ch = notify.channels(); cron = 'مضبوط' if __import__('os').environ.get('CRON_TOKEN') else 'غير مضبوط'
    return page('البيانات', 'نزّل نسخة احتياطية كل شهر. الملف نفسه يمكن استيراده من جديد.',
        section('نسخة احتياطية', html.A('تنزيل كل بيانات الشركة (JSON)', href='/admin/export')) if has else None,
        section('استيراد ملف البيانات', dcc.Upload(id='import-file', children=html.Div('اختر الملف roudhan_seed.json أو نسخة احتياطية، أو أسقطه هنا'), accept='.json', max_size=20_000_000,
                style={'border': '1px dashed #999', 'borderRadius': 8, 'padding': 24, 'textAlign': 'center', 'cursor': 'pointer'}),
                dmc.Checkbox(id='import-sure', label='استبدل كل بيانات الشركة في التطبيق بهذا الملف', mt='sm', checked=not has), html.Div(id='import-out'), helper='حسابات الدخول وسجل التغييرات تبقى كما هي.'),
        section('إعادة فتح شهر', dmc.Group([dmc.TextInput(id='open-month', placeholder='2026-12', w=130, **{'aria-label': 'الشهر'}), dmc.TextInput(id='open-reason', placeholder='السبب', w=300, **{'aria-label': 'السبب'}), dmc.Button('أعد الفتح', id='open-save', variant='default')]),
                html.Div(id='open-out'), helper='الشهر المفتوح يقبل التصحيح. النشر مجدداً يقفله.'),
        section('التذكيرات التلقائية', dmc.Text(f'تيليجرام: {"مفعّل" if ch["telegram"] else "غير مفعّل"} — بريد: {"مفعّل" if ch["email"] else "غير مفعّل"} — رمز الجدولة: {cron}.', size='sm'),
                dmc.Button('أرسل التذكير الآن', id='send-rem', variant='default', mt='sm'), html.Div(id='send-out'),
                helper='للتشغيل التلقائي اجعل خدمة جدولة مجانية تطلب يومياً /cron/daily?token=CRON_TOKEN. بدونها استخدم أزرار واتساب في صفحة المساهمات.'),
        section('سجل التغييرات', table(['الوقت (مسقط)', 'من', 'ماذا'], rows, left=3)))


@callback(Output('import-out', 'children'), Input('import-file', 'contents'), State('import-sure', 'checked'), prevent_initial_call=True)
@auth.admin_only
def import_file(contents, sure):
    if not contents:
        return no_update
    if not sure:
        return note('علّم المربع أولاً لأن الاستيراد يستبدل البيانات، ثم اختر الملف من جديد.')
    try:
        seed = json.loads(base64.b64decode(contents.split(',', 1)[1]).decode('utf-8'))
        assert isinstance(seed.get('transactions'), list) and isinstance(seed.get('members'), list)
        for t in seed['transactions']:
            assert t['category'] in lg.CATS and t['kind'] in ('in', 'out') and float(t['amount']) >= 0
        db.import_seed(seed, True, current_user.username)
        db.lock_imported_months()
    except Exception:
        return note('لم يتغير شيء. تعذّرت قراءة الملف كبيانات شركة روضان.', 'red')
    bank = lg.bank_balance()
    return note(f'تم استيراد {len(seed["transactions"])} حركة. رصيد الحساب {omr(bank, 3)} ر.ع.', 'green')


@callback(Output('open-out', 'children'), Input('open-save', 'n_clicks'), State('open-month', 'value'), State('open-reason', 'value'), prevent_initial_call=True)
@auth.admin_only
def reopen(_, text, reason):
    try:
        m = parse_month(text)
    except ValueError as exc:
        return note(str(exc))
    if not (reason or '').strip():
        return note('اكتب السبب.')
    if not db.one('SELECT 1 FROM months WHERE month=:m', m=m):
        return note(f'{lg.mlabel(m)} لا حركات له.')
    db.run('UPDATE months SET locked=0 WHERE month=:m', m=m)
    db.log(current_user.username, f'إعادة فتح {lg.mlabel(m)}. السبب: {reason.strip()}')
    return note(f'{lg.mlabel(m)} مفتوح.', 'green')


@callback(Output('send-out', 'children'), Input('send-rem', 'n_clicks'), prevent_initial_call=True)
@auth.admin_only
def send_now(_):
    txt, n = notify.reminders_text(); res = notify.send(txt, 'تذكير مساهمات روضان')
    return note('أُرسل: ' + json.dumps(res, ensure_ascii=False), 'green') if res else note('لا توجد قناة إرسال مفعّلة. استخدم أزرار واتساب في صفحة المساهمات.')


PAGES = {'/admin': ('التحديث الشهري', update), '/admin/records': ('تصحيح حركة', records), '/admin/people': ('الأعضاء والقواعد', people), '/admin/users': ('حسابات الدخول', users), '/admin/data': ('البيانات', data)}
