"""Жобалау үлгісі: STRATEGY (Стратегия) — DataMind дерек көздері.

Мәселе: компания деректерін әртүрлі көзден алады — Excel/CSV, PostgreSQL, MySQL, SQLite, демо.
Әр көздің оқу тәсілі әртүрлі, бірақ нәтижесі бірдей болуы керек: «кесте атауы -> DataFrame».
Strategy үлгісінде әр көз — бөлек класс (стратегия), ал DataImporter (контекст) қай стратегия
берілгенін білмей-ақ бірдей жұмыс істейді: жүктейді -> жұмыс кеңістігіне жазады -> профиль жасайды.

Жаңа көз қосу (мысалы, Google Sheets немесе 1С) = жаңа класс жазу ғана; DataImporter өзгермейді (OCP).

Нақты іске асыру: src/tenant.py (ingest_upload, ingest_sql, ingest_sqlite, use_demo).
Іске қосып көру:  python code/data_source_strategy.py
"""
from __future__ import annotations

import io
import sqlite3
from abc import ABC, abstractmethod
from typing import Dict, List

import pandas as pd

Tables = Dict[str, pd.DataFrame]


# ------------------------------------------------------------------ Strategy (интерфейс)
class DataSourceStrategy(ABC):
    """Барлық дерек көздеріне ортақ интерфейс."""

    kind: str = "abstract"

    @abstractmethod
    def describe(self) -> str:
        """Қолданушыға көрсетілетін атау, мысалы «PostgreSQL: db.company.kz/shop»."""

    @abstractmethod
    def list_tables(self) -> List[str]:
        """Көздегі кестелер/парақтар тізімі (қолданушы таңдауы үшін)."""

    @abstractmethod
    def load(self, tables: List[str] | None = None, row_limit: int = 300_000) -> Tables:
        """Таңдалған кестелерді оқу. Тек ОҚУ: көзге ешқашан жазбайды."""


# ------------------------------------------------------------------ Нақты стратегиялар
class ExcelSource(DataSourceStrategy):
    kind = "excel"

    def __init__(self, filename: str, data: bytes):
        self.filename, self.data = filename, data

    def describe(self) -> str:
        return f"Файл: {self.filename}"

    def _read(self) -> Tables:
        if self.filename.lower().endswith(".csv"):
            return {self.filename.rsplit(".", 1)[0]: pd.read_csv(io.BytesIO(self.data), sep=None, engine="python")}
        return pd.read_excel(io.BytesIO(self.data), sheet_name=None)

    def list_tables(self) -> List[str]:
        return list(self._read())

    def load(self, tables=None, row_limit=300_000) -> Tables:
        return {k: v.head(row_limit) for k, v in self._read().items() if not tables or k in tables}


class SqlServerSource(DataSourceStrategy):
    """PostgreSQL / MySQL: SQLAlchemy арқылы, сессия тек оқу режимінде; құпия сөз сақталмайды."""

    DRIVERS = {"postgresql": "postgresql+psycopg2", "mysql": "mysql+pymysql"}

    def __init__(self, kind: str, host: str, port: int, database: str, user: str, password: str):
        if kind not in self.DRIVERS:
            raise ValueError("Қолдау көрсетілмейтін ДҚ")
        self.kind, self.host, self.port, self.database, self.user, self._password = kind, host, port, database, user, password

    def describe(self) -> str:
        return f"{self.kind}: {self.host}/{self.database}"

    def _engine(self):
        from sqlalchemy import create_engine
        from sqlalchemy.engine import URL
        url = URL.create(self.DRIVERS[self.kind], username=self.user, password=self._password, host=self.host, port=self.port, database=self.database)
        args = {"connect_timeout": 8}
        if self.kind == "postgresql":
            args["options"] = "-c default_transaction_read_only=on"
        return create_engine(url, connect_args=args)

    def list_tables(self) -> List[str]:
        from sqlalchemy import inspect
        with self._engine().connect() as c:
            return inspect(c).get_table_names()

    def load(self, tables=None, row_limit=300_000) -> Tables:
        from sqlalchemy import text
        q = '"{}"' if self.kind == "postgresql" else "`{}`"
        with self._engine().connect() as c:
            return {t: pd.read_sql_query(text(f"SELECT * FROM {q.format(t)} LIMIT {int(row_limit)}"), c) for t in (tables or self.list_tables())}


class SqliteFileSource(DataSourceStrategy):
    kind = "sqlite"

    def __init__(self, path: str):
        self.path = path

    def describe(self) -> str:
        return f"SQLite: {self.path}"

    def list_tables(self) -> List[str]:
        with sqlite3.connect(f"file:{self.path}?mode=ro", uri=True) as con:
            return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]

    def load(self, tables=None, row_limit=300_000) -> Tables:
        with sqlite3.connect(f"file:{self.path}?mode=ro", uri=True) as con:
            return {t: pd.read_sql_query(f'SELECT * FROM "{t}" LIMIT {int(row_limit)}', con) for t in (tables or self.list_tables())}


class DemoSource(DataSourceStrategy):
    kind = "demo"

    def describe(self) -> str:
        return "Демо: Olist e-commerce"

    def list_tables(self) -> List[str]:
        return ["sales"]

    def load(self, tables=None, row_limit=300_000) -> Tables:
        return {"sales": pd.DataFrame({"order_date": pd.date_range("2018-01-01", periods=6, freq="MS"),
                                       "category": ["toys", "books", "toys", "garden", "books", "toys"],
                                       "revenue": [120.0, 80.5, 99.9, 45.0, 60.0, 130.0]})}


# ------------------------------------------------------------------ Context
class DataImporter:
    """Контекст: қандай стратегия берілсе де, бірдей алгоритм. Нақты көзге тәуелді емес (DIP)."""

    def __init__(self, strategy: DataSourceStrategy):
        self.strategy = strategy

    def set_strategy(self, strategy: DataSourceStrategy) -> None:
        """Әкімші дерек көзін ауыстырса — стратегия жұмыс кезінде ауыстырылады."""
        self.strategy = strategy

    def import_to(self, workspace_db: str, tables: List[str] | None = None) -> dict:
        data = self.strategy.load(tables)
        with sqlite3.connect(workspace_db) as con:
            for name, df in data.items():
                df.to_sql(name, con, index=False, if_exists="replace")
        main = max(data, key=lambda t: len(data[t]))
        return {"source": self.strategy.describe(), "kind": self.strategy.kind, "tables": {k: len(v) for k, v in data.items()}, "main_table": main}


if __name__ == "__main__":
    import tempfile

    ws = tempfile.mktemp(suffix=".db")
    csv = "date,city,amount\n2026-01-05,Алматы,1200\n2026-01-06,Астана,800\n2026-02-01,Алматы,950\n".encode()
    importer = DataImporter(ExcelSource("sales.csv", csv))
    print(importer.import_to(ws))
    importer.set_strategy(DemoSource())          # дерек көзі ауысты, DataImporter коды өзгерген жоқ
    print(importer.import_to(ws))
    importer.set_strategy(SqliteFileSource(ws))
    print(importer.strategy.describe(), importer.strategy.list_tables())
