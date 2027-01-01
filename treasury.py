"""التدفق النقدي الكلي للشركة، وتحويلات الدعم بين الصناديق، ودعم الطوارئ للمزرعة."""
import datetime as dt
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, ctx, html, no_update
from flask_login import current_user
import auth, db, logic as lg
from ui import BLUE, GREEN, GREY, ORANGE, RED, cards, chart, line, note, omr, page, section, table

SHORT = {'projects': 'المشاريع', 'farm': 'المزرعة', 'emergency': 'الطوارئ', 'home': 'البيت', 'charity': 'الخيرية', 'cow': 'الأبقار'}
TYPES = [('support', 'دعم (يُسدَّد لاحقاً)'), ('repay', 'سداد دعم سابق'), ('move', 'تحويل نهائي')]


def _waterfall(tx, ti, te, f):
    dist = lg.distributed_to(tx); ff = lg.farm_flow(tx); sp = ff.out.sum() if len(ff) else 0; cov = ff.cover.sum() if len(ff) else 0
    allin = float(tx[(tx.kind == 'in') & (tx.tdate >= ('2025-01-01' if lg.y25() else '2026-01-01'))].amount.sum())
    tot = sum(dist.values())
    rows = [['دخل حساب روضان (إجمالي)', omr(allin, 0)]] + [['− وُزّع على ' + lg.FUNDS[k], omr(v, 0)] for k, v in dist.items() if abs(v) > .5] + [
        ['= المتبقي لصندوق المزرعة', omr(allin - tot, 0)], ['− مصروف المزرعة', omr(sp, 0)], ['± فرق غير مفسَّر', omr(ff.unexpl.sum() if len(ff) else 0, 0)], ['+ دعم من صندوق الطوارئ', omr(cov, 0)], ['= رصيد المزرعة الآن', omr(f['farm'] + f['covered'], 0)]]
    return html.Div([table(['البند', 'ر.ع'], rows, left=0), html.Div(style={'height': 10}), html.Div(_flow_link())])


def _flow_link():
    from dash import dcc
    return dcc.Link('التفصيل الشهري في صفحة صندوق المزرعة ←', href='/fund/farm', className='more')


# ---------------------------------------------------------------- التدفق النقدي الكلي
def cashflow(user):
    tx = db.txns(); cf = lg.cashflow(tx); f = lg.funds(tx)
    if cf.empty:
        return page('التدفق النقدي', 'لا حركات بعد.')
    x = [lg.mlabel(m) for m in cf.ym]
    fig = go.Figure([go.Bar(x=x, y=cf.income, name='دخل', marker_color=GREEN), go.Bar(x=x, y=cf.expense, name='مصروف', marker_color=RED), line(x, cf.close, 'رصيد الحساب', BLUE)]); fig.update_layout(barmode='group')
    yr = cf.assign(y=cf.ym.str[:4]).groupby('y').agg(income=('income', 'sum'), expense=('expense', 'sum'), net=('net', 'sum')).reset_index()
    yrows = [[r.y, omr(r.income, 0), omr(r.expense, 0), omr(r.net, 0)] for r in yr.itertuples()]
    mrows = [[lg.mlabel(r.ym), omr(r.open, 0), omr(r.income, 0), omr(r.expense, 0), omr(r.net, 0), omr(r.close, 0)] for r in cf.iloc[::-1].itertuples()]
    inc = tx[(tx.kind == 'in')].assign(l=lambda d: d.category.map(lg.cat_label), g=lambda d: d.category.map(lambda c: lg.CATS[c][3])); inc = inc[inc.g != 'تمرير']
    exp = tx[(tx.kind == 'out')].assign(l=lambda d: d.category.map(lg.cat_label), g=lambda d: d.category.map(lambda c: lg.CATS[c][3])); exp = exp[exp.g != 'تمرير']
    ti, te = cf.income.sum(), cf.expense.sum()
    src = lambda d: [[k, omr(v, 0)] for k, v in d.groupby('l').amount.sum().sort_values(ascending=False).items()]
    since = lg.mlabel(cf.ym.iloc[0])
    return page('التدفق النقدي للشركة', 'كل ما دخل حساب روضان وكل ما خرج منه، مستقلاً عن توزيعه على الصناديق. التحويلات بين الصناديق لا تدخل هنا لأنها لا تغيّر رصيد الحساب.',
                cards([('رصيد الحساب الآن', omr(f['bank'], 0), 'بنك مسقط'), ('إجمالي الدخل', omr(ti, 0), f'منذ {since}', 'ok'), ('إجمالي المصروف', omr(te, 0), f'منذ {since}', 'bad'), ('الصافي', omr(ti - te, 0), f'منذ {since}', 'ok' if ti >= te else 'bad')]),
                (dmc.Text(f'رصيد الحساب من مارس 2026 يتضمن فرقاً مُرحَّلاً قدره {omr(lg.y25()["bank_adj"], 1)} ر.ع بين إكسل وكشف البنك في يناير وفبراير 2026، حتى يطابق رصيد البنك الفعلي.', size='sm', c='dimmed', mb='sm') if (lg.y25() or {}).get('bank_adj') else None),
                section('شهرياً: دخل ومصروف ورصيد الحساب', chart(fig, ['الشهر', 'دخل', 'مصروف', 'الرصيد'], [[lg.mlabel(m), omr(a, 0), omr(b, 0), omr(c, 0)] for m, a, b, c in zip(cf.ym, cf.income, cf.expense, cf.close)], height=320, label='التدفق النقدي')),
                section('من حساب روضان إلى الصناديق', _waterfall(tx, ti, te, f), helper='كل دخل الحساب يدخل أولاً ثم يُوزَّع: ما تبقى هو ما يعيش منه صندوق المزرعة، وإذا نفد غطّاه صندوق الطوارئ.'),
                section('حسب السنة', table(['السنة', 'دخل', 'مصروف', 'الصافي'], yrows, left=1)),
                html.Div([section('الدخل حسب المصدر', table(['المصدر', 'ر.ع'], src(inc))), section('المصروف حسب البند', table(['البند', 'ر.ع'], src(exp)))], className='two'),
                section('كل شهر', table(['الشهر', 'أول الشهر', 'دخل', 'مصروف', 'الصافي', 'آخر الشهر'], mrows, left=1)))


# ---------------------------------------------------------------- دعم الطوارئ للمزرعة
def support_table(tx):
    es = lg.emergency_support(tx)
    if es.empty:
        return dmc.Text('لا بيانات.', c='dimmed')
    rows = [[lg.mlabel(r.ym), omr(r.farm, 0), omr(r.support, 0) if abs(r.support) > .0005 else '—', omr(r.cumulative, 0) if r.cumulative else '—', omr(r.emergency_left, 0)] for r in es.iloc[::-1].itertuples()]
    return table(['الشهر', 'رصيد المزرعة', 'تغطية الطوارئ هذا الشهر', 'المغطّى تراكمياً', 'المتبقي في الطوارئ'], rows, left=1)


# ---------------------------------------------------------------- تحويلات الدعم
def _owed(tr):
    o = {}
    for r in tr.itertuples():
        if r.ttype == 'support': o[(r.from_fund, r.to_fund)] = o.get((r.from_fund, r.to_fund), 0) + r.amount
        elif r.ttype == 'repay': o[(r.to_fund, r.from_fund)] = o.get((r.to_fund, r.from_fund), 0) - r.amount
    return {k: v for k, v in o.items() if abs(v) > .0005}


def _list(can):
    tr = db.transfers(True).sort_values(['tdate', 'id'], ascending=False)
    items = []
    for r in tr.head(40).itertuples():
        dead = int(r.cancelled or 0)
        items.append(html.Div([html.Div([html.Div(f'{dict(TYPES).get(r.ttype, r.ttype).split(" (")[0]}: {SHORT[r.from_fund]} ← {SHORT[r.to_fund]}', className='tx-cat'),
                                         html.Div(r.reason or '', className='tx-sub'), html.Div(f'{r.tdate} · {r.created_by}' + (' · ملغى' if dead else ''), className='tx-date')], className='tx-main'),
                               html.Div(omr(r.amount, 1), className='tx-amt'),
                               dmc.Button('إلغاء', id={'type': 'tf-cancel', 'i': int(r.id)}, variant='default', size='xs', ml=8) if (can and not dead) else None], className='tx' + (' pre' if dead else '')))
    return items or [dmc.Text('لا تحويلات بعد.', c='dimmed')]


def _owed_view(tr):
    o = _owed(tr)
    return table(['الصندوق المُقرِض', 'الصندوق المستفيد', 'المتبقي للسداد'], [[lg.FUNDS[a], lg.FUNDS[b], omr(v, 1)] for (a, b), v in o.items()], left=0) if o else dmc.Text('لا دعم قائم.', c='dimmed')


def support(user):
    can = auth.can_move(); f = lg.funds(); tx = db.txns(); bd = lg.S('fund_base_date')
    import i18n
    opts = [{'value': k, 'label': f'{i18n.tr(SHORT[k])} ({omr(f[k], 0)})'} for k in lg.FUND_ORDER]
    form = section('تحويل جديد', dmc.SimpleGrid([
        dmc.TextInput(id='tf-date', label='التاريخ', value=dt.date.today().isoformat(), description=f'من {bd} حتى اليوم'),
        dmc.Select(id='tf-type', label='النوع', data=[{'value': k, 'label': l} for k, l in TYPES], value='support', allowDeselect=False),
        dmc.Select(id='tf-from', label='من صندوق', data=opts, value='projects', allowDeselect=False),
        dmc.Select(id='tf-to', label='إلى صندوق', data=opts, value='farm', allowDeselect=False),
        dmc.NumberInput(id='tf-amt', label='المبلغ (ر.ع)', min=0, decimalScale=3, value=None),
        dmc.TextInput(id='tf-reason', label='السبب', placeholder='مثال: تغطية رواتب العمال لشهر مارس')], cols={'base': 1, 'sm': 2}),
        dmc.Button('سجّل التحويل', id='tf-save', mt='sm'), html.Div(id='tf-out'),
        helper='لا يُقبل تحويل أكبر من رصيد الصندوق المصدر. «دعم» يبقى مطلوباً سداده ويظهر في الجدول أدناه، و«تحويل نهائي» لا يُسدَّد. كل حركة تظهر في حركة الصندوقين وتُحفظ باسم من سجّلها.') if can else \
        dmc.Text('تسجيل التحويلات للمدير وأمين الصندوق فقط.', c='dimmed', size='sm', mb='sm')
    return page('دعم الصناديق', 'استعمال مال صندوق لدعم مصاريف المزرعة أو البيت عند عدم كفاية رصيدهما، بموافقة مسجَّلة ومسبَّبة، حتى نصل إلى حلول جذرية.',
                cards([(SHORT[k], omr(f[k], 0), None, 'bad' if f[k] < 0 else '', '/fund/' + k) for k in lg.FUND_ORDER]),
                form, section('دعم قائم يجب سداده', html.Div(_owed_view(db.transfers()), id='tf-owed')), section('سجل التحويلات', html.Div(_list(can), id='tf-list', className='txs')),
                section('دعم الطوارئ للمزرعة شهرياً', support_table(tx), helper='المزرعة إذا صار رصيدها سالباً يغطي العجز صندوق الطوارئ تلقائياً. الجدول يبيّن كم غطّى كل شهر وكم بقي فيه.'))


@callback(Output('tf-out', 'children'), Output('tf-list', 'children'), Output('tf-owed', 'children'),
          Input('tf-save', 'n_clicks'), Input({'type': 'tf-cancel', 'i': ALL}, 'n_clicks'),
          State('tf-date', 'value'), State('tf-type', 'value'), State('tf-from', 'value'), State('tf-to', 'value'), State('tf-amt', 'value'), State('tf-reason', 'value'), prevent_initial_call=True)
@auth.mover_only
def tf_apply(_s, cancels, date, typ, src, dst, amt, reason):
    t = ctx.triggered_id; out = no_update
    if isinstance(t, dict):
        if not ctx.triggered or not ctx.triggered[0]['value']:
            return no_update, no_update, no_update
        db.run('UPDATE transfers SET cancelled=1 WHERE id=:i', i=int(t['i'])); db.log(current_user.username, f'إلغاء تحويل رقم {t["i"]}')
        out = note('أُلغي التحويل.', 'green')
    elif t == 'tf-save':
        try:
            d = dt.date.fromisoformat((date or '').strip()); a = round(float(amt or 0), 3)
        except ValueError:
            return note('اكتب التاريخ هكذا 2027-01-15 والمبلغ رقماً.', 'red'), no_update, no_update
        bd = lg.S('fund_base_date')
        if src == dst: return note('اختر صندوقين مختلفين.', 'red'), no_update, no_update
        if typ not in dict(TYPES) or src not in lg.FUNDS or dst not in lg.FUNDS: return note('بيانات غير صحيحة.', 'red'), no_update, no_update
        if not (bd <= d.isoformat() <= dt.date.today().isoformat()): return note(f'التاريخ بين {bd} واليوم.', 'red'), no_update, no_update
        if a <= 0: return note('اكتب مبلغاً أكبر من صفر.', 'red'), no_update, no_update
        if not (reason or '').strip(): return note('اكتب السبب.', 'red'), no_update, no_update
        have = lg.funds()[src]
        if a > have + 0.0005: return note(f'رصيد {lg.FUNDS[src]} {omr(have, 1)} فقط ولا يكفي لتحويل {omr(a, 1)}.', 'red'), no_update, no_update
        db.add_transfer(d.isoformat(), src, dst, a, typ, reason.strip(), current_user.username)
        db.log(current_user.username, f'{dict(TYPES)[typ]}: {omr(a, 3)} من {lg.FUNDS[src]} إلى {lg.FUNDS[dst]}. السبب: {reason.strip()}')
        out = note(f'سُجّل: {omr(a, 1)} ر.ع من {lg.FUNDS[src]} إلى {lg.FUNDS[dst]}.', 'green')
    return out, _list(True), _owed_view(db.transfers())
