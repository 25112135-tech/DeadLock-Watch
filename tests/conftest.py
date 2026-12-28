from __future__ import annotations

import random

import pytest
from hypothesis import settings

FIXED_SEED = 2026

settings.register_profile("ci", max_examples=150, derandomize=True)
settings.load_profile("ci")


@pytest.fixture
def rng() -> random.Random:
    return random.Random(FIXED_SEED)