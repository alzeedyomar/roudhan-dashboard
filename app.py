"""لوحة شركة روضان. التشغيل: gunicorn app:server"""
import json, logging
from dataclasses import asdict
import dash_mantine_components as dmc
from dash import ALL, Dash, _dash_renderer, Input, Output, State, ctx, dcc, html, no_update
from flask_login import current_user
import auth, db, logic as lg, views
from ui import note, omr, page, table

_dash_renderer._set_react_version('19.2.4')   # dash-mantine-components 3 يحتاج React 19
app = Dash(__name__, title='شركة روضان', update_title=None, suppress_callback_exceptions=True,
           meta_tags=[{'name': 'viewport', 'content': 'width=device-width, initial-scale=1'}, {'name': 'robots', 'content': 'noindex, nofollow'}])
server = app.server
auth.setup(server)
db.init()
import admin  # noqa: E402  (callbacks تحتاج التطبيق أولاً)

THEME = {'primaryColor': 'blue', 'fontFamily': "Tajawal, system-ui, -apple-system, 'Segoe UI', sans-serif", 'defaultRadius': 'sm'}


def nav_links(role):
    if role == 'viewer':
        return [(p, views.PAGES[p][0]) for p in sorted(auth.VIEWER_PAGES)]
    return [(p, v[0]) for p, v in views.PAGES.items()]


def layout():
    if not current_user.is_authenticated:
        return html.Div()
    role = current_user.role
    link = lambda p, t: dcc.Link(t, href=p, className='nav', id={'type': 'nav', 'p': p})
    main = nav_links(role)
    phone = [('/', 'الرئيسية'), ('/members', 'المساهمات'), ('/funds', 'الصناديق'), ('/plan', 'التصور')] if role != 'viewer' else [('/', 'الرئيسية'), ('/funds', 'الصناديق'), ('/plan', 'التصور')]
    if role == 'admin':
        phone[1] = ('/admin', 'تحديث')
    foot = html.Div([html.Div(f'{current_user.username}، {auth.ROLES[role]}'), html.A('تغيير كلمة المرور', href='/password', style={'display': 'block', 'margin': '8px 0', 'color': 'inherit'}),
                     html.Form([dcc.Input(type='hidden', name='csrf', value=auth.csrf_token()), html.Button('خروج', type='submit', style={'font': 'inherit', 'padding': '4px 10px'})], method='POST', action='/logout')], className='foot')
    adm = ([dmc.Text('المدير', size='xs', c='dimmed', mt='md', mb=4, mr=10)] + [link(p, v[0]) for p, v in admin.PAGES.items()]) if role == 'admin' else []
    return dmc.MantineProvider(theme=THEME, defaultColorScheme='light', children=[
        dcc.Location(id='url'),
        dmc.AppShell([
            dmc.AppShellHeader(html.Div([dmc.Burger(id='burger', opened=False, hiddenFrom='sm', size='sm', **{'aria-label': 'القائمة'}), dmc.Burger(id='fold', opened=True, visibleFrom='sm', size='sm', **{'aria-label': 'إظهار أو إخفاء القائمة'}),
                                         dmc.Text('شركة روضان', fw=650), html.Div(id='updated', className='updated'),
                                         dmc.ColorSchemeToggle(lightIcon=html.Span('فاتح'), darkIcon=html.Span('داكن'), color='gray', variant='subtle', w=52, size='lg', style={'fontSize': 13}, **{'aria-label': 'فاتح أو داكن'})], id='top')),
            dmc.AppShellNavbar([*[link(*x) for x in main], *adm, foot], id='nav'),
            dmc.AppShellMain(dcc.Loading(html.Div(id='page'), type='dot', delay_show=400)),
        ], id='shell', header={'height': 52}, padding='md', navbar={'width': 220, 'breakpoint': 'sm', 'collapsed': {'mobile': True, 'desktop': False}}),
        html.Nav([dcc.Link(t, href=p, id={'type': 'tab', 'p': p}) for p, t in phone], id='tabs', **{'aria-label': 'الصفحات الرئيسية'}),
    ])


app.layout = layout


@app.callback(Output('page', 'children'), Output('updated', 'children'), Output({'type': 'nav', 'p': ALL}, 'className'), Output({'type': 'tab', 'p': ALL}, 'className'), Output('burger', 'opened'),
              Input('url', 'pathname'), State({'type': 'nav', 'p': ALL}, 'id'), State({'type': 'tab', 'p': ALL}, 'id'))
def show(path, navs, tabs):
    path = (path or '/').rstrip('/') or '/'
    on = [('nav on' if n['p'] == path else 'nav') for n in navs], [('on' if n['p'] == path else '') for n in tabs], False
    if not auth.may_open(path):
        return page('غير متاحة لك', 'حسابك لا يفتح هذه الصفحة. اختر صفحة من القائمة.'), '', *on
    known = {**views.PAGES, **(admin.PAGES if auth.is_admin() else {})}
    if path not in known:
        return page('الصفحة غير موجودة', 'اختر صفحة من القائمة.'), '', *on
    has = db.has_data()
    if not has and path not in ('/admin/data', '/admin/users'):
        return page('لا توجد بيانات بعد', 'يستطيع المدير استيراد ملف البيانات من «البيانات».' if auth.is_admin() else 'لم يستورد المدير بيانات الشركة بعد.'), '', *on
    return known[path][1](current_user), (f'محدّث حتى {lg.mlabel(admin.last_month())}' if has else ''), *on


app.clientside_callback("(phone, desk) => ({width: 220, breakpoint: 'sm', collapsed: {mobile: !phone, desktop: !desk}})", Output('shell', 'navbar'), Input('burger', 'opened'), Input('fold', 'opened'))
app.clientside_callback("(n) => !!n", Output('money-grid', 'exportDataAsCsv'), Input('money-csv', 'n_clicks'), prevent_initial_call=True)
app.clientside_callback("(t, o) => ({...o, quickFilterText: t || ''})", Output('money-grid', 'dashGridOptions'), Input('money-search', 'value'), State('money-grid', 'dashGridOptions'), prevent_initial_call=True)


@app.callback(Output('s-body', 'children'), Input('s-month', 'value'))
def summary_body(ym):
    return views.summary_body(ym) if ym else None


PRESET_KEYS = ['collection', 'increase', 'inc_start', 'rent', 'rent_start', 'workers', 'wage_cut', 'gas_end', 'grass']


@app.callback(Output({'type': 'pj', 'k': 'collection'}, 'value'), Output({'type': 'pj', 'k': 'increase'}, 'value'), Output({'type': 'pj', 'k': 'rent'}, 'value'),
              Output({'type': 'pj', 'k': 'workers'}, 'value'), Output({'type': 'pj', 'k': 'wage_cut'}, 'value'), Input('pj-preset', 'value'), prevent_initial_call=True)
def preset_fill(key):
    if key == 'custom':
        return [no_update] * 5
    p = views.preset_params(key, lg.collection_rate())
    return round(p['collection'] * 100), p['increase'], p['rent'], p['workers'], round(p['wage_cut'] * 100)


@app.callback(Output('pj-out', 'children'), Input({'type': 'pj', 'k': ALL}, 'value'), State({'type': 'pj', 'k': ALL}, 'id'))
def projection(values, ids):
    try:
        p = views.params_from({i['k']: v for i, v in zip(ids, values)}, lg.collection_rate())
    except (TypeError, ValueError):
        return note('اكتب أرقاماً صحيحة في المدخلات.')
    return views.plan_result(p)


@app.callback(Output('scenario-list', 'children'), Input('scenario-save', 'n_clicks'), Input({'type': 'scenario-del', 'id': ALL}, 'n_clicks'), State('scenario-name', 'value'), State({'type': 'pj', 'k': ALL}, 'value'), State({'type': 'pj', 'k': ALL}, 'id'))
def scenarios(n, deletes, name, values, ids):
    message, what = None, ctx.triggered_id
    saved = db.q('SELECT id,name,inputs,created_by FROM scenarios ORDER BY id')
    if what == 'scenario-save' and n:
        if not auth.is_admin():
            message = note('الحفظ للمدير فقط.')
        elif len(saved) >= 3:
            message = note('محفوظ ثلاثة بالفعل. احذف واحداً أولاً.')
        elif not (name or '').strip():
            message = note('اكتب اسماً للسيناريو.')
        else:
            p = views.params_from({i['k']: v for i, v in zip(ids, values)}, lg.collection_rate())
            db.run('INSERT INTO scenarios (name,inputs,created_by) VALUES (:n,:i,:u)', n=name.strip()[:60], i=json.dumps(p, ensure_ascii=False), u=current_user.username)
            db.log(current_user.username, f'حفظ السيناريو {name.strip()[:60]}')
    elif isinstance(what, dict) and any(deletes or []):
        if auth.is_admin():
            db.run('DELETE FROM scenarios WHERE id=:i', i=int(what['id'])); db.log(current_user.username, f'حذف السيناريو {what["id"]}')
        else:
            message = note('الحذف للمدير فقط.')
    saved = db.q('SELECT id,name,inputs,created_by FROM scenarios ORDER BY id')
    if not len(saved):
        return [message, dmc.Text('لا شيء محفوظ بعد.', c='dimmed')]
    f, bank0, free0 = lg.start_state(); sm = views.start_month(); rows = []
    for r in saved.itertuples():
        p = json.loads(r.inputs); m = lg.metrics(lg.project(p, sm, bank0, free0))
        rows.append([r.name, f'{p.get("collection", 1):.0%}', omr(p.get('increase', 0)), omr(p.get('rent', 0)), str(len(p.get('workers', []))), lg.mlabel(m['zero']) if m['zero'] else 'لا يصفّر', omr(m['min_bank']), omr(m['bank_2030']), r.created_by or '',
                     dmc.Button('حذف', id={'type': 'scenario-del', 'id': int(r.id)}, size='compact-xs', variant='subtle', color='red') if auth.is_admin() else ''])
    return [message, table(['السيناريو', 'الالتزام', 'الزيادة', 'إيجار السكن', 'عمال', 'يصفّر في', 'أدنى رصيد', 'رصيد 2030', 'حفظه', ''], rows, left=1)]


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    app.run(debug=False, port=8050)
