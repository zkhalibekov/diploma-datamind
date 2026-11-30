"""SQL guard (R17-R19) тесттері."""
import pytest

from src.guard import GuardError, execute_readonly, validate_sql


def test_valid_select_runs_readonly():
    cols, rows, meta = execute_readonly("SELECT COUNT(*) AS n FROM orders")
    assert cols == ["n"] and rows[0][0] > 40000 and meta["truncated"] is False


@pytest.mark.parametrize("sql,rule", [
    ("DELETE FROM orders", "R17"), ("UPDATE orders SET status='x'", "R17"), ("SELECT 1; DROP TABLE orders", "R17"),
    ("SELECT 1 -- comment", "R17"), ("PRAGMA writable_schema = 1", "R17"),
    ("SELECT phone FROM customers", "R18"), ("SELECT * FROM orders", "R18"), ("SELECT 1 FROM sqlite_master", "R18"),
])
def test_dangerous_sql_is_refused(sql, rule):
    with pytest.raises(GuardError) as ex:
        validate_sql(sql)
    assert ex.value.rule_id == rule


def test_database_itself_is_read_only_even_if_guard_were_bypassed():
    import sqlite3
    from src.schema import DB_PATH
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM orders")
    con.close()


def test_row_cap_is_applied():
    cols, rows, meta = execute_readonly("SELECT id FROM order_items", max_rows=100)
    assert len(rows) == 100 and meta["truncated"] is True
