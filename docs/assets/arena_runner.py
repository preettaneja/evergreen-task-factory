"""Runs inside Pyodide. Applies a unified diff to the installed click package and runs a task's hidden tests."""
import importlib, json, os, re, shutil, sys

_state = {}


def _pkg():
    import importlib.util
    pkg = os.path.dirname(importlib.util.find_spec("click").origin)
    orig = "/tmp/_click_orig"
    if not os.path.exists(orig):
        shutil.copytree(pkg, orig, ignore=shutil.ignore_patterns("__pycache__"))
    _state["pkg"], _state["orig"] = pkg, orig
    return pkg


def reset():
    pkg = _pkg()
    shutil.rmtree(pkg, ignore_errors=True)
    shutil.copytree(_state["orig"], pkg)
    for name in [m for m in sys.modules if m == "click" or m.startswith("click.") or m.startswith("test_") or m == "tests"]:
        del sys.modules[name]
    importlib.invalidate_caches()


class PatchError(Exception):
    pass


def _parse(diff):
    files, cur, hunk = [], None, None
    rows = diff.replace("\r\n", "\n").split("\n")
    while rows and rows[-1] == "":
        rows.pop()
    for ln in rows:
        if ln.startswith("diff --git") or (ln.startswith("--- ") and (cur is None or cur.get("hunks"))):
            if ln.startswith("diff --git"):
                cur = {"old": None, "new": None, "hunks": []}
                files.append(cur)
                hunk = None
                continue
        if ln.startswith("--- "):
            if cur is None or cur["hunks"]:
                cur = {"old": None, "new": None, "hunks": []}
                files.append(cur)
            cur["old"] = ln[4:].split("\t")[0].strip()
        elif ln.startswith("+++ ") and cur is not None:
            cur["new"] = ln[4:].split("\t")[0].strip()
        elif ln.startswith("@@") and cur is not None:
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", ln)
            hunk = {"start": int(m.group(1)) if m else 1, "lines": []}
            cur["hunks"].append(hunk)
        elif hunk is not None and ln[:1] in (" ", "+", "-"):
            hunk["lines"].append(ln)
        elif hunk is not None and ln == "":
            hunk["lines"].append(" ")
    return [f for f in files if f["hunks"] or f.get("new")]


def _target(path, pkg):
    p = re.sub(r"^[ab]/", "", path or "")
    for prefix in ("src/click/", "click/"):
        if p.startswith(prefix):
            return os.path.join(pkg, p[len(prefix):])
    return None


def apply_patch(diff, pkg):
    applied, skipped = [], []
    for f in _parse(diff):
        new_p = f["new"] if f["new"] not in (None, "/dev/null") else f["old"]
        dest = _target(new_p, pkg)
        if dest is None:
            skipped.append(re.sub(r"^[ab]/", "", new_p or "?"))
            continue
        if f["old"] == "/dev/null":
            body = [l[1:] for h in f["hunks"] for l in h["lines"] if l[0] == "+"]
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, "w").write("\n".join(body) + "\n")
            applied.append(os.path.relpath(dest, pkg))
            continue
        if f["new"] == "/dev/null":
            if os.path.exists(dest):
                os.remove(dest)
            applied.append(os.path.relpath(dest, pkg) + " (deleted)")
            continue
        if not os.path.exists(dest):
            raise PatchError("file not found in click 8.5.1: " + os.path.relpath(dest, pkg))
        text = open(dest).read()
        lines = text.split("\n")
        shift = 0
        for n, h in enumerate(f["hunks"], 1):
            old = [l[1:] for l in h["lines"] if l[0] in " -"]
            new = [l[1:] for l in h["lines"] if l[0] in " +"]
            want = h["start"] - 1 + shift
            cands = [i for i in range(len(lines) - len(old) + 1) if lines[i:i + len(old)] == old]
            if not cands:
                cands = [i for i in range(len(lines) - len(old) + 1) if [x.rstrip() for x in lines[i:i + len(old)]] == [x.rstrip() for x in old]]
            if not cands:
                raise PatchError("hunk %d of %s does not apply: the surrounding code differs from click 8.5.1" % (n, os.path.relpath(dest, pkg)))
            i = min(cands, key=lambda c: abs(c - want))
            lines[i:i + len(old)] = new
            shift += len(new) - len(old)
        open(dest, "w").write("\n".join(lines))
        applied.append(os.path.relpath(dest, pkg))
    return applied, skipped


def run(patch, tests_json, f2p_json):
    import pytest
    tests, f2p = json.loads(tests_json), json.loads(f2p_json)
    out = {"applied": [], "skipped": [], "error": None, "results": {}}
    reset()
    try:
        if patch.strip():
            out["applied"], out["skipped"] = apply_patch(patch, _state["pkg"])
    except PatchError as e:
        out["error"] = str(e)
        for t in f2p:
            out["results"][t] = {"ok": False, "msg": "patch did not apply"}
        return json.dumps(out)
    work = "/tmp/work"
    shutil.rmtree(work, ignore_errors=True)
    for rel, body in tests.items():
        p = os.path.join(work, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(body)
    os.chdir(work)
    sys.path.insert(0, work)

    class Plugin:
        def pytest_runtest_logreport(self, report):
            if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
                msg = ""
                if report.outcome == "failed" and report.longrepr is not None:
                    msg = str(report.longrepr).strip().split("\n")[-1][:240]
                out["results"][report.nodeid] = {"ok": report.outcome == "passed", "msg": msg}

    import contextlib, io
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            pytest.main(["-q", "-p", "no:cacheprovider", "--tb=line"] + sorted(tests), plugins=[Plugin()])
    except SystemExit:
        pass
    finally:
        sys.path.remove(work)
    # a collection error (e.g. missing symbol) leaves nothing recorded: count every expected test as failed
    for t in f2p:
        out["results"].setdefault(t, {"ok": False, "msg": "not collected (import or collection error)"})
    return json.dumps(out)
