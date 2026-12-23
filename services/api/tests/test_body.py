"""JavaScript-style truthiness, used by PUT /users/profile like Express's `if (req.body.id)`."""

import pytest

from app.body import is_truthy


@pytest.mark.parametrize("value", [None, False, 0, 0.0, "", float("nan")])
def test_falsy_values_like_javascript(value):
    assert not is_truthy(value)


@pytest.mark.parametrize("value", [True, 1, -1, "0", "x", [], {}, [0]])
def test_truthy_values_like_javascript(value):
    assert is_truthy(value)
