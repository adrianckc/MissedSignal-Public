"""Portable SOC stage packets. A checksum identifies a snapshot, not an authenticated author."""

import csv
from hashlib import sha256
import json

from fastapi import HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from adapters import unique

STAGE = "soc-stage/v1"
STUDY = "soc-study/v1"
STUDIES = ("ExposureLedger", "BlockImpact", "SightImpact", "QueueTwin", "SecondLook")


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )


def checksum(value):
    return sha256(canonical(value).encode("ascii")).hexdigest()


def reject_number(_):
    raise ValueError("Non-finite number")


def decode_file(raw):
    obj = json.loads(
        raw.lstrip("\ufeff"), object_pairs_hook=unique, parse_constant=reject_number
    )
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    # Reject overflows parsed as infinity and isolated UTF-16 surrogate escapes.
    json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf8")
    return obj


def identifier(value):
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 180
        or value.strip() != value
        or not value.isprintable()
    ):
        raise ValueError("Use trimmed, printable scope identifiers")
    return value


def check_scope(tool, case, tenant, subject):
    key = identifier(case.get("case_id"))
    identifier(tenant)
    identifier(subject)
    if tool == "ShiftTrace" and case.get("tenant") != tenant:
        raise ValueError("Tenant does not match the handover")
    if tool == "ClosureLens" and case.get("subject") != subject:
        raise ValueError("Subject does not match the review")
    if tool == "ExposureLedger" and case.get("mailbox") != subject:
        raise ValueError("Use the exact mailbox as the investigation subject")
    return key


def read_stage(text, tool, tenant, subject):
    if tool in STUDIES:
        raise ValueError("An analysis must identify its parent investigation")
    obj = decode_file(text)
    if "format" not in obj:
        check_scope(tool, obj, tenant, subject)
        return obj
    signature = obj.pop("sha256", None)
    if (
        set(obj) != {"format", "tool", "tenant", "subject", "case_id", "case"}
        or obj["format"] != STAGE
        or obj["tool"] != tool
        or obj["tenant"] != tenant
        or obj["subject"] != subject
        or not isinstance(obj["case"], dict)
        or checksum(obj) != signature
        or obj["case_id"] != check_scope(tool, obj["case"], tenant, subject)
    ):
        raise ValueError("Check stage version, checksum, tenant, subject and case")
    return obj["case"]


def packet(tool, case, tenant, subject, investigation_id=None):
    """Keep the source's own ID. Linking a separate analysis requires another explicit ID."""
    key = check_scope(tool, case, tenant, subject)
    data = dict(
        format=STAGE, tool=tool, case_id=key, tenant=tenant, subject=subject, case=case
    )
    if tool in STUDIES:
        data.update(format=STUDY, investigation_id=identifier(investigation_id))
    elif investigation_id is not None:
        raise ValueError("The primary stages already identify their investigation")
    return dict(data, sha256=checksum(data))


def check_study(data, tenant, subject, investigation_id):
    tool = data.get("tool")
    case = data.get("case")
    if tool not in STUDIES or not isinstance(case, dict):
        raise ValueError("Select an analysis stage exported by one of the five tools")
    expected = packet(tool, case, tenant, subject, investigation_id)
    if data != expected:
        raise ValueError(
            "Check the analysis version, checksum, tenant, subject and investigation ID"
        )
    return tool


class Export(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document: str = Field(min_length=2, max_length=3_800_000)
    tenant: str
    subject: str
    confirmed: StrictBool
    investigation_id: str | None = None


def install_stage(app, tool, analyze):
    @app.post("/workflow/stage")
    def export_stage(data: Export):
        if not data.confirmed:
            raise HTTPException(422, "Confirm the tenant and subject before exporting")
        try:
            case = decode_file(data.document)
            value = packet(tool, case, data.tenant, data.subject, data.investigation_id)
            result = analyze(case)
            if result["case_id"] != value["case_id"] or result["tool"] != tool:
                raise ValueError("Inconsistent case")
            raw = json.dumps(
                value,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            )
            if len(raw.encode("utf8")) > 3_800_000:
                raise ValueError("Stage too large")
        except (
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
            IndexError,
            OverflowError,
            OSError,
            csv.Error,
            RecursionError,
        ):
            raise HTTPException(
                422, "Check the case, investigation ID, scope and file size"
            ) from None
        return Response(
            raw,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{tool}-stage.json"'
            },
        )
