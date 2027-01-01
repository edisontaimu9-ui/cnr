import pytest

from cnr_api.auth import scope
from cnr_api.auth.keys import Caller


def test_the_owner_goes_in_front_of_the_id():
    assert scope.scoped_id(Caller("a", "admin", is_root=True), " x ") == "root:x"
    assert scope.scoped_id(Caller("a", "consumer", 7, owner_id="u1"), "x") == "u:u1:x"
    assert scope.scoped_id(Caller("a", "consumer", 7), "x") == "k:7:x"
    stored = {"session_id": "k:7:x"}
    assert scope.unscoped(Caller("a", "consumer", 7), stored, "session_id") == {"session_id": "x"}
    assert scope.unscoped(Caller("a", "consumer", 8), stored, "session_id") == stored


def test_no_caller_is_refused():
    with pytest.raises(scope.Refused):
        scope.scoped_id(None, "x")
