"""Stateless rule review API. Never write user input into the repository."""

import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field

from lifecycle import (
    Draft,
    Move,
    Selection,
    Package,
    evaluate,
    replay,
    draft,
    coverage_portfolio,
    transition,
    validation_message,
)
from reporting import Options
from rule_checks import ERRORS
from rule_report import change_report, priorities
from rulebook import DEMO, load_package, parse


class Trace(Selection):
    index: int = Field(strict=True, ge=0)


class Handoff(Selection):
    technique: str


class Export(Selection):
    options: Options = Options()


def rules_router(download, answer):
    router = APIRouter(prefix="/rules")

    def checked(fn, *args):
        try:
            return fn(*args)
        except ERRORS as exc:
            raise HTTPException(422, validation_message(exc)) from None

    def response(pack, result):
        return dict(package=pack.model_dump(mode="json"), result=result)

    @router.get("/demo")
    def demo():
        pack = checked(load_package, DEMO)
        return response(pack, checked(evaluate, Selection(package=pack)))

    @router.get("/schema")
    def schema():
        return Package.model_json_schema()

    @router.post("/open")
    def open_package(payload: dict):
        if not isinstance(payload.get("text"), str):
            raise HTTPException(422, "Supply a package as UTF-8 JSON text")
        package = checked(Package.model_validate, checked(parse, payload["text"]))
        return response(package, checked(evaluate, Selection(package=package)))

    @router.post("/review")
    def review(payload: dict):
        data = checked(Selection.model_validate, payload)
        return checked(evaluate, data)

    @router.post("/draft")
    def register(payload: dict):
        return response(*checked(draft, checked(Draft.model_validate, payload)))

    @router.post("/move")
    def decide(payload: dict):
        return response(*checked(transition, checked(Move.model_validate, payload)))

    @router.post("/replay")
    def inspect(payload: dict):
        data = checked(Trace.model_validate, payload)
        return checked(replay, data, data.index)

    @router.post("/portfolio")
    def handoff(payload: dict):
        data = checked(Handoff.model_validate, payload)
        return checked(coverage_portfolio, data, data.technique)

    @router.post("/report/{kind}")
    def report(kind: Literal["html", "pdf"], payload: dict):
        data = checked(Export.model_validate, payload)
        options = data.options
        if not options.masked:
            raise HTTPException(422, "Rule change reports only support masked output")
        if options.local_ai and options.audience == "technical":
            raise HTTPException(422, "AI priority belongs to the executive summary")
        result = checked(evaluate, data)
        status, selected = "off", None
        if options.local_ai:
            keys = priorities(result)
            status = "no-selection"
            try:
                choice = answer(
                    "Choose one existing rule review key. Return only that exact key. "
                    "These are aggregate counts for offline checks. " + json.dumps(keys, sort_keys=True)
                ).strip()
                if choice in keys:
                    status, selected = "included", choice
            except HTTPException as exc:
                if exc.status_code not in (409, 502):
                    raise
                status = "unavailable"
        doc = change_report(
            data.package, result, options, selected, synthetic=data.package == load_package(DEMO)
        )
        return download(kind, doc, options, status, prefix="MissedSignal-rules")

    return router
