import os, sqlite3, uuid
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "store.db"
UPLOAD_DIR = APP_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deployment")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
ALLOWED = {"png", "jpg", "jpeg", "webp"}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, category TEXT,
            description TEXT, price REAL NOT NULL, image TEXT, active INTEGER DEFAULT 1)""")
        con.execute("""CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer TEXT NOT NULL, phone TEXT NOT NULL,
            address TEXT NOT NULL, items TEXT NOT NULL, total REAL NOT NULL,
            payment_ref TEXT NOT NULL, status TEXT DEFAULT 'Payment review', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("""CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY, password_hash TEXT NOT NULL)""")
        if not con.execute("SELECT 1 FROM admins LIMIT 1").fetchone():
            con.execute("INSERT INTO admins(username,password_hash) VALUES(?,?)",
                        ("admin", generate_password_hash(os.environ.get("ADMIN_PASSWORD", "ChangeMe123!"))))
        if not con.execute("SELECT 1 FROM settings WHERE key='qr_image'").fetchone():
            con.execute("INSERT INTO settings(key,value) VALUES('qr_image','')")
        if not con.execute("SELECT 1 FROM products LIMIT 1").fetchone():
            con.execute("INSERT INTO products(name,category,description,price,image) VALUES(?,?,?,?,?)",
                        ("Classic Oversized T-Shirt","T-Shirts","Comfortable everyday cotton-style look. Add your own product photo from Admin.",599,""))

init_db()

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def allowed_file(name):
    return "." in name and name.rsplit(".",1)[1].lower() in ALLOWED

@app.route("/")
def home():
    with db() as con:
        products = con.execute("SELECT * FROM products WHERE active=1 ORDER BY id DESC").fetchall()
        qr = con.execute("SELECT value FROM settings WHERE key='qr_image'").fetchone()["value"]
    return render_template("home.html", products=products, qr=qr)

@app.route("/checkout", methods=["GET","POST"])
def checkout():
    if request.method == "POST":
        customer = request.form.get("customer","").strip()
        phone = request.form.get("phone","").strip()
        address = request.form.get("address","").strip()
        items = request.form.get("items","").strip()
        payment_ref = request.form.get("payment_ref","").strip()
        try:
            total = float(request.form.get("total","0"))
        except ValueError:
            total = 0
        if not all([customer, phone, address, items, payment_ref]) or total <= 0:
            flash("Please complete all fields and enter your payment reference.")
            return redirect(url_for("checkout"))
        with db() as con:
            con.execute("""INSERT INTO orders(customer,phone,address,items,total,payment_ref)
                           VALUES(?,?,?,?,?,?)""",
                        (customer, phone, address, items, total, payment_ref))
            order_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        return render_template("success.html", order_id=order_id)
    with db() as con:
        qr = con.execute("SELECT value FROM settings WHERE key='qr_image'").fetchone()["value"]
    return render_template("checkout.html", qr=qr)

@app.route("/admin", methods=["GET"])
@admin_required
def admin():
    with db() as con:
        products = con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        orders = con.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
        qr = con.execute("SELECT value FROM settings WHERE key='qr_image'").fetchone()["value"]
    return render_template("admin.html", products=products, orders=orders, qr=qr)

@app.route("/admin/login", methods=["GET","POST"])
def admin_login():
    if request.method == "POST":
        with db() as con:
            admin = con.execute("SELECT * FROM admins WHERE username=?", (request.form.get("username",""),)).fetchone()
        if admin and check_password_hash(admin["password_hash"], request.form.get("password","")):
            session["admin"] = True
            return redirect(url_for("admin"))
        flash("Incorrect username or password.")
    return render_template("login.html")

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin/product", methods=["POST"])
@admin_required
def add_product():
    name = request.form.get("name","").strip()
    category = request.form.get("category","").strip()
    description = request.form.get("description","").strip()
    try:
        price = float(request.form.get("price","0"))
    except ValueError:
        price = 0
    image_name = ""
    file = request.files.get("image")
    if file and file.filename and allowed_file(file.filename):
        ext = secure_filename(file.filename).rsplit(".",1)[1].lower()
        image_name = f"{uuid.uuid4().hex}.{ext}"
        file.save(UPLOAD_DIR / image_name)
    if name and price > 0:
        with db() as con:
            con.execute("INSERT INTO products(name,category,description,price,image) VALUES(?,?,?,?,?)",
                        (name,category,description,price,image_name))
    return redirect(url_for("admin"))

@app.route("/admin/product/<int:product_id>/toggle", methods=["POST"])
@admin_required
def toggle_product(product_id):
    with db() as con:
        con.execute("UPDATE products SET active=CASE active WHEN 1 THEN 0 ELSE 1 END WHERE id=?", (product_id,))
    return redirect(url_for("admin"))

@app.route("/admin/qr", methods=["POST"])
@admin_required
def update_qr():
    file = request.files.get("qr")
    if file and file.filename and allowed_file(file.filename):
        ext = secure_filename(file.filename).rsplit(".",1)[1].lower()
        filename = f"payment-qr-{uuid.uuid4().hex}.{ext}"
        file.save(UPLOAD_DIR / filename)
        with db() as con:
            old = con.execute("SELECT value FROM settings WHERE key='qr_image'").fetchone()["value"]
            con.execute("UPDATE settings SET value=? WHERE key='qr_image'", (filename,))
        if old:
            try: (UPLOAD_DIR / old).unlink(missing_ok=True)
            except OSError: pass
    return redirect(url_for("admin"))

@app.route("/admin/order/<int:order_id>", methods=["POST"])
@admin_required
def update_order(order_id):
    status = request.form.get("status","Payment review")
    if status not in {"Payment review","Paid / confirmed","Processing","Shipped","Delivered","Cancelled"}:
        abort(400)
    with db() as con:
        con.execute("UPDATE orders SET status=? WHERE id=?", (status,order_id))
    return redirect(url_for("admin"))

if __name__ == "__main__":
    app.run(debug=True)
