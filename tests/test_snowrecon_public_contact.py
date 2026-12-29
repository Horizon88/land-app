import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from snowrecon_public_contact import public_contact, TOLERANCE, DISTANCES


def test_offset_and_duplicate_fee():
    p = sh.box(0, 0, 100, 100)
    fee = sh.box(103, 10, 110, 90)
    assert public_contact(p, fee, 0) == 0
    assert public_contact(p, fee, 5) > 80
    assert public_contact(p, fee) == public_contact(p, sh.STRtree([fee, fee]), 10)
    assert TOLERANCE == 10 and DISTANCES == [0, 5, 10, 20]
    assert public_contact(p, sh.STRtree([])) == 0
    assert public_contact(p, sh.box(100, 5, 110, 85), 0) == 80
    with pytest.raises(ValueError):
        public_contact(p, fee, -1)
