"""الإجراءات: تلقائية من البيانات، ويدوية يضيفها المدير."""
import datetime as dt, urllib.parse
import dash_mantine_components as dmc
from dash import ALL, Input, Output, State, callback, ctx, dcc, html, no_update
from flask_login import current_user
import auth, db, i18n, logic as lg, recur
from ui import cards, note, omr, page, section

SEED = [
    ('ابحث عن مستأجر لسكن المزرعة', 'الإيجار متوقف الآن. أي مستأجر جديد يضيف دخلاً شهرياً ثابتاً. عند التأجير حدّث مبلغ «إيجار سكن المزرعة» في الإعدادات.', ''),
    ('قرار: إيقاف راتب عامل واحد', 'يوفّر بين 100 و170 ر.ع شهرياً. قرّر أي عامل، ثم عدّل أو أوقف بنده من «البنود الشهرية الثابتة».', ''),
    ('الخال علي: إنهاء الإشراف أو نقله لصندوق المزرعة', 'الإشراف يُصرف مؤقتاً من صندوق المشاريع حتى 1-2-2027.', '2027-02-01'),
    ('إعادة ما سُحب من صندوق الطوارئ', 'الهدف إعادة الطوارئ إلى 3,000 ر.ع بعد تغطية عجز المزرعة. راجع «تصور سداد العجز» لمعرفة الزيادة المطلوبة.', ''),
]


def ensure_seed():
    if db.get_setting('actions_seeded'):
        return
    if not int(db.q('SELECT COUNT(*) n FROM actions').iloc[0, 0]):
        for t, d, due in SEED:
            db.run('INSERT INTO actions (title,detail,due,status,created_by,created_at) VALUES (:t,:d,:u,\'open\',:by,:c)', t=t, d=d, u=due, by='النظام', c=db.now())
    db.set_setting('actions_seeded', True)


def auto_actions():
    out = []; ym = lg.cur_month(); st = lg.member_status(); late = st[(st.balance < -0.0005) & st.active]
    for r in late.itertuples():
        msg = lg.reminder_text(r.name, r.monthly, r.balance, ym); ph = ''.join(c for c in r.phone if c.isdigit())
        out.append(dict(title=f'تحصيل {lg.n3(-r.balance)} ر.ع من {r.name}', detail=f'الالتزام الشهري {lg.n3(r.monthly)} ر.ع.', wa=(f'https://wa.me/{ph}?text={urllib.parse.quote(i18n.tr(msg))}' if ph else None)))
    for o in lg.overdue_fixed():
        it = o['item']; out.append(dict(title=f"{'دخل ثابت' if o['kind'] == 'in' else 'مصروف ثابت'} غير مسجّل: {it['name']} ({lg.mlabel(o['month'])})", detail=f'حلّ موعده في {lg.due_date(o["month"])} ولم يدخل في أي تحديث. المبلغ {lg.n3(float(it["amount"]))} ر.ع.', wa=None))
    f = lg.funds()
    if f['farm'] < 0:
        out.append(dict(title=f'عجز صندوق المزرعة {omr(-f["farm"], 1)} ر.ع', detail='يُغطّى حالياً من الطوارئ. راجع «تصور سداد العجز».', wa=None))
    gas = recur.by_id('gas')
    if gas and gas.get('end'):
        left = len(lg.months_between(lg.cur_month(), gas['end'])) if gas['end'] >= lg.cur_month() else 0
        if 0 < left <= 6:
            out.append(dict(title=f'إيجار محل الغاز ينتهي في {lg.mlabel(gas["end"])}', detail=f'يفقد الدخل {omr(gas["amount"])} ر.ع شهرياً. جهّز بديلاً.', wa=None))
    return out


def ADD_FORM():
    return section('إضافة إجراء', dmc.TextInput(id='act-title', placeholder='مثال: اتصل بالمستأجر المحتمل', mb=6), dmc.Textarea(id='act-detail', placeholder='تفاصيل (اختياري)', autosize=True, minRows=2, mb=6),
                   dmc.TextInput(id='act-due', placeholder='الموعد YYYY-MM-DD (اختياري)', mb=8), dmc.Button('أضف', id='act-add'))


def page_actions(user):
    ensure_seed()
    return page('الإجراءات', 'ما يحتاج متابعة: تلقائي من البيانات، ويدوي تضيفه أنت.', dcc.Store(id='act-tick', data=0), html.Div(id='act-body'), ADD_FORM() if auth.is_admin() else None)


def _due_badge(due):
    if not isinstance(due, str) or not due:
        return None
    late = due < dt.date.today().isoformat()
    return html.Span(('متأخر · ' if late else 'الموعد · ') + due, className='badge ' + ('bad' if late else 'ok'))


def body():
    adm = auth.is_admin()
    rows = db.q("SELECT id,title,detail,due,status,done_at FROM actions ORDER BY CASE WHEN due='' OR due IS NULL THEN '9999' ELSE due END, id")
    op = rows[rows.status == 'open']; done = rows[rows.status == 'done']; auto = auto_actions()
    late = int(sum(1 for r in op.itertuples() if r.due and r.due < dt.date.today().isoformat()))
    def btn(label, op_, i, **kw):
        return dmc.Button(label, id={'type': 'act-btn', 'op': op_, 'id': int(i)}, size='compact-sm', variant=kw.get('variant', 'light'), color=kw.get('color', 'blue'))
    card = lambda r, extra: html.Div([html.Div([html.B(r.title), _due_badge(r.due)], className='act-head'), html.Div(r.detail if isinstance(r.detail, str) else '', className='act-detail'), html.Div(extra, className='act-btns') if adm else None], className='act')
    return [cards([('مفتوحة', str(len(op)), 'يدوية'), ('متأخرة', str(late), 'تجاوزت موعدها', 'bad' if late else 'ok'), ('تلقائية', str(len(auto)), 'من البيانات'), ('منجزة', str(len(done)), None)]),
            section('تلقائية من البيانات', *([html.Div([html.Div([html.B(a['title'])], className='act-head'), html.Div(a['detail'], className='act-detail'), html.A('إرسال واتساب', href=a['wa'], target='_blank', rel='noopener noreferrer', className='wa') if a['wa'] else None], className='act auto') for a in auto] or [dmc.Text('لا شيء الآن.', c='dimmed')])),
            section('مفتوحة', *([card(r, [btn('✓ تم', 'done', r.id, color='green'), btn('حذف', 'del', r.id, color='red', variant='subtle')]) for r in op.itertuples()] or [dmc.Text('لا إجراءات مفتوحة.', c='dimmed')])),
            section('منجزة', html.Details([html.Summary(f'عرض {len(done)}'), *[card(r, [btn('إعادة فتح', 'open', r.id, variant='subtle')]) for r in done.itertuples()]])) if len(done) else None]


@callback(Output('act-body', 'children'), Input('act-tick', 'data'), Input({'type': 'act-btn', 'op': ALL, 'id': ALL}, 'n_clicks'), Input('act-add', 'n_clicks'),
          State('act-title', 'value'), State('act-detail', 'value'), State('act-due', 'value'))
def act_callback(_, clicks, add, title, detail, due):
    t = ctx.triggered_id
    if not current_user.is_authenticated:
        return no_update
    msg = None
    if t == 'act-add' and add:
        if not auth.is_admin():
            return no_update
        title = (title or '').strip()
        due = (due or '').strip()
        try:
            if due:
                dt.date.fromisoformat(due)
        except ValueError:
            return [note('اكتب الموعد هكذا: 2027-03-01', 'red'), *body()]
        if not title:
            return [note('اكتب عنوان الإجراء.'), *body()]
        db.run("INSERT INTO actions (title,detail,due,status,created_by,created_at) VALUES (:t,:d,:u,'open',:by,:c)", t=title[:200], d=(detail or '')[:1000], u=due, by=current_user.username, c=db.now())
        db.log(current_user.username, f'إجراء جديد: {title[:80]}')
    elif isinstance(t, dict) and ctx.triggered and ctx.triggered[0]['value']:
        if not auth.is_admin():
            return no_update
        i = int(t['id']); op = t['op']
        if op == 'done':
            db.run("UPDATE actions SET status='done',done_at=:d WHERE id=:i", d=db.now(), i=i)
        elif op == 'open':
            db.run("UPDATE actions SET status='open',done_at=NULL WHERE id=:i", i=i)
        elif op == 'del':
            db.run('DELETE FROM actions WHERE id=:i', i=i)
        db.log(current_user.username, f'إجراء {i}: {op}')
    return [msg, *body()]
