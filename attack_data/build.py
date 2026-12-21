"""Reduce the pinned MITRE STIX bundle to a local reference. No network calls."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUNDLE = "539a843a7b53ed9749740b2123dddae3726b1a4831841c32aca740b011b910b5"
REVISION = "f59b03ecf828579d5f9e93683ce25b7e2e5fd9d7"


def build(raw):
    if sha256(raw).hexdigest() != BUNDLE:
        raise ValueError("Expected the pinned Enterprise ATT&CK 20.1 bundle")
    active = [o for o in json.loads(raw)["objects"] if not o.get("revoked") and not o.get("x_mitre_deprecated")]

    def ident(obj):
        return next(e["external_id"] for e in obj["external_references"] if e["source_name"]=="mitre-attack")

    matrix, = (o for o in active if o["type"]=="x-mitre-matrix")
    collection, = (o for o in active if o["type"]=="x-mitre-collection")
    by_id = {o["id"]:o for o in active if o["type"]=="x-mitre-tactic"}
    tactics = [by_id[t] for t in matrix["tactic_refs"]]
    lookup = {o["x_mitre_shortname"]:ident(o) for o in tactics}
    entries = {}
    for o in active:
        if o["type"] != "attack-pattern":
            continue
        key = ident(o)
        phases = [lookup[p["phase_name"]] for p in o["kill_chain_phases"]]
        if key in entries or not phases or ("." in key) != bool(o.get("x_mitre_is_subtechnique")):
            raise ValueError("Check ATT&CK object " + key)
        entries[key] = dict(name=o["name"], tactics=sorted(set(phases)))
    if any(k.split(".")[0] not in entries for k in entries):
        raise ValueError("Unresolved parent")
    return dict(version=collection["x_mitre_version"], source_sha256=BUNDLE,
                source="https://github.com/mitre-attack/attack-stix-data/tree/"+REVISION,
                license=(ROOT/"LICENSE.txt").read_text(encoding="utf8"),
                tactics={ident(o):o["name"] for o in tactics}, techniques=dict(sorted(entries.items())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle",type=Path)
    parser.add_argument("--check",action="store_true")
    args = parser.parse_args()
    out = ROOT / "enterprise.json"
    result = build(args.bundle.read_bytes())
    if args.check:
        if json.loads(out.read_text(encoding="utf8")) != result:
            raise SystemExit("Catalog differs from the pinned source")
    else:
        out.write_text(json.dumps(result,ensure_ascii=False,indent=1)+"\n",encoding="utf8")
    print(result["version"],len(result["techniques"]),"techniques and sub-techniques")
