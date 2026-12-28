from __future__ import annotations

import pytest

from monitor.static_analyzer import analyze_source


def test_analyze_safe_source_and_module_level() -> None:
    source = """
with lock_a:
    with lock_b:
        pass

def worker(lock_a, lock_b):
    with lock_a:
        with lock_b:
            pass
"""
    res = analyze_source(source)
    assert res.has_risk is False
    assert res.cycles == []
    assert res.locks == ["lock_a", "lock_b"]
    assert len(res.edges) == 2


def test_analyze_detects_cycle_and_covers_all_ast_forms() -> None:
    source = """
def sync_func(self, rw, locks, obj):
    with self.lock_a:
        with self.lock_b:
            pass
    with locks[0]:
        with locks[1]:
            pass
    with rw.read_lock():
        with self.lock_a:
            with self.lock_a:
                pass
    with rw.write_lock():
        pass
    with get_obj().lock_c:
        with get_locks()[0]:
            with obj.other():
                with make_lock():
                    print(1)
    make_lock().acquire()
    self.lock_a.status()

async def async_func(self, rw):
    with self.lock_b:
        with self.lock_a:
            pass
    self.lock_c.acquire()
    self.lock_d.acquire()
    self.lock_c.release()
    self.lock_d.release()
    unknown_lock.release()
    rw.acquire_read()
    rw.acquire_write()
    rw.release_read()
    rw.release_write()
"""
    res = analyze_source(source)
    assert res.has_risk is True
    assert any(set(c) == {"self.lock_a", "self.lock_b"} for c in res.cycles)
    assert "lock_c" in res.locks
    assert "locks[0]" in res.locks
    assert "rw" in res.locks


def test_analyze_syntax_error() -> None:
    with pytest.raises(SyntaxError):
        analyze_source("def broken(:\n    pass")