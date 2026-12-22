"""`Request.sizes()` answers what the wire carried, not four zeros.

Juggler's `Network.requestFinished` carries the sizes the engine measured:
`transferSize` and `encodedBodySize` are typed as numbers in its protocol.
The stub answered zeros for all four fields, which a caller adding up a
bandwidth or a cost budget cannot tell from an empty exchange - a plausible
value instead of an answer, the failure mode `wrapper-01` forbids.

Firefox does not measure header bytes, so Playwright's server computes them:
the request line is 4 bytes of separators plus the method, the URL pathname
and 8 for the HTTP version; every header is `len(name) + len(value) + 4`; the
response line adds 8 for the version, 3 for the code, the status text and a
closing 2. The same arithmetic stands here (upstream `network.ts`).

The answer has the four fields of `RequestSizes` and no `transferSize`:
Playwright's server computes it and its protocol validator drops it
(`validator.ts`, `RequestSizes`). It comes once the request has finished or
failed, and counts what went out, a route's overrides included.
"""
from __future__ import annotations

import base64
import threading

import pytest

from invisible_core.juggler import connection as juggler
from invisible_playwright._juggler.dispatcher import Deferred, may_answer_later
from invisible_playwright._juggler.server import RouteDispatcher

import test_a_closed_context_leaves_nothing_in_the_registry as _registry
import test_a_request_and_a_response_are_light as _light

#: the fixture of the other module, under its own name
browser = _registry.browser
page_of = _light.page_of
HEADERS = _light.HEADERS

pytestmark = pytest.mark.unit


def headers_bytes(headers) -> int:
    return sum(len(h["name"]) + len(h["value"]) + 4 for h in headers)


def request_line(method: str, path: str, headers) -> int:
    return 4 + len(method) + len(path) + 8 + headers_bytes(headers)


def status_line(status_text: str, headers) -> int:
    return 4 + 8 + 3 + len(status_text) + headers_bytes(headers) + 2


def held(page, n, response=HEADERS, post=None, **more):
    """A request and its response, not yet ended; `more` goes on the request's event."""
    conn = page.conn
    rid = "R%d" % n
    request = dict({"requestId": rid, "url": "https://example.com/%d" % n,
               "method": "POST" if post else "GET",
               "headers": HEADERS, "frameId": None, "navigationId": None,
               "resourceType": "Script"}, **more)
    if post:
        request["postData"] = post
    conn.dispatch_event("Network.requestWillBeSent", request, page.session)
    if response is not None:
        conn.dispatch_event("Network.responseReceived", {
            "requestId": rid, "status": 200, "statusText": "OK", "headers": response,
            "remoteIPAddress": "192.0.2.1", "remotePort": 443,
            "securityDetails": None}, page.session)
    return page._request_log[-1]


def end(page, request, finished=None):
    """`requestFinished` with the engine's measures, or `requestFailed` without them."""
    if finished is None:
        page.conn.dispatch_event("Network.requestFailed", {
            "requestId": request.request_id, "errorCode": "NS_ERROR_NET_RESET"}, page.session)
    else:
        page.conn.dispatch_event("Network.requestFinished", dict(
            {"requestId": request.request_id}, **finished), page.session)


def traffic(page, n, finished, post=None):
    """The light test's traffic, with the sizes Juggler sends on requestFinished."""
    request = held(page, n, post=post)
    end(page, request, finished)
    return request


def ask(browser, response):
    """`sizes()` as the client calls it: by a transport that can post a reply later. Returns the answer's event and box."""
    with may_answer_later():
        answer = browser.server.handle({"guid": response.guid, "method": "sizes", "params": {}})
    assert isinstance(answer, Deferred), "answered before the request ended: %r" % (answer,)
    answered, box = threading.Event(), {}

    def done(result, failure):
        box.update(result=result, failure=failure)
        answered.set()

    answer.begin(done)
    return answered, box


def test_a_finished_request_answers_the_sizes_the_engine_measured(browser):
    page = page_of(browser)[1]
    request = traffic(page, 1, {"protocolVersion": "h2", "transferSize": 1234,
                                "encodedBodySize": 987})
    assert request.response.op_sizes({}) == {
        "sizes": {"requestBodySize": 0,
                  "requestHeadersSize": request_line("GET", "/1", HEADERS),
                  "responseBodySize": 987,
                  "responseHeadersSize": status_line("OK", HEADERS)}}


@pytest.mark.parametrize("content_length, body", [("1250", 1250), ("+7", 0), (None, 0)])
def test_a_request_that_failed_after_its_response_counts_content_length(browser, content_length, body):
    """The engine measures nothing for it: as Playwright's `_onRequestFailed`,
    the body is Content-Length, and 0 without one that is plain digits."""
    page = page_of(browser)[1]
    headers = HEADERS + ([{"name": "Content-Length", "value": content_length}]
                         if content_length else [])
    request = held(page, 1, response=headers)
    end(page, request)
    assert request.response.op_sizes({}) == {
        "sizes": {"requestBodySize": 0,
                  "requestHeadersSize": request_line("GET", "/1", HEADERS),
                  "responseBodySize": body,
                  "responseHeadersSize": status_line("OK", headers)}}


def test_sizes_asked_before_the_end_answers_the_measure_that_comes_with_it(browser):
    page = page_of(browser)[1]
    request = held(page, 1, response=HEADERS + [{"name": "Content-Length", "value": "5"}])
    answered, box = ask(browser, request.response)
    assert not answered.is_set()
    end(page, request, {"encodedBodySize": 987})
    assert answered.wait(60), "no answer after requestFinished"
    assert box["failure"] is None
    assert box["result"]["sizes"]["responseBodySize"] == 987


def test_a_page_closed_before_the_end_ends_the_wait_with_its_error(browser):
    page = page_of(browser)[1]
    request = held(page, 1)
    answered, box = ask(browser, request.response)
    browser.server.handle({"guid": page.guid, "method": "close", "params": {}})
    assert answered.wait(60), "no answer after the page closed"
    assert box["result"] is None
    assert isinstance(box["failure"], juggler.TargetClosedError)


@pytest.mark.parametrize("named", [{}, {"Cookie": "a=1"}])
def test_what_a_route_overrides_is_what_the_request_counts(browser, named):
    """Method, URL, headers and body, as Playwright's `_applyOverrides`. `Host`
    and `Cookie` stay the request's when the route names none: the engine does
    not take them off."""
    page = page_of(browser)[1]
    request = held(page, 1, isIntercepted=False)
    sent = [{"name": "x-new", "value": "1"}]
    sent += [{"name": k, "value": v} for k, v in named.items()]
    RouteDispatcher(browser.server, request).op_continue({
        "url": "https://example.com/elsewhere", "method": "PUT", "headers": sent,
        "postData": base64.b64encode(b"x" * 41).decode()})
    end(page, request, {"encodedBodySize": 3})
    kept = [h for h in HEADERS if h["name"] in ("Host", "Cookie") and h["name"] not in named]
    assert request.op_raw_request_headers({}) == {"headers": sent + kept}
    sizes = request.response.op_sizes({})["sizes"]
    assert sizes["requestHeadersSize"] == request_line("PUT", "/elsewhere", sent + kept)
    assert sizes["requestBodySize"] == 41


def test_a_post_body_counts_by_its_decoded_bytes(browser):
    page = page_of(browser)[1]
    body = b"x" * 40
    request = traffic(page, 2, {"transferSize": 512, "encodedBodySize": 40,
                                "protocolVersion": "h2"},
                      post=base64.b64encode(body).decode())
    assert request.response.op_sizes({})["sizes"]["requestBodySize"] == 40


def test_the_response_headers_count_the_bytes_of_the_wire_one_entry_per_cookie(browser):
    """Juggler hands every `Set-Cookie` line over as one value joined by "\\n". The client gets one entry for each, and the size is that of the
    block the server wrote; the commas of `Date` split nothing."""
    wire = (b"HTTP/1.1 200 OK\r\n"
            b"Date: Tue, 22 Dec 2026 10:00:00 GMT\r\n"
            b"Set-Cookie: a=1; Path=/\r\n"
            b"Set-Cookie: b=2; Path=/\r\n"
            b"\r\n")
    date = {"name": "Date", "value": "Tue, 22 Dec 2026 10:00:00 GMT"}
    told = [date, {"name": "Set-Cookie", "value": "a=1; Path=/\nb=2; Path=/"}]
    page = page_of(browser)[1]
    request = held(page, 1, response=told)
    end(page, request, {"encodedBodySize": 0})
    assert request.response.op_raw_response_headers({}) == {"headers": [
        date, {"name": "Set-Cookie", "value": "a=1; Path=/"}, {"name": "Set-Cookie", "value": "b=2; Path=/"}]}
    assert request.response.op_sizes({})["sizes"]["responseHeadersSize"] == len(wire)
