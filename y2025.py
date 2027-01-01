"""دمج سجل 2025 (من الإكسل الأصلي) في سجلات الشركة: حركات شهرية حقيقية + أرصدة الصناديق من 1 يناير 2025."""
import calendar
import db, logic as lg

SRC = 'Excel 2025'
SRC26 = 'Excel 2026'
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


def _norm(n): return (n or '').strip().replace('ة', 'ه').replace('أ', 'ا').replace('إ', 'ا')


def build26(rows):
    """يناير وفبراير 2026 من إكسل: بنود شهرية، ومساهمة كل عضو باسمه، وقسط الوالد (161) دخلاً."""
    names = {_norm(r.name): r.name for r in db.members().itertuples()}
    out = []
    for m in rows:
        d = _eom(m['month']); note = (m.get('note') or '').strip(); nt = ('إكسل 2026: ' + note) if note else 'إكسل 2026'
        add = lambda kind, amt, cat, member='', party='': out.append(dict(tdate=d, kind=kind, amount=float(amt), category=cat, member=member, party=party, note=nt, source=SRC26))
        for k, v in m['ded'].items():
            cat, party = DED[k]
            if k == 'قسط MG وفورد' and abs(v - 261) < .01:
                add('out', 100, 'mg', '', 'MG'); add('out', 161, 'ford', '', 'فورد')
            else:
                add('out', v, cat, '', 'كريم ونويد' if k == 'راتب كريم' else party)
        for k, v in m['other_in'].items():
            cat, party = INC[k]; add('in', v, cat, '', party)
        for k, v in m['members'].items():
            add('in', v, 'members', names.get(_norm(k), k))
        if m.get('father_excl'):
            add('in', m['father_excl'], 'ford_in', '', 'الوالد')
        i = sum(x['amount'] for x in out if x['tdate'] == d and x['kind'] == 'in'); o = sum(x['amount'] for x in out if x['tdate'] == d and x['kind'] == 'out')
        assert abs(i - m['income'] - m.get('father_excl', 0)) < .01 and abs(o - m['deductions']) < .01, f"مجموع {m['month']} لا يطابق إكسل"
    return out


def integrate(who, use_excel_2026=True):
    h = (db.get_setting('history') or {}).get('2025')
    if not h:
        raise ValueError('استورد سجل 2025 أولاً.')
    tx, meta = build(h)
    end = meta['balances'][-1]['total']
    db.run("DELETE FROM transactions WHERE source IN (:a,:b)", a=SRC, b=SRC26)
    db.run("UPDATE transactions SET cancelled=0 WHERE cancelled=2")
    h26 = (db.get_setting('history') or {}).get('2026') or []
    old_bank = float(lg.S('opening_bank')) + float(db.q("SELECT COALESCE(SUM(CASE WHEN kind='in' THEN amount ELSE -amount END),0) v FROM transactions WHERE tdate>='2026-01-01' AND source NOT IN ('Excel 2025','Excel 2026') AND COALESCE(cancelled,0) IN (0,2)").iloc[0, 0])
    if use_excel_2026 and h26:
        rows26 = [m for m in h26 if m['month'] in ('2026-01', '2026-02')]
        tx26 = build26(rows26)
        db.run("UPDATE transactions SET cancelled=2 WHERE tdate>='2026-01-01' AND tdate<='2026-02-31' AND COALESCE(cancelled,0)=0")
        tx += tx26
    else:
        use_excel_2026 = False
    for t in tx:
        db.add_txn(t['tdate'], t['kind'], t['amount'], t['category'], t['member'], t['party'], t['note'], t.get('source', SRC), who)
    have = {r[0] for r in db.q('SELECT month FROM months').itertuples(index=False)}
    for b in meta['balances']:
        if b['month'] not in have:
            db.run('INSERT INTO months (month,locked,bank_balance,note) VALUES (:m,1,:b,NULL)', m=b['month'], b=b['total'])
    h26 = (db.get_setting('history') or {}).get('2026') or []
    meta['bal2026'] = [{'month': m['month'], **{k: float(m[k]) for k in FK}, 'total': float(m['total']), 'income': float(m['income']), 'deductions': float(m['deductions'])} for m in h26 if m['month'] in ('2026-01', '2026-02')]
    meta['excel_end'] = end
    meta['excel26'] = use_excel_2026
    meta['bank_open_2026'] = end if use_excel_2026 else lg.S('opening_bank')
    meta['gap'] = round(lg.S('opening_bank') - end, 3)
    meta['bank_adj'] = 0.0
    db.set_setting('y2025', meta)
    if use_excel_2026:
        meta['bank_adj'] = round(old_bank - lg.bank_balance(), 3)   # فرق إكسل عن البنك في يناير وفبراير: يُبقي رصيد الحساب مطابقاً للبنك ويظهر بنداً غير مفسَّر
        db.set_setting('y2025', meta)
    db.log(who, f'دمج سجل 2025 في السجلات: {len(tx)} حركة. فرق رصيد البنك بين نهاية 2025 وبداية 2026: {meta["gap"]}')
    return len(tx), meta


def remove(who):
    db.run("DELETE FROM transactions WHERE source IN (:a,:b)", a=SRC, b=SRC26)
    db.run("UPDATE transactions SET cancelled=0 WHERE cancelled=2")
    db.run("DELETE FROM months WHERE month LIKE '2025-%'")
    db.run("DELETE FROM settings WHERE k='y2025'")
    db.log(who, 'فك دمج سجل 2025 من السجلات')
