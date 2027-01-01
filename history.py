"""سجل السنوات السابقة (2025) من ملف الإكسل الأصلي: الصناديق شهرياً، الدخل والخصومات، ومساهمات كل عضو، مع ملاحظات كل شهر."""
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import Input, Output, callback, html
import db, logic as lg
from ui import BLUE, GREEN, GREY, ORANGE, RED, AQUA, cards, chart, line, omr, page, section, table

FK = [('home', 'صندوق البيت'), ('farm', 'صندوق المزرعة'), ('charity', 'صندوق الخيرية'), ('projects', 'صندوق المشاريع'), ('emergency', 'صندوق الطوارئ')]


def _data(year='2025'):
    h = db.get_setting('history') or {}
    return h.get(year) or []


def page_history(user):
    rows = _data()
    if not rows:
        return page('سجل 2025', 'لم يُستورد سجل 2025 بعد. يستطيع المدير رفعه من «البيانات».')
    opts = [{'value': m['month'], 'label': lg.mlabel(m['month'])} for m in rows]
    return page('سجل 2025', 'أرقام 2025 من ملف الإكسل الأصلي: أرصدة الصناديق، الدخل والخصومات، ومساهمات كل عضو، مع ملاحظات كل شهر.',
                html.Div(id='hist-year'),
                section('اختر شهراً', dmc.Select(id='hist-month', data=opts, value=rows[-1]['month'], allowDeselect=False, w=220), html.Div(id='hist-month-body', style={'marginTop': 12})))


def _sum_rows(rows):
    names = sorted({n for m in rows for n in m['members']}, key=lambda n: -sum(m['members'].get(n, 0) for m in rows))
    return names


@callback(Output('hist-year', 'children'), Input('hist-month', 'value'))
def year_body(_):
    rows = _data(); x = [lg.mlabel(m['month']) for m in rows]
    tin = sum(m['income'] for m in rows); tout = sum(m['deductions'] for m in rows)
    fig = go.Figure([go.Scatter(x=x, y=[m[k] for m in rows], name=lb, mode='lines+markers', line=dict(width=2)) for k, lb in FK]); fig.update_layout(hovermode='x unified')
    fig2 = go.Figure([go.Bar(x=x, y=[m['income'] for m in rows], name='دخل', marker_color=GREEN), go.Bar(x=x, y=[m['deductions'] for m in rows], name='مصروف', marker_color=RED)]); fig2.update_layout(barmode='group')
    names = _sum_rows(rows)
    mt = table(['العضو', *[lg.mlabel(m['month']).split()[0] for m in rows], 'المجموع'],
               [[n, *[omr(m['members'].get(n, 0), 0) if m['members'].get(n) else '—' for m in rows], omr(sum(m['members'].get(n, 0) for m in rows), 0)] for n in names], left=0)
    last = rows[-1]
    return [cards([('دخل 2025', omr(tin, 0), 'مجموع الدخل الشهري'), ('مصروف 2025', omr(tout, 0), 'مجموع الخصومات'), ('الحساب آخر 2025', omr(last['total'], 0), lg.mlabel(last['month'])),
                   ('مساهمات الأعضاء 2025', omr(sum(sum(m['members'].values()) for m in rows), 0), 'كل الأعضاء')]),
            section('أرصدة الصناديق شهرياً', chart(fig, ['الشهر'], [], 320, 'أرصدة الصناديق 2025')),
            section('الدخل والمصروف شهرياً', chart(fig2, ['الشهر'], [], 280, 'دخل ومصروف 2025')),
            section('مساهمات كل عضو في 2025', mt, helper='الأرقام بالريال العُماني كما في الإكسل الأصلي.')]


@callback(Output('hist-month-body', 'children'), Input('hist-month', 'value'))
def month_body(ym):
    m = next((x for x in _data() if x['month'] == ym), None)
    if not m:
        return None
    fund = table(['الصندوق', 'الرصيد'], [[lb, omr(m[k], 1)] for k, lb in FK] + [['المجموع في الحساب', omr(m['total'], 1)]])
    ded = table(['الخصم', 'ر.ع'], [[k, omr(v, 1)] for k, v in m['ded'].items()]) if m['ded'] else dmc.Text('لا تفاصيل.', c='dimmed')
    inc = table(['الدخل', 'ر.ع'], [[k, omr(v, 1)] for k, v in m['other_in'].items()]) if m['other_in'] else dmc.Text('لا دخل تشغيلي مسجل.', c='dimmed')
    mem = table(['العضو', 'ر.ع'], [[k, omr(v, 0)] for k, v in m['members'].items()]) if m['members'] else dmc.Text('لا مساهمات.', c='dimmed')
    return [cards([('دخل الشهر', omr(m['income'], 0), None), ('مصروف الشهر', omr(m['deductions'], 0), None, 'bad')]),
            html.Div([section('أرصدة الصناديق', fund), section('مساهمات الأعضاء', mem)], className='two'),
            html.Div([section('الخصومات', ded), section('دخل آخر', inc)], className='two'),
            section('ملاحظات الشهر', html.Pre(m['note'], className='msg') if m['note'] else dmc.Text('لا ملاحظات مسجلة لهذا الشهر.', c='dimmed'))]
