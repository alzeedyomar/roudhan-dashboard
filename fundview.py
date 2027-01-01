"""حركة الصناديق: اختر صندوقاً وانظر أين دخل المال وأين خرج."""
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update
import db, logic as lg
from ui import BLUE, GREEN, GREY, ORANGE, RED, cards, chart, omr, page, section, table

PALETTE = ['#257de0', '#f47230', '#00b894', '#8e44ad', '#e84393', '#fdcb6e', '#636e72', '#2d3436', '#0984e3', '#d63031']
PERIODS = [('3', '٣ أشهر'), ('6', '٦ أشهر'), ('12', 'سنة'), ('all', 'الكل')]
SHORT = {'projects': 'المشاريع', 'farm': 'المزرعة', 'emergency': 'الطوارئ', 'home': 'البيت', 'charity': 'الخيرية', 'cow': 'الأبقار'}


def page_fund(user, key='projects'):
    key = key if key in lg.FUNDS else 'projects'
    return page('حركة الصناديق', 'اضغط صندوقاً لترى أين دخل المال وأين خرج. اضغط بنداً لتصفية الحركات.',
                dmc.SegmentedControl(id='fd-fund', value=key, data=[{'value': k, 'label': SHORT[k]} for k in lg.FUND_ORDER], fullWidth=True, mb='sm', className='seg-scroll'),
                dmc.SegmentedControl(id='fd-period', value='all', data=[{'value': v, 'label': l} for v, l in PERIODS], fullWidth=True, mb='sm'),
                html.Div([dmc.MultiSelect(id='fd-cats', data=[], value=[], placeholder='كل البنود (اختر لتصفية)', clearable=True, style={'flex': 1}), dmc.TextInput(id='fd-q', placeholder='بحث', style={'width': 130})], className='filters'),
                html.Div(id='fd-body'))


def _flow_chart():
    ff = lg.farm_flow()
    if ff.empty: return None
    x = [lg.mlabel(m) for m in ff.ym]
    fig = go.Figure([go.Bar(x=x, y=ff.inn, name='دخل حساب روضان', marker_color=GREEN), go.Bar(x=x, y=ff.dist, name='وُزّع للصناديق', marker_color=GREY),
                     go.Bar(x=x, y=ff.out, name='مصروف المزرعة', marker_color=RED), go.Bar(x=x, y=ff.cover, name='دعم الطوارئ', marker_color=ORANGE),
                     go.Scatter(x=x, y=ff.balance, name='رصيد المزرعة', mode='lines+markers', line=dict(color=BLUE, width=3))])
    fig.update_layout(barmode='group')
    return chart(fig, ['الشهر', 'دخل حساب روضان', 'وُزّع للصناديق', 'مصروف المزرعة', 'دعم الطوارئ', 'رصيد المزرعة'],
                 [[lg.mlabel(r.ym), omr(r.inn, 0), omr(r.dist, 0), omr(r.out, 0), omr(r.cover, 0), omr(r.balance, 0)] for r in ff.itertuples()], height=340, label='من دخل الحساب إلى رصيد المزرعة')


def _flow_table():
    ff = lg.farm_flow()
    if ff.empty: return dmc.Text('لا بيانات.', c='dimmed')
    z = lambda v: omr(v, 0) if abs(v) > .5 else '—'
    return table(['الشهر', 'دخل الحساب', 'وُزّع للصناديق', 'المتبقي للمزرعة', 'مصروف المزرعة', 'فرق غير مفسَّر', 'دعم الطوارئ', 'رصيد المزرعة'],
                 [[lg.mlabel(r.ym), z(r.inn), z(r.dist), z(r.left), z(r.out), z(r.unexpl), z(r.cover), omr(r.balance, 0)] for r in ff.iloc[::-1].itertuples()], left=1)


def _support_table():
    import treasury
    return treasury.support_table(db.txns())


def _ledger(fund, period):
    df = lg.fund_ledger(fund)
    if period != 'all':
        cut = str(lg.pd.Period(lg.cur_month(), 'M') - (int(period) - 1))
        df = df[(df.ym >= cut) | (df.kind == 'base')]
    return df


@callback(Output('fd-cats', 'data'), Input('fd-fund', 'value'))
def cat_options(fund):
    df = lg.fund_ledger(fund)
    return [{'value': k, 'label': c} for k, c in df[~df.kind.isin(['base'])][['key', 'cat']].drop_duplicates().itertuples(index=False)]


@callback(Output('fd-cats', 'value'), Input('fd-fund', 'value'), Input({'type': 'fd-cat', 'k': ALL}, 'n_clicks'), State('fd-cats', 'value'), prevent_initial_call=True)
def pick_cat(fund, clicks, cur):
    t = ctx.triggered_id
    if t == 'fd-fund':
        return []
    if isinstance(t, dict) and ctx.triggered and ctx.triggered[0]['value']:
        return list(dict.fromkeys((cur or []) + [t['k']]))
    return no_update


@callback(Output('fd-body', 'children'), Input('fd-fund', 'value'), Input('fd-period', 'value'), Input('fd-cats', 'value'), Input('fd-q', 'value'))
def fund_body(fund, period, cats, q):
    df = _ledger(fund, period); f = lg.funds(); bal = f.get(fund, 0.0) + (f['covered'] if fund == 'farm' else 0.0)
    valid = set(df.key); cats = [c for c in (cats or []) if c in valid]
    moves = df[~df.kind.isin(['base', *lg.TRANSFER_KINDS])]; trf = df[df.kind.isin(lg.TRANSFER_KINDS)]
    mk = moves[~moves.pre]; inn = mk[mk.eff > 0].eff.sum(); out = -mk[mk.eff < 0].eff.sum()
    tin = trf[trf.eff > 0].eff.sum(); tout = -trf[trf.eff < 0].eff.sum()
    since = 'منذ 1 يناير 2025' if lg.y25() else 'منذ الرصيد الافتتاحي'
    cs = [('الرصيد الآن', omr(bal, 1), lg.FUNDS[fund], 'bad' if bal < 0 else ''), ('دخل من خارج الصناديق', omr(inn, 1), since, 'ok'), ('مصروف فعلي', omr(out, 1), since, 'bad' if out else ''),
          ('تحويلات واردة', omr(tin, 1), since, 'ok' if tin else ''), ('تحويلات صادرة', omr(tout, 1), since, 'bad' if tout else '')]
    cov = df[df.kind == 'cover'].eff.sum()
    if fund == 'farm':
        dist = -df[df.kind == 'xfer'].eff.sum()
        cs = [('رصيد المزرعة الآن (بعد دعم الطوارئ)', omr(bal, 1), 'صفر = المزرعة استنفدت دخلها وتغطيها الطوارئ' if bal < .5 else None, 'bad' if bal < .5 else 'ok'), ('دخل حساب روضان', omr(inn, 1), since, 'ok'), ('وُزّع على الصناديق', omr(dist, 1), 'المشاريع والطوارئ والبيت والخيرية'),
              ('المتبقي للمزرعة', omr(inn - dist, 1), 'دخل الحساب − التوزيع', 'ok'), ('مصروف المزرعة', omr(out, 1), since, 'bad' if out else ''), ('دعم الطوارئ للمزرعة', omr(cov, 1), 'تراكمي حتى الآن', 'bad' if cov else '')]
    elif fund == 'emergency':
        cs = [('الرصيد الآن', omr(bal, 1), lg.FUNDS[fund], 'bad' if bal < 3000 else 'ok'), ('دعم للمزرعة حتى الآن', omr(-cov, 1), 'تراكمي', 'bad' if cov else ''), ('تحويلات واردة', omr(tin - max(cov, 0), 1), since, 'ok'), ('تحويلات صادرة', omr(tout - max(-cov, 0), 1), since)]
    kp = cards(cs)
    # مصروف شهري حسب البند
    o = moves[moves.eff < 0].copy(); o['v'] = -o.eff
    fig = go.Figure(); months = sorted(o.ym.unique())
    for n, (c, g) in enumerate(o.groupby('cat')):
        s = g.groupby('ym').v.sum().reindex(months, fill_value=0)
        fig.add_bar(x=[lg.mlabel(m) for m in months], y=[float(v) for v in s.values], name=c, marker_color=PALETTE[n % len(PALETTE)], hovertemplate='%{y:,.0f}')
    fig.update_layout(barmode='stack')
    br = o.groupby(['key', 'cat']).v.agg(total='sum', n='count').sort_values('total', ascending=False).reset_index(); tot = br['total'].sum() or 1
    rows = [html.Button([html.Span(r.cat, className='bk-name'), html.Span(f'{int(r.n)} حركة', className='bk-n'), html.Span(omr(r.total, 1), className='bk-v'),
                         html.Div(html.Div(style={'width': f'{r.total / tot * 100:.0f}%'}, className='bk-fill'), className='bk-bar')], id={'type': 'fd-cat', 'k': r.key}, className='bk' + (' on' if r.key in cats else ''), n_clicks=0) for r in br.itertuples()] if len(br) else []
    # قائمة الحركات
    d = df
    if cats: d = d[d.key.isin(cats)]
    if q: d = d[d.apply(lambda r: q.strip() in f"{r['cat']} {r['party']} {r['note']}", axis=1)]
    items = []
    for r in d.head(120).itertuples():
        items.append(html.Div([html.Div([html.Div(r.cat, className='tx-cat'), html.Div(' · '.join(x for x in (r.party, r.note) if x), className='tx-sub'), html.Div(r.date + (' · قبل الرصيد الافتتاحي' if r.pre else ''), className='tx-date')], className='tx-main'),
                               html.Div(('+' if r.eff > 0 else '−') + omr(abs(r.eff), 1), className='tx-amt ' + ('pos' if r.eff > 0 else 'neg'))], className='tx' + (' pre' if r.pre else '')))
    sub = f'{len(d)} حركة' + (f' (يظهر أول 120)' if len(d) > 120 else '')
    return [kp,
            section('أين ذهب المال', chart(fig, ['الشهر'], [], 300, 'مصروف الصندوق شهرياً') if len(o) else dmc.Text('لا مصروف في هذه الفترة.', c='dimmed'), helper='كل لون بند. الأعمدة شهرية.'),
            section('حسب البند (اضغط للتصفية)', html.Div(rows, className='bks')) if rows else None,
            section('التحويلات بين الصناديق', table(['التحويل', 'وارد', 'صادر'], [[r.cat, omr(r.i, 1) if r.i else '—', omr(r.o, 1) if r.o else '—'] for r in
                    trf.assign(i=trf.eff.clip(lower=0), o=(-trf.eff).clip(lower=0)).groupby('cat')[['i', 'o']].sum().reset_index().itertuples()], left=0), helper='كل دخل الشركة يدخل صندوق المزرعة أولاً، ومنه يُحوَّل إلى بقية الصناديق.') if len(trf) else None,
            section('شهرياً: من دخل الحساب إلى رصيد المزرعة', html.Div([_flow_chart(), _flow_table()]), helper='دخل الحساب − الموزع على الصناديق = المتبقي للمزرعة. منه يُصرف على المزرعة، وإذا نفد يغطي الطوارئ الفرق.') if fund == 'farm' else None,
            section('دعم الطوارئ للمزرعة شهرياً', _support_table(), helper='كل شهر: رصيد المزرعة قبل الدعم، وما غطّاه صندوق الطوارئ، وما بقي فيه.') if fund == 'emergency' else None,
            section('الحركات', dmc.Text(sub, c='dimmed', size='sm', mb=6), html.Div(items or [dmc.Text('لا حركات.', c='dimmed')], className='txs'),
                    helper='الحركات المعتّمة وقعت قبل تاريخ الرصيد الافتتاحي ومشمولة فيه.')]
