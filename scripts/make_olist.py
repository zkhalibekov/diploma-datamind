"""Olist (Бразилия e-commerce, ашық датасет, ~100 мың тапсырыс, 2016-2018) -> бір жалпақ `sales` кестесі (SQLite).

Қолдану: python scripts/make_olist.py <olist_csv_папкасы> [шығыс.db]
Тек 'delivered' тапсырыстар алынады. Бір жол = тапсырыстың бір позициясы (order item).
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

src = Path(sys.argv[1])
out = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "data" / "demo_olist.db")
rd = lambda n, **k: pd.read_csv(src / f"olist_{n}_dataset.csv", **k)

orders = rd("orders", usecols=["order_id", "customer_id", "order_status", "order_purchase_timestamp"])
orders = orders[orders.order_status == "delivered"].copy()
orders["order_date"] = pd.to_datetime(orders.order_purchase_timestamp).dt.strftime("%Y-%m-%d")
items = rd("order_items", usecols=["order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"])
prod = rd("products", usecols=["product_id", "product_category_name"])
tr = pd.read_csv(src / "product_category_name_translation.csv")
cust = rd("customers", usecols=["customer_id", "customer_unique_id", "customer_city", "customer_state"])
pay = rd("order_payments", usecols=["order_id", "payment_sequential", "payment_type"])
pay = pay[pay.payment_sequential == 1][["order_id", "payment_type"]]
rev = rd("order_reviews", usecols=["order_id", "review_score"]).groupby("order_id", as_index=False).review_score.mean()

df = (items.merge(orders, on="order_id").merge(prod, on="product_id", how="left").merge(tr, on="product_category_name", how="left")
      .merge(cust, on="customer_id", how="left").merge(pay, on="order_id", how="left").merge(rev, on="order_id", how="left"))
df["category"] = df.product_category_name_english.fillna(df.product_category_name).fillna("unknown")
df = df.rename(columns={"customer_state": "state", "customer_city": "city", "freight_value": "freight"})
df["revenue"] = df.price
df["review_score"] = df.review_score.round(2)
cols = ["order_id", "order_item_id", "order_date", "category", "state", "city", "payment_type", "customer_unique_id", "seller_id", "price", "freight", "revenue", "review_score"]
df = df[cols].sort_values("order_date")
out.parent.mkdir(parents=True, exist_ok=True)
if out.exists():
    out.unlink()
con = sqlite3.connect(out)
df.to_sql("sales", con, index=False)
con.execute("CREATE INDEX ix_sales_date ON sales(order_date)")
con.commit()
con.execute("VACUUM")
con.close()
print(len(df), "жол,", df.order_id.nunique(), "тапсырыс,", df.order_date.min(), "-", df.order_date.max(), "->", out, round(out.stat().st_size / 1e6, 1), "MB")
