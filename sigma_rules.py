"""Bounded Sigma 2.1 YAML subset. Compile data to predicates, never to executable code."""

from dataclasses import dataclass
from datetime import date
import re
from uuid import UUID

import yaml

META = {
    "title",
    "id",
    "status",
    "level",
    "author",
    "description",
    "logsource",
    "detection",
    "falsepositives",
    "tags",
    "references",
    "fields",
    "date",
    "modified",
    "license",
    "name",
}
LISTS = {"falsepositives", "tags", "references", "fields"}
LOG_KEYS = {"product", "category", "service"}
OPERATORS = {"and", "or", "not"}


def _value(node, depth=0):
    if depth > 8:
        raise ValueError("YAML nesting exceeds eight levels")
    if isinstance(node, yaml.MappingNode):
        result = {}
        for key, val in node.value:
            k = _value(key, depth + 1)
            if not isinstance(k, str) or not k.strip() or k != k.strip() or k in result or k == "<<":
                raise ValueError(f"Use unique, trimmed YAML string keys at line {key.start_mark.line + 1}")
            result[k] = _value(val, depth + 1)
        return result
    if isinstance(node, yaml.SequenceNode):
        return [_value(item, depth + 1) for item in node.value]
    # Read scalar text from the representation graph. Never construct tagged objects.
    kind = node.tag.removeprefix("tag:yaml.org,2002:")
    if kind == "str" or (kind == "timestamp" and re.fullmatch(r"\d{4}-\d\d-\d\d", node.value)):
        node.value.encode("utf8")
        return node.value
    if kind == "int" and re.fullmatch(r"-?(0|[1-9][0-9]{0,18})", node.value):
        return int(node.value)
    raise ValueError(
        f"Use strings or decimal integers at line {node.start_mark.line + 1}. "
        "Quote ambiguous values such as yes, no, on and off"
    )


def read_yaml(source):
    if not isinstance(source, str) or not 0 < len(source) <= 32768:
        raise ValueError("Supply one YAML document up to 32,768 characters")
    try:
        for i, token in enumerate(yaml.scan(source, Loader=yaml.SafeLoader)):
            if isinstance(
                token,
                (
                    yaml.tokens.TagToken,
                    yaml.tokens.AnchorToken,
                    yaml.tokens.AliasToken,
                    yaml.tokens.DirectiveToken,
                ),
            ):
                raise ValueError("YAML tags, anchors, aliases and directives are unsupported")
            if i >= 2048:
                raise ValueError("Too many YAML tokens")
        root = yaml.compose(source, Loader=yaml.SafeLoader)
        if not isinstance(root, yaml.MappingNode):
            raise ValueError("Supply one YAML rule mapping")
        return _value(root)
    except (yaml.YAMLError, RecursionError, UnicodeError) as exc:
        mark = getattr(exc, "problem_mark", None)
        location = f" near line {mark.line + 1}" if mark else ""
        raise ValueError("Invalid or overly nested single-document YAML" + location) from None


def _metadata(data):
    if set(data) - META:
        raise ValueError("Unsupported Sigma metadata or rule type")
    for k in set(data) - LISTS - {"logsource", "detection"}:
        if not isinstance(data[k], str) or not data[k].strip():
            raise ValueError(f"Use a nonempty string for {k}")
    if not data.get("title") or len(data["title"]) > 256:
        raise ValueError("Supply a title up to 256 characters")
    if "id" in data:
        try:
            uid = UUID(data["id"])
        except ValueError:
            raise ValueError("Use a canonical Sigma UUIDv4") from None
        if uid.version != 4 or str(uid) != data["id"].lower():
            raise ValueError("Use a canonical Sigma UUIDv4")
    if data.get("status", "test") not in ("stable", "test", "experimental", "deprecated", "unsupported"):
        raise ValueError("Unsupported Sigma status")
    if data.get("level", "low") not in ("informational", "low", "medium", "high", "critical"):
        raise ValueError("Unsupported Sigma level")
    for key in LISTS & set(data):
        if not isinstance(data[key], list) or not all(isinstance(x, str) and x.strip() for x in data[key]):
            raise ValueError(f"Use a list of strings for {key}")
    for key in ("date", "modified"):
        if key in data:
            try:
                if date.fromisoformat(data[key]).isoformat() != data[key]:
                    raise ValueError
            except ValueError:
                raise ValueError("Use YYYY-MM-DD for Sigma dates") from None
    if "date" in data and "modified" in data and data["modified"] < data["date"]:
        raise ValueError("Modification predates creation")
    log = data.get("logsource")
    if (
        not isinstance(log, dict)
        or not LOG_KEYS.intersection(log)
        or set(log) - LOG_KEYS - {"definition"}
        or any(
            not isinstance(v, str)
            or not v.strip()
            or (k != "definition" and not re.fullmatch("[a-z0-9_.-]+", v))
            for k, v in log.items()
        )
    ):
        raise ValueError("Supply a logsource with category, product or service")


def _predicate(key, value):
    field, *mods = key.split("|")
    if not re.fullmatch(r"[\w.@-]{1,128}", field):
        raise ValueError("Use simple or dotted field names")
    every = bool(mods and mods[-1] == "all")
    if every:
        mods.pop()
    if len(mods) > 1 or (mods and mods[0] not in ("contains", "startswith", "endswith")):
        raise ValueError("Only contains, startswith, endswith and a final all modifier are supported")
    if every and not isinstance(value, list):
        raise ValueError("Use all only with a value list")
    values = value if isinstance(value, list) else [value]
    if not 1 <= len(values) <= 32 or any(
        type(v) not in (str, int)
        or not 1 <= len(str(v)) <= 512
        or any(c in str(v) for c in ("*", "?", "%", "\\\\"))
        for v in values
    ):
        raise ValueError(
            "Use 1-32 nonempty literals without wildcards, placeholders or escaped backslashes"
        )
    return field, (mods[0] if mods else "equal"), every, tuple(str(v).casefold() for v in values)


def _condition(raw, selections):
    if not isinstance(raw, str) or not raw.strip() or not re.fullmatch(r"[a-zA-Z0-9_()\s]+", raw):
        raise ValueError("Use named selections with and, or, not and parentheses")
    tokens = re.findall(r"[a-zA-Z0-9_]+|[()]", raw)
    if len(tokens) > 100:
        raise ValueError("Limit the condition to 100 tokens")
    used = set()
    pos = 0

    def take(tok):
        nonlocal pos
        if pos < len(tokens) and tokens[pos] == tok:
            pos += 1
            return True
        return False

    def operand():
        nonlocal pos
        if take("not"):
            return ("not", operand())
        if take("("):
            result = expression()
            if not take(")"):
                raise ValueError("Unbalanced condition")
            return result
        if pos >= len(tokens) or tokens[pos] not in selections:
            raise ValueError("Expected a named selection in condition")
        name = tokens[pos]
        pos += 1
        used.add(name)
        return name

    def conjunction():
        value = operand()
        while take("and"):
            value = ("and", value, operand())
        return value

    def expression():
        value = conjunction()
        while take("or"):
            value = ("or", value, conjunction())
        return value

    tree = expression()
    if pos != len(tokens) or used != set(selections):
        raise ValueError("Unsupported condition or unused selection")
    return tree


def _combine(op, left, right):
    deciding = op == "or"
    if left is deciding or right is deciding:
        return deciding
    return None if left is None or right is None else not deciding


def _evaluate(tree, values):
    if isinstance(tree, str):
        return values[tree]
    left = _evaluate(tree[1], values)
    if tree[0] == "not":
        return None if left is None else not left
    return _combine(tree[0], left, _evaluate(tree[2], values))


@dataclass(frozen=True)
class Program:
    data: dict
    selectors: dict
    condition: tuple | str

    def classify(self, get):
        """Return (definitely excluded, unresolved fields). NOT unknown is still unknown."""
        results, missing = {}, []
        for name, predicates in self.selectors.items():
            state = True
            for field, op, every, literals in predicates:
                raw = get(field)
                if type(raw) not in (int, str) or raw == "":
                    missing.append(field)
                    test = None
                else:
                    value = str(raw).casefold()
                    compare = {
                        "equal": value.__eq__,
                        "contains": value.__contains__,
                        "startswith": value.startswith,
                        "endswith": value.endswith,
                    }[op]
                    test = (all if every else any)(compare(x) for x in literals)
                state = _combine("and", state, test)
            results[name] = state
        verdict = _evaluate(self.condition, results)
        return verdict is False, list(dict.fromkeys(missing)) if verdict is None else []


def compile_rule(source):
    data = read_yaml(source)
    _metadata(data)
    detection = data.get("detection")
    if not isinstance(detection, dict) or not 2 <= len(detection) <= 17 or "condition" not in detection:
        raise ValueError("Supply a detection with 1-16 named selections and a condition")
    selectors = {}
    for name, fields in detection.items():
        if name == "condition":
            continue
        if (
            not re.fullmatch("[a-zA-Z_][a-zA-Z0-9_]{0,63}", name)
            or name in OPERATORS | {"timeframe"}
            or not isinstance(fields, dict)
            or not 1 <= len(fields) <= 16
        ):
            raise ValueError("Each named selection must be a nonempty field map with up to 16 fields")
        selectors[name] = [_predicate(k, v) for k, v in fields.items()]
    return Program(data, selectors, _condition(detection["condition"], selectors))
