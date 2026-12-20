import os
import secrets
from functools import wraps
from flask import (
    Flask,
    render_template,
    render_template_string,
    request,
    redirect,
    url_for,
    session,
    flash,
)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import db as store
from db import get_db

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.secret_key = os.environ.get("SECRET_KEY", "betterdine-dev-secret-key-change-me")
ADMIN_PIN = os.environ.get("ADMIN_PIN", "2026")

UPLOAD_FOLDER = os.path.join("static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

PAYMENT_DETAILS = {
    "method": "M-Pesa Paybill",
    "paybill": "9188111",
    "account_number": "502141",
    "account_name": "Absa Next",
}

TIERS = {
    "basic": {"label": "Basic", "fee": 350, "per_view": 25, "referral_bonus": 250},
    "apprentice": {"label": "Apprentice", "fee": 500, "per_view": 50, "referral_bonus": 500},
    "advanced": {"label": "Advanced", "fee": 1000, "per_view": 75, "referral_bonus": 750},
    "pro": {"label": "Pro", "fee": 1500, "per_view": 100, "referral_bonus": 1000},
}

TOP_EARNERS = [
    {"name": "Kelvin Mwangi", "tier": "PRO", "views": 200, "earnings": 20000},
    {"name": "Anita Chebet", "tier": "PRO", "views": 185, "earnings": 18500},
    {"name": "David Omondi", "tier": "ADVANCED", "views": 190, "earnings": 14250},
    {"name": "Grace Wanjiku", "tier": "PRO", "views": 135, "earnings": 13500},
    {"name": "Peter Kiprop", "tier": "APPRENTICE", "views": 205, "earnings": 10250},
]

ADMIN_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Betterdine — Admin Control</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #f3f6f5; margin: 0; padding: 16px; color: #162420; }
    .wrap { max-width: 920px; margin: 0 auto; }
    .card { background: #fff; border-radius: 14px; padding: 18px; margin-bottom: 16px; box-shadow: 0 4px 16px rgba(0,0,0,.05); }
    .alert { background: #e6f4f1; color: #0f4c45; padding: 10px 12px; border-radius: 8px; margin-bottom: 14px; font-weight: 600; }
    table { width: 100%; border-collapse: collapse; font-size: .9rem; }
    th, td { padding: 10px 6px; border-bottom: 1px solid #eef2f1; text-align: left; vertical-align: middle; }
    button, .btn { padding: 7px 11px; border: none; border-radius: 8px; background: #0f4c45; color: #fff; font-weight: 600; cursor: pointer; text-decoration: none; display: inline-block; font-size: .84rem; margin-bottom: 4px; }
    button.warn { background: #b45309; }
    button.light { background: #e8efed; color: #0f4c45; }
    button:disabled { opacity: .6; cursor: not-allowed; }
    input, select { padding: 8px 10px; border: 1px solid #d0d8d5; border-radius: 8px; }
    .top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <div style="display:flex; align-items:center; gap:10px;">
        <img src="{{ url_for('static', filename='logo.svg') }}" alt="Betterdine" height="32" />
        <h2 style="margin:0;">Admin Control</h2>
      </div>
      <div>
        <a class="btn light" href="{{ url_for('dashboard') }}">User View</a>
        {% if is_admin %}
          <a class="btn warn" href="{{ url_for('admin_logout') }}">Lock Admin</a>
        {% endif %}
      </div>
    </div>

    {% with messages = get_flashed_messages() %}
      {% if messages %}
        {% for msg in messages %}
          <div class="alert">{{ msg }}</div>
        {% endfor %}
      {% endif %}
    {% endwith %}

    {% if not is_admin %}
      <div class="card" style="max-width:380px;">
        <h3 style="margin-top:0;">Enter Admin PIN</h3>
        <form method="POST" action="{{ url_for('admin_login') }}">
          <input type="password" name="pin" placeholder="Admin PIN" required />
          <button type="submit">Unlock Panel</button>
        </form>
      </div>
    {% else %}
      <div class="card">
        <h3 style="margin-top:0;">Users &amp; Activation / Referral Controls</h3>
        <table>
          <thead>
            <tr>
              <th>User</th>
              <th>Status</th>
              <th>Pending Pay</th>
              <th>Balance</th>
              <th>Ref Gate</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {% for u in users %}
            <tr>
              <td>
                <strong>{{ u.full_name }}</strong><br>
                <small>{{ u.phone }} &middot; Code: {{ u.referral_code }}</small>
                {% if u.referred_by %}<br><small>Ref By: {{ u.referred_by }}</small>{% endif %}
              </td>
              <td>{% if u.is_activated %}Active ({{ u.tier|upper }}){% else %}Locked{% endif %}</td>
              <td>
                {% if u.pending_tier %}
                  {{ u.pending_tier|upper }} (KSh {{ tiers[u.pending_tier].fee }})<br><small>Ref: {{ u.payment_ref or "N/A" }}</small>
                {% else %}—{% endif %}
              </td>
              <td>KSh {{ "{:,.0f}".format(u.total_balance) }}<br><small>Refs: {{ u.referrals_since_payout }}</small></td>
              <td>{% if u.require_referral_gate %}ON (Ref 1){% else %}OFF{% endif %}</td>
              <td>
                {% if not u.is_activated %}
                  <form method="POST" action="{{ url_for('admin_activate', user_id=u.id) }}" style="display:inline-flex; gap:4px; align-items:center;">
                    <select name="tier">
                      {% for k, t in tiers.items() %}
                        <option value="{{ k }}" {% if k == u.pending_tier %}selected{% endif %}>{{ t.label }} (KSh {{ t.fee }})</option>
                      {% endfor %}
                    </select>
                    <button type="submit">Activate</button>
                  </form>
                {% endif %}
                {% if u.referred_by %}
                  <form method="POST" action="{{ url_for('admin_credit_referral', user_id=u.id) }}" style="display:inline;">
                    <button type="submit" class="light" {% if u.referral_credited %}disabled{% endif %}>
                      {% if u.referral_credited %}Referral Credited{% else %}Credit Referrer Bonus{% endif %}
                    </button>
                  </form>
                {% endif %}
                <form method="POST" action="{{ url_for('admin_toggle_ref_gate', user_id=u.id) }}" style="display:inline;">
                  <button type="submit" class="warn">
                    {% if u.require_referral_gate %}Remove Ref Gate{% else %}Require 1 Referral{% endif %}
                  </button>
                </form>
              </td>
            </tr>
            {% endfor %}
          </tbody>
        </table>
      </div>

      <div class="card">
        <h3 style="margin-top:0;">Submitted Screenshots &amp; Views</h3>
        <table>
          <thead>
            <tr><th>User</th><th>Views</th><th>Payout</th><th>Screenshot</th><th>Status</th></tr>
          </thead>
          <tbody>
            {% for s in submissions %}
            <tr>
              <td>User #{{ s.user_id }}</td>
              <td>{{ s.views_claimed }}</td>
              <td>KSh {{ "{:,.0f}".format(s.estimated_payout) }}</td>
              <td><a href="{{ url_for('static', filename=s.screenshot_path.split('static/', 1)[-1].replace('\\\\', '/')) }}" target="_blank">View Image</a></td>
              <td>{{ s.status }}</td>
            </tr>
            {% else %}
            <tr><td colspan="5">No submissions yet.</td></tr>
            {% endfor %}
          </tbody>
        </table>
      </div>
    {% endif %}
  </div>
</body>
</html>
"""


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin"))
        return fn(*args, **kwargs)
    return wrapper


def generate_referral_code():
    return "BD" + secrets.token_hex(3).upper()


@app.route("/health")
def health():
    return {"status": "ok"}, 200


@app.route("/")
def index():
    ref_code = request.args.get("ref", "").strip().upper() or None
    if ref_code:
        session["pending_ref"] = ref_code

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO link_clicks (referral_code, ip_address) VALUES (%s, %s)",
            (ref_code, request.remote_addr),
        )
    conn.commit()
    conn.close()

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return render_template("auth.html", pending_ref=session.get("pending_ref", ""))


@app.route("/register", methods=["POST"])
def register():
    full_name = request.form.get("full_name", "").strip()
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "")
    referred_by = (request.form.get("referred_by", "") or session.get("pending_ref") or "").strip().upper() or None

    if not full_name or not phone or not password:
        flash("Please fill in all required fields.")
        return redirect(url_for("index"))

    password_hash = generate_password_hash(password)
    my_ref_code = generate_referral_code()

    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (full_name, phone, password_hash, referral_code, referred_by)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (full_name, phone, password_hash, my_ref_code, referred_by),
            )
            new_user_id = cur.lastrowid
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        flash("That phone number is already registered. Please log in instead.")
        return redirect(url_for("index"))
    conn.close()

    session["user_id"] = new_user_id
    session.pop("pending_ref", None)
    return redirect(url_for("dashboard"))


@app.route("/login", methods=["POST"])
def login():
    phone = request.form.get("phone", "").strip()
    password = request.form.get("password", "")

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE phone = %s", (phone,))
        user = cur.fetchone()
    conn.close()

    if not user or not check_password_hash(user["password_hash"], password):
        flash("Invalid phone number or password.")
        return redirect(url_for("index"))

    session["user_id"] = user["id"]
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("index"))

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (session["user_id"],))
        user = cur.fetchone()
    conn.close()

    if not user:
        session.clear()
        return redirect(url_for("index"))

    tier_info = TIERS.get(user["tier"])
    pending_tier_info = TIERS.get(user.get("pending_tier"))
    default_tier_key = user.get("pending_tier") if user.get("pending_tier") in TIERS else "basic"
    referral_link = url_for("index", ref=user["referral_code"], _external=True)

    return render_template(
        "dashboard.html",
        user=user,
        tier_info=tier_info,
        pending_tier_info=pending_tier_info,
        default_tier_key=default_tier_key,
        tiers=TIERS,
        payment=PAYMENT_DETAILS,
        referral_link=referral_link,
        top_earners=TOP_EARNERS,
    )


@app.route("/request-activation", methods=["POST"])
def request_activation():
    if "user_id" not in session:
        return redirect(url_for("index"))

    chosen_tier = request.form.get("tier", "").strip().lower()
    payment_ref = request.form.get("payment_ref", "").strip()
    if chosen_tier not in TIERS:
        flash("Please choose a valid tier.")
        return redirect(url_for("dashboard"))

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE users SET pending_tier = %s, payment_ref = %s WHERE id = %s",
            (chosen_tier, payment_ref, session["user_id"]),
        )
    conn.commit()
    conn.close()

    flash(
        f"Submitted {TIERS[chosen_tier]['label']} (KSh {TIERS[chosen_tier]['fee']}) payment request. "
        "Account stays locked until admin verifies Paybill payment."
    )
    return redirect(url_for("dashboard"))


@app.route("/submit-views", methods=["POST"])
def submit_views():
    if "user_id" not in session:
        return redirect(url_for("index"))

    views_raw = request.form.get("views_claimed", "0").strip()
    screenshot = request.files.get("screenshot")

    try:
        views_claimed = int(views_raw)
        if views_claimed <= 0:
            raise ValueError()
    except ValueError:
        flash("Please enter a valid number of views greater than 0.")
        return redirect(url_for("dashboard"))

    if not screenshot or screenshot.filename == "":
        flash("Please upload a screenshot of your WhatsApp status views.")
        return redirect(url_for("dashboard"))

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (session["user_id"],))
        user = cur.fetchone()

        if not user or not user["is_activated"] or user["tier"] not in TIERS:
            conn.close()
            flash("Your account is still locked. Wait for admin activation.")
            return redirect(url_for("dashboard"))

        filename = f"u{user['id']}_{secrets.token_hex(4)}_{secure_filename(screenshot.filename)}"
        save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        screenshot.save(save_path)

        rate = TIERS[user["tier"]]["per_view"]
        payout = views_claimed * rate

        cur.execute(
            """
            INSERT INTO submissions (user_id, views_claimed, screenshot_path, estimated_payout)
            VALUES (%s, %s, %s, %s)
            """,
            (user["id"], views_claimed, save_path, payout),
        )
        cur.execute(
            "UPDATE users SET total_balance = total_balance + %s WHERE id = %s",
            (payout, user["id"]),
        )
    conn.commit()
    conn.close()

    flash(f"Submitted {views_claimed} views! KSh {payout:,.0f} added — awaiting admin review.")
    return redirect(url_for("dashboard"))


@app.route("/withdraw", methods=["POST"])
def withdraw():
    if "user_id" not in session:
        return redirect(url_for("index"))

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (session["user_id"],))
        user = cur.fetchone()
    conn.close()

    if not user or not user["is_activated"]:
        flash("Please wait for admin activation first.")
        return redirect(url_for("dashboard"))

    if user["total_balance"] <= 0:
        flash("No balance available to withdraw yet.")
        return redirect(url_for("dashboard"))

    if user.get("require_referral_gate") and user.get("referrals_since_payout", 0) < 1:
        flash("Refer 1 person to unlock withdrawal.")
        return redirect(url_for("dashboard"))

    amount = user["total_balance"]
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("UPDATE users SET total_balance = 0 WHERE id = %s", (user["id"],))
    conn.commit()
    conn.close()

    flash(f"Withdrew KSh {amount:,.0f}! No transaction fee — takes less than 5 minutes to your phone.")
    return redirect(url_for("dashboard"))


@app.route("/admin")
def admin():
    return render_template_string(
        ADMIN_TEMPLATE,
        is_admin=bool(session.get("is_admin")),
        users=store.USERS,
        submissions=store.SUBMISSIONS,
        tiers=TIERS,
    )


@app.route("/admin/login", methods=["POST"])
def admin_login():
    if request.form.get("pin", "").strip() == ADMIN_PIN:
        session["is_admin"] = True
        flash("Admin panel unlocked.")
    else:
        flash("Wrong admin PIN.")
    return redirect(url_for("admin"))


@app.route("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return redirect(url_for("admin"))


@app.route("/admin/activate/<int:user_id>", methods=["POST"])
@admin_required
def admin_activate(user_id):
    chosen_tier = request.form.get("tier", "").strip().lower()
    if chosen_tier not in TIERS:
        flash("Invalid tier.")
        return redirect(url_for("admin"))

    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user = cur.fetchone()
        if not user:
            conn.close()
            flash("User not found.")
            return redirect(url_for("admin"))

        cur.execute(
            "UPDATE users SET tier = %s, is_activated = 1 WHERE id = %s",
            (chosen_tier, user_id),
        )
    conn.commit()
    conn.close()

    flash(f"Activated user #{user_id} on {TIERS[chosen_tier]['label']}.")
    return redirect(url_for("admin"))


@app.route("/admin/credit-referral/<int:user_id>", methods=["POST"])
@admin_required
def admin_credit_referral(user_id):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user = cur.fetchone()
        if not user:
            conn.close()
            flash("User not found.")
            return redirect(url_for("admin"))

        ref_code = (user.get("referred_by") or "").strip().upper()
        if not ref_code:
            conn.close()
            flash(f"User #{user_id} was not referred by anyone.")
            return redirect(url_for("admin"))

        if user.get("referral_credited"):
            conn.close()
            flash(f"Referral bonus for user #{user_id} was already credited.")
            return redirect(url_for("admin"))

        cur.execute("SELECT * FROM users WHERE referral_code = %s", (ref_code,))
        referrer = cur.fetchone()
        if not referrer or referrer.get("tier") not in TIERS:
            conn.close()
            flash("Referrer not found or has no active tier yet.")
            return redirect(url_for("admin"))

        bonus = TIERS[referrer["tier"]]["referral_bonus"]
        cur.execute(
            """
            UPDATE users
            SET total_balance = total_balance + %s,
                referrals_since_payout = referrals_since_payout + 1
            WHERE id = %s
            """,
            (bonus, referrer["id"]),
        )
        for u in store.USERS:
            if u["id"] == user_id:
                u["referral_credited"] = 1
    conn.commit()
    conn.close()

    flash(
        f"Credited KSh {bonus:,.0f} referral bonus to {referrer['full_name']} "
        f"(User #{referrer['id']}) for referring User #{user_id}."
    )
    return redirect(url_for("admin"))


@app.route("/admin/toggle-ref-gate/<int:user_id>", methods=["POST"])
@admin_required
def admin_toggle_ref_gate(user_id):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user = cur.fetchone()
        if not user:
            conn.close()
            flash("User not found.")
            return redirect(url_for("admin"))

        new_flag = 0 if user.get("require_referral_gate") else 1
        cur.execute(
            "UPDATE users SET require_referral_gate = %s WHERE id = %s",
            (new_flag, user_id),
        )
    conn.commit()
    conn.close()

    state = "enabled (Refer 1 person shown)" if new_flag else "disabled"
    flash(f"Referral withdrawal gate {state} for user #{user_id}.")
    return redirect(url_for("admin"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)