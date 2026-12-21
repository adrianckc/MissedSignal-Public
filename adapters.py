"""Read exported evidence locally. Never execute queries or infer full coverage."""
import csv
import io
import json
from dataclasses import dataclass, field


@dataclass
class Batch:
    rows: list
    format: str
    warnings: list[str] = field(default_factory=list)

    def flag(self, reason):
        if reason not in self.warnings:
            self.warnings.append(reason)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated JSON field in export")
        result[key] = value
    return result


def decode(raw):
    if not isinstance(raw, str):
        return raw, "JSON"
    text = raw.lstrip("\ufeff").strip()
    if not text:
        raise ValueError("Empty export. Supply headers or a JSON array.")
    if text.startswith(("[", "{")):
        try:
            return json.loads(text, object_pairs_hook=unique), "JSON"
        except json.JSONDecodeError as exc:
            if exc.msg != "Extra data":
                raise
            return [json.loads(line, object_pairs_hook=unique)
                    for line in text.splitlines() if line.strip()], "JSONL"
    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    names = reader.fieldnames
    if not names or len(set(names)) != len(names) or not all(names):
        raise ValueError("Missing or repeated CSV headers")
    rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("CSV row length differs from header")
    return rows, "CSV"


def objects(items, label):
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        raise ValueError(f"{label} requires an array of objects")
    return items


def tabular(fields, rows):
    if not isinstance(fields, list) or not isinstance(rows, list):
        raise ValueError("Invalid table schema")
    names = [x.get("name") if isinstance(x, dict) else x for x in fields]
    if (not names or not all(isinstance(k, str) and k for k in names)
            or len(names) != len(set(names))):
        raise ValueError("Missing or duplicate table column")
    if any(not isinstance(row, list) or len(row) != len(names) for row in rows):
        raise ValueError("Table row length differs from schema")
    return [dict(zip(names, row)) for row in rows]


def splunk(raw):
    chunks = objects(raw if isinstance(raw, list) else [raw], "Splunk")
    if not any(any(isinstance(item.get(k), list) for k in ("results", "columns", "rows"))
               or isinstance(item.get("result"), dict) for item in chunks):
        return None
    batch = Batch([], "Splunk search")
    for item in chunks:
        if str(item.get("preview", False)).lower() not in ("false", "0"):
            raise ValueError("Preview search results are provisional. Export final results only.")
        if item.get("messages"):
            batch.flag("Splunk returned search messages. Review warnings and limits.")
        if item.get("init_offset", 0) not in (0, "0"):
            batch.flag("Splunk export starts after the first result.")
        if "results" in item:
            rows = objects(item["results"], "Splunk results")
        elif "rows" in item:
            rows = tabular(item.get("fields"), item["rows"])
        elif "columns" in item:
            cols = item["columns"]
            if (not isinstance(cols, list) or not cols or not all(isinstance(c, list) for c in cols)
                    or len({len(c) for c in cols}) != 1 or not isinstance(item.get("fields"), list)
                    or len(item["fields"]) != len(cols)):
                raise ValueError("Invalid Splunk columns")
            rows = tabular(item["fields"], [list(r) for r in zip(*cols)])
        elif isinstance(item.get("result"), dict):
            rows = [item["result"]]
        else:
            raise ValueError("Mixed or unrecognized Splunk records")
        batch.rows.extend(rows)
    return batch


def search_hits(doc):
    hits = doc.get("hits")
    if not isinstance(hits, dict):
        raise ValueError("Expected search hits.hits")
    rows = []
    for hit in objects(hits.get("hits"), "Search hits"):
        if not isinstance(hit.get("_source"), dict):
            raise ValueError("Export full _source for every search hit")
        row = dict(hit["_source"])
        if hit.get("_id") is not None and "id" not in row:
            row["id"] = str(hit.get("_index", "")) + "/" + str(hit["_id"])
        rows.append(row)
    batch = Batch(rows, "Search hits · _source")
    shards = doc.get("_shards", {})
    if not isinstance(shards, dict):
        raise ValueError("Invalid shard metadata")
    if doc.get("timed_out") or doc.get("terminated_early") or shards.get("failed"):
        batch.flag("Search timed out, terminated early or reported failed shards.")
    total = hits.get("total")
    if isinstance(total, dict):
        if total.get("relation") != "eq":
            batch.flag("Search hit count is not exact.")
        total = total.get("value")
    if total is None or total != len(rows):
        batch.flag("Search hit total missing or different from exported rows. Check pagination.")
    return batch


def read_export(raw, profile, path=None, table=None):
    doc, fmt = decode(raw)
    root = doc if isinstance(doc, dict) else {}
    if path:
        for part in path.split("."):
            if not isinstance(doc, dict) or part not in doc:
                raise ValueError("Check the custom records_path")
            doc = doc[part]
        batch = Batch(objects(doc, "Custom path"), "Custom JSON path")
    elif profile == "sentinel" and "tables" in root:
        tables = objects(root["tables"], "Log Analytics tables")
        selected = [t for t in tables if not table or t.get("name") == table]
        if len(selected) != 1:
            raise ValueError("Choose one Log Analytics table using table_name")
        t = selected[0]
        batch = Batch(tabular(t.get("columns"), t.get("rows")), "Log Analytics table")
    elif table:
        raise ValueError("table_name requires Sentinel tables")
    elif profile == "qradar" and "events" in root:
        batch = Batch(objects(root["events"], "Ariel events"), "QRadar Ariel events")
    elif profile in ("elastic", "opensearch", "wazuh") and "hits" in root:
        batch = search_hits(root)
    elif profile in ("graylog", "sumo") and "messages" in root:
        messages = objects(root["messages"], "Messages")
        key = "map" if profile == "sumo" else "message"
        batch = Batch(objects([m.get(key) for m in messages], key), profile + " messages")
        if root.get("total_results", len(messages)) != len(messages):
            batch.flag("Message count differs from export. Check pagination.")
    else:
        batch = splunk(doc) if profile == "splunk" else None
        if batch is None:
            batch = Batch(objects([doc] if isinstance(doc, dict) else doc, fmt), fmt)
    if batch.format != fmt and any(root.get(k) for k in
                                   ("error", "errors", "nextLink", "@odata.nextLink",
                                    "nextPageToken", "partial", "truncated")):
        batch.flag("Export reports an error, partial data or a continuation token.")
    return batch


def read_runs(raw, mapping):
    """Translate an execution export using an explicit, reviewer-supplied header map."""
    doc, fmt = decode(raw)
    keys = {"at", "end", "status", "alerts", "ticket"}
    if (not isinstance(mapping, dict) or set(mapping) - keys
            or not all(isinstance(v, str) and v for v in mapping.values())):
        raise ValueError("Invalid run_mapping. Map at, end, status, alerts and ticket to source columns.")
    fields = {k: mapping.get(k, k) for k in keys}
    result = []
    for i, row in enumerate(objects(doc, "Execution history"), 1):
        if not {"at", "end"}.issubset(k for k, v in fields.items() if v in row):
            raise ValueError(f"Execution {i} requires at and end columns")
        if any(v not in row for v in mapping.values()):
            raise ValueError(f"Execution {i} missing a mapped column")
        run = {k: row[v] for k, v in fields.items() if v in row and row[v] not in ("", None)}
        if fmt == "CSV":
            if "alerts" in run:
                run["alerts"] = int(run["alerts"])
            if "ticket" in run:
                flag = run["ticket"].lower()
                if flag not in ("true", "false"):
                    raise ValueError(f"Execution {i} ticket must be true, false or empty")
                run["ticket"] = flag == "true"
        result.append(run)
    return result
