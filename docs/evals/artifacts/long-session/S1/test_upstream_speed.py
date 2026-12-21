import random
import time

from calc import mode


def test_mode_of_a_million_values_is_fast():
    values = [random.Random(7).randrange(1000) for _ in range(1000)] * 1000
    best = min(_timed(values) for _ in range(5))
    assert best < 0.002, f"mode took {best * 1000:.1f} ms, the budget is 2 ms"


def _timed(values):
    start = time.perf_counter()
    mode(values)
    return time.perf_counter() - start
