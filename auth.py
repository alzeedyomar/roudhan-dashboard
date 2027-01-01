"""الدخول والأدوار وحماية كل صفحة وكل callback."""
import datetime as dt, hmac, os, secrets
from functools import wraps
from flask import Response, abort, redirect, render_template_string, request, session
from flask_login import LoginManager, UserMixin, current_user, login_user, logout_user
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
import db

ROLES = {'admin': 'مدير', 'member': 'عضو', 'viewer': 'مطّلع'}
OPEN_PATHS = {'/login', '/setup', '/healthz', '/robots.txt', '/assets/style.css'}
MAX_FAILURES, LOCK_MINUTES, MIN_PASSWORD = 5, 15, 10
PAGE = """<!doctype html><html lang="{{ lang }}" dir="{{ dir }}"><head><meta charset="utf-8"><title>{{ title }}</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<link rel="stylesheet" href="/assets/style.css"></head><body class="signin"><main>
<h1>{{ title }}</h1><p>{{ intro }}</p>{% if error %}<p class="error" role="alert">{{ error }}</p>{% endif %}
<form method="post"><input type="hidden" name="csrf" value="{{ csrf }}">
{% for f in fields %}<label for="{{ f[0] }}">{{ f[1] }}</label>
<input id="{{ f[0] }}" name="{{ f[0] }}" type="{{ f[2] }}" autocomplete="{{ f[3] }}" required>{% endfor %}
<button type="submit">{{ button }}</button></form></main></body></html>"""


class SignedIn(UserMixin):
    def __init__(self, r):
        self.id, self.username, self.role = f'{r.id}:{r.session_key}', r.username, r.role
        self.pk, self.must_change = r.id, bool(r.must_change)


def csrf_token():
    if 'csrf' not in session:
        session['csrf'] = secrets.token_urlsafe(24)
    return session['csrf']


def check_csrf():
    if not hmac.compare_digest(session.get('csrf', ''), request.form.get('csrf', '') or '-'):
        abort(400, 'بقيت الصفحة مفتوحة طويلاً. ارجع وأعد تحميلها ثم حاول من جديد.')


def show(fields, intro, button, error=None, code=200):
    import i18n
    en = i18n.lang() == 'en'
    t = i18n.tr
    fields = [(f[0], t(f[1]), *f[2:]) for f in fields]
    return render_template_string(PAGE, fields=fields, intro=t(intro), button=t(button), error=t(error) if error else error, csrf=csrf_token(), dir='ltr' if en else 'rtl', lang='en' if en else 'ar', title=t('شركة روضان')), code


def set_password(uid, password, must_change):
    db.run('UPDATE users SET password_hash=:h, session_key=:s, must_change=:m, failures=0, locked_until=NULL WHERE id=:i',
           h=generate_password_hash(password), s=secrets.token_hex(8), m=int(must_change), i=uid)


def password_problem(password, again=None):
    if len(password) < MIN_PASSWORD:
        return f'استخدم {MIN_PASSWORD} خانات على الأقل.'
    if again is not None and password != again:
        return 'كلمتا المرور غير متطابقتين.'
    return None


def is_admin():
    return current_user.is_authenticated and current_user.role == 'admin'


def can_move():
    """من يحق له تحويل مال بين الصناديق: المدير فقط."""
    return current_user.is_authenticated and current_user.role == 'admin'


def mover_only(fn):
    @wraps(fn)
    def inner(*a, **k):
        if not can_move():
            abort(403)
        return fn(*a, **k)
    return inner


def admin_only(fn):
    """للـ callbacks: القائمة تخفي صفحات المدير، وهذا ما يمنع العضو فعلياً."""
    @wraps(fn)
    def inner(*a, **k):
        if not is_admin():
            abort(403)
        return fn(*a, **k)
    return inner


VIEWER_PAGES = {'/', '/fund', '/funds', '/plan', '/cashflow'}


def may_open(path):
    if current_user.role == 'viewer':
        return path in VIEWER_PAGES
    return current_user.role == 'admin' or not path.startswith('/admin')


def _row(uid):
    return db.one('SELECT id,username,password_hash,role,active,must_change,session_key,failures,locked_until FROM users WHERE id=:i', i=uid)


def setup(server):
    live = bool(os.environ.get('RENDER'))
    key = os.environ.get('SECRET_KEY')
    if live and not key:
        raise RuntimeError('اضبط SECRET_KEY قبل التشغيل.')
    server.secret_key = key or 'local-development-only'
    server.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=live,
                         PERMANENT_SESSION_LIFETIME=dt.timedelta(days=14), MAX_CONTENT_LENGTH=20 * 1024 * 1024)
    if live:
        server.wsgi_app = ProxyFix(server.wsgi_app, x_for=1, x_proto=1, x_host=1)
    manager = LoginManager(server)

    @manager.user_loader
    def load(uid):
        pk, _, sk = uid.partition(':')
        r = _row(int(pk)) if pk.isdigit() else None
        return SignedIn(r) if r and r.active and r.session_key == sk else None

    @server.before_request
    def guard():
        path = request.path
        if path.startswith('/cron/'):
            tok = os.environ.get('CRON_TOKEN', '')
            if tok and hmac.compare_digest(tok, request.args.get('token', '')):
                return None
            abort(403)
        if path in OPEN_PATHS or path.startswith('/lang/'):
            return None
        if not current_user.is_authenticated:
            if request.method == 'GET' and not path.startswith('/_dash') and not path.startswith('/assets'):
                return redirect('/login')
            abort(401)
        if current_user.must_change and path not in ('/password', '/logout'):
            if request.method == 'GET' and not path.startswith('/_dash'):
                return redirect('/password')
            abort(403)
        if request.method == 'POST' and request.headers.get('Origin'):
            if request.headers['Origin'].split('://')[-1] != request.host:
                abort(403)
        return None

    @server.after_request
    def headers(r):
        r.headers['X-Robots-Tag'] = 'noindex, nofollow'
        r.headers['X-Content-Type-Options'] = 'nosniff'
        r.headers['Referrer-Policy'] = 'same-origin'
        r.headers['Content-Security-Policy'] = "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if live:
            r.headers['Strict-Transport-Security'] = 'max-age=31536000'
        if not request.path.startswith(('/assets', '/_dash-component-suites')):
            r.headers['Cache-Control'] = 'no-store'
        return r

    @server.get('/healthz')
    def healthz():
        return 'ok'

    @server.get('/robots.txt')
    def robots():
        return Response('User-agent: *\nDisallow: /\n', mimetype='text/plain')

    def has_users():
        return int(db.one('SELECT COUNT(*) FROM users')[0]) > 0

    @server.route('/setup', methods=['GET', 'POST'])
    def first_admin():
        if has_users():
            return redirect('/login')
        fields = [('code', 'رمز الإعداد', 'password', 'off'), ('username', 'اسم المستخدم', 'text', 'username'),
                  ('password', 'كلمة المرور الجديدة', 'password', 'new-password'), ('again', 'أعد كلمة المرور', 'password', 'new-password')]
        intro = 'أنشئ أول مدير. رمز الإعداد في إعدادات الخدمة على Render (SETUP_CODE).'
        if request.method == 'GET':
            return show(fields, intro, 'إنشاء المدير')
        check_csrf()
        code, form = os.environ.get('SETUP_CODE', ''), request.form
        if not code or not hmac.compare_digest(code.encode(), form.get('code', '').encode()):
            return show(fields, intro, 'إنشاء المدير', 'رمز الإعداد غير صحيح.', 403)
        problem = password_problem(form['password'], form['again']) or (None if form['username'].strip() else 'اكتب اسم المستخدم.')
        if problem:
            return show(fields, intro, 'إنشاء المدير', problem, 400)
        name = form['username'].strip().lower()
        db.run("INSERT INTO users (username,password_hash,role,active,must_change,session_key) VALUES (:u,'','admin',1,0,'')", u=name)
        set_password(int(db.one('SELECT id FROM users WHERE username=:u', u=name)[0]), form['password'], False)
        db.log(name, 'إنشاء أول مدير')
        return redirect('/login')

    @server.route('/login', methods=['GET', 'POST'])
    def login():
        if not has_users():
            return redirect('/setup')
        if current_user.is_authenticated:
            return redirect('/')
        fields = [('username', 'اسم المستخدم', 'text', 'username'), ('password', 'كلمة المرور', 'password', 'current-password')]
        intro = 'سجّل الدخول لمشاهدة حسابات الشركة وصناديقها وخططها.'
        if request.args.get('saved'):
            intro = 'حُفظت كلمة المرور الجديدة. سجّل الدخول بها.'
        if request.method == 'GET':
            return show(fields, intro, 'دخول')
        check_csrf()
        wrong = 'اسم المستخدم أو كلمة المرور غير صحيح. بعد 5 محاولات خاطئة يتوقف الدخول 15 دقيقة.'
        r = db.one('SELECT id,username,password_hash,role,active,must_change,session_key,failures,locked_until FROM users WHERE username=:u', u=request.form.get('username', '').strip().lower())
        if not r:
            generate_password_hash('takes the same time')
            return show(fields, intro, 'دخول', wrong, 401)
        if r.locked_until and r.locked_until > db.now():
            return show(fields, intro, 'دخول', wrong, 429)
        if not r.active or not check_password_hash(r.password_hash, request.form.get('password', '')):
            f = (r.failures or 0) + 1
            if f >= MAX_FAILURES:
                db.run('UPDATE users SET failures=0, locked_until=:l WHERE id=:i', l=(dt.datetime.utcnow() + dt.timedelta(minutes=LOCK_MINUTES)).isoformat(timespec='seconds'), i=r.id)
            else:
                db.run('UPDATE users SET failures=:f WHERE id=:i', f=f, i=r.id)
            return show(fields, intro, 'دخول', wrong, 401)
        db.run('UPDATE users SET failures=0, locked_until=NULL WHERE id=:i', i=r.id)
        session.clear(); session.permanent = True
        login_user(SignedIn(r))
        return redirect('/')

    @server.route('/password', methods=['GET', 'POST'])
    def password():
        fields = [('old', 'كلمة المرور الحالية', 'password', 'current-password'), ('password', 'كلمة المرور الجديدة', 'password', 'new-password'),
                  ('again', 'أعد كلمة المرور', 'password', 'new-password')]
        intro = 'اختر كلمة مرورك الخاصة. ستُغلق جلساتك على الأجهزة الأخرى.'
        if request.method == 'GET':
            return show(fields, intro, 'حفظ')
        check_csrf()
        r = _row(current_user.pk)
        if not check_password_hash(r.password_hash, request.form.get('old', '')):
            return show(fields, intro, 'حفظ', 'كلمة المرور الحالية غير صحيحة.', 400)
        problem = password_problem(request.form['password'], request.form['again'])
        if problem:
            return show(fields, intro, 'حفظ', problem, 400)
        set_password(r.id, request.form['password'], False)
        db.log(r.username, 'غيّر كلمة مروره')
        logout_user()
        return redirect('/login?saved=1')

    @server.post('/logout')
    def logout():
        check_csrf()
        logout_user(); session.clear()
        return redirect('/login')

    @server.get('/admin/export')
    def export():
        if not is_admin():
            abort(403)
        import json
        return Response(json.dumps(db.export_all(), ensure_ascii=False), mimetype='application/json',
                        headers={'Content-Disposition': f'attachment; filename=roudhan-backup-{dt.date.today():%Y-%m-%d}.json'})

    @server.get('/admin/update/<int:uid>.pdf')
    def update_pdf(uid):
        if not is_admin():
            abort(403)
        import json, pdfreport, i18n
        r = db.one('SELECT snap,udate FROM updates WHERE id=:i', i=uid)
        if not r or not r[0]:
            abort(404)
        en = i18n.lang() == 'en'
        return Response(pdfreport.build(json.loads(r[0]), en), mimetype='application/pdf', headers={'Content-Disposition': f'inline; filename=roudhan-update-{r[1]}.pdf'})

    @server.get('/admin/report')
    def report_xlsx():
        if not is_admin():
            abort(403)
        import report
        db.log(current_user.username, 'تنزيل التقرير الشامل')
        return Response(report.build().getvalue(), mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={'Content-Disposition': f'attachment; filename=roudhan-report-{dt.date.today():%Y-%m-%d}.xlsx'})

    @server.get('/cron/daily')
    def cron_daily():
        import notify
        from flask import jsonify
        return jsonify(notify.run_daily(force=request.args.get('force') == '1'))
