"""البنود الشهرية الثابتة: تُعرَّف مرة واحدة ثم تُؤشَّر كل شهر."""
import db

DEFAULT = [
    dict(id='gas', name='إيجار محل الغاز', kind='in', cat='gas', amount=125, party='محل الغاز', start='2026-01', end='2027-06', note='ينتهي 6-2027'),
    dict(id='rent', name='إيجار سكن المزرعة', kind='in', cat='rent', amount=0, party='', start='2026-01', end='', note='متوقف حتى يوجد مستأجر جديد'),
    dict(id='w_kareem', name='راتب كريم', kind='out', cat='wage', amount=170, party='كريم', start='2026-01', end='', note=''),
    dict(id='w_abdulsattar', name='راتب عبدالستار', kind='out', cat='wage', amount=150, party='عبدالستار', start='2026-01', end='', note=''),
    dict(id='w_imtiaz', name='راتب امتياز', kind='out', cat='wage', amount=170, party='امتياز', start='2026-01', end='', note=''),
    dict(id='w_khalifa', name='راتب خليفة', kind='out', cat='wage', amount=100, party='خليفة', start='2026-01', end='', note=''),
    dict(id='mom', name='راتب الوالدة', kind='out', cat='mom', amount=100, party='الوالدة', start='2026-01', end='', note=''),
    dict(id='elec', name='فاتورة كهرباء المزرعة', kind='out', cat='elec', amount=135, party='شركة الكهرباء', start='2026-01', end='', note='المبلغ يتغير؛ عدّله حسب الفاتورة'),
    dict(id='mg', name='قسط MG', kind='out', cat='mg', amount=100, party='قسط MG', start='2026-01', end='2030-08', note='ينتهي 8-2030'),
    dict(id='jam', name='الجمعية المالية (400)', kind='out', cat='jam', amount=400, party='الجمعية المالية', start='2026-01', end='2028-12', note='ينتهي 12-2028'),
]
KEYS = ['id', 'name', 'kind', 'cat', 'amount', 'party', 'start', 'end', 'note']


def items():
    v = db.get_setting('recurring')
    return v if v else DEFAULT


def save(rows):
    db.set_setting('recurring', rows)


def due(month, kind):
    return [i for i in items() if i['kind'] == kind and i['start'] <= month and (not i.get('end') or month <= i['end'])]


def by_id(i):
    return next((x for x in items() if x['id'] == i), None)
