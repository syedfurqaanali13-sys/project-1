import os
import random
import sqlite3
from functools import wraps
from flask import (
    Flask, request, redirect, url_for, session,
    render_template_string, flash
)
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------- CONFIG ----------------
SHOP_NAME = "WEEGO"
CURRENCY = "SAR"
DEFAULT_ADMIN_PIN = "1122334455"
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "grocery.db")

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "quickcart-local-secret-change-me")

ORDER_STEPS = ["Pending", "Preparing", "Out for Delivery", "Delivered"]
CATEGORIES = ["Fruits & Veg", "Dairy & Eggs", "Bakery", "Snacks & Drinks", "Pantry", "Personal Care"]


# ---------------- DATABASE ----------------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                unit TEXT NOT NULL DEFAULT '1 pc',
                stock INTEGER NOT NULL DEFAULT 20,
                emoji TEXT NOT NULL DEFAULT '🛒',
                description TEXT NOT NULL DEFAULT ''
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT UNIQUE NOT NULL,
                user_id INTEGER,
                customer_name TEXT NOT NULL,
                customer_email TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                items_summary TEXT NOT NULL,
                total REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # Seed default admin PIN if not set
        pin_row = conn.execute("SELECT value FROM settings WHERE key = 'admin_pin_hash'").fetchone()
        if not pin_row:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES ('admin_pin_hash', ?)",
                (generate_password_hash(DEFAULT_ADMIN_PIN),)
            )

        # Seed sample products if empty
        count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            samples = [
                ("Fresh Red Apples", "Fruits & Veg", 9.50, "1 kg", 40, "🍎", "Crisp sweet red apples."),
                ("Organic Bananas", "Fruits & Veg", 6.00, "1 kg", 50, "🍌", "Fresh yellow bananas."),
                ("Cherry Tomatoes", "Fruits & Veg", 7.25, "500 g", 30, "🍅", "Juicy greenhouse tomatoes."),
                ("Fresh Whole Milk", "Dairy & Eggs", 8.50, "2 L", 35, "🥛", "Cold fresh dairy milk."),
                ("Farm Eggs (Large)", "Dairy & Eggs", 18.00, "12 pcs", 25, "🥚", "Brown farm-fresh eggs."),
                ("Greek Yogurt", "Dairy & Eggs", 12.50, "450 g", 20, "🥣", "Thick creamy yogurt."),
                ("Sourdough Loaf", "Bakery", 14.00, "1 loaf", 15, "🍞", "Baked fresh daily."),
                ("Butter Croissants", "Bakery", 11.00, "4 pcs", 22, "🥐", "Flaky golden croissants."),
                ("Sparkling Water Pack", "Snacks & Drinks", 16.00, "6 x 330ml", 45, "💧", "Chilled sparkling water."),
                ("Salted Potato Chips", "Snacks & Drinks", 7.00, "160 g", 60, "🥔", "Classic crunchy chips."),
                ("Orange Juice 100%", "Snacks & Drinks", 10.50, "1 L", 30, "🍊", "No added sugar."),
                ("Basmati Rice", "Pantry", 34.00, "5 kg", 18, "🍚", "Aged long-grain rice."),
                ("Extra Virgin Olive Oil", "Pantry", 42.00, "750 ml", 14, "🫒", "Cold-pressed olive oil."),
                ("Pasta Penne", "Pantry", 5.50, "500 g", 50, "🍝", "Durum wheat pasta."),
                ("Hand Wash Liquid", "Personal Care", 13.00, "500 ml", 28, "🧴", "Gentle aloe formula."),
            ]
            conn.executemany(
                "INSERT INTO products (name, category, price, unit, stock, emoji, description) VALUES (?, ?, ?, ?, ?, ?, ?)",
                samples
            )


# ---------------- HELPERS ----------------
def get_cart():
    return session.get("cart", {})


def get_cart_count():
    return sum(get_cart().values())


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    with db() as conn:
        return conn.execute("SELECT id, full_name, email, username FROM users WHERE id = ?", (uid,)).fetchone()


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warn")
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return wrapper


def verify_admin_pin(pin):
    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'admin_pin_hash'").fetchone()
    return bool(row and check_password_hash(row["value"], pin))


# ---------------- SHARED STYLES & LAYOUT ----------------
BASE_CSS = """
<style>
  :root {
    --yellow: #feee00;
    --dark: #404553;
    --ink: #1e293b;
    --muted: #64748b;
    --bg: #f7f7fa;
    --card: #ffffff;
    --border: #e2e8f0;
    --blue: #3866df;
    --green: #16a34a;
    --red: #dc2626;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg); color: var(--ink);
  }
  a { color: inherit; text-decoration: none; }

  /* Noon-inspired top header */
  .topbar {
    background: var(--yellow); color: var(--dark);
    position: sticky; top: 0; z-index: 50;
    box-shadow: 0 2px 6px rgba(0,0,0,0.06);
  }
  .topbar-inner {
    max-width: 1240px; margin: 0 auto; padding: 10px 16px;
    display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
  }
  .brand {
    font-size: 22px; font-weight: 900; letter-spacing: -0.5px;
    display: flex; align-items: center; gap: 6px; color: var(--dark);
  }
  .brand-badge {
    background: var(--dark); color: var(--yellow);
    padding: 3px 8px; border-radius: 6px; font-size: 16px;
  }
  .search-form { flex: 1; min-width: 200px; display: flex; }
  .search-form input {
    width: 100%; padding: 9px 14px; border: 1px solid #d4c600;
    border-radius: 6px 0 0 6px; font-size: 14px; outline: none; margin: 0;
  }
  .search-form button {
    padding: 9px 16px; background: var(--dark); color: #fff;
    border: none; border-radius: 0 6px 6px 0; cursor: pointer; font-weight: 600;
  }
  .nav-links { display: flex; align-items: center; gap: 14px; font-size: 14px; font-weight: 700; }
  .nav-links a:hover { text-decoration: underline; }
  .cart-pill {
    background: var(--dark); color: #fff; padding: 6px 12px;
    border-radius: 20px; font-size: 13px;
  }

  /* Category strip */
  .cat-bar {
    background: #fff; border-bottom: 1px solid var(--border);
  }
  .cat-bar-inner {
    max-width: 1240px; margin: 0 auto; padding: 8px 16px;
    display: flex; gap: 8px; overflow-x: auto; white-space: nowrap;
  }
  .cat-chip {
    padding: 6px 14px; border-radius: 20px; font-size: 13px; font-weight: 600;
    background: #f1f5f9; color: var(--dark); border: 1px solid transparent;
  }
  .cat-chip.active, .cat-chip:hover {
    background: var(--yellow); border-color: #d4c600;
  }

  /* Layout */
  .wrap { max-width: 1240px; margin: 20px auto; padding: 0 16px; }
  .panel {
    background: var(--card); border: 1px solid var(--border);
    border-radius: 10px; padding: 20px; margin-bottom: 18px;
  }
  .shop-layout { display: grid; grid-template-columns: 240px 1fr; gap: 18px; align-items: start; }
  @media (max-width: 820px) { .shop-layout { grid-template-columns: 1fr; } }

  /* Product Grid */
  .grid {
    display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 14px;
  }
  .card {
    background: #fff; border: 1px solid var(--border); border-radius: 10px;
    padding: 14px; display: flex; flex-direction: column; justify-content: space-between;
    transition: box-shadow 0.15s;
  }
  .card:hover { box-shadow: 0 6px 18px rgba(0,0,0,0.07); }
  .emoji-box {
    height: 110px; background: #f8fafc; border-radius: 8px;
    display: flex; align-items: center; justify-content: center;
    font-size: 48px; margin-bottom: 10px;
  }
  .cat-tag { font-size: 11px; text-transform: uppercase; color: var(--muted); font-weight: 700; }
  .prod-title { font-size: 15px; font-weight: 700; margin: 4px 0; }
  .prod-unit { font-size: 12px; color: var(--muted); }
  .price-row { display: flex; align-items: baseline; justify-content: space-between; margin: 10px 0 8px; }
  .price { font-size: 18px; font-weight: 800; color: var(--dark); }
  .stock-ok { font-size: 11px; color: var(--green); font-weight: 700; }

  /* Buttons & Inputs */
  input, select, textarea {
    width: 100%; padding: 9px 11px; border: 1px solid #cbd5e1;
    border-radius: 6px; font-size: 14px; margin: 4px 0 12px; background: #fff;
  }
  label { font-size: 13px; font-weight: 600; color: var(--dark); display: block; }
  .btn {
    display: inline-block; padding: 9px 15px; border-radius: 6px;
    border: none; cursor: pointer; font-weight: 700; font-size: 14px;
    background: var(--dark); color: #fff; text-align: center;
  }
  .btn-yellow { background: var(--yellow); color: var(--dark); border: 1px solid #d4c600; }
  .btn-blue { background: var(--blue); color: #fff; }
  .btn-danger { background: var(--red); color: #fff; }
  .btn-outline { background: #fff; color: var(--dark); border: 1px solid #cbd5e1; }
  .btn-sm { padding: 6px 10px; font-size: 12px; }

  /* Alerts & Badges */
  .flash { padding: 10px 14px; border-radius: 8px; margin-bottom: 14px; font-size: 14px; font-weight: 600; }
  .flash-ok { background: #dcfce7; color: #166534; border: 1px solid #86efac; }
  .flash-err { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
  .flash-warn { background: #fef9c3; color: #854d0e; border: 1px solid #fde047; }

  .badge {
    display: inline-block; padding: 3px 9px; border-radius: 12px;
    font-size: 12px; font-weight: 700; background: #e2e8f0; color: var(--dark);
  }
  .badge-Pending { background: #fef9c3; color: #854d0e; }
  .badge-Preparing { background: #dbeafe; color: #1e40af; }
  .badge-Out { background: #ffedd5; color: #9a3412; }
  .badge-Delivered { background: #dcfce7; color: #166534; }

  /* Auth pages with subtle repeating Brand Logo watermark background */
  .auth-bg {
    min-height: calc(100vh - 64px);
    display: flex; align-items: center; justify-content: center; padding: 30px 16px;
    background-color: #f4f5f7;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='220' height='140' viewBox='0 0 220 140'%3E%3Ctext x='20' y='80' fill='%23404553' fill-opacity='0.06' font-family='Arial,sans-serif' font-weight='900' font-size='28' transform='rotate(-20 110 70)'%3EQuickCart%3C/text%3E%3C/svg%3E");
  }
  .auth-card {
    width: 100%; max-width: 420px; background: rgba(255,255,255,0.97);
    border: 1px solid var(--border); border-radius: 12px; padding: 28px;
    box-shadow: 0 12px 30px rgba(0,0,0,0.08);
  }

  /* Tables & Tabs */
  table { width: 100%; border-collapse: collapse; font-size: 14px; }
  th, td { text-align: left; padding: 10px; border-bottom: 1px solid var(--border); vertical-align: middle; }
  th { background: #f8fafc; color: var(--muted); font-size: 12px; text-transform: uppercase; }
  .tabs { display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap; }
  .tab {
    padding: 9px 16px; border-radius: 8px; font-weight: 700; font-size: 14px;
    background: #e2e8f0; color: var(--dark);
  }
  .tab.active { background: var(--dark); color: var(--yellow); }

  /* Order progress bar */
  .progress-row { display: flex; gap: 6px; margin-top: 12px; }
  .progress-step {
    flex: 1; text-align: center; padding: 6px 4px; border-radius: 6px;
    font-size: 11px; font-weight: 700; background: #e2e8f0; color: #64748b;
  }
  .progress-step.done { background: var(--green); color: #fff; }
</style>
"""

HEADER_HTML = """
<div class="topbar">
  <div class="topbar-inner">
    <a href="/" class="brand"><span class="brand-badge">QC</span> {{ shop }}</a>
    <form class="search-form" method="get" action="/">
      <input name="q" value="{{ q|default('') }}" placeholder="What are you looking for?">
      <button type="submit">Search</button>
    </form>
    <div class="nav-links">
      {% if user %}
        <a href="/my-orders">My Orders ({{ user['username'] }})</a>
        <a href="/customer/logout">Logout</a>
      {% else %}
        <a href="/login">Login / Sign Up</a>
      {% endif %}
      <a href="/admin">Admin</a>
      <a href="/cart" class="cart-pill">🛒 Cart ({{ cart_count }})</a>
    </div>
  </div>
</div>
{% if show_cats|default(false) %}
<div class="cat-bar">
  <div class="cat-bar-inner">
    <a class="cat-chip {% if not selected_cat %}active{% endif %}" href="/">All</a>
    {% for c in categories %}
      <a class="cat-chip {% if selected_cat == c %}active{% endif %}" href="/?cat={{ c|urlencode }}">{{ c }}</a>
    {% endfor %}
  </div>
</div>
{% endif %}
"""

FLASH_HTML = """
{% with messages = get_flashed_messages(with_categories=true) %}
  {% if messages %}
    {% for cat, msg in messages %}
      <div class="flash flash-{{ cat }}">{{ msg }}</div>
    {% endfor %}
  {% endif %}
{% endwith %}
"""


def render_page(body_html, **ctx):
    ctx.setdefault("shop", SHOP_NAME)
    ctx.setdefault("currency", CURRENCY)
    ctx.setdefault("cart_count", get_cart_count())
    ctx.setdefault("user", current_user())
    ctx.setdefault("categories", CATEGORIES)
    return render_template_string(
        "<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{{ shop }}</title>"
        + BASE_CSS + "</head><body>" + HEADER_HTML + body_html + "</body></html>",
        **ctx
    )


# ---------------- STOREFRONT (NOON-STYLE FILTERS) ----------------
@app.route("/")
def shop():
    q = (request.args.get("q") or "").strip()
    cat = (request.args.get("cat") or "").strip()
    sort = (request.args.get("sort") or "newest").strip()
    min_p = (request.args.get("min_price") or "").strip()
    max_p = (request.args.get("max_price") or "").strip()

    sql = "SELECT * FROM products WHERE 1=1"
    params = []

    if q:
        sql += " AND (name LIKE ? OR description LIKE ? OR category LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like, like])
    if cat:
        sql += " AND category = ?"
        params.append(cat)
    if min_p:
        try:
            sql += " AND price >= ?"
            params.append(float(min_p))
        except ValueError:
            pass
    if max_p:
        try:
            sql += " AND price <= ?"
            params.append(float(max_p))
        except ValueError:
            pass

    if sort == "low_high":
        sql += " ORDER BY price ASC"
    elif sort == "high_low":
        sql += " ORDER BY price DESC"
    else:
        sql += " ORDER BY id DESC"

    with db() as conn:
        products = conn.execute(sql, params).fetchall()

    body = """
    <div class="wrap">
      """ + FLASH_HTML + """
      <div class="shop-layout">
        <!-- Filters Sidebar -->
        <aside class="panel">
          <h3 style="margin-top:0;">Filters</h3>
          <form method="get" action="/">
            <input type="hidden" name="q" value="{{ q }}">
            <label>Category</label>
            <select name="cat">
              <option value="">All Categories</option>
              {% for c in categories %}
                <option value="{{ c }}" {% if selected_cat == c %}selected{% endif %}>{{ c }}</option>
              {% endfor %}
            </select>

            <label>Sort by</label>
            <select name="sort">
              <option value="newest" {% if sort == 'newest' %}selected{% endif %}>Recommended / Newest</option>
              <option value="low_high" {% if sort == 'low_high' %}selected{% endif %}>Price: Low to High</option>
              <option value="high_low" {% if sort == 'high_low' %}selected{% endif %}>Price: High to Low</option>
            </select>

            <label>Price Range ({{ currency }})</label>
            <div style="display:flex; gap:8px;">
              <input name="min_price" type="number" step="0.01" min="0" value="{{ min_p }}" placeholder="Min">
              <input name="max_price" type="number" step="0.01" min="0" value="{{ max_p }}" placeholder="Max">
            </div>

            <button class="btn btn-yellow" style="width:100%;" type="submit">Apply Filters</button>
            <a href="/" class="btn btn-outline" style="width:100%; margin-top:8px;">Reset All</a>
          </form>
        </aside>

        <!-- Products Grid -->
        <section>
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
            <div style="font-weight:700; color:#404553;">
              {{ products|length }} item(s) found{% if selected_cat %} in {{ selected_cat }}{% endif %}
            </div>
          </div>

          {% if not products %}
            <div class="panel" style="text-align:center; padding:40px;">
              <h3>No matching products found</h3>
              <p style="color:#64748b;">Try clearing your price range or search term.</p>
              <a href="/" class="btn btn-yellow">Show All Products</a>
            </div>
          {% else %}
            <div class="grid">
              {% for p in products %}
                <div class="card">
                  <div>
                    <div class="emoji-box">{{ p['emoji'] }}</div>
                    <div class="cat-tag">{{ p['category'] }}</div>
                    <div class="prod-title">{{ p['name'] }}</div>
                    <div class="prod-unit">{{ p['unit'] }}</div>
                  </div>
                  <div>
                    <div class="price-row">
                      <span class="price">{{ "%.2f"|format(p['price']) }} <small>{{ currency }}</small></span>
                      <span class="stock-ok">In Stock</span>
                    </div>
                    <form method="post" action="/cart/add/{{ p['id'] }}">
                      <button class="btn btn-yellow" style="width:100%;" type="submit">Add to Cart</button>
                    </form>
                  </div>
                </div>
              {% endfor %}
            </div>
          {% endif %}
        </section>
      </div>
    </div>
    """
    return render_page(
        body, products=products, q=q, selected_cat=cat,
        sort=sort, min_p=min_p, max_p=max_p, show_cats=True
    )


# ---------------- CUSTOMER AUTH (SIGNUP / LOGIN / RESET PASSWORD) ----------------
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        username = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        if not (full_name and email and username and password):
            flash("Please fill in all fields.", "err")
        elif password != confirm:
            flash("Passwords do not match.", "err")
        elif len(password) < 4:
            flash("Password must be at least 4 characters.", "err")
        else:
            try:
                with db() as conn:
                    cur = conn.execute(
                        "INSERT INTO users (full_name, email, username, password_hash) VALUES (?, ?, ?, ?)",
                        (full_name, email, username, generate_password_hash(password))
                    )
                    session["user_id"] = cur.lastrowid
                flash(f"Welcome to {SHOP_NAME}, {full_name}!", "ok")
                return redirect(url_for("shop"))
            except sqlite3.IntegrityError:
                flash("That email or username is already registered.", "err")

    body = """
    <div class="auth-bg">
      <div class="auth-card">
        <div style="text-align:center; margin-bottom:18px;">
          <div class="brand" style="justify-content:center; font-size:26px;">
            <span class="brand-badge">QC</span> {{ shop }}
          </div>
          <p style="color:#64748b; margin:6px 0 0;">Create your customer account</p>
        </div>
        """ + FLASH_HTML + """
        <form method="post">
          <label>Full Name</label>
          <input name="full_name" placeholder="e.g. Ahmed Ali" required>
          <label>Email (Gmail)</label>
          <input name="email" type="email" placeholder="you@gmail.com" required>
          <label>Username</label>
          <input name="username" placeholder="Choose a username" required>
          <label>Password</label>
          <input name="password" type="password" placeholder="Create password" required>
          <label>Confirm Password</label>
          <input name="confirm_password" type="password" placeholder="Re-enter password" required>
          <button class="btn btn-yellow" style="width:100%;" type="submit">Create Account</button>
        </form>
        <p style="text-align:center; font-size:13px; margin-top:14px;">
          Already have an account? <a href="/login" style="color:#3866df; font-weight:700;">Log in</a>
        </p>
      </div>
    </div>
    """
    return render_page(body)


@app.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.args.get("next") or url_for("shop")
    if request.method == "POST":
        ident = (request.form.get("identifier") or "").strip().lower()
        password = request.form.get("password") or ""
        with db() as conn:
            u = conn.execute(
                "SELECT * FROM users WHERE LOWER(username) = ? OR LOWER(email) = ?",
                (ident, ident)
            ).fetchone()
        if u and check_password_hash(u["password_hash"], password):
            session["user_id"] = u["id"]
            flash(f"Welcome back, {u['full_name']}!", "ok")
            return redirect(request.form.get("next") or url_for("shop"))
        flash("Invalid username/email or password.", "err")

    body = """
    <div class="auth-bg">
      <div class="auth-card">
        <div style="text-align:center; margin-bottom:18px;">
          <div class="brand" style="justify-content:center; font-size:26px;">
            <span class="brand-badge">QC</span> {{ shop }}
          </div>
          <p style="color:#64748b; margin:6px 0 0;">Customer Sign In</p>
        </div>
        """ + FLASH_HTML + """
        <form method="post">
          <input type="hidden" name="next" value="{{ next_url }}">
          <label>Username or Email</label>
          <input name="identifier" placeholder="Enter username or Gmail" required>
          <label>Password</label>
          <input name="password" type="password" placeholder="Enter password" required>
          <div style="text-align:right; margin:-6px 0 12px;">
            <a href="/forgot-password" style="font-size:13px; color:#3866df; font-weight:600;">Forgot password?</a>
          </div>
          <button class="btn btn-yellow" style="width:100%;" type="submit">Log In</button>
        </form>
        <p style="text-align:center; font-size:13px; margin-top:16px;">
          Don't have an account? <a href="/signup" style="color:#3866df; font-weight:700;">Sign up</a>
        </p>
      </div>
    </div>
    """
    return render_page(body, next_url=next_url)


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        email = (request.form.get("email") or "").strip().lower()
        new_pw = request.form.get("new_password") or ""
        confirm_pw = request.form.get("confirm_password") or ""

        if new_pw != confirm_pw:
            flash("New passwords do not match.", "err")
        elif len(new_pw) < 4:
            flash("New password must be at least 4 characters.", "err")
        else:
            with db() as conn:
                u = conn.execute(
                    "SELECT id FROM users WHERE LOWER(username) = ? AND LOWER(email) = ?",
                    (username, email)
                ).fetchone()
                if not u:
                    flash("No account matched that username and email.", "err")
                else:
                    conn.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (generate_password_hash(new_pw), u["id"])
                    )
                    flash("Password reset! You can now log in with your new password.", "ok")
                    return redirect(url_for("login"))

    body = """
    <div class="auth-bg">
      <div class="auth-card">
        <div style="text-align:center; margin-bottom:18px;">
          <div class="brand" style="justify-content:center; font-size:24px;">
            <span class="brand-badge">QC</span> Reset Password
          </div>
          <p style="color:#64748b; margin:6px 0 0;">Verify your username and email</p>
        </div>
        """ + FLASH_HTML + """
        <form method="post">
          <label>Username</label>
          <input name="username" placeholder="Your username" required>
          <label>Registered Email (Gmail)</label>
          <input name="email" type="email" placeholder="you@gmail.com" required>
          <label>New Password</label>
          <input name="new_password" type="password" placeholder="Enter new password" required>
          <label>Confirm New Password</label>
          <input name="confirm_password" type="password" placeholder="Confirm new password" required>
          <button class="btn btn-blue" style="width:100%;" type="submit">Reset Password</button>
        </form>
        <p style="text-align:center; font-size:13px; margin-top:14px;">
          <a href="/login" style="color:#3866df; font-weight:700;">← Back to Login</a>
        </p>
      </div>
    </div>
    """
    return render_page(body)


@app.route("/customer/logout")
def customer_logout():
    session.pop("user_id", None)
    flash("Logged out successfully.", "ok")
    return redirect(url_for("shop"))


# ---------------- CART & CHECKOUT ----------------
@app.route("/cart/add/<int:pid>", methods=["POST"])
def add_to_cart(pid):
    cart = get_cart()
    key = str(pid)
    cart[key] = cart.get(key, 0) + 1
    session["cart"] = cart
    flash("Added item to cart.", "ok")
    return redirect(request.referrer or url_for("shop"))


@app.route("/cart/update/<int:pid>/<action>", methods=["POST"])
def update_cart(pid, action):
    cart = get_cart()
    key = str(pid)
    if key in cart:
        if action == "inc":
            cart[key] += 1
        elif action == "dec":
            cart[key] -= 1
            if cart[key] <= 0:
                cart.pop(key)
        elif action == "del":
            cart.pop(key)
    session["cart"] = cart
    return redirect(url_for("cart_view"))


@app.route("/cart")
def cart_view():
    cart = get_cart()
    items = []
    total = 0.0
    if cart:
        ids = [int(k) for k in cart.keys()]
        placeholders = ",".join("?" for _ in ids)
        with db() as conn:
            rows = conn.execute(f"SELECT * FROM products WHERE id IN ({placeholders})", ids).fetchall()
        for r in rows:
            qty = cart.get(str(r["id"]), 0)
            sub = r["price"] * qty
            total += sub
            items.append({"p": r, "qty": qty, "sub": sub})

    body = """
    <div class="wrap" style="max-width:920px;">
      """ + FLASH_HTML + """
      <div class="panel">
        <h2 style="margin-top:0;">Your Cart</h2>
        {% if not items %}
          <p style="color:#64748b;">Your cart is empty.</p>
          <a href="/" class="btn btn-yellow">Start Shopping</a>
        {% else %}
          <table>
            <thead>
              <tr><th>Product</th><th>Price</th><th>Qty</th><th>Subtotal</th><th></th></tr>
            </thead>
            <tbody>
              {% for it in items %}
                <tr>
                  <td><b>{{ it['p']['emoji'] }} {{ it['p']['name'] }}</b><br><small style="color:#64748b;">{{ it['p']['unit'] }}</small></td>
                  <td>{{ "%.2f"|format(it['p']['price']) }} {{ currency }}</td>
                  <td style="white-space:nowrap;">
                    <form method="post" action="/cart/update/{{ it['p']['id'] }}/dec" style="display:inline;">
                      <button class="btn btn-outline btn-sm">-</button>
                    </form>
                    <b style="margin:0 8px;">{{ it['qty'] }}</b>
                    <form method="post" action="/cart/update/{{ it['p']['id'] }}/inc" style="display:inline;">
                      <button class="btn btn-outline btn-sm">+</button>
                    </form>
                  </td>
                  <td><b>{{ "%.2f"|format(it['sub']) }} {{ currency }}</b></td>
                  <td>
                    <form method="post" action="/cart/update/{{ it['p']['id'] }}/del">
                      <button class="btn btn-danger btn-sm">Remove</button>
                    </form>
                  </td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
          <div style="text-align:right; margin-top:16px;">
            <h3>Total: {{ "%.2f"|format(total) }} {{ currency }}</h3>
            {% if user %}
              <form method="post" action="/checkout" style="max-width:460px; margin-left:auto; text-align:left; background:#f8fafc; padding:16px; border-radius:8px; border:1px solid #e2e8f0;">
                <h4 style="margin-top:0;">Delivery Details</h4>
                <label>Full Name</label>
                <input name="customer_name" value="{{ user['full_name'] }}" required>
                <label>Email</label>
                <input name="customer_email" type="email" value="{{ user['email'] }}" required>
                <label>Phone Number</label>
                <input name="phone" placeholder="05X XXX XXXX" required>
                <label>Delivery Address</label>
                <textarea name="address" rows="2" placeholder="Street, building, apartment" required></textarea>
                <button class="btn btn-yellow" style="width:100%;" type="submit">Place Order (Cash on Delivery)</button>
              </form>
            {% else %}
              <p style="color:#64748b;">Please log in or sign up so you can track all your orders on your personal page.</p>
              <a href="/login?next=/cart" class="btn btn-yellow">Log In / Sign Up to Checkout</a>
            {% endif %}
          </div>
        {% endif %}
      </div>
    </div>
    """
    return render_page(body, items=items, total=total)


@app.route("/checkout", methods=["POST"])
@login_required
def checkout():
    u = current_user()
    cart = get_cart()
    if not cart:
        flash("Your cart is empty.", "warn")
        return redirect(url_for("shop"))

    ids = [int(k) for k in cart.keys()]
    placeholders = ",".join("?" for _ in ids)
    with db() as conn:
        rows = conn.execute(f"SELECT * FROM products WHERE id IN ({placeholders})", ids).fetchall()
        summary_parts = []
        total = 0.0
        for r in rows:
            qty = cart.get(str(r["id"]), 0)
            total += r["price"] * qty
            summary_parts.append(f"{r['name']} x{qty}")

        order_code = f"ORD-{random.randint(1000, 9999)}"
        conn.execute(
            """INSERT INTO orders
               (order_code, user_id, customer_name, customer_email, phone, address, items_summary, total, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending')""",
            (
                order_code, u["id"],
                (request.form.get("customer_name") or u["full_name"]).strip(),
                (request.form.get("customer_email") or u["email"]).strip(),
                (request.form.get("phone") or "").strip(),
                (request.form.get("address") or "").strip(),
                ", ".join(summary_parts),
                total
            )
        )
    session["cart"] = {}
    flash(f"Order {order_code} placed! Track its live status below.", "ok")
    return redirect(url_for("my_orders"))


# ---------------- PERSONAL CUSTOMER ORDERS PAGE ----------------
@app.route("/my-orders")
@login_required
def my_orders():
    u = current_user()
    with db() as conn:
        orders = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC",
            (u["id"],)
        ).fetchall()

    body = """
    <div class="wrap" style="max-width:860px;">
      """ + FLASH_HTML + """
      <div class="panel">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
          <div>
            <h2 style="margin:0;">My Orders</h2>
            <p style="margin:4px 0 0; color:#64748b; font-size:13px;">
              Logged in as <b>{{ user['full_name'] }}</b> (@{{ user['username'] }} · {{ user['email'] }})
            </p>
          </div>
          <a href="/" class="btn btn-yellow">Continue Shopping</a>
        </div>
      </div>

      {% if not orders %}
        <div class="panel" style="text-align:center; padding:36px;">
          <h3>No orders yet</h3>
          <p style="color:#64748b;">Orders you place will appear here with live status tracking.</p>
          <a href="/" class="btn btn-yellow">Browse Groceries</a>
        </div>
      {% else %}
        {% for o in orders %}
          {% set idx = steps.index(o['status']) if o['status'] in steps else 0 %}
          <div class="panel">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
              <div>
                <b style="font-size:16px;">{{ o['order_code'] }}</b>
                <span style="color:#64748b; font-size:12px; margin-left:8px;">{{ o['created_at'] }}</span>
              </div>
              <span class="badge badge-{{ o['status'].split()[0] }}">{{ o['status'] }}</span>
            </div>
            <p style="margin:8px 0 4px;"><b>Items:</b> {{ o['items_summary'] }}</p>
            <p style="margin:4px 0;"><b>Total:</b> {{ "%.2f"|format(o['total']) }} {{ currency }} · <b>Address:</b> {{ o['address'] }}</p>
            <div class="progress-row">
              {% for s in steps %}
                <div class="progress-step {% if loop.index0 <= idx %}done{% endif %}">{{ s }}</div>
              {% endfor %}
            </div>
          </div>
        {% endfor %}
      {% endif %}
    </div>
    """
    return render_page(body, orders=orders, steps=ORDER_STEPS)


# ---------------- ADMIN DASHBOARD (TABS: ORDERS / INVENTORY / CHANGE PIN) ----------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        pin = (request.form.get("pin") or "").strip()
        if verify_admin_pin(pin):
            session["admin"] = True
            return redirect(url_for("admin_dashboard"))
        flash("Incorrect Admin PIN.", "err")

    body = """
    <div class="auth-bg">
      <div class="auth-card">
        <div style="text-align:center; margin-bottom:18px;">
          <div class="brand" style="justify-content:center; font-size:24px;">
            <span class="brand-badge">ADMIN</span> {{ shop }}
          </div>
          <p style="color:#64748b; margin:6px 0 0;">Enter Shop Admin PIN (default: 1234)</p>
        </div>
        """ + FLASH_HTML + """
        <form method="post">
          <label>Admin PIN</label>
          <input name="pin" type="password" placeholder="Enter PIN" required autofocus>
          <button class="btn" style="width:100%;" type="submit">Unlock Dashboard</button>
        </form>
      </div>
    </div>
    """
    return render_page(body)


@app.route("/admin")
@admin_required
def admin_dashboard():
    tab = request.args.get("tab") or "orders"
    with db() as conn:
        orders = conn.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
        products = conn.execute("SELECT * FROM products ORDER BY id DESC").fetchall()

    body = """
    <div class="wrap">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:12px;">
        <h2 style="margin:0;">Shop Admin Dashboard</h2>
        <a href="/admin/logout" class="btn btn-outline btn-sm">Admin Logout</a>
      </div>
      """ + FLASH_HTML + """

      <div class="tabs">
        <a class="tab {% if tab == 'orders' %}active{% endif %}" href="/admin?tab=orders">Orders ({{ orders|length }})</a>
        <a class="tab {% if tab == 'inventory' %}active{% endif %}" href="/admin?tab=inventory">Inventory ({{ products|length }})</a>
        <a class="tab {% if tab == 'pin' %}active{% endif %}" href="/admin?tab=pin">Change PIN</a>
      </div>

      {% if tab == 'orders' %}
        <div class="panel" style="overflow-x:auto;">
          <h3 style="margin-top:0;">Customer Orders</h3>
          {% if not orders %}
            <p style="color:#64748b;">No orders placed yet.</p>
          {% else %}
            <table>
              <thead>
                <tr><th>Order</th><th>Customer</th><th>Items</th><th>Total</th><th>Status</th><th>Update</th></tr>
              </thead>
              <tbody>
                {% for o in orders %}
                  <tr>
                    <td><b>{{ o['order_code'] }}</b><br><small>{{ o['created_at'] }}</small></td>
                    <td>{{ o['customer_name'] }}<br><small>{{ o['customer_email'] }} · {{ o['phone'] }}</small></td>
                    <td>{{ o['items_summary'] }}</td>
                    <td><b>{{ "%.2f"|format(o['total']) }} {{ currency }}</b></td>
                    <td><span class="badge badge-{{ o['status'].split()[0] }}">{{ o['status'] }}</span></td>
                    <td>
                      <form method="post" action="/admin/order/{{ o['id'] }}/status" style="display:flex; gap:6px; align-items:center;">
                        <select name="status" style="margin:0; width:auto;">
                          {% for s in steps %}
                            <option value="{{ s }}" {% if o['status'] == s %}selected{% endif %}>{{ s }}</option>
                          {% endfor %}
                        </select>
                        <button class="btn btn-sm" type="submit">Save</button>
                      </form>
                    </td>
                  </tr>
                {% endfor %}
              </tbody>
            </table>
          {% endif %}
        </div>

      {% elif tab == 'inventory' %}
        <div class="panel">
          <h3 style="margin-top:0;">Add New Product</h3>
          <form method="post" action="/admin/product/add" style="display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:10px; align-items:end;">
            <div><label>Name</label><input name="name" required></div>
            <div>
              <label>Category</label>
              <select name="category">
                {% for c in categories %}<option value="{{ c }}">{{ c }}</option>{% endfor %}
              </select>
            </div>
            <div><label>Price ({{ currency }})</label><input name="price" type="number" step="0.01" required></div>
            <div><label>Unit</label><input name="unit" value="1 pc" required></div>
            <div><label>Emoji</label><input name="emoji" value="🛒" required></div>
            <div><button class="btn btn-yellow" style="width:100%; margin-bottom:12px;" type="submit">Add Product</button></div>
          </form>
        </div>

        <div class="panel" style="overflow-x:auto;">
          <h3 style="margin-top:0;">Current Products</h3>
          <table>
            <thead><tr><th>Product</th><th>Category</th><th>Price</th><th>Unit</th><th></th></tr></thead>
            <tbody>
              {% for p in products %}
                <tr>
                  <td><b>{{ p['emoji'] }} {{ p['name'] }}</b></td>
                  <td>{{ p['category'] }}</td>
                  <td>{{ "%.2f"|format(p['price']) }} {{ currency }}</td>
                  <td>{{ p['unit'] }}</td>
                  <td>
                    <form method="post" action="/admin/product/{{ p['id'] }}/delete">
                      <button class="btn btn-danger btn-sm">Delete</button>
                    </form>
                  </td>
                </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>

      {% elif tab == 'pin' %}
        <div class="panel" style="max-width:440px;">
          <h3 style="margin-top:0;">Change Admin PIN</h3>
          <form method="post" action="/admin/change-pin">
            <label>Current PIN</label>
            <input name="current_pin" type="password" placeholder="Enter current PIN" required>
            <label>New PIN</label>
            <input name="new_pin" type="password" placeholder="Enter new PIN (min 4 chars)" required>
            <label>Confirm New PIN</label>
            <input name="confirm_pin" type="password" placeholder="Re-enter new PIN" required>
            <button class="btn btn-blue" style="width:100%;" type="submit">Update PIN</button>
          </form>
        </div>
      {% endif %}
    </div>
    """
    return render_page(body, tab=tab, orders=orders, products=products, steps=ORDER_STEPS)


@app.route("/admin/order/<int:oid>/status", methods=["POST"])
@admin_required
def admin_update_order_status(oid):
    new_status = request.form.get("status")
    if new_status in ORDER_STEPS:
        with db() as conn:
            conn.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, oid))
        flash(f"Order status updated to {new_status}.", "ok")
    return redirect(url_for("admin_dashboard", tab="orders"))


@app.route("/admin/product/add", methods=["POST"])
@admin_required
def admin_add_product():
    with db() as conn:
        conn.execute(
            "INSERT INTO products (name, category, price, unit, emoji) VALUES (?, ?, ?, ?, ?)",
            (
                request.form["name"].strip(),
                request.form["category"].strip(),
                float(request.form["price"]),
                request.form["unit"].strip(),
                request.form["emoji"].strip() or "🛒"
            )
        )
    flash("Product added.", "ok")
    return redirect(url_for("admin_dashboard", tab="inventory"))


@app.route("/admin/product/<int:pid>/delete", methods=["POST"])
@admin_required
def admin_delete_product(pid):
    with db() as conn:
        conn.execute("DELETE FROM products WHERE id = ?", (pid,))
    flash("Product deleted.", "ok")
    return redirect(url_for("admin_dashboard", tab="inventory"))


@app.route("/admin/change-pin", methods=["POST"])
@admin_required
def admin_change_pin():
    current_pin = (request.form.get("current_pin") or "").strip()
    new_pin = (request.form.get("new_pin") or "").strip()
    confirm_pin = (request.form.get("confirm_pin") or "").strip()

    if not verify_admin_pin(current_pin):
        flash("Current PIN is incorrect.", "err")
    elif new_pin != confirm_pin:
        flash("New PIN and Confirm PIN do not match.", "err")
    elif len(new_pin) < 4:
        flash("New PIN must be at least 4 characters.", "err")
    else:
        with db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('admin_pin_hash', ?)",
                (generate_password_hash(new_pin),)
            )
        flash("Admin PIN updated successfully!", "ok")
    return redirect(url_for("admin_dashboard", tab="pin"))


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return redirect(url_for("shop"))


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)

