# GEN-Z Store

A Flask + SQLite clothing-store starter with product catalogue, cart, size selection, UPI QR payment review, and admin dashboard.

## Run locally

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000`.

Admin login: `http://127.0.0.1:5000/admin/login`
- Username: `admin`
- Password: `ChangeMe123!` only if `ADMIN_PASSWORD` was not configured before the first database was created.

## Render deployment

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Set environment variables in Render:
  - `SECRET_KEY`: a long random secret
  - `ADMIN_PASSWORD`: a strong admin password

**Important:** The admin password is created only when the database is first initialized. If a database already exists, changing `ADMIN_PASSWORD` later does not automatically change the existing admin password.

## Before accepting real orders

The UPI QR flow records a customer-entered UPI reference and marks the order as `Payment review`. It does not verify that money arrived. Check the transaction in your UPI/merchant account before marking an order `Paid / confirmed`. A screenshot or typed UTR is not proof of payment.

SQLite and uploaded images may be lost when a Render instance is recreated unless persistent storage is configured. For a real store, configure a persistent disk or managed database/object storage, backups, CSRF protection, rate limiting, privacy/returns/shipping policies, and validate customer information. For automatic payments, use an eligible payment gateway with server-side verification and signed webhooks. Real payment accounts may require adult/guardian involvement and provider eligibility.
