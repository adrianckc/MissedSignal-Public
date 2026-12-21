"""Stateless monthly review routes. Only fixed action counts can reach the optional local model."""

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from reporting import Options
from rule_checks import ERRORS
from rulebook import parse
from trend_demo import demo_history
from trend_evidence import History, Review, review_error
from trend_labels import catalog
from trend_report import monthly_report
from trends import evaluate


class Export(Review):
    options: Options = Options()


def checked(fn, *args):
    try:
        return fn(*args)
    except ERRORS as exc:
        raise HTTPException(422, review_error(exc)) from None


async def read_body(request: Request):
    # Preserve the raw JSON until duplicate evidence and attestation keys have been checked.
    return await request.body()


def parse_body(raw: bytes = Depends(read_body)):
    return checked(parse, checked(raw.decode, "utf-8-sig"))


def trends_router(download, answer):
    router = APIRouter(prefix="/trends")

    @router.get("/demo")
    def demo():
        return demo_history()

    @router.get("/schema")
    def schema():
        return History.model_json_schema()

    @router.get("/catalog")
    def labels():
        return catalog()

    @router.post("/open")
    def open_history(payload=Depends(parse_body)):
        history = checked(History.model_validate, payload)
        checked(evaluate, Review(history=history))
        return history

    @router.post("/review")
    def review(payload=Depends(parse_body)):
        return checked(evaluate, checked(Review.model_validate, payload))

    @router.post("/report/{kind}")
    def report(kind: Literal["html", "pdf"], payload=Depends(parse_body)):
        data = checked(Export.model_validate, payload)
        options = data.options
        if not options.masked:
            raise HTTPException(422, "Monthly reports only support masked output")
        if options.local_ai and options.audience == "technical":
            raise HTTPException(422, "AI priority belongs to the executive summary")
        if "zone" in data.model_fields_set and data.zone != options.zone:
            raise HTTPException(422, "Use the same time zone for the review and report")
        result = checked(evaluate, data.model_copy(update={"zone": options.zone}))
        status, selected = "off", None
        if options.local_ai:
            keys = result["actions"]
            status = "no-selection"
            if keys:
                try:
                    choice = answer(
                        "Choose one existing SOC review action key. Return only the exact key. "
                        "These counts group monthly checks for an offline exercise. "
                        + json.dumps(keys, sort_keys=True)
                    ).strip()
                    if choice in keys:
                        status, selected = "included", choice
                except HTTPException as exc:
                    if exc.status_code not in (409, 502):
                        raise
                    status = "unavailable"
        doc = monthly_report(result, options, selected)
        return download(kind, doc, options, status, prefix="MissedSignal-trends-" + result["month"])

    return router
