"""Run as a separate process from the patched tree. Loopback only, fictional data."""
import argparse, gc, hashlib, json, math, os, platform, socket, statistics
import subprocess, sys, tempfile, threading, time
from pathlib import Path
from measure import HASHES, rss_reader

def live_rss():
    if sys.platform=="linux":
        return int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")
    import ctypes as ct
    from ctypes import wintypes as w
    class Mem(ct.Structure):
        _fields_=[("cb",w.DWORD),("fault",w.DWORD),("peak",ct.c_size_t),("rss",ct.c_size_t),("other",ct.c_size_t*6)]
    k=ct.WinDLL("kernel32",use_last_error=True)
    k.GetCurrentProcess.restype=w.HANDLE
    fn=ct.WinDLL("psapi",use_last_error=True).GetProcessMemoryInfo
    fn.argtypes=[w.HANDLE,ct.POINTER(Mem),w.DWORD]
    fn.restype=w.BOOL
    info=Mem()
    info.cb=ct.sizeof(info)
    if not fn(k.GetCurrentProcess(),ct.byref(info),info.cb):
        raise ct.WinError(ct.get_last_error())
    return info.rss

def stats(xs):
    return dict(p50=statistics.median(xs),p95=sorted(xs)[math.ceil(len(xs)*.95)-1],ms=xs)

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()

def payload():
    from test_indexed_replay import generated
    a=generated(220,5,5,seed=13)
    a["rows"].sort(key=lambda row:row["time"])
    a.update(rule_id="one",scope="bench",trial=10)
    b=generated(130,9,60,seed=41)
    b.update(case_id=a["case_id"],rule_id="two",scope="bench",trial=1)
    a["related_rules"]=[b]
    return a

def worker(casefile):
    sys.path.insert(0,str(Path.cwd()))
    import app,engine,httpx,uvicorn
    from fastapi.testclient import TestClient
    payload=json.loads(casefile.read_text(encoding="utf8"))
    expected=json.loads(json.dumps(app.review(payload)))
    headers={"X-Local-Review":"1"}
    with TestClient(app.app) as client:
        result=client.post("/analyze",headers=headers,json=payload)
        if result.status_code!=200 or result.json()!=expected:
            raise AssertionError("TestClient mismatch")
    peak=rss_reader()
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    url=f"http://127.0.0.1:{sock.getsockname()[1]}/analyze"
    server=uvicorn.Server(uvicorn.Config(app.app,host="127.0.0.1",port=0,log_level="error",
                                         proxy_headers=False,access_log=False,loop="asyncio"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
    thread.start()
    runs=[]
    rss=[]
    try:
        for _ in range(500):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError("uvicorn failed")
            time.sleep(.01)
        if not server.started:
            raise TimeoutError("loopback startup")
        with httpx.Client(trust_env=False,timeout=15) as client:
            for i in range(1050):
                start=time.perf_counter_ns()
                response=client.post(url,json=payload,headers=headers)
                elapsed=(time.perf_counter_ns()-start)/1e6
                if response.status_code!=200 or response.json()!=expected:
                    raise AssertionError("loopback mismatch")
                del response
                if i>=50:
                    runs.append(elapsed)
                    rss.append(live_rss())
    finally:
        server.should_exit=True
        thread.join(timeout=10)
        sock.close()
    if thread.is_alive():
        raise RuntimeError("loopback shutdown")
    return dict(mode=getattr(engine,"_REPLAY_MODE","main"),digest=digest(expected),api=stats(runs),
                peak=peak(),rss=rss,growth=statistics.median(rss[-100:])-statistics.median(rss[:100]))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--worker",type=Path)
    a=p.parse_args()
    if a.worker:
        print(json.dumps(worker(a.worker)))
        return 0
    if not a.out or a.out.exists() or not a.baseline:
        p.error("Provide --baseline pointing to unmodified main, and a new --out")
    modes=["main","current","guarded","scan"]
    roots={m:(a.baseline.resolve() if m=="main" else Path.cwd()) for m in modes}
    for mode,root in roots.items():
        raw=(root/"engine.py").read_text(encoding="utf8").encode()
        if hashlib.sha256(raw).hexdigest()!=HASHES["main" if mode=="main" else "patch"]:
            raise ValueError("Engine SHA mismatch")
    def invoke(mode,cmd):
        e=dict(os.environ,PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
        e.pop("MISSEDSIGNAL_REPLAY",None)
        e.pop("PYTHONPATH",None)
        if mode in ("guarded","scan"):
            e["MISSEDSIGNAL_REPLAY"]=mode
        t=time.perf_counter_ns()
        raw=subprocess.check_output([sys.executable,"-B",*cmd],env=e,cwd=roots[mode],timeout=240)
        return json.loads(raw),(time.perf_counter_ns()-t)/1e6
    data={"platform":platform.platform(),"python":sys.version,"hashes":HASHES,"results":{}}
    results=data["results"]
    with tempfile.TemporaryDirectory() as tmp:
        case=Path(tmp)/"case.json"
        sys.path.insert(0,str(Path.cwd()))
        case.write_text(json.dumps(payload()),encoding="utf8")
        for m in modes:
            results[m]=invoke(m,[str(Path(__file__).resolve()),"--worker",str(case)])[0]
            if results[m]["mode"]!=m or results[m]["digest"]!=results["main"]["digest"]:
                raise AssertionError("Startup or API report mismatch")
            print(m,"API complete",flush=True)
        times={m:[] for m in modes}
        for n in range(32):
            j=(n//2)%len(modes)
            order=modes[j:]+modes[:j]
            for m in (order if n%2 else order[::-1]):
                out,ms=invoke(m,["app.py",str(case)])
                if digest(out)!=results[m]["digest"]:
                    raise AssertionError("CLI mismatch")
                if n:
                    times[m].append(ms)
            if n%5==0:
                print("CLI",n,flush=True)
        for m in modes:
            results[m]["cli"]=stats(times[m])
    flags=[]
    for m in modes:
        if results[m]["growth"]>4*1024**2:
            flags.append([m,"rss_growth"])
        if results[m]["peak"]>results["main"]["peak"]+8*1024**2:
            flags.append([m,"peak"])
        for kind in ("api","cli"):
            for q,r in (("p50",1.05),("p95",1.10)):
                if results[m][kind][q]>results["main"][kind][q]*r:
                    flags.append([m,kind,q])
    data["flags"]=flags
    with a.out.open("x",encoding="utf8") as f:
        json.dump(data,f,allow_nan=False)
    print("flags",flags)
    return 2 if flags else 0
if __name__=="__main__":
    sys.exit(main())
