---
title: "SOCKS5 vs HTTP proxy: what each does in the browser"
description: "SOCKS5 vs HTTP proxy in the browser: how each authenticates and what the proxy is sent. Both are given to the patched Firefox engine in the same command; SOCKS credentials travel in the SOCKS handshake, HTTP ones in a Proxy-Authorization header."
parent: "Network, Proxy and WebRTC"
grand_parent: "Guides"
nav_order: 10
---


# SOCKS5 vs HTTP proxy: what each does in the browser

**The practical difference between a SOCKS5 and an HTTP proxy in the browser is how
each authenticates and what the proxy is sent, not speed.** With a `socks5://` URL the
patched Firefox engine opens the connection and speaks the authentication in the SOCKS
handshake. With an `http://` URL the engine opens a tunnel with `CONNECT` and sends the
credentials in a `Proxy-Authorization` header. In both cases the browser resolves the
names itself, with DNS-over-HTTPS through the proxy.

Most comparisons of these two proxy types argue about speed or overhead. That is
the least interesting difference and almost never the one that decides whether your
automation works. The difference that matters is the protocol on the wire: SOCKS
authenticates inside its own handshake, before any HTTP is spoken, and an HTTP proxy
authenticates with an HTTP header.

This page is about that difference. It is written for Playwright, it uses a real API,
and the behaviour described is what the shipped build actually does when you hand it
each kind of proxy URL.

## SOCKS5 vs HTTP proxy at a glance

Every row below is a property of the proxy type the URL scheme selects, not a tuning
option you set separately. The scheme is the only switch.

| Property | SOCKS proxy (`socks5://`, `socks4://`, `socks://`) | HTTP/HTTPS proxy (`http://`, `https://`) |
|---|---|---|
| Where auth happens | Connection layer, inside the SOCKS handshake | HTTP Basic auth, a `Proxy-Authorization` header |
| Who holds the credentials | The patched browser engine | The patched browser engine |
| How the engine is given the proxy | One command, `Browser.setBrowserProxy`, with host, port, credentials and the measured exit; no `network.proxy.*` routing or authentication preference is written | The same command |
| DNS resolution | The browser resolves the name itself, by DNS-over-HTTPS through the proxy (`network.proxy.socks_remote_dns` is not declared) | The same |
| What the proxy is sent for a site | A SOCKS5 connect to the address the browser resolved, or to the name of the site where the proxy accepts only names or its exit has not been measured; SOCKS4 always gets the IPv4 address | A `CONNECT` to the address or to the name, by the same rule |
| Needed a source patch | Yes, to speak authenticated SOCKS5 | No SOCKS handshake is involved: the credentials are an HTTP header |
| UDP (WebRTC, HTTP/3) | SOCKS5 can relay it (UDP ASSOCIATE); SOCKS4 cannot | Not carried: CONNECT is TCP only |

## The one distinction that actually changes behaviour

Both proxy types move your traffic through an exit. The question that separates them
is: **who speaks the authentication handshake, and over which protocol?**

- A **SOCKS proxy** (`socks5://`, `socks4://`, `socks://`) authenticates at the
  connection layer, before any HTTP is spoken. The username and password are part of
  the SOCKS handshake itself.
- An **HTTP/HTTPS proxy** (`http://`, `https://`) authenticates with HTTP Basic auth, a
  [`Proxy-Authorization`](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Proxy-Authorization)
  header the client sends after it opens the connection.

Those are different mechanisms living at different layers, and the engine speaks both.
The scheme in the URL is the switch. Nothing else you configure changes which one runs.

## What the wrapper does with each scheme

When you pass a proxy, the wrapper reads the URL scheme and gives the proxy to the
patched engine with one command, whatever the scheme is. No `network.proxy.*`
preference of routing or of authentication is written for it.

For a `socks5://`, `socks4://` or `socks://` URL, the command carries the host, the
port and the credentials, and the engine speaks the credentials as part of the SOCKS
handshake. No name reaches the local resolver (the browser resolves it with
DNS-over-HTTPS through the proxy, and `network.proxy.socks_remote_dns` is not declared).

For an `http://` or `https://` URL, the command carries the same fields, and the engine
sends the credentials to the proxy as HTTP Basic auth in a `Proxy-Authorization`
header. Names resolve the same way.

So the two schemes differ in wire protocol, not in which piece of software holds the
credentials: in both cases it is the browser you are trying to make look real.

## Why SOCKS5 authentication needed a source patch

SOCKS5 authentication needed a source patch because stock Firefox only speaks SOCKS5
**without** credentials: given a SOCKS5 proxy that requires a username and password, an
unmodified engine never performs the authenticated handshake, so any exit that demands
auth refuses the connection. Most commercial residential and mobile exits demand auth,
so on a stock engine, authenticated SOCKS5, which is the common case, simply did not
work.

This build carries a C++ patch to the proxy service so the engine reads a SOCKS
username and password and includes them in the SOCKS5 handshake. Without the patch
there would be nothing on the engine side to authenticate with. With the patch, an
authenticated `socks5://user:pass@exit:1080` is a first-class citizen, handled the
same way an unauthenticated one is.

HTTP proxies never needed this, because the credentials of an HTTP proxy are a header,
not a handshake. For the SOCKS side specifically, see
[SOCKS5 proxy authentication in Playwright](playwright-socks5-proxy-authentication.md),
which covers the URL format and the failure you get when auth is silently dropped.

## Using each one, and confirming which path ran

The API is the same for both; only the scheme changes. The `browser` object is a real
Playwright `Browser`, so every method you already use works unchanged.

SOCKS5, authenticated:

```python
from invisible_playwright import InvisiblePlaywright

proxy = {"server": "socks5://gate.example.com:1080", "username": "u", "password": "p"}

with InvisiblePlaywright(seed=42, proxy=proxy) as browser:
    page = browser.new_page()
    page.goto("https://example.com")
    # No name reached the local resolver: the browser resolved example.com
    # with DNS-over-HTTPS through the proxy.
```

HTTP, authenticated:

```python
from invisible_playwright import InvisiblePlaywright

proxy = {"server": "http://gate.example.com:8080", "username": "u", "password": "p"}

with InvisiblePlaywright(seed=42, proxy=proxy) as browser:
    page = browser.new_page()
    page.goto("https://example.com")
    # The engine sent the credentials in a Proxy-Authorization header
    # and opened a CONNECT tunnel; the browser resolved example.com with
    # DNS-over-HTTPS through the proxy.
```

Do not assume the proxy took effect. Confirm the exit address from inside the browser,
because a test that passes on localhost has measured the path you do not use:

```python
with InvisiblePlaywright(seed=42, proxy=proxy) as browser:
    page = browser.new_page()
    # any endpoint that echoes the caller's IP; replace with your own
    page.goto("https://example.com/ip")
    print(page.inner_text("body"))
```

A quick measurement worth doing once, so the abstract distinction becomes concrete:
drive the same exit through both a `socks5://` URL and an `http://` URL from the same
credentials, and read the exit IP inside the page each time. The address is identical,
as it must be, because it is the same exit. What differs is not visible in that
number: with SOCKS the credentials went in the SOCKS handshake, and with HTTP in a
`Proxy-Authorization` header. The exit IP being equal is the point. It tells you both
reach the same place; which protocol authenticated is a property of your setup, not of
the exit.

## UDP: SOCKS5 can relay it, an HTTP proxy cannot

SOCKS5 is not TCP only. [RFC 1928](https://www.rfc-editor.org/rfc/rfc1928) defines a second
command next to CONNECT, **UDP ASSOCIATE**: the client asks the proxy for a UDP relay,
sends its datagrams to that relay inside a small SOCKS header, and the proxy forwards
them. SOCKS4 has no such command, and an HTTP or HTTPS proxy only opens TCP tunnels with
CONNECT, so it carries no UDP at all.

Two facts about practice matter here. Most residential exits do not implement UDP
ASSOCIATE, or relay UDP from an address different from their TCP exit. And a stock
browser does not ask the proxy to relay WebRTC's UDP even when the proxy could: its proxy
setting covers TCP traffic, and the ICE stack sends UDP from the machine's own interface.
That is why a proxy alone does not stop the WebRTC leak in a stock browser, whatever the
proxy supports.

This library measures before it relies on UDP. Before launch, and before a context that
brings its own SOCKS5 proxy, it opens a UDP ASSOCIATE, sends a STUN Binding request
through the relay, and compares the address the STUN server saw with the proxy's TCP
exit, for every address family the exit has. The measurement fits in about three seconds
and runs in parallel with the measurement of the exit. Only if a reply comes back and the
addresses are equal does the browser send WebRTC's UDP through the relay; the server-reflexive candidate is then the proxy's
exit, produced by a real STUN reply.

Anything else (ASSOCIATE refused, no reply, a different address, an IPv6 exit whose
relay carries only IPv4, a proxy that is not SOCKS5) makes the browser treat the proxy as a router that drops UDP: no
datagram leaves the machine, neither through the proxy nor directly, there is no
server-reflexive candidate, and the host candidates stay `.local` names. Gathering ends
with one `icecandidateerror` (701) for the STUN request after about eleven seconds. There is
never a fallback to a direct datagram, and no option forces UDP on, declares a public IP
or edits a candidate. Each context uses its own proxy for WebRTC, so a context with its
own SOCKS5 proxy gets its own server-reflexive candidate.

HTTP/3 follows the same road: over the relay when the proxy carries coherent UDP,
otherwise the browser falls back to HTTP/2. The only knob is which STUN servers the
measurement uses (IP literals, `"ip:port"` for IPv4 and `"[ipv6]:port"` for IPv6, used by the Python process to measure the exit and by the engine to observe its IPv6 address; the core ships its
own defaults):

```python
from invisible_playwright import InvisiblePlaywright

proxy = {"server": "socks5://gate.example.com:1080", "username": "u", "password": "p"}

# 192.0.2.10 is a placeholder: put a STUN server you can reach, or leave
# udp_stun_servers out to use the defaults. An unreachable one means no UDP.
with InvisiblePlaywright(seed=42, proxy=proxy, udp_stun_servers=["192.0.2.10:3478"]) as browser:
    page = browser.new_page()
```

For what a page then sees, and how to check it, see
[how to check if a proxy leaks your real IP](how-to-check-proxy-ip-leak.md).

## Plain http:// pages behind an HTTP or an HTTPS proxy

Behind an HTTP or an HTTPS proxy an `https://` page always goes through a tunnel: the
browser resolves the name itself, and the proxy receives a `CONNECT` to port 443. What
that `CONNECT` names depends on the exit: the address the browser resolved where the
proxy accepts addresses, the name of the site (`CONNECT host:443`) where the proxy
accepts only names or its exit has not been measured.

An `http://` page goes through a tunnel only where the measure of the exit found that
the proxy accepts a `CONNECT` to port 80 (the same rule names the address or the name,
`CONNECT host:80`). Where the proxy refused that `CONNECT`, or the exit has not been
measured, the request goes to the proxy in absolute form (`GET http://host/path`), as a
retail Firefox sends it.

That matters when the proxy limits the ports a tunnel may reach. Many proxies accept
`CONNECT` to port 443 only and answer anything else with `403 Forbidden`. The launch
measures that, so a page at `http://` (port 80) behind such a proxy is sent in absolute
form and loads. `https://` pages on the same proxy load as before, because they ask for
port 443.

## Which one to choose

For browser automation that has to look like a real user, prefer **SOCKS5** when the
exit offers it. Two reasons, both structural rather than about speed:

- The connection and its authentication are handled by the engine you spent effort
  making realistic, in one place, at the layer below HTTP. No credential travels as an
  HTTP header.
- Remote DNS is forced on, so hostnames resolve at the exit. A local resolution is a
  classic story mismatch: the browser claims to be somewhere the DNS lookup says it is
  not. See [when the timezone does not match the proxy](timezone-proxy-mismatch.md) for
  the general shape of that failure and everything else that has to agree.

Reach for an **HTTP/HTTPS proxy** when that is all the exit gives you, or when a piece
of tooling around you already speaks HTTP proxying. It works, it authenticates, and for
most sites it is indistinguishable at the destination. Just know that the wire protocol
is different: a `CONNECT` tunnel and a `Proxy-Authorization` header, not a SOCKS
handshake, and no UDP.

Whichever you pick, the exit reputation and the WebRTC surface matter more than the
scheme. A [WebRTC path that leaks or comes back empty through a proxy](webrtc-leak-proxy.md)
will undo a perfectly authenticated tunnel, and it fails in both directions.

## Conclusion

SOCKS5 versus HTTP is not a speed contest. It is a question of how the proxy is
authenticated and what it can carry. In this build both kinds of URL are given to the
patched engine in the same command, credentials included, and the browser resolves the
names itself with DNS-over-HTTPS through the proxy; the engine speaks authenticated
SOCKS5 because it was patched to. Pick SOCKS when you can, confirm the exit from inside
the browser rather than assuming it, and remember that the scheme decides the wire
protocol.

## Short answers to the questions that lead here

**Is SOCKS5 more anonymous than an HTTP proxy?** Not inherently. Both send your
traffic through an exit. The practical difference here is the wire protocol: SOCKS
credentials go in the SOCKS handshake, HTTP proxy credentials in a header. The engine
does both, and the names resolve the same way behind either.

**Does authenticated SOCKS5 work in Firefox?** In stock Firefox, no: it supports
SOCKS5 only without credentials. This build carries a source patch so the engine reads
a SOCKS username and password and includes them in the handshake.

**Why does my SOCKS5 proxy with a password fail in a normal browser?** Because
unmodified Firefox performs the SOCKS5 handshake without credentials, so any exit that
requires auth refuses the connection.

**Will the two schemes give me a different exit IP?** No. Through the same exit the IP
is the same. What differs is the protocol that authenticated, not the address the site
sees.

**Do I need to set anything besides the URL to switch between them?** No. The scheme in
the proxy URL is the only switch.

**Does an HTTP proxy leak DNS?** Not through this package: behind an HTTP or HTTPS proxy,
as behind a SOCKS one, the browser resolves each name with DNS-over-HTTPS through the
proxy. Confirm your real exit and resolver from inside the browser rather than trusting
the scheme alone.

## Sources

- This project's proxy command, which gives a proxy of any URL scheme to the patched
  engine, read from its own implementation.
- The engine's SOCKS proxy handling, patched so an authenticated SOCKS5 handshake is
  performed with a username and password, described in this project's patch notes.
- Firefox's own proxy preferences (`network.proxy.type`, `network.proxy.socks_remote_dns`),
  which are standard `about:config` settings.
- The SOCKS protocol itself: SOCKS version 5 is defined in
  [RFC 1928](https://www.rfc-editor.org/rfc/rfc1928), and its username/password
  authentication method, the one the patch performs, is defined separately in
  [RFC 1929](https://www.rfc-editor.org/rfc/rfc1929).
- The HTTP side's `Proxy-Authorization` header and the Basic authentication scheme it
  carries are documented on
  [MDN's Proxy-Authorization reference](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Proxy-Authorization).

**See also:** [SOCKS5 proxy authentication in Playwright](playwright-socks5-proxy-authentication.md),
[rotating proxies across runs](how-to-rotate-proxies-playwright.md), and
[a different proxy per browser context](playwright-proxy-per-context.md).

---

*Written while maintaining [invisible_playwright](https://github.com/oss-invisible/playwright),
a Firefox patched at the C++ level driven by stock Playwright. The SOCKS5
authentication described here exists because the stock engine did not do it.*
