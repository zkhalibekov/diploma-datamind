"""Оқу мақсатындағы демо-дүкен (marketplace) деректер қорын жасайды: data/shop_demo.db

Деректер СИНТЕТИКАЛЫҚ (кездейсоқ, seed=42): нақты компанияның деректері емес.
Кестелер: customers, categories, products, orders, order_items.
Қасақана енгізілген құбылыстар (аномалия анықтау тесті үшін):
  * Ақтөбе, 2026-03: тапсырыс саны ~3 есе өседі (акция);
  * Павлодар, 2025-08: тапсырыс саны ~70% төмендейді (логистика іркілісі);
  * Қараша-желтоқсан: маусымдық өсім (Black Friday, жаңа жыл).
"""
import os
import sqlite3
import random
import datetime as dt
import numpy as np

SEED = 42
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "shop_demo.db")

CITIES = [("Алматы", .27), ("Астана", .20), ("Шымкент", .12), ("Қарағанды", .08), ("Ақтөбе", .07),
          ("Атырау", .06), ("Павлодар", .05), ("Өскемен", .05), ("Тараз", .05), ("Қостанай", .05)]
SEGMENTS = [("new", .45), ("regular", .40), ("vip", .15)]
PAYMENTS = [("card", .50), ("installment", .22), ("credit", .12), ("cash", .16)]
STATUSES = [("completed", .86), ("cancelled", .09), ("returned", .05)]
# (категория, орташа баға (₸), брендтер)
CATEGORIES = [
    ("Смартфоны", 260000, ["Samsung", "Apple", "Xiaomi", "Honor"]),
    ("Ноутбуки", 420000, ["Lenovo", "Asus", "HP", "Acer"]),
    ("Телевизоры", 230000, ["LG", "Samsung", "Hisense", "TCL"]),
    ("Бытовая техника", 120000, ["Bosch", "Midea", "Beko", "Artel"]),
    ("Аксессуары", 9000, ["Baseus", "Anker", "Ugreen", "Xiaomi"]),
    ("Одежда", 22000, ["Zara", "Mango", "Befree", "Adidas"]),
    ("Обувь", 31000, ["Nike", "Adidas", "Puma", "Reebok"]),
    ("Красота", 8000, ["L'Oreal", "Nivea", "Maybelline", "Garnier"]),
    ("Детские товары", 14000, ["Lego", "Huggies", "Chicco", "Pampers"]),
    ("Мебель", 95000, ["Hoff", "Mebelkz", "Ikea", "Stolplit"]),
    ("Продукты", 4000, ["Nestle", "Coca-Cola", "Lipton", "Bonduelle"]),
    ("Спорт", 26000, ["Nike", "Decathlon", "Puma", "Demix"]),
]
FIRST = ["Айдар", "Данияр", "Ерлан", "Нұрлан", "Асем", "Гүлназ", "Алия", "Мадина", "Серік", "Бақыт", "Арман", "Динара",
         "Руслан", "Жанар", "Айгерім", "Тимур", "Камила", "Олжас", "Сабина", "Әлім"]
LAST = ["Қасымов", "Жұмабаев", "Ахметова", "Сатыбалдиев", "Омарова", "Нұрғалиев", "Беков", "Серікбаева", "Тоқтаров", "Ибраев"]

START, END = dt.date(2025, 1, 1), dt.date(2026, 10, 31)

SCHEMA = """
CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT NOT NULL, brand TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id), price REAL NOT NULL CHECK(price > 0));
CREATE TABLE customers (id INTEGER PRIMARY KEY, full_name TEXT NOT NULL, phone TEXT, email TEXT, iin TEXT,
    city TEXT NOT NULL, segment TEXT NOT NULL, registered_at TEXT NOT NULL);
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
    order_date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('completed','cancelled','returned')),
    payment_method TEXT NOT NULL);
CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id),
    product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity > 0),
    unit_price REAL NOT NULL CHECK(unit_price > 0));
CREATE INDEX ix_orders_date ON orders(order_date);
CREATE INDEX ix_items_order ON order_items(order_id);
"""


def pick(rng, pairs):
    return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs])[0]


def month_factor(d):
    """Маусымдық және өсу коэффициенті."""
    m = d.month
    base = {1: .85, 2: .9, 3: 1.1, 4: 1.0, 5: 1.0, 6: .95, 7: .9, 8: .95, 9: 1.05, 10: 1.1, 11: 1.55, 12: 1.45}[m]
    months_from_start = (d.year - START.year) * 12 + d.month - 1
    return base * (1 + 0.02 * months_from_start)


def build(n_orders=45000, n_customers=8000, seed=SEED):
    rng = random.Random(seed)
    nrng = np.random.default_rng(seed)
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)

    con.executemany("INSERT INTO categories VALUES (?,?)", [(i + 1, c[0]) for i, c in enumerate(CATEGORIES)])
    products = []
    pid = 1
    for ci, (cname, avg, brands) in enumerate(CATEGORIES, start=1):
        for k in range(36):
            brand = brands[k % len(brands)]
            price = float(np.round(nrng.lognormal(np.log(avg), 0.45) / 100) * 100)
            products.append((pid, f"{brand} {cname[:4]}-{k + 1}", brand, ci, max(price, 500.0)))
            pid += 1
    con.executemany("INSERT INTO products VALUES (?,?,?,?,?)", products)

    customers = []
    for cid in range(1, n_customers + 1):
        reg = START + dt.timedelta(days=rng.randint(-400, (END - START).days))
        customers.append((cid, f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                          f"+7 7{rng.randint(0, 9)}{rng.randint(0, 9)} {rng.randint(100, 999)} {rng.randint(1000, 9999)}",
                          f"user{cid}@example.kz", f"{rng.randint(900101, 991231)}{rng.randint(500000, 599999)}",
                          pick(rng, CITIES), pick(rng, SEGMENTS), reg.isoformat()))
    con.executemany("INSERT INTO customers VALUES (?,?,?,?,?,?,?,?)", customers)
    cust_city = {c[0]: c[5] for c in customers}
    by_city = {}
    for cid, city in cust_city.items():
        by_city.setdefault(city, []).append(cid)

    days = [START + dt.timedelta(days=i) for i in range((END - START).days + 1)]
    weights = np.array([month_factor(d) * (1.15 if d.weekday() >= 5 else 1.0) for d in days])
    weights /= weights.sum()
    order_days = nrng.choice(len(days), size=n_orders, p=weights)

    orders, items = [], []
    oid = iid = 1
    for di in order_days:
        d = days[di]
        cid = rng.randint(1, n_customers)
        # Ақтөбе 2026-03 акциясы және Павлодар 2025-08 іркілісі
        if d.year == 2026 and d.month == 3 and rng.random() < 0.18:
            cid = rng.choice(by_city["Ақтөбе"])
        if d.year == 2025 and d.month == 8 and cust_city[cid] == "Павлодар" and rng.random() < 0.70:
            continue
        status = pick(rng, STATUSES)
        orders.append((oid, cid, d.isoformat(), status, pick(rng, PAYMENTS)))
        for _ in range(rng.choices([1, 2, 3, 4], weights=[.55, .27, .12, .06])[0]):
            p = rng.choice(products)
            q = rng.choices([1, 2, 3], weights=[.85, .11, .04])[0]
            unit = round(p[4] * rng.uniform(0.93, 1.05) / 100) * 100
            items.append((iid, oid, p[0], q, max(unit, 500.0)))
            iid += 1
        oid += 1
    con.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", orders)
    con.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", items)
    con.commit()
    for t in ["customers", "categories", "products", "orders", "order_items"]:
        print(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    con.close()
    print("OK ->", DB_PATH, round(os.path.getsize(DB_PATH) / 1e6, 1), "MB")


if __name__ == "__main__":
    build()
