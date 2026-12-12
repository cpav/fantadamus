"""mvp-gate P1 (R3.2, R3.3, R3.6): how many examples a property test runs, by profile and kind (design C3)."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from scripts.checks import thresholds

from tests import hypothesis_profiles
from tests.hypothesis_profiles import DEV_EXAMPLES, examples


def _count(name: str) -> int:
    value = thresholds.load_current()[name]["value"]
    assert isinstance(value, int)
    return value


CI = _count("hypothesis_ci_examples")
DISK = _count("hypothesis_disk_examples")


@given(st.sampled_from(hypothesis_profiles.PROFILES), st.booleans())
def test_p1_examples_by_profile_and_kind(profile: str, disk: bool) -> None:
    expected = {
        ("ci", False): CI,
        ("ci", True): DISK,
        ("thorough", False): CI,
        ("thorough", True): CI,
        ("dev", False): DEV_EXAMPLES,
        ("dev", True): DEV_EXAMPLES,
    }[(profile, disk)]
    assert examples(disk=disk, profile=profile) == expected
    if profile != "dev":
        assert examples(disk=disk, profile=profile) >= (DISK if disk else CI)
