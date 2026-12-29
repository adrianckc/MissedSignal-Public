"""Replay-only benchmark. Run from a patched disposable source tree. No network."""
import argparse, ast, gc, hashlib, json, math, os, platform, random
import statistics, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "66c1c3e1adf6fa12ba3c4c114dfd33eacad7ed80"
MAIN = "62e0a0721015140ece2ae9b5a4f163abc98c57c2"
HASHES = {"v100": "b433bc704e089ae3b0dc705a38b732a2ededf2706e38d77a097b115d8c1fb3c2",
          "main": "f6f0de12c06917920e5b9e0adc089ed3b54e12eafc930249fa4627289378a03c",
          "patch": "7bffdad250fe9d3e55f3e53c4b4d95aaf0a42097ece31cba1edfefbd9bc92e5d"}
# n, runs, lookback minutes, step seconds, shuffle, initial end offset in steps
CASES = {
    "tiny": (1,1,1,60,False,0), "small": (10,3,5,30,False,0),
    "p999": (111,9,1,60,True,0), "p1000": (125,8,1,60,True,0),
    "p1001": (77,13,1,60,True,0), "p1002": (501,2,1,60,True,0),
    "one": (2000,1,10080,1,True,0), "few-events": (3,500,1,60,True,0),
    "five-sorted": (1000,5,1,60,False,0), "six-shuffled": (1000,6,1,60,True,0),
    "four-shuffled": (1000,4,1,60,True,0), "wide-sorted": (1000,250,10080,1,False,700),
    "seven-sorted": (1000,7,1,60,False,0), "eight-shuffled": (1000,8,1,60,True,0),
    "sparse": (1000,250,1,60,False,0), "dense": (1000,250,10080,1,False,0),
    "wide-shuffled": (1000,250,10080,1,True,700),
    "full": (1000,250,10080,1,True,1000),
    "two-cap": (125000,2,1,60,True,0), "eight-cap": (31250,8,1,60,True,0),
}
MODES = ("v100","main","current","guarded","scan")
MEM_CASES = ("small","p1000","p1001","sparse","dense","wide-shuffled","full","two-cap","eight-cap")

def setup(refs):
    sys.path.insert(0,str(Path.cwd()))
    import engine
    if Path(engine.__file__).resolve() != Path("engine.py").resolve():
        raise RuntimeError("Wrong engine")
    funcs = {}
    for name, path in (("v100",refs/"v100.py"),("main",refs/"main.py"),("patch",Path("engine.py"))):
        source = path.read_text(encoding="utf8")
        if hashlib.sha256(source.encode()).hexdigest() != HASHES[name]:
            raise ValueError("Wrong source: "+name)
        if name == "patch":
            continue
        nodes = [n for n in ast.parse(source).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))
                 and n.name in {"replay","pipeline","_WindowIndex"}]
        from bisect import bisect_right
        ns = {"timedelta":timedelta, "bisect_right":bisect_right}
        exec(compile(ast.Module(body=nodes,type_ignores=[]),name,"exec"),ns)
        funcs[name] = ns["replay"]
    return engine, funcs

def fixture(engine,label):
    n,q,minutes,step,shuffle,offset=CASES[label]
    base=engine.Case.model_validate(json.loads(Path("examples/01 Late arrival.json").read_text(encoding="utf8")))
    stamp=datetime(2026,1,1,tzinfo=timezone.utc)
    ids=list(range(n))
    if shuffle:
        random.Random(703).shuffle(ids)
    events={f"id-{i}": (stamp+timedelta(seconds=step*i),stamp+timedelta(seconds=step*i+i%37),
                         None,["field"] if i%19==0 else [],i%13==0) for i in ids}
    runs=[engine.Run(at=stamp+timedelta(seconds=step*(i+1+offset)+7),
                     end=stamp+timedelta(seconds=step*(i+1+offset)),status="ok",alerts=None) for i in range(q)]
    return base.model_copy(update={"runs":runs}),events,minutes

def select(engine, funcs, mode):
    if mode in funcs:
        return funcs[mode]
    engine._REPLAY_MODE=mode  # Single-thread test worker. Never switch in a server.
    return engine.replay

def rss_reader():
    if sys.platform=="linux":
        import resource
        return lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
    if sys.platform!="win32":
        raise RuntimeError("Only Windows/Linux are supported")
    import ctypes as ct
    from ctypes import wintypes as w
    class Counters(ct.Structure):
        _fields_=[("cb",w.DWORD),("faults",w.DWORD)]+[(x,ct.c_size_t) for x in
                    ("peak","working","peakPaged","paged","peakNonpaged","nonpaged","pagefile","peakPagefile")]
    api=ct.WinDLL("psapi",use_last_error=True).GetProcessMemoryInfo
    api.argtypes=[w.HANDLE,ct.POINTER(Counters),w.DWORD]
    api.restype=w.BOOL
    kernel=ct.WinDLL("kernel32",use_last_error=True)
    kernel.GetCurrentProcess.restype=w.HANDLE
    handle=kernel.GetCurrentProcess()
    def peak():
        data=Counters()
        data.cb=ct.sizeof(data)
        if not api(handle,ct.byref(data),data.cb):
            raise ct.WinError(ct.get_last_error())
        return data.peak
    return peak

def memory(refs,label,mode):
    import tracemalloc
    engine,funcs=setup(refs)
    peak=rss_reader()
    args=fixture(engine,label)
    replay=select(engine,funcs,mode)
    gc.collect()
    before=peak()
    output=replay(*args)
    high=peak()
    del output
    gc.collect()
    tracemalloc.start()
    output=replay(*args)
    heap=tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    digest=hashlib.sha256(json.dumps(output,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return dict(pre_peak=before,rss=high,heap=heap,digest=digest)

def measure_time(engine,funcs,label,count):
    args=fixture(engine,label)
    expected=funcs["v100"](*args)
    samples={m:[] for m in MODES}
    def batch(f,k):
        start=time.perf_counter_ns()
        for _ in range(k):
            result=f(*args)
        elapsed=(time.perf_counter_ns()-start)/1e6/k
        if result!=expected:
            raise AssertionError(label+" replay divergence")
        return elapsed
    for mode in MODES:
        batch(select(engine,funcs,mode),2)
    k=max(1,min(1000,math.ceil(3/statistics.median(batch(funcs["v100"],1) for _ in range(3)))))
    for i in range(count):
        j=(i//2)%len(MODES)
        order=MODES[j:]+MODES[:j]
        for mode in (order[::-1] if i%2 else order):
            samples[mode].append(batch(select(engine,funcs,mode),k))
    stats={m:dict(p50=statistics.median(s),p95=sorted(s)[math.ceil(.95*len(s))-1]) for m,s in samples.items()}
    return dict(batch=k,ms=samples,stats=stats)

def gate(data):
    errors=[]
    for label,row in data["time"].items():
        stats=row["stats"]
        for mode in ("current","guarded","scan"):
            # Guard the default vs main, the fallback vs v100 and the candidate vs both.
            refs={"current":["main"],"guarded":["main","v100"],"scan":["v100"]}[mode]
            for ref in refs:
                for q,ratio,slack in (("p50",1.05,.001),("p95",1.10,.003)):
                    base=stats[ref][q]
                    if stats[mode][q]>max(base*ratio,base+slack):
                        errors.append([label,mode,ref,q])
            if mode!="scan" and label in ("sparse","dense"):
                if stats["v100"]["p50"]/stats[mode]["p50"] < (2 if label=="sparse" else 1.5):
                    errors.append([label,mode,"v100","speedup"])
    for label,rows in data["memory"].items():
        small=label in ("small","p1000","p1001")
        for mode,refs in (("current",["main"]),("guarded",["v100","main"]),("scan",["v100"])):
            for ref in refs:
                for metric,cap in (("heap",65536 if small else 4*2**20),("rss",(2 if small else 8)*2**20)):
                    if max(s[metric] for s in rows[mode])>max(s[metric] for s in rows[ref])+cap:
                        errors.append([label,mode,ref,metric])
    return errors

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--refs",type=Path,required=True)
    p.add_argument("--out",type=Path)
    p.add_argument("--worker",nargs=2)
    p.add_argument("--quick",action="store_true")
    a=p.parse_args()
    if a.worker:
        print(json.dumps(memory(a.refs,*a.worker)))
        return
    if not a.out or a.out.exists():
        p.error("Provide a new --out file")
    count,reps=(11,1) if a.quick else (31,3)
    data=dict(base=BASE,main=MAIN,hashes=HASHES,python=sys.version,platform=platform.platform(),
              cpu=platform.processor(),quick=a.quick,cases=CASES,blocks=count,replicates=reps,
              memory={},time={})
    # Begin with a lightweight parent to prevent parent peak RSS contaminating forked children.
    for label in MEM_CASES:
        rows=data["memory"][label]={m:[] for m in MODES}
        for i in range(reps):
            for mode in (MODES[::-1] if i%2 else MODES):
                cmd=[sys.executable,"-B",str(Path(__file__).resolve()),"--refs",str(a.refs),"--worker",label,mode]
                rows[mode].append(json.loads(subprocess.check_output(cmd,text=True,timeout=180)))
        if len({s["digest"] for vals in rows.values() for s in vals})!=1:
            raise AssertionError(label+" memory worker parity")
        print("memory",label,flush=True)
    engine,funcs=setup(a.refs)
    import importlib.metadata as meta
    data["versions"]={}
    for pkg in ("fastapi","starlette","pydantic","httpx","httpx2","PyYAML","uvicorn"):
        try:
            data["versions"][pkg]=meta.version(pkg)
        except meta.PackageNotFoundError:
            data["versions"][pkg]=None
    for label in CASES:
        data["time"][label]=measure_time(engine,funcs,label,count)
        print("timing",label,flush=True)
    data["flags"]=gate(data)
    with a.out.open("x",encoding="utf8") as f:
        json.dump(data,f,indent=2,allow_nan=False)
    print("flags",data["flags"])
    return 2 if data["flags"] else (3 if a.quick else 0)

if __name__=="__main__":
    sys.exit(main())
