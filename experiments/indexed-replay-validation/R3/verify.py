"""Disposable verification only. Reads a local clone. Never fetches, pushes or checks out in it."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from measure import MAIN,BASE

HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--repo",type=Path,required=True,help="Existing local repository containing both commits")
    p.add_argument("--out",type=Path,required=True,help="New results folder outside the source tree")
    p.add_argument("--quick",action="store_true",help="Smoke only, cannot qualify")
    a=p.parse_args()
    repo=a.repo.resolve()
    out=a.out.resolve()
    env={k:v for k,v in os.environ.items() if not k.startswith("GIT_") and k not in
         ("MISSEDSIGNAL_REPLAY","PYTHONPATH","PYTHONHOME")}
    env.update(GIT_OPTIONAL_LOCKS="0",GIT_NO_LAZY_FETCH="1",GIT_TERMINAL_PROMPT="0",
               PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",PYTHONHASHSEED="0")
    def git(*args):
        return subprocess.check_output(["git","--no-replace-objects","-C",str(repo),*args],env=env)
    root=Path(git("rev-parse","--show-toplevel").decode().strip()).resolve()
    if root!=repo or out.is_relative_to(root) or Path(tempfile.gettempdir()).resolve().is_relative_to(root):
        p.error("Use the source root and choose external results and TEMP directories")
    for revision in (MAIN,BASE):
        git("cat-file","-e",revision+"^{commit}")
    out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="ms-eval-") as tmp:
        refs=Path(tmp)
        tree=refs/"copy"
        # Standalone local clone. Keep historical Git-aware tests operational, no hard links.
        subprocess.run(["git","clone","--local","--no-hardlinks","--no-checkout",
                        "-c","core.autocrlf=false","--",
                        str(repo),str(tree)],check=True,env=env)
        def run(*cmd,mode=None,check=True):
            e=env.copy()
            if mode is not None:
                e["MISSEDSIGNAL_REPLAY"]=mode
            with (out/"checks.log").open("a",encoding="utf8") as log:
                print("mode",mode,"cmd",*cmd,file=log,flush=True)
                result=subprocess.run(cmd,cwd=tree,env=e,stdout=log,stderr=subprocess.STDOUT)
                print("exit",result.returncode,file=log)
            if check:
                result.check_returncode()
            return result.returncode
        run("git","-c","core.autocrlf=false","checkout","--detach",MAIN)
        for name,commit in (("v100",BASE),("main",MAIN)):
            (refs/(name+".py")).write_bytes(git("show",commit+":engine.py"))
        patch=HERE/"indexed-replay.patch"
        py=sys.executable
        run("git","apply","--check",patch)
        run("git","apply",patch)
        run("git","diff","--check")
        run("git","apply","--reverse","--check",patch)
        if not a.quick:
            run(py,"-c",(
                "import importlib.metadata as m, pathlib, sys\n"
                "if sys.version_info[:2] != (3,12): raise SystemExit('Expected CI Python 3.12')\n"
                "for name in ['requirements-runtime.txt','requirements.txt']:\n"
                " for line in pathlib.Path(name).read_text(encoding='utf8').splitlines():\n"
                "  if '==' in line and not line.startswith('#'):\n"
                "   pkg,version=line.split('==')\n"
                "   if m.version(pkg)!=version: raise SystemExit('Pin mismatch: '+line)"))
        run(py,HERE/"test_replay_policy.py")
        for mode in ("current","scan","guarded"):
            run(py,"-m","unittest","-v","test_indexed_replay","test_engine","test_diagnostics",
                "test_sigma_rules","test_adapters","test_benchmark",mode=mode)
            run(py,"benchmark.py","--check",mode=mode)
        if not a.quick:
            run(py,"-m","pip","check")
            run(py,"-m","unittest","-v")
            run(py,"-m","unittest","-v",mode="guarded")
        status=run(py,HERE/"measure.py","--refs",refs,"--out",out/"measurements.json",
                   *(["--quick"] if a.quick else []),check=False)
        run("git","apply","--reverse",patch)
        run("git","diff","--exit-code","--","engine.py","docs/INDEXED_REPLAY.md")
        print("See",out,"for results. A single run cannot authorize release.")
        return status

if __name__=="__main__":
    sys.exit(main())
