# GEN Z – Clothing Store Starter

A Flask + SQLite starter store with:
- Public clothing catalogue
- Checkout with COD disabled
- Store-admin login
- Add/hide products and upload product photos
- Replace the payment QR image whenever it changes
- Customer order list and manual payment/order status review

## Run locally (Mac)

```bash
cd GEN-Z-store
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export SECRET_KEY="put-a-long-random-secret-here"
export ADMIN_PASSWORD="choose-a-strong-admin-password"
python app.py
```

Open http://127.0.0.1:5000

Admin: http://127.0.0.1:5000/admin/login  
Default username: `admin`  
Password: the value of `ADMIN_PASSWORD` (if not set, the starter default is `ChangeMe123!`).

## Before making it public

1. Change the admin password and `SECRET_KEY`.
2. Use HTTPS and a production WSGI server (for example Gunicorn); do not run Flask debug mode publicly.
3. Add CSRF protection, rate limiting, backups, privacy/returns/shipping policies, and validate phone/address inputs.
4. The current QR flow only collects a UPI reference and marks an order as `Payment review`. It does **not** verify money received. Check the transaction in your merchant account before changing the status to `Paid / confirmed`.
5. For automatic verification, integrate a payment gateway checkout (such as Razorpay/ Cashfree) using its official server-side order creation and signed webhook verification. Never trust a screenshot or browser success message.
6. Real merchant/payment accounts and legal business setup may require an adult/guardian and applicable provider eligibility. Ask a parent/guardian to handle the real payment account and compliance.

This is a starter project, not a production-audited store. Do not collect real customer orders until the security and payment steps above are completed.
