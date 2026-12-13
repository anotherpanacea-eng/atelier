"""CalvinoBench extra Gemini painters (Carbon, Hydrogen), text-only, Mac, 2026-12-12.
Mirrors the Neon High / Astra 6.3 harness: Neon round 1's INSTR unchanged, then the v1 packet (atelier main
3dfdf4d). agy from a fresh empty temp folder whose AGENTS.md says "no tools". One repair, in the same
conversation, with the traceback. Render `python -I draw.py --seed 1 --out picture.png`, byte-identical rerun.
  python3 gemini_harness.py MODEL_ID LABEL city [city ...]     resumable (skips a city with done.json)"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, time, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
AGY = str(Path.home() / ".local/bin/agy")
PY = str(Path.home() / ".venvs/calvino/bin/python")
INSTR = ("You are a painter who paints in code. Write one complete Python program, draw.py, using only numpy, PIL and scipy, "
         "that follows the packet below exactly, including the ledger shape. --seed defaults to 1. You cannot see study images; "
         "work from the packet's words. Avoid scattered separate marks that never become a place, and avoid glossy greeting-card "
         "finish (no airbrush gradients, clip-art outlines or glow). Reply with the whole program in one fenced python block.")


def log(run, msg):
    line = f"{datetime.datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    with open(run / "run.log", "a", encoding="utf-8") as f: f.write(line + "\n")


def agy(model, prompt, conv=None):
    work = tempfile.mkdtemp(prefix="cb-agy-")
    Path(work, "AGENTS.md").write_text("Answer in text only. Use no tools: do not read, write or run anything.\n")
    cmd = [AGY, "--model", model, "--output-format", "json"] + (["--conversation", conv] if conv else [])
    t0 = time.time()
    p = subprocess.run(cmd, input=prompt, text=True, capture_output=True, cwd=work, timeout=3600)
    shutil.rmtree(work, ignore_errors=True)
    try: j = json.loads(p.stdout)
    except ValueError: j = {}
    text = j.get("result") or j.get("response") or j.get("text") or p.stdout
    return text, {"exit": p.returncode, "gen_s": round(time.time() - t0, 1),
                  "conversation": j.get("conversation_id") or j.get("conversationId") or j.get("session_id"),
                  "usage": j.get("usage") or j.get("stats"), "stderr_tail": p.stderr[-600:] if p.returncode else ""}


def extract(text):
    m = re.findall(r"```(?:python|py)\s*\n(.*?)```", text or "", re.S)
    return max(m, key=len) if m else None


def execute(code, out="picture.png"):
    work = Path(tempfile.mkdtemp(prefix="cb-run-")); (work / "draw.py").write_text(code, encoding="utf-8")
    t0 = time.time()
    try:
        p = subprocess.run([PY, "-I", "draw.py", "--seed", "1", "--out", out], cwd=work, capture_output=True, text=True, timeout=900)
        rc, o, e = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        rc, o, e = "TIMEOUT", "", "TimeoutExpired: the program ran over the 900 s limit"
    return rc, round(time.time() - t0, 1), o, e, work


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def city(run, model, name):
    d = run / name; d.mkdir(parents=True, exist_ok=True)
    if (d / "done.json").exists(): log(run, f"{name}: done, skip"); return
    prompt = INSTR + "\n\n---\n\n" + (HERE / "packets" / name / "PACKET.md").read_text(encoding="utf-8")
    (d / "prompt.md").write_text(prompt, encoding="utf-8")
    rec = {"city": name, "model": model, "calls": [], "t_start": datetime.datetime.now().isoformat(timespec="seconds")}
    t_city = time.time(); ok = False; conv = None; ask = prompt
    for attempt in ("first", "repair"):
        text, meta = agy(model, ask, None)  # agy --conversation did not carry the first reply (input tokens fell), so the repair is a fresh call with prompt + code + traceback (Astra's method)
        conv = conv or meta.get("conversation")
        (d / f"reply-{attempt}.md").write_text(text or "", encoding="utf-8")
        code = extract(text)
        call = {"attempt": attempt, **meta}
        if not code:
            call["result"] = "NO CODE"; rec["calls"].append(call); log(run, f"{name} {attempt}: NO CODE {meta}")
            if attempt == "first":
                ask = prompt if not conv else "Your reply had no program. Reply with the complete draw.py in one ```python fenced block."
                continue
            break
        (d / f"draw-{attempt}.py").write_text(code, encoding="utf-8")
        rc, rw, o, e, work = execute(code)
        ok = rc == 0 and (work / "picture.png").exists()
        (d / f"run-{attempt}.log").write_text(json.dumps({"rc": rc, "wall_s": rw, "ok": ok}) + "\n--- stdout\n" + o[-3000:] + "\n--- stderr\n" + e[-6000:])
        call.update(result="ok" if ok else "crash", run_wall_s=rw); rec["calls"].append(call)
        log(run, f"{name} {attempt}: gen {meta['gen_s']}s run {call['result']} {rw}s")
        if ok:
            for f in work.iterdir():
                if f.is_file(): shutil.copy(f, d / f.name)
            shutil.rmtree(work, ignore_errors=True)
            rc2, rw2, _, e2, work2 = execute(code, "picture-rerun.png")
            p2 = work2 / "picture-rerun.png"
            same = rc2 == 0 and p2.exists() and sha(p2) == sha(d / "picture.png")
            rec["rerun"] = {"rc": rc2, "byte_identical": same, "sha256": sha(d / "picture.png")[:16], "err_tail": "" if same else e2[-400:]}
            shutil.rmtree(work2, ignore_errors=True)
            break
        tb = (e[-5000:] or o[-2000:]); shutil.rmtree(work, ignore_errors=True)
        ask = ("I ran your program with `python draw.py --seed 1 --out picture.png` (Python 3, numpy, Pillow, scipy) in an empty folder. It failed:\n\n```\n"
               + tb + "\n```\n\nFix it. Reply with the complete corrected program in one ```python fenced block.")
        if True:
            ask = prompt + "\n\n---\nYou wrote this program for the picture above:\n\n```python\n" + code + "\n```\n\n" + ask
    rec["status"] = "ok" if ok else "failed"
    rec["city_minutes"] = round((time.time() - t_city) / 60, 1)
    (d / "done.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    log(run, f"{name}: {rec['status']} in {rec['city_minutes']} min")


if __name__ == "__main__":
    model, label, cities = sys.argv[1], sys.argv[2], sys.argv[3:]
    run = HERE / label; run.mkdir(exist_ok=True)
    for n in cities: city(run, model, n)
    log(run, "ALL DONE")
