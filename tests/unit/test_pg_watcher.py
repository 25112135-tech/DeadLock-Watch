from __future__ import annotations

import sys
import types

import pytest

from monitor.pg_watcher import (
    PG_WAIT_QUERY,
    PGWaitRow,
    build_report_from_pg_rows,
    inspect_postgres,
)


def test_build_report_empty_and_chain() -> None:
    empty_report = build_report_from_pg_rows([])
    assert empty_report.has_deadlock is False
    assert empty_report.edges == []
    assert empty_report.cycle is None
    assert empty_report.sccs == []
    assert empty_report.queries == {}
    assert empty_report.victim.mode == "no_deadlock"

    chain_rows = [
        PGWaitRow(1, 2, "orders", "UPDATE orders SET status=1", 0.0),
    ]
    chain_report = build_report_from_pg_rows(chain_rows)
    assert chain_report.has_deadlock is False
    assert chain_report.edges == [(1, 2, "orders")]
    assert chain_report.queries == {1: "UPDATE orders SET status=1"}


def test_build_report_deadlock_and_victim_cost() -> None:
    rows = [
        PGWaitRow(101, 102, "accounts", "UPDATE accounts WHERE id=1", -5.0),
        PGWaitRow(102, 101, "accounts", "UPDATE accounts WHERE id=2", 12.5),
    ]
    report = build_report_from_pg_rows(rows)
    assert report.has_deadlock is True
    assert report.cycle is not None
    assert set(report.cycle) == {101, 102}
    assert report.victim.victims == [101]
    assert report.victim.total_cost == 0.01


def test_inspect_postgres_missing_psycopg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "psycopg", None)
    with pytest.raises(RuntimeError, match="psycopg"):
        inspect_postgres("postgresql://localhost/test")


def test_inspect_postgres_with_mocked_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    executed: list[str] = []

    class FakeCursor:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, _exc_type: object, _exc: object, _tb: object) -> None:
            return None

        def execute(self, query: str) -> None:
            executed.append(query)

        def fetchall(self) -> list[tuple[int, int, str, str, float | None]]:
            return [
                (10, 20, "tbl_a", "UPDATE tbl_a", None),
                (20, 10, "tbl_b", "UPDATE tbl_b", 4.2),
            ]

    class FakeConnection:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, _exc_type: object, _exc: object, _tb: object) -> None:
            return None

        def cursor(self) -> FakeCursor:
            return FakeCursor()

    class FakePsycopg(types.ModuleType):
        def connect(self, _dsn: str) -> FakeConnection:
            return FakeConnection()

    monkeypatch.setitem(sys.modules, "psycopg", FakePsycopg("psycopg"))

    report = inspect_postgres("postgresql://localhost/test")
    assert executed == [PG_WAIT_QUERY]
    assert report.has_deadlock is True
    assert report.victim.victims == [10]
    assert report.victim.total_cost == 0.01
    assert report.queries == {10: "UPDATE tbl_a", 20: "UPDATE tbl_b"}