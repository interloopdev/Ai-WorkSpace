"""Shopping cart helpers (contains seeded bugs for the demo)."""
import sqlite3


def add_item(item, cart=[]):
    # BUG: mutable default argument - the cart is shared between calls
    cart.append(item)
    return cart


def find_user(conn: sqlite3.Connection, name: str):
    # BUG: SQL injection through string formatting
    return conn.execute(f"SELECT * FROM users WHERE name = '{name}'").fetchall()


def safe_parse(text):
    try:
        return int(text)
    except:  # BUG: bare except
        return None
