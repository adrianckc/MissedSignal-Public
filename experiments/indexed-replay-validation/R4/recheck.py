"""Extra repeatability check only. No substitutions for independent full runs."""
import argparse
import json
from pathlib import Path
import platform
import sys
import measure as m

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--refs",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    if a.out.exists():
        parser.error("New output file required")
    engine,funcs=m.setup(a.refs)
    labels=["tiny","small","p999","p1000","p1001","p1002","one","few-events","five-sorted","four-shuffled","six-shuffled"]
    data=dict(hashes=m.HASHES,python=sys.version,platform=platform.platform(),blocks=31,
              memory={},time={},cases={k:m.CASES[k] for k in labels})
    for name in labels:
        data["time"][name]=m.measure_time(engine,funcs,name,31)
    data["flags"]=m.gate(data)
    with a.out.open("x",encoding="utf8") as f:
        json.dump(data,f,indent=2,allow_nan=False)
    print(data["flags"])

if __name__=="__main__":
    main()
