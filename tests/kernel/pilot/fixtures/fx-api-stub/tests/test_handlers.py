from apistub.handlers import route


def test_known_item():
    assert route("GET", "/items/1") == (200, {"id": "1", "name": "widget"})


def test_unknown_item_is_404():
    assert route("GET", "/items/99")[0] == 404


def test_unknown_route():
    assert route("POST", "/nope")[0] == 404
