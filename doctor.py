"""Check a local installation or a loopback deployment using only synthetic inputs."""

import argparse
import json
import sys

import httpx

from assurance import PROFILES_ORDER
from engine import RELEASE
from readiness import BRIEFS, checks, is_pdf, valid_replay
from showcase import demo_case

HEADERS = {"X-Local-Review": "1"}


def _successful(response):
    # The runtime uses HTTPX; newer Starlette TestClient uses HTTPX2 and
    # its HTTPStatusError is a different class. A non-2xx response is a
    # failed probe regardless of the client, including redirects.
    if not 200 <= response.status_code < 300:
        raise ValueError("Unsuccessful HTTP probe")
    return response


def online(client, pdf=False, require_ai_off=False):
    def live():
        return _successful(client.get("/health/live")).json() == dict(status="live", release=RELEASE)

    def ready():
        reply = _successful(client.get("/health/ready")).json()
        return (
            reply["status"] == "ready"
            and reply["release"] == RELEASE
            and all(reply["checks"][k] is True for k in ("workspace", "samples", "briefs", "replay"))
        )

    def replay(p):
        reply = _successful(client.post("/analyze", json=demo_case(p), headers=HEADERS)).json()
        return reply["profile"] == p and valid_replay(reply)

    def export(lang, kind):
        payload = dict(case=demo_case("sentinel"), options=dict(language=lang, masked=True))
        reply = _successful(client.post("/reports/" + kind, json=payload, headers=HEADERS))
        if reply.headers.get("X-Report-AI") != "off":
            return False
        if kind == "pdf":
            return is_pdf(reply.content)
        return f'<html lang="{lang}">' in reply.text and "DEMO-01" not in reply.text

    probes = {
        "live": live,
        "ready": ready,
        "local_guard": lambda: client.post("/analyze", json={}).status_code == 403,
        "demo": lambda: 'id="exercise"' in _successful(client.get("/demo")).text,
    }
    if require_ai_off:
        probes["ai_off"] = lambda: _successful(client.get("/examples")).json()["ai"] is False
    for profile in PROFILES_ORDER:
        probes["replay/" + profile] = lambda p=profile: replay(p)
    for language in BRIEFS:
        probes["brief/" + language] = lambda lang=language: is_pdf(
            _successful(client.get(f"/briefs/{lang}.pdf")).content
        )
        probes["html/" + language] = lambda lang=language: export(lang, "html")
        if pdf:
            probes["pdf/" + language] = lambda lang=language: export(lang, "pdf")
    results = {}
    for name, check in probes.items():
        try:
            results[name] = bool(check())
        except (httpx.HTTPError, ValueError, KeyError, IndexError, AttributeError, TypeError):
            results[name] = False
        if name == "live" and not results[name]:
            # Do not send any further probes to an unknown process on this port.
            break
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, help="Probe a running instance on 127.0.0.1")
    parser.add_argument("--pdf", action="store_true", help="Also render two synthetic PDFs")
    parser.add_argument(
        "--require-ai-off", action="store_true", help="Check the default no-model configuration"
    )
    parser.add_argument("--json", action="store_true", help="Machine-readable results")
    args = parser.parse_args(argv)
    if args.port is None:
        if args.pdf or args.require_ai_off:
            parser.error("--pdf and --require-ai-off need --port")
        results = checks()
    else:
        if not 1 <= args.port <= 65535:
            parser.error("invalid port")
        with httpx.Client(
            base_url=f"http://127.0.0.1:{args.port}",
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(45, connect=3),
        ) as client:
            results = online(client, args.pdf, args.require_ai_off)
    ok = all(results.values())
    if args.json:
        print(json.dumps(dict(release=RELEASE, ok=ok, checks=results)))
    else:
        for name, value in results.items():
            print("PASS" if value else "FAIL", name)
        print(f"MissedSignal v{RELEASE} | {sum(results.values())}/{len(results)} passed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
