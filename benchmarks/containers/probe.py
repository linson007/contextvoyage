"""Observe the request's callables, including synchronous dependencies run in the thread pool."""

import threading

from fastapi.testclient import TestClient
from tutorial005 import app

(route,) = [route for route in app.routes if route.path == "/items/"]
calls = []


def profile(frame, event, arg):
    if event == "call" and frame.f_globals.get("__name__") == "tutorial005":
        calls.append(frame.f_code)


threading.setprofile(profile)
try:
    with TestClient(app) as client:
        response = client.get("/items/", params={"q": "container-check"})
        if response.status_code != 200 or response.json() != {"q_or_cookie": "container-check"}:
            raise ValueError("Unexpected response")
finally:
    threading.setprofile(None)

node = route.dependant
chain = [node.call]
while node.dependencies:
    (node,) = node.dependencies
    chain.append(node.call)
if calls != [fn.__code__ for fn in reversed(chain)]:
    raise ValueError("Request did not execute the declared dependency chain")
for caller, provider in zip(chain, chain[1:]):
    print("DV", caller.__name__, provider.__name__, sep="\t")
