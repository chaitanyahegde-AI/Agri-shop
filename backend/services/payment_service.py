"""
Payment service - TEST MODE for the prototype.

No real money moves and no real card/bank details are collected. The test
gateway page lets you press "Pay" (success) or "Simulate failure".

To go live later, plug a real gateway (e.g. Razorpay test keys) in create_gateway_order()
and verify its signature in verify_payment(). Keys must live in .env, never in the frontend.
"""
import hmac
import hashlib
import secrets

from flask import current_app

from extensions import db
from models import Payment


def _ref():
    return "TXN" + secrets.token_hex(6).upper()


def signature(ref, amount):
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, f"{ref}|{amount:.2f}".encode(), hashlib.sha256).hexdigest()


def create_payments(orders, method):
    """Creates one PENDING payment per order. Returns the list of Payment rows."""
    pays = []
    for o in orders:
        p = Payment(order_id=o.order_id, method=method, amount=o.total, status="PENDING",
                    transaction_ref=_ref(), gateway="COD" if method == "COD" else "TEST-GATEWAY")
        db.session.add(p)
        pays.append(p)
    return pays


def verify_payment(payment, sig):
    """Server-side verification of the (test) gateway signature."""
    return hmac.compare_digest(signature(payment.transaction_ref, payment.amount), sig or "")


def mark(payment, success):
    payment.status = "SUCCESS" if success else "FAILED"
    payment.order.payment_status = "PAID" if success else "FAILED"
