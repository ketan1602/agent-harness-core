"""Request handlers. Each returns (status, body)."""

ITEMS = {"1": {"id": "1", "name": "widget"}, "2": {"id": "2", "name": "gadget"}}


def get_item(item_id):
    item = ITEMS.get(item_id)
    if item is None:
        return 404, {"error": "not found"}
    return 200, item


def legacy_handler(request):
    return 200, {"legacy": True}


def route(method, path):
    if method == "GET" and path.startswith("/items/"):
        return get_item(path.rsplit("/", 1)[1])
    return 404, {"error": "no route"}
