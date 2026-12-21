"""Local CLI and read-only analysis API."""
import argparse
from collections import Counter
import json
import os
import csv
import hashlib
from pathlib import Path
from typing import Literal


import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

from engine import NAME, PORT, RELEASE, Case, analyze
from stage_exchange import install_stage
from readiness import BRIEFS, checks
from showcase import demo_html
from benchmark import Trial, evaluate, inspect_case
from corpus import load, scenarios
from reporting import Options, html_report, pdf_report
from assurance import assess, Portfolio, CATALOG, PROFILES_ORDER
from coverage_demo import demo_plan
from coverage_report import coverage_html, navigator_layer, ACTIONS
from rules_api import rules_router
from trends_api import trends_router

ROOT = Path(__file__).parent
app = FastAPI(title=NAME, version=RELEASE, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
LIMIT = 4_000_000


@app.middleware("http")
async def guard(request: Request, call_next):
    resp = None
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if request.headers.get("X-Local-Review") != "1" or request.headers.get("origin") not in (
                None, "http://" + request.headers.get("host", "")):
            resp = JSONResponse({"detail": "Local requests only"}, 403)
        elif not length.isascii() or not length.isdigit() or len(length) > 10 or int(length) > LIMIT:
            resp = JSONResponse({"detail": "Use a case under 4 MB"}, 413)
    if resp is None:
        resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; object-src 'none'; "
                                               "frame-ancestors 'none'; base-uri 'none'")
    return resp


@app.get("/")
def home():
    return FileResponse(ROOT / "static/index.html")


@app.get("/health/live")
def live():
    return {"status": "live", "release": RELEASE}


@app.get("/health/ready")
def ready():
    results = checks(ROOT)
    ok = all(results.values())
    return JSONResponse({"status": "ready" if ok else "unavailable", "release": RELEASE,
                         "checks": results}, status_code=200 if ok else 503)


@app.get("/demo")
def interview_demo():
    return Response(demo_html(), media_type="text/html")


@app.get("/briefs/{language}.pdf")
def brief(language: str):
    if language not in BRIEFS:
        raise HTTPException(404, "Unknown interview language")
    path = ROOT / BRIEFS[language]
    if not path.is_file():
        raise HTTPException(503, "Interview brief unavailable")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@app.get("/examples")
def examples():
    return {"name": NAME, "ai": bool(os.getenv("SOC_LOCAL_MODEL")),
            "cases": {f.stem: json.loads(f.read_text(encoding="utf8"))
                      for f in sorted((ROOT / "examples").glob("*.json"))}}


@app.get("/schema")
def schema():
    return Case.model_json_schema()


@app.get("/benchmark/case/{profile}/{key}")
@app.post("/benchmark/case/{profile}/{key}")
def benchmark_case(profile: str, key: str, trial: Trial | None = None):
    try:
        return inspect_case(profile, key, trial)
    except KeyError:
        raise HTTPException(404, "Unknown synthetic scenario or profile") from None


@app.post("/benchmark/compare")
def compare_trial(trial: Trial):
    return evaluate(list(scenarios()), trial.pair(), load("gates.json"))


def review(case):
    try:
        report = analyze(case)
        canonical = json.dumps(case, sort_keys=True, separators=(",", ":"), allow_nan=False)
        report["input_sha256"] = hashlib.sha256(canonical.encode()).hexdigest()
        return report
    except ValidationError as exc:
        item = exc.errors(include_input=False)[0]
        raise HTTPException(422, ".".join(map(str, item["loc"])) + " " + item["msg"]) from None
    except (ValueError, TypeError, KeyError, OverflowError, OSError, csv.Error, RecursionError) as exc:
        raise HTTPException(422, str(exc)[:180]) from None


@app.post("/analyze")
def run(case: dict):
    return review(case)


@app.get("/coverage/catalog")
def catalog():
    return dict(CATALOG,profiles=PROFILES_ORDER,actions={k:v[0] for k,v in ACTIONS.items()})


@app.get("/coverage/demo")
def coverage_demo():
    return demo_plan()


@app.get("/coverage/schema")
def portfolio_schema():
    return Portfolio.model_json_schema()


@app.post("/coverage/check")
def coverage_check(portfolio: Portfolio):
    try:
        return dict(assess(portfolio),synthetic=portfolio.model_dump()==demo_plan())
    except ValueError as exc:
        raise HTTPException(422,str(exc)[:160]) from None


@app.post("/coverage/layer")
def coverage_layer(portfolio: Portfolio, language: Literal["en","zh-HK"]="en", profile: str | None=None):
    result = coverage_check(portfolio)
    if profile is not None and profile not in result["profiles"]:
        raise HTTPException(422,"Select a profile in this portfolio")
    name = f"MissedSignal-layer-{profile or 'all'}-{language}.json"
    return JSONResponse(navigator_layer(result,language,profile),
                        headers={"Content-Disposition":f'attachment; filename="{name}"',
                                 "X-Content-Type-Options":"nosniff"})


@app.post("/coverage/report/{kind}")
def export_coverage(kind: str, portfolio: Portfolio, options: Options):
    if kind not in ("html","pdf"):
        raise HTTPException(404,"Choose HTML or PDF")
    if not options.masked:
        raise HTTPException(422,"Coverage reports only support masked output")
    if options.local_ai and options.audience=="technical":
        raise HTTPException(422,"AI priority belongs to the executive summary")
    result = coverage_check(portfolio)
    priority, selected = "off", None
    if options.local_ai:
        counts = Counter(result["cells"][i]["actions"][0] for i in result["queue"])
        priority = "no-selection"
        if counts:
            try:
                key = local_answer("Choose one existing SOC review action key. Return only the exact key. "
                                   "These numbers count primary checks needed in an offline exercise. "
                                   +json.dumps(counts,sort_keys=True)).strip()
                if key in counts:
                    priority, selected = "included", key
            except HTTPException as exc:
                if exc.status_code not in (409,502):
                    raise
                priority = "unavailable"
    document = coverage_html(result,options,selected,synthetic=result["synthetic"])
    return download(kind,document,options,priority,prefix="MissedSignal-coverage")


@app.post("/reports/{kind}")
def export_report(kind: str, case: dict, options: Options):
    if kind not in ("html","pdf"):
        raise HTTPException(404, "Choose HTML or PDF")
    report = review(case)
    selected = None
    priority = "off"
    if options.local_ai:
        if options.audience == "technical":
            raise HTTPException(422, "AI priority belongs to the executive summary")
        try:
            answer = model_response(case, True, report=report)[0].strip()
            keys = {f["level"]+"/"+f["code"] for r in report["diagnostics"]["rules"]
                    for f in r["findings"]}
            if answer in keys:
                selected, priority = answer, "included"
            else:
                priority = "no-selection"
        except HTTPException as exc:
            if exc.status_code not in (409,502):
                raise
            priority = "unavailable"
    try:
        document = html_report(report, options, selected)
    except (ValueError,OverflowError):
        raise HTTPException(422, "Check report timestamps") from None
    return download(kind,document,options,priority)


def download(kind,document,options,priority,prefix="MissedSignal"):
    name = f"{prefix}-{options.language}-{options.audience}-{'masked' if options.masked else 'internal'}.{kind}"
    headers = {"Content-Disposition":f'attachment; filename="{name}"',
               "X-Content-Type-Options":"nosniff", "X-Report-AI":priority}
    if kind == "html":
        return Response(document,media_type="text/html",headers=headers)
    try:
        data = pdf_report(document)
    except Exception:
        raise HTTPException(503, "PDF renderer unavailable. Check Playwright and Edge or Chromium. "
                            "You can print the HTML to PDF instead.") from None
    return Response(data,media_type="application/pdf",headers=headers)


@app.post("/explain")
def explain(case: dict):
    return {"note": model_response(case, False)[0]}


@app.post("/summary")
def summarize(case: dict):
    """Render findings from verified codes only. Never display arbitrary generated claims."""
    answer, group = model_response(case, True)
    items = [f for r in group["rules"] for f in r["findings"]]
    counts = Counter(f["level"] + "/" + f["code"] for f in items)
    choices = {f["level"] + "/" + f["code"]: f["check"] for f in items}
    trials = Counter(r["validation"]["verdict"] for r in group["rules"])
    facts = ", ".join(f"{key} × {n}" for key,n in sorted(counts.items())) or "no flags"
    simulations = ", ".join(f"{key} × {n}" for key,n in sorted(trials.items()))
    note = (f"{len(group['rules'])} rule(s) reviewed. Findings: {facts}. "
            f"Shared candidates: {len(group['shared'])}. Replay: {simulations}.")
    key = answer.strip()
    if key in choices:
        note += f" Suggested check ({key}): {choices[key]}"
    return {"note": note, "selected": key in choices}


def model_response(case, select, *, report=None):
    if not os.getenv("SOC_LOCAL_MODEL"):
        raise HTTPException(409, "Local AI disabled")
    if report is None:
        report = review(case)
    codes = [item["result"] for item in report.get("runs", report.get("claims", []))]
    group = report["diagnostics"]
    # Only fixed vocabulary and counts cross the local AI boundary.
    summary = json.dumps({"tool": NAME, "primary_metrics": report["metrics"],
                          "primary_outcomes": Counter(codes),
                          "all_rules_findings": Counter(f["level"] + "/" + f["code"]
                                for r in group["rules"] for f in r["findings"]),
                          "simulations": Counter(r["validation"]["verdict"] for r in group["rules"]),
                          "shared_patterns": len(group["shared"])})
    task = ("Choose one key from all_rules_findings that a SOC reviewer should check first. "
            "Return only the exact key (including level and slash), no quotes or explanation. "
            "If no keys exist return NONE. " if select else
            "Suggest two verification questions only. No claims or conclusions. ")
    prompt = task + "Use only these aggregate observations. Simulations are offline only. " + summary
    return local_answer(prompt), group


def local_answer(prompt):
    model = os.getenv("SOC_LOCAL_MODEL")
    if not model:
        raise HTTPException(409, "Local AI disabled")
    try:
        port = int(os.getenv("SOC_LOCAL_PORT", "11434"))
        if not 1 <= port <= 65535:
            raise ValueError
        with httpx.Client(trust_env=False, timeout=90, follow_redirects=False) as client:
            response = client.post(f"http://127.0.0.1:{port}/v1/chat/completions",
                                   json={"model": model, "stream": False,
                                         "messages": [{"role": "user", "content": prompt}]})
            answer = response.raise_for_status().json()["choices"][0]["message"]["content"]
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError
            return answer[:4000]
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
        raise HTTPException(502, "Check the local model and port. Analysis is unchanged.") from None


app.include_router(rules_router(download, lambda prompt: local_answer(prompt)))
app.include_router(trends_router(download, lambda prompt: local_answer(prompt)))
install_stage(app, NAME, analyze)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=NAME)
    parser.add_argument("case", nargs="?", type=Path)
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    if args.case:
        try:
            print(json.dumps(review(json.loads(args.case.read_text(encoding="utf-8-sig"))), indent=2))
        except (HTTPException, OSError, ValueError) as exc:
            parser.error(str(exc))
    else:
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False,
                    proxy_headers=False, server_header=False)
