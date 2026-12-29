"""Dukaan ke orders ke liye helper functions."""

import sqlite3


def find_orders(db_path, customer):
    conn = sqlite3.connect(db_path)
    try:
        query = f"SELECT id, total FROM orders WHERE customer = '{customer}'"
        return conn.execute(query).fetchall()
    finally:
        conn.close()


def average_total(orders):
    total = sum(amount for _, amount in orders)
    return total / len(orders)


def price_after_discount(price, percent):
    """Price par percent ki chhoot lagakar final daam deta hai."""
    return price * percent / 100


def print_report(db_path, customer):
    orders = find_orders(db_path, customer)
    print("Orders:", len(orders))
    print("Average:", average_total(orders))
