"""Synthetic SOC portfolio. Different gaps exercise review states, never vendor quality."""
from assurance import PROFILES_ORDER
from corpus import encode

# P pass, L late, E failed run, D alert mismatch, F false positive,
# I incomplete evidence, O one-sided test, U untested, - unmapped, . outside scope.
# Columns follow PROFILES_ORDER. Each target is a deliberately simplified signal.
EXERCISES = (
    ("T1110.001","P1","login failures",     "LPPPEPIPPU-P"),
    ("T1078.004","P1","unusual cloud login","PDPIPPU-OPP-"),
    ("T1098.003","P1","role change",        "UPF-PIPP.DP-"),
    ("T1621",    "P2","MFA requests",       "PPPIUL-POPPP"),
    ("T1136.003","P2","account created",    "PUPPDP.PIP-U"),
    ("T1114.003","P2","forwarding change",  "-IPUP.PPFL-P"),
    ("T1530",    "P3","storage read",       "OP-PPUEP-IPP"),
    ("T1486",    "P3","file change burst",  "P.PPLPUP-PIF"),
)


def exercise(profile,rule,signal,variant,positive):
    count = 3 if positive or variant=="F" else 1
    # A scheduled maintenance burst can legitimately meet the same count rule.
    rows = [dict(id="E"+str(n),time=f"2026-12-01T10:0{n}:00Z",
                 change_window="routine maintenance" if not positive else "none",
                 ingested=f"2026-12-01T10:0{n}:05Z",signal=signal,
                 available="2026-12-01T10:08:00Z" if positive and variant=="L"
                 else f"2026-12-01T10:0{n}:08Z") for n in range(1,count+1)]
    first = "2026-12-01T10:05:00Z"
    second = "2026-12-01T10:10:00Z"
    status = "failed" if positive and variant=="E" else "ok"
    alert = 0 if positive and variant in ("E","L","D") else int(count>=3)
    case = dict(case_id=rule+("-POS" if positive else "-NEG"),rule_id=rule,
                source="Synthetic training export",lookback=5,trial=10,threshold=3,
                rows=rows,match={"signal":signal},complete=variant!="I",
                runs=[dict(at=first,end=first,status=status,alerts=alert),
                      dict(at=second,end=second,status="ok",alerts=0)])
    return dict(label="incident" if positive else "benign",case=encode(case,profile))


def demo_plan():
    scope, rules = [], []
    for i,(technique,priority,signal,variants) in enumerate(EXERCISES,1):
        profiles = []
        for j,(profile,variant) in enumerate(zip(PROFILES_ORDER,variants,strict=True),1):
            if variant==".":
                continue
            profiles.append(profile)
            if variant=="-":
                continue
            rid = f"LAB-{i:02}-{j:02}"
            labels = [] if variant=="U" else [True] if variant=="O" else [True,False]
            rules.append(dict(id=rid,technique=technique,profile=profile,
                              tests=[exercise(profile,rid,signal,variant,label) for label in labels]))
        scope.append(dict(technique=technique,priority=priority,profiles=profiles))
    return dict(version=1,scope=scope,rules=rules)
