"""عناصر مشتركة بين الصفحات."""
import dash_ag_grid as dag
import dash_mantine_components as dmc
import plotly.graph_objects as go
from dash import dcc, html

BLUE, ORANGE, AQUA, GREY, RED, GREEN = '#257de0', '#f47230', '#00b894', '#8a8a8a', '#c53030', '#2f855a'


def omr(x, places=0):
    if x is None:
        return '-'
    x = round(float(x), places) + 0.0
    return f'{x:,.{places}f}'


def signed(x, places=0):
    return ('+' if x > 0 else '') + omr(x, places)


def gain(x, text):
    return dmc.Text(text, span=True, c='green.8' if x > 0 else 'red.7' if x < 0 else 'dimmed', className='gain')


def page(title, helper, *body):
    return html.Div([dmc.Title(title, order=1, className='page-title'), dmc.Text(helper, c='dimmed', mb='lg') if helper else None, *body], className='page')


def section(title, *body, helper=None):
    return html.Section([dmc.Title(title, order=2, className='section-title'), dmc.Text(helper, c='dimmed', size='sm', mb='xs') if helper else None, *body], className='section')


def cards(items):
    """items: (عنوان، قيمة، نص صغير، لون اختياري، رابط اختياري). البطاقة ذات الرابط قابلة للضغط."""
    def one(i):
        inner = [dmc.Text(i[0], c='dimmed', size='sm'), html.Div(i[1], className='figure', style={'color': {'bad': RED, 'ok': GREEN}.get(i[3] if len(i) > 3 else '', 'inherit')}),
                 dmc.Text(i[2], c='dimmed', size='xs') if i[2] else None]
        href = i[4] if len(i) > 4 else None
        return dcc.Link(inner, href=href, className='card tap') if href else html.Div(inner, className='card')
    return html.Div([one(i) for i in items], className='cards')


def table(head, rows, left=1, foot=None):
    def cells(row, tag, kind=None):
        out = []
        for i, x in enumerate(row):
            align = 'right' if (i in left if isinstance(left, (set, tuple, list)) else i < left) else 'left'
            out.append(tag(x, style={'textAlign': align}, **({'scope': 'col'} if kind == 'head' else {})))
        return html.Tr(out)
    return html.Div(html.Table([html.Thead(cells(head, html.Th, 'head')), html.Tbody([cells(r, html.Td) for r in rows]), html.Tfoot(cells(foot, html.Td)) if foot else None]), className='table', tabIndex=0)


def chart(fig, head, rows, height=300, label=''):
    fig.update_layout(height=height, margin=dict(l=46, r=12, t=28, b=8), paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                      font=dict(family='Tajawal, system-ui, sans-serif', size=12, color=GREY), hovermode='x unified', bargap=.35,
                      legend=dict(orientation='h', y=1.12, x=1, xanchor='right', yanchor='bottom'), dragmode=False, showlegend=len(fig.data) > 1)
    fig.update_xaxes(showgrid=False, fixedrange=True, automargin=True)
    fig.update_yaxes(gridcolor='rgba(138,138,138,.22)', zerolinecolor='rgba(138,138,138,.6)', tickformat=',.0f', fixedrange=True, automargin=True)
    return html.Div([html.Div(dcc.Graph(figure=fig, config=dict(displayModeBar=False, responsive=True)), role='img', **{'aria-label': label}),
                     html.Details([html.Summary('عرض كجدول'), table(head, rows)])], className='chart')


def line(x, y, name, color, **kw):
    return go.Scatter(x=x, y=y, name=name, mode='lines', line=dict(color=color, width=2, **kw), hovertemplate='%{y:,.0f}')


def grid(id_, columns, rows, **kw):
    options = {'pagination': True, 'paginationPageSize': 25, 'paginationPageSizeSelector': [25, 50, 100], 'animateRows': False, 'enableRtl': True, **kw.pop('options', {})}
    return dag.AgGrid(id=id_, columnDefs=columns, rowData=rows, defaultColDef=dict(resizable=True, sortable=True, filter=True),
                      dashGridOptions=options, className='ag-theme-quartz club-grid', **{'style': {'height': 560}, **kw})


def note(text, color='yellow', title=None):
    return dmc.Alert(text, color=color, title=title, variant='light', my='sm')
