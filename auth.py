"""auth.py -- admin authentication helpers."""
from functools import wraps
from flask import session, redirect, url_for
from werkzeug.security import check_password_hash
import database


def verify_admin(username, password):
    """Return True if username/password match the stored admin hash."""
    admin = database.get_admin_by_username(username)
    if not admin:
        return False
    return check_password_hash(admin["password"], password)


def login_required(view_func):
    """Decorator: redirect to /admin/login if no active admin session."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return view_func(*args, **kwargs)
    return wrapped
