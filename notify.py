import os, datetime as dt
import requests
import db, logic as lg

def channels():
    return {'telegram': bool(os.environ.get('TELEGRAM_BOT_TOKEN') and os.environ.get('TELEGRAM_CHAT_ID')),
            'email': bool(os.environ.get('SMTP_HOST') and os.environ.get('MAIL_TO'))}

def send(text, subject='شركة روضان'):
    res = {}
    if channels()['telegram']:
        try:
            r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                              json={'chat_id': os.environ['TELEGRAM_CHAT_ID'], 'text': text}, timeout=15)
            res['telegram'] = r.status_code
        except Exception as e:
            res['telegram'] = str(e)[:80]
    if channels()['email']:
        try:
            import smtplib
            from email.mime.text import MIMEText
            m = MIMEText(text, 'plain', 'utf-8'); m['Subject'] = subject
            m['From'] = os.environ.get('SMTP_USER', 'roudhan@localhost'); m['To'] = os.environ['MAIL_TO']
            with smtplib.SMTP(os.environ['SMTP_HOST'], int(os.environ.get('SMTP_PORT', 587)), timeout=20) as s:
                s.starttls()
                if os.environ.get('SMTP_USER'): s.login(os.environ['SMTP_USER'], os.environ.get('SMTP_PASS', ''))
                s.send_message(m, to_addrs=[a.strip() for a in os.environ['MAIL_TO'].split(',')])
            res['email'] = 'ok'
        except Exception as e:
            res['email'] = str(e)[:80]
    return res

def reminders_text(today=None):
    today = today or dt.date.today(); ym = lg.cur_month(today)
    st = lg.member_status(ym); st = st[st.active]
    late = st[st.balance < -0.0005]
    paid_this = lg.member_matrix(today.year)
    lines = [f'تذكير مساهمات شركة روضان — {lg.mlabel(ym)}']
    if len(late):
        for r in late.itertuples(): lines.append(f'• {r.name}: المتأخر {lg.n3(-r.balance)} ر.ع (الالتزام الشهري {lg.n3(r.monthly)})')
        lines.append('نرجو التحويل لحساب الشركة وإرسال الإيصال في الجروب.')
    else:
        lines.append('لا توجد متأخرات — جزاكم الله خيراً.')
    return '\n'.join(lines), len(late)

def monthly_summary_text(today=None):
    today = today or dt.date.today()
    prev = (today.replace(day=1) - dt.timedelta(days=1)).strftime('%Y-%m')
    s = lg.month_summary(prev); return lg.summary_text(s, lg.member_status(prev))

def run_daily(today=None, force=False):
    today = today or dt.date.today(); out = {'date': str(today), 'sent': []}
    days = [int(x) for x in str(lg.S('reminder_days')).split(',') if x.strip().isdigit()]
    if force or today.day in days:
        txt, n = reminders_text(today)
        if n or force: out['reminder'] = txt; out['sent'].append(send(txt, 'تذكير مساهمات روضان'))
    if force or today.day == 1:
        txt = monthly_summary_text(today); out['summary'] = txt; out['sent'].append(send(txt, 'الملخص الشهري — روضان'))
    return out
