"""قاعدة البيانات: الجداول، السجل، الاستيراد والتصدير."""
import os, json
from datetime import datetime
import pandas as pd
from sqlalchemy import create_engine, text


def _url():
    u = os.environ.get('DATABASE_URL', '').strip()
    if not u:
        return 'sqlite:///local.db'
    for old in ('postgres://', 'postgresql://'):
        if u.startswith(old):
            return 'postgresql+psycopg://' + u[len(old):]
    return u


engine = create_engine(_url(), pool_pre_ping=True, future=True)
IS_PG = engine.dialect.name == 'postgresql'
PK = 'SERIAL PRIMARY KEY' if IS_PG else 'INTEGER PRIMARY KEY AUTOINCREMENT'


def now():
    return datetime.utcnow().isoformat(timespec='seconds')


def init():
    with engine.begin() as c:
        c.execute(text(f'''CREATE TABLE IF NOT EXISTS transactions (
            id {PK}, tdate VARCHAR(10) NOT NULL, kind VARCHAR(3) NOT NULL, amount NUMERIC(12,3) NOT NULL,
            category VARCHAR(30) NOT NULL, member VARCHAR(60), party VARCHAR(80), note TEXT,
            source VARCHAR(20) DEFAULT 'manual', cancelled INTEGER DEFAULT 0, created_by VARCHAR(60), created_at VARCHAR(25))'''))
        c.execute(text('''CREATE TABLE IF NOT EXISTS members (
            name VARCHAR(60) PRIMARY KEY, monthly NUMERIC(10,3), start_month VARCHAR(7), end_month VARCHAR(7),
            opening_credit NUMERIC(10,3) DEFAULT 0, hist2025 NUMERIC(10,3) DEFAULT 0, phone VARCHAR(30) DEFAULT '')'''))
        c.execute(text('CREATE TABLE IF NOT EXISTS settings (k VARCHAR(60) PRIMARY KEY, v TEXT)'))
        c.execute(text('''CREATE TABLE IF NOT EXISTS months (
            month VARCHAR(7) PRIMARY KEY, locked INTEGER DEFAULT 1, bank_balance NUMERIC(14,3), note TEXT)'''))
        c.execute(text(f'''CREATE TABLE IF NOT EXISTS users (
            id {PK}, username VARCHAR(60) UNIQUE NOT NULL, password_hash VARCHAR(255) NOT NULL, role VARCHAR(10) NOT NULL,
            active INTEGER DEFAULT 1, must_change INTEGER DEFAULT 1, session_key VARCHAR(40) DEFAULT '',
            failures INTEGER DEFAULT 0, locked_until VARCHAR(25))'''))
        c.execute(text(f'''CREATE TABLE IF NOT EXISTS change_history (
            id {PK}, at VARCHAR(25), who VARCHAR(60), what TEXT)'''))
        c.execute(text(f'''CREATE TABLE IF NOT EXISTS updates (
            id {PK}, udate VARCHAR(10), month VARCHAR(7), note TEXT, bank_balance FLOAT, n_rows INTEGER, created_by VARCHAR(60), created_at VARCHAR(25))'''))
        c.execute(text(f'''CREATE TABLE IF NOT EXISTS actions (
            id {PK}, title VARCHAR(200) NOT NULL, detail TEXT, due VARCHAR(10), status VARCHAR(8) DEFAULT 'open',
            created_by VARCHAR(60), created_at VARCHAR(25), done_at VARCHAR(25))'''))
        c.execute(text(f'''CREATE TABLE IF NOT EXISTS transfers (
            id {PK}, tdate VARCHAR(10) NOT NULL, from_fund VARCHAR(12) NOT NULL, to_fund VARCHAR(12) NOT NULL, amount NUMERIC(12,3) NOT NULL,
            ttype VARCHAR(8) DEFAULT 'support', reason TEXT, cancelled INTEGER DEFAULT 0, created_by VARCHAR(60), created_at VARCHAR(25))'''))
        c.execute(text(f'''CREATE TABLE IF NOT EXISTS scenarios (
            id {PK}, name VARCHAR(60), inputs TEXT, created_by VARCHAR(60))'''))
    try:
        with engine.begin() as c:
            c.execute(text('ALTER TABLE updates ADD COLUMN snap TEXT'))
    except Exception:
        pass


def q(sql, **p):
    with engine.connect() as c:
        return pd.read_sql(text(sql), c, params=p)


def run(sql, **p):
    with engine.begin() as c:
        return c.execute(text(sql), p)


def one(sql, **p):
    with engine.connect() as c:
        return c.execute(text(sql), p).fetchone()


def log(who, what):
    run('INSERT INTO change_history (at,who,what) VALUES (:a,:w,:t)', a=now(), w=who, t=what)


def get_setting(k, default=None):
    r = one('SELECT v FROM settings WHERE k=:k', k=k)
    return json.loads(r[0]) if r else default


def set_setting(k, v):
    with engine.begin() as c:
        c.execute(text('DELETE FROM settings WHERE k=:k'), {'k': k})
        c.execute(text('INSERT INTO settings (k,v) VALUES (:k,:v)'), {'k': k, 'v': json.dumps(v, ensure_ascii=False)})


def txns(include_cancelled=False):
    w = '' if include_cancelled else 'WHERE COALESCE(cancelled,0)=0'
    df = q(f'SELECT id,tdate,kind,amount,category,member,party,note,source,cancelled FROM transactions {w} ORDER BY tdate,id')
    df['amount'] = df['amount'].astype(float)
    return df


def transfers(include_cancelled=False):
    w = '' if include_cancelled else 'WHERE COALESCE(cancelled,0)=0'
    df = q(f'SELECT id,tdate,from_fund,to_fund,amount,ttype,reason,cancelled,created_by FROM transfers {w} ORDER BY tdate,id')
    df['amount'] = df['amount'].astype(float)
    return df


def add_transfer(tdate, src, dst, amount, ttype, reason, by):
    run('INSERT INTO transfers (tdate,from_fund,to_fund,amount,ttype,reason,cancelled,created_by,created_at) VALUES (:d,:f,:t,:a,:y,:r,0,:by,:c)', d=tdate, f=src, t=dst, a=float(amount), y=ttype, r=reason or '', by=by, c=now())


def members():
    df = q('SELECT * FROM members ORDER BY monthly DESC, name')
    for c in ('monthly', 'opening_credit', 'hist2025'):
        df[c] = df[c].astype(float)
    return df


def months():
    return q('SELECT month,locked,bank_balance,note FROM months ORDER BY month')


def add_txn(tdate, kind, amount, category, member='', party='', note='', source='manual', by=''):
    run('INSERT INTO transactions (tdate,kind,amount,category,member,party,note,source,cancelled,created_by,created_at) VALUES (:d,:k,:a,:c,:m,:p,:n,:s,0,:by,:t)',
        d=tdate, k=kind, a=float(amount), c=category, m=member or '', p=party or '', n=note or '', s=source, by=by, t=now())


def cancel_txn(i):
    run('UPDATE transactions SET cancelled=1 WHERE id=:i', i=int(i))


def import_seed(seed, replace=True, who='استيراد'):
    """seed: transactions, members, settings, months. Users and history stay."""
    with engine.begin() as c:
        if replace:
            for t in ('transactions', 'members', 'months'):
                c.execute(text(f'DELETE FROM {t}'))
        for t in seed.get('transactions', []):
            c.execute(text('INSERT INTO transactions (tdate,kind,amount,category,member,party,note,source,cancelled,created_by,created_at) VALUES (:tdate,:kind,:amount,:category,:member,:party,:note,:source,:cancelled,:by,:t)'),
                      {**{k: t.get(k, '') for k in ('tdate', 'kind', 'amount', 'category', 'member', 'party', 'note')}, 'source': t.get('source', 'bank'),
                       'cancelled': int(t.get('cancelled') or 0), 'by': t.get('created_by') or who, 't': now()})
        for m in seed.get('members', []):
            c.execute(text('INSERT INTO members (name,monthly,start_month,end_month,opening_credit,hist2025,phone) VALUES (:name,:monthly,:start_month,:end_month,:opening_credit,:hist2025,:phone)'),
                      {k: m.get(k) for k in ('name', 'monthly', 'start_month', 'end_month', 'opening_credit', 'hist2025', 'phone')})
        for m in seed.get('months', []):
            c.execute(text('INSERT INTO months (month,locked,bank_balance,note) VALUES (:month,:locked,:bank_balance,:note)'),
                      {'month': m['month'], 'locked': int(m.get('locked', 1)), 'bank_balance': m.get('bank_balance'), 'note': m.get('note')})
    with engine.begin() as c:
        if replace and 'actions' in seed:
            c.execute(text('DELETE FROM actions'))
        for a in seed.get('actions', []) if replace else []:
            c.execute(text('INSERT INTO actions (title,detail,due,status,created_by,created_at,done_at) VALUES (:title,:detail,:due,:status,:created_by,:created_at,:done_at)'), {k: (a.get(k) or None) if k == 'done_at' else (a.get(k) or '') for k in ('title', 'detail', 'due', 'status', 'created_by', 'created_at', 'done_at')})
        if replace and 'transfers' in seed:
            c.execute(text('DELETE FROM transfers'))
        for t in seed.get('transfers', []) if replace else []:
            c.execute(text('INSERT INTO transfers (tdate,from_fund,to_fund,amount,ttype,reason,cancelled,created_by,created_at) VALUES (:tdate,:from_fund,:to_fund,:amount,:ttype,:reason,:cancelled,:created_by,:t)'),
                      {'tdate': t['tdate'], 'from_fund': t['from_fund'], 'to_fund': t['to_fund'], 'amount': t['amount'], 'ttype': t.get('ttype') or 'support', 'reason': t.get('reason') or '', 'cancelled': int(t.get('cancelled') or 0), 'created_by': t.get('created_by') or who, 't': now()})
        if replace and 'updates' in seed:
            c.execute(text('DELETE FROM updates'))
        for u in seed.get('updates', []) if replace else []:
            c.execute(text('INSERT INTO updates (udate,month,note,bank_balance,n_rows,created_by,created_at,snap) VALUES (:udate,:month,:note,:bank_balance,:n_rows,:created_by,:created_at,:snap)'), {'snap': u.get('snap') or None, 'udate': u.get('udate'), 'month': u.get('month'), 'note': u.get('note') or '', 'bank_balance': u.get('bank_balance') or None, 'n_rows': int(u.get('n_rows') or 0), 'created_by': u.get('created_by') or '', 'created_at': u.get('created_at') or ''})
    for k, v in seed.get('settings', {}).items():
        set_setting(k, v)
    log(who, f"استيراد بيانات: {len(seed.get('transactions', []))} معاملة و{len(seed.get('members', []))} عضواً")


def export_all():
    t = txns(True).drop(columns=['id'])
    return {'transactions': t.to_dict('records'), 'members': members().to_dict('records'), 'months': months().to_dict('records'),
            'settings': {r.k: json.loads(r.v) for r in q('SELECT k,v FROM settings').itertuples()},
            'transfers': transfers(True).drop(columns=['id']).to_dict('records'),
            'actions': q('SELECT title,detail,due,status,created_by,created_at,done_at FROM actions ORDER BY id').fillna('').to_dict('records'),
            'updates': q('SELECT udate,month,note,bank_balance,n_rows,created_by,created_at,snap FROM updates ORDER BY id').fillna('').to_dict('records')}


def has_data():
    return int(q('SELECT COUNT(*) n FROM transactions').iloc[0, 0]) > 0


def lock_imported_months():
    """كل شهر فيه حركات ولا سطر له في الجدول يصبح منشوراً ومقفلاً."""
    have = {r[0] for r in q('SELECT month FROM months').itertuples(index=False)}
    for m in sorted(set(txns(True).tdate.str[:7])):
        if m not in have:
            run('INSERT INTO months (month,locked,bank_balance,note) VALUES (:m,1,NULL,NULL)', m=m)
