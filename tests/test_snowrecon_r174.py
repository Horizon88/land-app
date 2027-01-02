import sys
from pathlib import Path
from unittest.mock import patch
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_r174 import check, data, validate


def test_publication():
    check()


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("line", "road", 1000.001),
        ("line", "gain", 79.999),
        ("line", "length", 299.99),
        ("crb", "votes", 11),
        ("crb", "median", 149.99),
        ("crb", "p25", 134.99),
        ("snow", "strict", True),
        ("snow", "live", "fail"),
        ("line", "cross", 8.01),
    ],
)
def test_ineligible_snow_only_miss(section, key, value):
    x = data("r174")["rows"][0]
    x[section][key] = value
    with pytest.raises(AssertionError):
        validate(x)
