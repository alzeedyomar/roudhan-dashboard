"""دمج سجل 2025 (من الإكسل الأصلي) في سجلات الشركة: حركات شهرية حقيقية + أرصدة الصناديق من 1 يناير 2025."""
import calendar
import db, logic as lg

SRC = 'Excel 2025'
DED = {'خصومات من صندوق البيت': ('home', ''), 'اعمال خيرية': ('char', ''), 'تكاليف مشروع المانجو': ('mango', ''), 'تكاليف مشروع البيت المحمي': ('gh', ''),
       'خصومات من صندوق المزرعة': ('farm', ''), 'فاتورة الكهرباء': ('elec', ''), 'راتب كريم': ('wage', 'كريم'), 'قسط جمعية مالية': ('jam', ''),
       'قسط MG وفورد': ('mg', 'MG + فورد (مجمّع في إكسل 2025)'), 'راتب الوالدة': ('mom', '')}
INC = {'المستثمر (الجمعية)': ('invest_in', ''), 'حشيش': ('grass', ''), 'إيجار محل الغاز': ('gas', ''), 'إيجار السكن': ('rent', ''), 'أخرى': ('misc', '')}
FK = ['home', 'farm', 'charity', 'projects', 'emergency']


def _eom(ym):
    y, m = map(int, ym.split('-')); return f'{ym}-{calendar.monthrange(y, m)[1]:02d}'


def build(rows):
    """rows: history['2025'] (12 شهراً). يرجع قائمة الحركات وأرصدة الصناديق الشهرية. يرفع AssertionError إن لم تتطابق المجاميع."""
    out = []
    for m in rows:
        d = _eom(m['month']); note = (m.get('note') or '').strip()
        nt = ('إكسل 2025: ' + note) if note else 'إكسل 2025'
        for k, v in m['ded'].items():
            cat, party = DED[k]
            out.append(dict(tdate=d, kind='out', amount=float(v), category=cat, member='', party=party, note=nt, source=SRC))
        for k, v in m['other_in'].items():
            cat, party = INC[k]
            out.append(dict(tdate=d, kind='in', amount=float(v), category=cat, member='', party=party, note=nt, source=SRC))
        mem = dict(m['members']); dad = mem.pop('الوالد', 0)
        if dad:
            out.append(dict(tdate=d, kind='in', amount=float(dad), category='ford_in', member='', party='الوالد', note=nt, source=SRC))
        tot = sum(mem.values())
        if tot:
            out.append(dict(tdate=d, kind='in', amount=float(tot), category='members', member='', party='إجمالي مساهمات الأعضاء (السجل الفردي في صفحة سجل 2025)', note=nt, source=SRC))
        i = sum(x['amount'] for x in out if x['tdate'] == d and x['kind'] == 'in'); o = sum(x['amount'] for x in out if x['tdate'] == d and x['kind'] == 'out')
        assert abs(i - m['income']) < .01 and abs(o - m['deductions']) < .01, f"مجموع {m['month']} لا يطابق الإكسل"
    opening = rows[0]['total'] - rows[0]['income'] + rows[0]['deductions']
    bal = [{'month': m['month'], **{k: float(m[k]) for k in FK}, 'total': float(m['total'])} for m in rows]
    return out, {'opening': round(opening, 3), 'balances': bal}


def integrate(who):
    h = (db.get_setting('history') or {}).get('2025')
    if not h:
        raise ValueError('استورد سجل 2025 أولاً.')
    tx, meta = build(h)
    end = meta['balances'][-1]['total']
    db.run("DELETE FROM transactions WHERE source=:s", s=SRC)
    for t in tx:
        db.add_txn(t['tdate'], t['kind'], t['amount'], t['category'], t['member'], t['party'], t['note'], SRC, who)
    have = {r[0] for r in db.q('SELECT month FROM months').itertuples(index=False)}
    for b in meta['balances']:
        if b['month'] not in have:
            db.run('INSERT INTO months (month,locked,bank_balance,note) VALUES (:m,1,:b,NULL)', m=b['month'], b=b['total'])
    h26 = (db.get_setting('history') or {}).get('2026') or []
    meta['bal2026'] = [{'month': m['month'], **{k: float(m[k]) for k in FK}, 'total': float(m['total']), 'income': float(m['income']), 'deductions': float(m['deductions'])} for m in h26 if m['month'] in ('2026-01', '2026-02')]
    meta['excel_end'] = end
    meta['bank_open_2026'] = lg.S('opening_bank')
    meta['gap'] = round(meta['bank_open_2026'] - end, 3)
    db.set_setting('y2025', meta)
    db.log(who, f'دمج سجل 2025 في السجلات: {len(tx)} حركة. فرق رصيد البنك بين نهاية 2025 وبداية 2026: {meta["gap"]}')
    return len(tx), meta


def remove(who):
    db.run("DELETE FROM transactions WHERE source=:s", s=SRC)
    db.run("DELETE FROM months WHERE month LIKE '2025-%'")
    db.run("DELETE FROM settings WHERE k='y2025'")
    db.log(who, 'فك دمج سجل 2025 من السجلات')
