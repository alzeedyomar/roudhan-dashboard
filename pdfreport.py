"""ملف PDF من صفحة واحدة لكل تحديث شهري منشور، مبني من لقطة محفوظة وقت النشر."""
import io, os, re, json
import arabic_reshaper
from bidi import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepInFrame, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
import i18n

FONT = os.path.join(os.path.dirname(__file__), 'assets', 'fonts')
pdfmetrics.registerFont(TTFont('F', os.path.join(FONT, 'DejaVuSans.ttf')))
pdfmetrics.registerFont(TTFont('FB', os.path.join(FONT, 'DejaVuSans-Bold.ttf')))
AR = re.compile('[\u0600-\u06FF]')
GREEN, RED, INK, GREY, LINE = colors.HexColor('#1f7a4d'), colors.HexColor('#b3261e'), colors.HexColor('#1c1b1a'), colors.HexColor('#6b6b6b'), colors.HexColor('#d9d6cf')


def om(v, d=1):
    return f'{float(v):,.{d}f}'


_R = arabic_reshaper.ArabicReshaper({'support_ligatures': False, 'delete_harakat': True})


def shape(s):
    s = '' if s is None else str(s)
    if not AR.search(s):
        return s
    return get_display(_R.reshape(s))


def build(snap, en=False):
    rtl = not en
    N = lambda s: i18n._one(s) if en and isinstance(s, str) else s
    T = lambda s: shape(N(s))
    al = 2 if rtl else 0
    st = lambda **k: ParagraphStyle('s', fontName=k.pop('font', 'F'), fontSize=k.pop('size', 8.5), leading=k.pop('lead', 11), alignment=k.pop('align', al), textColor=k.pop('color', INK), **k)
    P = lambda s, **k: Paragraph(T(s).replace('&', '&amp;'), st(**k))
    order = (lambda r: list(reversed(r))) if rtl else (lambda r: r)

    def table(head, rows, widths, num_cols=(), bold_last=False):
        data = [order([P(h, font='FB', size=8, color=colors.white) for h in head])] + [order([P(c, align=(2 if i in num_cols else al)) if not isinstance(c, Paragraph) else c for i, c in enumerate(r)]) for r in rows]
        w = order(list(widths))
        t = Table(data, colWidths=w, repeatRows=1)
        sty = [('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3a3a38')), ('LINEBELOW', (0, 1), (-1, -1), .25, LINE), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
               ('TOPPADDING', (0, 0), (-1, -1), 2.2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2.2), ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3)]
        if bold_last:
            sty.append(('BACKGROUND', (0, -1), (-1, -1), colors.HexColor('#efede8')))
        t.setStyle(TableStyle(sty))
        return t

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=10 * mm, bottomMargin=10 * mm, title=N('شركة روضان — تحديث ') + snap['date'])
    W = A4[0] - 24 * mm
    s = []
    s.append(P('شركة روضان — التحديث المالي', font='FB', size=16, lead=20))
    s.append(P(f"{snap['date']} · {snap['month_label']} · {snap['by']}", size=9, color=GREY))
    s.append(Spacer(1, 4 * mm))
    kp = [('رصيد الحساب (البنك)', om(snap['bank'], 3), INK), ('دخل هذا التحديث', om(snap['in'], 1), GREEN), ('مصروف هذا التحديث', om(snap['out'], 1), RED), ('الصافي', om(snap['in'] - snap['out'], 1), GREEN if snap['in'] >= snap['out'] else RED)]
    cell = lambda lab, val, col: [P(lab, size=7.5, color=GREY, align=1), P(val + ' ' + N('ر.ع'), font='FB', size=12.5, lead=16, align=1, color=col)]
    k = Table([order([cell(*x) for x in kp])], colWidths=[W / 4] * 4)
    k.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), .5, LINE), ('INNERGRID', (0, 0), (-1, -1), .5, LINE), ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#faf9f6')), ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5)]))
    s += [k, Spacer(1, 4 * mm)]

    rows = snap['rows']
    if len(rows) > 16:
        g = {}
        for r in rows:
            key = (r['kind'], r['cat']); g[key] = g.get(key, 0) + r['amount']
        rows = [dict(kind=k0, cat=c, party='', amount=a, n=sum(1 for r in snap['rows'] if (r['kind'], r['cat']) == (k0, c))) for (k0, c), a in g.items()]
    body = [[r['cat'] + (f" ×{r['n']}" if r.get('n', 1) > 1 else ''), r['party'] or '', om(r['amount'], 3) if r['kind'] == 'in' else '', om(r['amount'], 3) if r['kind'] == 'out' else ''] for r in rows]
    body.append(['المجموع', '', om(snap['in'], 3), om(snap['out'], 3)])
    s.append(P('الحركات المنشورة في هذا التحديث', font='FB', size=10, lead=13))
    s.append(table(['البند', 'الطرف', 'دخل', 'مصروف'], body, [W * .37, W * .33, W * .15, W * .15], num_cols=(2, 3), bold_last=True))
    s.append(Spacer(1, 3 * mm))

    fr = [[f['name'], om(f['bal'], 1), f.get('sub', '')] for f in snap['funds']]
    left = [P('أرصدة الصناديق الآن', font='FB', size=10, lead=13), table(['الصندوق', 'الرصيد', ''], fr, [W * .24, W * .12, W * .14], num_cols=(1,))]
    late = [[m['name'], om(m['late'], 1)] for m in snap['late']] or [['—', '']]
    paid = '، '.join(snap['paid']) if snap['paid'] else '—'
    right = [P('الأعضاء', font='FB', size=10, lead=13), P(N('سدّد في هذا التحديث:') + ' ' + paid, size=8), Spacer(1, 1.5 * mm), table(['المتأخر', 'ر.ع'], late, [W * .3, W * .16], num_cols=(1,))]
    two = Table([order([left, right])], colWidths=order([W * .52, W * .48]), hAlign='CENTER')
    two.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 2), ('RIGHTPADDING', (0, 0), (-1, -1), 2)]))
    s.append(two)
    s.append(Spacer(1, 3 * mm))

    notes = [x for x in [snap.get('note'), ('إجراء جديد: ' + snap['action']) if snap.get('action') else ''] + snap.get('alerts', []) if x]
    if notes:
        s.append(P('ملاحظات وتنبيهات', font='FB', size=10, lead=13))
        for n in notes:
            s.append(P('• ' + n, size=8.5))
    s.append(Spacer(1, 3 * mm))
    s.append(P(f"{N('رصيد السجلات')} {om(snap['cash'], 3)} · {N('رصيد البنك المُدخل')} {om(snap['bank'], 3)}" + (f" · {N('سبب الفرق')}: {snap['reason']}" if snap.get('reason') else '') + f" · {snap['created']}", size=7, color=GREY, align=1))
    frame = KeepInFrame(W, A4[1] - 20 * mm, s, mode='shrink')
    doc.build([frame])
    return buf.getvalue()
