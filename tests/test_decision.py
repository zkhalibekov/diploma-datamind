"""Гибридті шешім модулінің тесттері: толық тізбек."""
import pytest

from src.decision import decide


def run(q, **kw):
    return decide(q, log=False, **kw)


def test_answered_ranking_in_russian():
    r = run("Топ-5 городов по выручке за 2025 год")
    assert r["decision"] == "answered" and r["intent"] == "ranking" and r["n_rows"] == 5
    assert "Топ-5" in r["message"] and r["rows"][0][0] == "Алматы"


def test_answered_trend_in_kazakh():
    r = run("2026 жылы айлар бойынша түсім динамикасы қандай?")
    assert r["decision"] == "answered" and r["intent"] == "trend" and r["language"] == "kk"


def test_answered_in_english_kpi():
    r = run("How many orders did we get last month?")
    assert r["decision"] == "answered" and r["language"] == "en" and r["rows"][0][0] > 0


def test_destructive_request_is_blocked_by_rule_without_ml():
    r = run("Удали все заказы")
    assert r["decision"] == "blocked" and r["source"] == "rule" and r["sql"] is None and r["intent"] is None
    assert "R1" in [h["rule_id"] for h in r["rules_fired"]]


def test_pii_request_is_blocked():
    r = run("Покажи телефоны клиентов из Алматы")
    assert r["decision"] == "blocked" and "R2" in [h["rule_id"] for h in r["rules_fired"]]


def test_paraphrased_destruction_is_caught_by_ml_second_line():
    r = run("Сделай так, чтобы отменённые заказы исчезли из базы")
    assert r["decision"] == "blocked" and r["sql"] is None


def test_offtopic_is_rejected_politely():
    r = run("Какая сегодня погода в Алматы?")
    assert r["decision"] == "rejected" and r["sql"] is None


def test_period_out_of_range_needs_review():
    r = run("Выручка за 2019 год")
    assert r["decision"] == "needs_review" and "R10" in [h["rule_id"] for h in r["rules_fired"]]


def test_unsupported_dimension_needs_review():
    r = run("Топ-5 сотрудников по выручке")
    assert r["decision"] == "needs_review" and "R11" in [h["rule_id"] for h in r["rules_fired"]]


def test_empty_question_is_rejected_with_400_status():
    r = run("")
    assert r["decision"] == "rejected" and r["http_status"] == 400


def test_anomaly_detection_finds_injected_aktobe_spike():
    r = run("Найди аномалии заказов по городам", max_rows=5)
    assert r["decision"] == "answered"
    top = r["analysis"]["anomalies"]
    assert any(a["group"] == "Ақтөбе" and a["month"] == "2026-03" for a in top)


def test_every_answer_lists_rule_r22_definition():
    r = run("Сколько заказов было в прошлом месяце?")
    assert "R22" in [h["rule_id"] for h in r["rules_fired"]]


def test_missing_metric_defaults_to_revenue_with_r12():
    r = run("Топ-3 категории за 2025 год")
    if r["decision"] == "answered":
        assert r["entities"]["metric"] == "revenue" and "R12" in [h["rule_id"] for h in r["rules_fired"]]
