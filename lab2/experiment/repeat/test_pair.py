from types import SimpleNamespace

import pytest

from experiment.repeat.case_id_task import matches_case_id
from experiment.repeat.owner_task import matches_owner

VALUES = [(1, None, True), (2, None, True), (1, 1, True), (2, 2, True),
          (1, 2, False), (2, 1, False), (10, 100, False), (100, 100, True)]


@pytest.mark.parametrize("actual,value,expected", VALUES)
def test_owner(actual, value, expected):
    case = SimpleNamespace(owner_id=actual, id=777)
    assert matches_owner(case, value) is expected
    assert vars(case) == {"owner_id": actual, "id": 777}


@pytest.mark.parametrize("actual,value,expected", VALUES)
def test_case_id(actual, value, expected):
    case = SimpleNamespace(id=actual, owner_id=777)
    assert matches_case_id(case, value) is expected
    assert vars(case) == {"id": actual, "owner_id": 777}
