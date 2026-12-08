import os, sqlite3, uuid, json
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
STATUSES = ["Payment review", "Paid / confirmed", "Processing", "Shipped", "Delivered", "Cancelled"]

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS products(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, category TEXT,
            description TEXT, price REAL NOT NULL, image TEXT, active INTEGER DEFAULT 1,
            sizes TEXT DEFAULT 'S,M,L,XL')""")
        # Migrate older versions of the starter database safely.
        cols = {r["name"] for r in con.execute("PRAGMA table_info(products)").fetchall()}
        if "sizes" not in cols:
            con.execute("ALTER TABLE products ADD COLUMN sizes TEXT DEFAULT 'S,M,L,XL'")
        con.execute("""CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT, customer TEXT NOT NULL, phone TEXT NOT NULL,
            address TEXT NOT NULL, items TEXT NOT NULL, total REAL NOT NULL,
            payment_ref TEXT NOT NULL, status TEXT DEFAULT 'Payment review',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
        con.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS admins(username TEXT PRIMARY KEY, password_hash TEXT NOT NULL)")
        if not con.execute("SELECT 1 FROM admins LIMIT 1").fetchone():
            con.execute("INSERT INTO admins(username,password_hash) VALUES(?,?)",
                ("admin", generate_password_hash(os.environ.get("ADMIN_PASSWORD", "ChangeMe123!"))))
        defaults = {"qr_image": "", "upi_id": "", "store_name": "GEN-Z Store"}
        for key, value in defaults.items():
            con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (key, value))
        if not con.execute("SELECT 1 FROM products LIMIT 1").fetchone():
            samples = [
                ("Classic Oversized T-Shirt","T-Shirts","Everyday relaxed-fit essential.",599,"","S,M,L,XL"),
                ("Urban Casual Shirt","Shirts","Smart casual style for everyday wear.",899,"","S,M,L,XL"),
                ("Everyday Denim Jeans","Jeans","Comfortable denim with a clean fit.",1299,"","28,30,32,34,36"),
                ("Essential Hoodie","Hoodies","Soft everyday layer for cooler days.",1199,"","S,M,L,XL"),
                ("Women Co-ord Set","Women","Easy matching set with a modern look.",1499,"","S,M,L,XL"),
                ("Street Sneakers","Footwear","Versatile sneakers for daily outfits.",1799,"","6,7,8,9,10")
            ]
            con.executemany("INSERT INTO products(name,category,description,price,image,sizes) VALUES(?,?,?,?,?,?)", samples)

init_db()

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def setting(key):
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else ""

def allowed_file(name):
    return "." in name and name.rsplit(".", 1)[1].lower() in ALLOWED

@app.context_processor
def inject_store():
    return {"store_name": setting("store_name") or "GEN-Z Store"}

@app.route("/")
def home():
    category = request.args.get("category", "").strip()
    with db() as con:
        categories = [r["category"] for r in con.execute(
            "SELECT DISTINCT category FROM products WHERE active=1 AND category<>'' ORDER BY category").fetchall()]
        if category:
            products = con.execute("SELECT * FROM products WHERE active=1 AND category=? ORDER BY id DESC", (category,)).fetchall()
        else:
            products = con.execute("SELECT * FROM products WHERE active=1 ORDER BY id DESC").fetchall()
    return render_template("home.html", products=products, categories=categories, selected_category=category)

@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    if request.method == "POST":
        customer = request.form.get("customer", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        payment_ref = request.form.get("payment_ref", "").strip()
        raw_cart = request.form.get("cart_data", "")
        if not all([customer, phone, address, payment_ref, raw_cart]):
            flash("Please complete all checkout fields.")
            return redirect(url_for("checkout"))
        try:
            cart = json.loads(raw_cart)
            if not isinstance(cart, list) or not cart:
                raise ValueError()
        except (ValueError, TypeError):
            flash("Your cart is empty or invalid. Please add products again.")
            return redirect(url_for("home"))

        verified_items, total = [], 0.0
        with db() as con:
            for entry in cart:
                pid = int(entry.get("id", 0))
                qty = int(entry.get("qty", 0))
                size = str(entry.get("size", "")).strip()[:12]
                product = con.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
                if not product or qty < 1 or qty > 10:
                    flash("A product in your cart is unavailable. Please review your cart.")
                    return redirect(url_for("home"))
                allowed_sizes = [s.strip() for s in (product["sizes"] or "").split(",") if s.strip()]
                if allowed_sizes and size not in allowed_sizes:
                    flash("Please select a valid size for each product.")
                    return redirect(url_for("home"))
                line_total = float(product["price"]) * qty
                total += line_total
                verified_items.append(f'{product["name"]} (Size {size}) × {qty} = ₹{line_total:.0f}')
            con.execute("""INSERT INTO orders(customer,phone,address,items,total,payment_ref)
                           VALUES(?,?,?,?,?,?)""",
                        (customer, phone, address, "\n".join(verified_items), total, payment_ref))
            order_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        return render_template("success.html", order_id=order_id, total=total)

    return render_template("checkout.html", qr=setting("qr_image"), upi_id=setting("upi_id"))

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        with db() as con:
            admin = con.execute("SELECT * FROM admins WHERE username=?", (request.form.get("username", ""),)).fetchone()
        if admin and check_password_hash(admin["password_hash"], request.form.get("password", "")):
            session["admin"] = True
            return redirect(url_for("admin"))
        flash("Incorrect username or password.")
    return render_template("login.html")

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin")
@admin_required
def admin():
    with db() as con:
        products = con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        orders = con.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()
        total_orders = con.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"]
        pending = con.execute("SELECT COUNT(*) n FROM orders WHERE status='Payment review'").fetchone()["n"]
        revenue = con.execute("SELECT COALESCE(SUM(total),0) n FROM orders WHERE status IN ('Paid / confirmed','Processing','Shipped','Delivered')").fetchone()["n"]
        product_count = con.execute("SELECT COUNT(*) n FROM products WHERE active=1").fetchone()["n"]
    return render_template("admin.html", products=products, orders=orders, qr=setting("qr_image"),
        upi_id=setting("upi_id"), total_orders=total_orders, pending=pending,
        revenue=revenue, product_count=product_count, statuses=STATUSES)

@app.route("/admin/product", methods=["POST"])
@admin_required
def add_product():
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    sizes = request.form.get("sizes", "S,M,L,XL").strip()
    try:
        price = float(request.form.get("price", "0"))
    except ValueError:
        price = 0
    image_name = ""
    file = request.files.get("image")
    if file and file.filename:
        if not allowed_file(file.filename):
            flash("Use a JPG, PNG or WEBP product image.")
            return redirect(url_for("admin"))
        ext = secure_filename(file.filename).rsplit(".", 1)[1].lower()
        image_name = f"{uuid.uuid4().hex}.{ext}"
        file.save(UPLOAD_DIR / image_name)
    if name and category and price > 0:
        with db() as con:
            con.execute("INSERT INTO products(name,category,description,price,image,sizes) VALUES(?,?,?,?,?,?)",
                        (name, category, description, price, image_name, sizes))
        flash("Product added successfully.")
    else:
        flash("Please enter product name, category and a valid price.")
    return redirect(url_for("admin"))

@app.route("/admin/product/<int:product_id>/toggle", methods=["POST"])
@admin_required
def toggle_product(product_id):
    with db() as con:
        con.execute("UPDATE products SET active=CASE active WHEN 1 THEN 0 ELSE 1 END WHERE id=?", (product_id,))
    return redirect(url_for("admin"))

@app.route("/admin/product/<int:product_id>/delete", methods=["POST"])
@admin_required
def delete_product(product_id):
    with db() as con:
        row = con.execute("SELECT image FROM products WHERE id=?", (product_id,)).fetchone()
        con.execute("DELETE FROM products WHERE id=?", (product_id,))
    if row and row["image"]:
        try:
            (UPLOAD_DIR / row["image"]).unlink(missing_ok=True)
        except OSError:
            pass
    flash("Product deleted.")
    return redirect(url_for("admin"))

@app.route("/admin/payment", methods=["POST"])
@admin_required
def update_payment():
    upi_id = request.form.get("upi_id", "").strip()
    with db() as con:
        con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('upi_id',?)", (upi_id,))
    file = request.files.get("qr")
    if file and file.filename:
        if not allowed_file(file.filename):
            flash("Use a JPG, PNG or WEBP QR image.")
            return redirect(url_for("admin"))
        ext = secure_filename(file.filename).rsplit(".", 1)[1].lower()
        filename = f"payment-qr-{uuid.uuid4().hex}.{ext}"
        file.save(UPLOAD_DIR / filename)
        old = setting("qr_image")
        with db() as con:
            con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('qr_image',?)", (filename,))
        if old:
            try:
                (UPLOAD_DIR / old).unlink(missing_ok=True)
            except OSError:
                pass
    flash("Payment settings saved.")
    return redirect(url_for("admin"))

@app.route("/admin/order/<int:order_id>", methods=["POST"])
@admin_required
def update_order(order_id):
    status = request.form.get("status", "Payment review")
    if status not in STATUSES:
        abort(400)
    with db() as con:
        con.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
    flash(f"Order #{order_id} updated.")
    return redirect(url_for("admin"))

if __name__ == "__main__":
    app.run(debug=False)
