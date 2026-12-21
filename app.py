import os, sqlite3, secrets, hmac, hashlib, smtplib
from email.message import EmailMessage
from datetime import datetime, timezone
from functools import wraps
from flask import Flask, request, redirect, url_for, session, flash, render_template_string, jsonify
from dotenv import load_dotenv

load_dotenv()
from werkzeug.security import generate_password_hash, check_password_hash

APP_NAME = "AyenAI Solutions"
DB_PATH = os.getenv("DATABASE_PATH", "ayenai.db")
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "change-this-before-deployment-" + secrets.token_hex(16))
ADMIN_PASSWORD_HASH = os.getenv("ADMIN_PASSWORD_HASH", "")
PAYMENT_WEBHOOK_SECRET = os.getenv("PAYMENT_WEBHOOK_SECRET", "")
PAYMENT_LINK = os.getenv("PAYMENT_LINK", "")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
FROM_EMAIL = os.getenv("FROM_EMAIL", SMTP_USER)

PLANS = {
    "Starter": {"price": 5000, "description": "One FAQ assistant and enquiry capture"},
    "Growth": {"price": 15000, "description": "FAQ assistant, lead capture and booking enquiries"},
    "Pro": {"price": 30000, "description": "Advanced workflows and monthly performance summary"},
}

BASE = """
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }} | AyenAI Solutions</title>
<style>
:root{--ink:#172033;--muted:#667085;--blue:#2357d5;--bg:#f5f7fb;--line:#e5e9f2}
*{box-sizing:border-box}body{margin:0;font-family:Arial,sans-serif;background:var(--bg);color:var(--ink);line-height:1.5}
header{background:#101a32;color:white;padding:16px 5%;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
header a{color:white;text-decoration:none;margin-left:14px}.brand{font-weight:800;font-size:19px}
main{max-width:1050px;margin:30px auto;padding:0 16px}.hero{background:linear-gradient(135deg,#172b57,#2357d5);color:white;padding:38px 26px;border-radius:18px}
h1{font-size:clamp(30px,5vw,48px);line-height:1.1;margin:0 0 14px}.hero p{max-width:650px;color:#e7edff}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px;margin:22px 0}
.card{background:white;border:1px solid var(--line);border-radius:14px;padding:20px;box-shadow:0 5px 20px #17203308}
.price{font-size:27px;font-weight:800}.muted{color:var(--muted)}label{display:block;font-weight:700;margin:12px 0 5px}
input,select,textarea{width:100%;padding:12px;border:1px solid #cfd6e3;border-radius:9px;font:inherit;background:white}
button,.btn{display:inline-block;background:var(--blue);color:white;border:0;border-radius:9px;padding:12px 17px;font-weight:700;text-decoration:none;cursor:pointer}
.btn.secondary{background:#eaf0ff;color:#2149a8}.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
table{width:100%;border-collapse:collapse;background:white}th,td{text-align:left;padding:11px;border-bottom:1px solid var(--line);font-size:14px}
.notice{background:#fff7df;padding:12px;border-radius:9px;margin:14px 0}.success{background:#e9f8ef;padding:12px;border-radius:9px;margin:14px 0}
footer{text-align:center;color:var(--muted);padding:30px 10px}.chat{background:#fff;border:1px solid var(--line);padding:15px;border-radius:12px;margin-top:15px}
@media(max-width:600px){header nav{width:100%}header a{margin:0 12px 0 0}main{margin:18px auto}.hero{padding:28px 20px}}
</style></head><body>
<header><a class="brand" href="{{ url_for('home') }}">AyenAI Solutions</a><nav><a href="{{ url_for('home') }}">Home</a><a href="{{ url_for('contact') }}">Contact</a><a href="{{ url_for('admin') }}">Owner login</a></nav></header>
<main>{% with messages=get_flashed_messages() %}{% for m in messages %}<div class="success">{{m}}</div>{% endfor %}{% endwith %}{{ body|safe }}</main>
<footer>© {{ year }} AyenAI Solutions · AI automation for growing businesses</footer></body></html>
"""

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS leads(
      id INTEGER PRIMARY KEY AUTOINCREMENT, business TEXT NOT NULL, contact TEXT NOT NULL,
      email TEXT NOT NULL, category TEXT, plan TEXT, message TEXT, status TEXT DEFAULT 'NEW',
      created_at TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS subscribers(
      id INTEGER PRIMARY KEY AUTOINCREMENT, business TEXT NOT NULL, email TEXT NOT NULL,
      plan TEXT NOT NULL, amount INTEGER NOT NULL, payment_ref TEXT UNIQUE,
      status TEXT DEFAULT 'PENDING', created_at TEXT NOT NULL)""")
    con.commit()
    return con

def page(title, body, **ctx):
    return render_template_string(BASE, title=title, body=render_template_string(body, **ctx), year=datetime.now().year)

def notify(subject, body):
    if not all([SMTP_HOST, SMTP_USER, SMTP_PASSWORD, FROM_EMAIL, ADMIN_EMAIL]):
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, FROM_EMAIL, ADMIN_EMAIL
    msg.set_content(body)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as s:
            s.starttls()
            s.login(SMTP_USER, SMTP_PASSWORD)
            s.send_message(msg)
    except Exception as e:
        app.logger.warning("Email notification failed: %s", e)

def owner_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("owner"):
            return redirect(url_for("admin"))
        return fn(*args, **kwargs)
    return wrapper

@app.route("/")
def home():
    body = """
    <section class="hero"><h1>Give your business an AI assistant.</h1>
    <p>We help restaurants, hotels and small businesses answer common questions, collect enquiries and organise booking requests — even outside business hours.</p>
    <div class="row"><a class="btn" href="#plans">See packages</a><a class="btn secondary" href="{{ url_for('contact') }}">Request a demo</a></div></section>
    <h2>What we automate</h2><div class="grid">
    <div class="card"><h3>Customer questions</h3><p>Provide instant answers to common questions using information supplied by your business.</p></div>
    <div class="card"><h3>Enquiry capture</h3><p>Collect customer contact details and requests in one organised dashboard.</p></div>
    <div class="card"><h3>Booking requests</h3><p>Capture reservation requests for staff to confirm. No double-booking promises.</p></div></div>
    <h2 id="plans">Monthly packages</h2><div class="grid">
    {% for name,p in plans.items() %}<div class="card"><h3>{{name}}</h3><div class="price">{{"{:,}".format(p.price)}} XAF</div><p class="muted">per month</p><p>{{p.description}}</p><a class="btn" href="{{ url_for('subscribe', plan=name) }}">Choose {{name}}</a></div>{% endfor %}</div>
    <p class="muted">Plans and prices are examples and can be adjusted before launch. AI answers must be configured with each client's approved business information.</p>
    """
    return page("AI business automation", body, plans=PLANS)

@app.route("/contact", methods=["GET","POST"])
def contact():
    if request.method == "POST":
        business=request.form.get("business","").strip()
        contact_name=request.form.get("contact","").strip()
        email=request.form.get("email","").strip()
        category=request.form.get("category","").strip()
        message=request.form.get("message","").strip()
        if not all([business,contact_name,email]):
            flash("Please complete business name, contact name and email.")
            return redirect(url_for("contact"))
        con=db()
        con.execute("INSERT INTO leads(business,contact,email,category,message,created_at) VALUES(?,?,?,?,?,?)",
                    (business,contact_name,email,category,message,datetime.now(timezone.utc).isoformat()))
        con.commit(); con.close()
        notify("New AyenAI demo request", f"Business: {business}\nContact: {contact_name}\nEmail: {email}\nType: {category}\nMessage: {message}")
        return page("Request received","<div class='success'><h2>Thank you!</h2><p>Your request has been received. We will contact you to discuss setup.</p></div>")
    body="""<div class="card"><h1>Request a demo</h1><p>Tell us about your business and what you want to automate.</p>
    <form method="post"><label>Business name</label><input name="business" required>
    <label>Your name</label><input name="contact" required><label>Email</label><input name="email" type="email" required>
    <label>Business type</label><select name="category"><option>Restaurant</option><option>Hotel</option><option>Online shop</option><option>Other</option></select>
    <label>What should we automate?</label><textarea name="message" rows="4"></textarea><p><button>Send request</button></p></form></div>"""
    return page("Request a demo",body)

@app.route("/subscribe/<plan>", methods=["GET","POST"])
def subscribe(plan):
    if plan not in PLANS: return "Unknown plan",404
    if request.method=="POST":
        business=request.form.get("business","").strip()
        email=request.form.get("email","").strip()
        if not business or not email: flash("Please enter business name and email."); return redirect(url_for("subscribe",plan=plan))
        ref="AY-"+secrets.token_hex(7).upper()
        con=db()
        con.execute("INSERT INTO subscribers(business,email,plan,amount,payment_ref,created_at) VALUES(?,?,?,?,?,?)",
                    (business,email,plan,PLANS[plan]["price"],ref,datetime.now(timezone.utc).isoformat()))
        con.commit(); con.close()
        notify("New AyenAI subscription awaiting payment",f"{business}\n{email}\n{plan}\nReference: {ref}")
        if PAYMENT_LINK:
            return page("Payment",f"""<div class='card'><h2>Complete payment</h2><p>Package: {plan} · {PLANS[plan]['price']:,} XAF</p><p>Your reference: <b>{ref}</b></p><p>Continue to the configured payment provider. Your service remains pending until a verified payment notification is received.</p><a class='btn' href='{PAYMENT_LINK}' target='_blank' rel='noopener'>Open payment page</a></div>""")
        return page("Subscription pending",f"<div class='notice'><h2>Request saved</h2><p>Reference: <b>{ref}</b></p><p>Payment gateway is not configured yet. No money has been collected and the service is not active.</p></div>")
    body="""<div class="card"><h1>Subscribe to {{plan}}</h1><p>{{"{:,}".format(price)}} XAF per month</p>
    <form method="post"><label>Business name</label><input name="business" required><label>Email</label><input name="email" type="email" required><p><button>Create subscription</button></p></form></div>"""
    return page("Subscribe",body,plan=plan,price=PLANS[plan]["price"])

@app.route("/assistant",methods=["POST"])
def assistant():
    data=request.get_json(silent=True) or {}
    q=(data.get("message") or "").lower()
    if any(x in q for x in ["price","cost","package","plan"]):
        answer="Our example monthly packages are Starter 5,000 XAF, Growth 15,000 XAF and Pro 30,000 XAF. Visit the home page to compare them."
    elif any(x in q for x in ["book","reservation","room","table"]):
        answer="We can collect a booking request. Please use the Request a demo/contact form and include your preferred date, time and party or room details. The business must confirm availability."
    elif any(x in q for x in ["hello","hi","good morning"]):
        answer="Hello! Welcome to AyenAI Solutions. We help businesses automate customer enquiries and booking requests. What would you like to know?"
    else:
        answer="Thanks for your question. Please use the Request a demo form and our team will follow up. This starter assistant only answers basic questions; it does not yet use a live AI model."
    return jsonify({"answer":answer})

@app.route("/admin",methods=["GET","POST"])
def admin():
    if request.method=="POST":
        password=request.form.get("password","")
        if not ADMIN_PASSWORD_HASH:
            flash("Set ADMIN_PASSWORD_HASH in the deployment environment before using the owner dashboard.")
        elif check_password_hash(ADMIN_PASSWORD_HASH,password):
            session["owner"]=True
            return redirect(url_for("dashboard"))
        else: flash("Incorrect password.")
    body="""<div class="card"><h1>Owner login</h1><form method="post"><label>Admin password</label><input type="password" name="password" required><p><button>Log in</button></p></form></div>"""
    return page("Owner login",body)

@app.route("/dashboard")
@owner_required
def dashboard():
    con=db()
    leads=con.execute("SELECT * FROM leads ORDER BY id DESC LIMIT 100").fetchall()
    subs=con.execute("SELECT * FROM subscribers ORDER BY id DESC LIMIT 100").fetchall()
    total=con.execute("SELECT COUNT(*) n FROM subscribers WHERE status='ACTIVE'").fetchone()["n"]
    revenue=con.execute("SELECT COALESCE(SUM(amount),0) n FROM subscribers WHERE status='ACTIVE'").fetchone()["n"]
    con.close()
    body="""<div class="row" style="justify-content:space-between"><h1>Owner dashboard</h1><a class="btn secondary" href="{{url_for('logout')}}">Log out</a></div>
    <div class="grid"><div class="card"><span class="muted">Active subscriptions</span><div class="price">{{active}}</div></div><div class="card"><span class="muted">Monthly recurring amount</span><div class="price">{{"{:,}".format(revenue)}} XAF</div><small>Before expenses; only marked-active subscriptions.</small></div></div>
    <h2>Subscriptions</h2><div class="card"><table><tr><th>Business</th><th>Plan</th><th>Amount</th><th>Status</th><th>Action</th></tr>
    {% for s in subs %}<tr><td>{{s.business}}<br><small>{{s.email}}</small></td><td>{{s.plan}}</td><td>{{"{:,}".format(s.amount)}} XAF</td><td>{{s.status}}</td><td>{% if s.status!='ACTIVE' %}<form method="post" action="{{url_for('activate',sid=s.id)}}"><button>Mark paid / activate</button></form>{% endif %}</td></tr>{% else %}<tr><td colspan="5">No subscriptions yet.</td></tr>{% endfor %}</table></div>
    <h2>Demo requests</h2><div class="card"><table><tr><th>Business</th><th>Contact</th><th>Type</th><th>Message</th><th>Date</th></tr>{% for l in leads %}<tr><td>{{l.business}}</td><td>{{l.contact}}<br>{{l.email}}</td><td>{{l.category}}</td><td>{{l.message}}</td><td>{{l.created_at[:10]}}</td></tr>{% else %}<tr><td colspan="5">No requests yet.</td></tr>{% endfor %}</table></div>
    <p class="notice">Payment activation is manual in this starter build. Do not activate an order until you have independently confirmed the payment. Connect and test a provider webhook before enabling automatic activation.</p>"""
    return page("Dashboard",body,leads=leads,subs=subs,active=total,revenue=revenue)

@app.route("/admin/activate/<int:sid>",methods=["POST"])
@owner_required
def activate(sid):
    con=db(); con.execute("UPDATE subscribers SET status='ACTIVE' WHERE id=?",(sid,)); con.commit(); con.close()
    flash("Subscription marked active."); return redirect(url_for("dashboard"))

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("home"))

@app.route("/health")
def health():
    return jsonify({"status":"ok","app":"AyenAI Solutions"})

@app.errorhandler(404)
def not_found(e): return page("Not found","<div class='card'><h2>Page not found</h2><a href='/'>Return home</a></div>"),404

if __name__=="__main__":
    db().close()
    app.run(host="0.0.0.0",port=int(os.getenv("PORT","5000")),debug=False)
