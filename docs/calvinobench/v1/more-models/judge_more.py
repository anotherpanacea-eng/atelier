"""CalvinoBench "more models" judging: each new painter against fixed v1 anchors.

Same judge call as tools/calvino_judge.py (atelier, branch claude/calvino-judge): one sandboxed
`claude -p` per pair, frozen rubric v0 (everything before ## Calibration), v1 brief feeling and
medium, letters fixed by the same hash rule, Read limited to the temp folder. Only the pair
schedule differs: new painter vs anchor, anchor by anchor, so a partial run is still usable.

Usage: python3 judge_more.py --anchors neon,fable,astra,sol --new sonnet,haiku,... [--limit N]
Writes pairs/<city>--<a>--<b>.json (a, b sorted), and board.json via --fit.
"""
import argparse, hashlib, json, math, random, re, shutil, subprocess, sys, tempfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
BRIEFS = KIT / "briefs"
ENTRIES = KIT / "entries"
RUBRIC = KIT / "rubric-v0.md"
PAIRS = KIT / "pairs"
MODEL = "claude-sonnet-5-5"


def cities():
    return [f.stem.split("-", 1)[1] for f in sorted(BRIEFS.glob("[0-9][0-9]-*.md"))]


def brief(city):
    f = next(BRIEFS.glob(f"[0-9][0-9]-{city}.md"))
    text = f.read_text(encoding="utf-8")
    return (re.search(r"\*\*Feeling in one line:\*\* (.*)", text).group(1),
            re.search(r"\*\*Medium:\*\* (.*)", text).group(1))


def prompt(city, names):
    feel, medium = brief(city)
    rubric = RUBRIC.read_text(encoding="utf-8").split("## Calibration")[0]
    pics = "\n".join(f"Picture {n.split('.')[0]}: {n}" for n in names)
    return (f"{rubric}\n\n## This city\n\nFeeling: {feel}\nMedium: {medium}\n\n"
            f"Open each picture in this folder with your Read tool and look at it at full size:\n"
            f"{pics}\n\nAnswer with the JSON object only.")


def valid(answer, letters):
    s = answer.get("scores")
    return (answer.get("pick") in letters + ["tie"] and isinstance(s, dict) and set(s) == set(letters)
            and all(isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 10 for v in s.values()))


def ask(city, pics):
    letters = sorted(pics)
    with tempfile.TemporaryDirectory(prefix="calvino-judge-") as tmp:
        names = []
        for L in letters:
            shutil.copyfile(pics[L], Path(tmp) / f"{L}.jpg")
            names.append(f"{L}.jpg")
        cmd = ["claude", "-p", prompt(city, names), "--model", MODEL,
               "--allowedTools", "Read(./**)", "--output-format", "json"]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=900, cwd=tmp)
    try:
        out = json.loads(res.stdout)
    except ValueError:
        out = {}
    if res.returncode != 0 or out.get("is_error"):
        sys.exit(f"{city}: the CLI failed, stopping ({(out.get('result') or res.stderr).strip()[:200]})")
    try:
        answer = json.loads(re.search(r"\{.*\}", out["result"], re.S).group(0))
    except Exception as exc:
        print(f"{city}: no answer ({exc})", file=sys.stderr)
        return None, out
    return (answer if valid(answer, letters) else None), out


def v1_done():
    return {(r["city"], frozenset((r["painter_a"], r["painter_b"])))
            for r in json.loads((KIT / "pairs.json").read_text())}


def schedule(anchors, new):
    seen = v1_done()
    for anchor in anchors:
        for city in cities():
            a_pic = ENTRIES / anchor / f"{city}.jpg"
            if not a_pic.exists():
                continue
            for n in new:
                n_pic = ENTRIES / n / f"{city}.jpg"
                if n_pic.exists() and (city, frozenset((anchor, n))) not in seen:
                    yield city, anchor, n


def judge(args):
    PAIRS.mkdir(exist_ok=True)
    done = 0
    for city, anchor, n in schedule(args.anchors.split(","), args.new.split(",")):
        a, b = sorted([anchor, n])
        dest = PAIRS / f"{city}--{a}--{b}.json"
        if dest.exists():
            continue
        pair = [a, b]
        if int(hashlib.sha1(f"{city}:{a}:{b}".encode()).hexdigest(), 16) % 2:
            pair.reverse()
        pics = {L: ENTRIES / p / f"{city}.jpg" for L, p in zip("AB", pair)}
        answer, raw = ask(city, pics)
        if answer is None:
            continue
        who = dict(zip("AB", pair))
        usage = raw.get("usage", {})
        dest.write_text(json.dumps({"id": dest.stem, "city": city, "model": MODEL, "painters": who,
                                    "cost_usd": raw.get("total_cost_usd"), "usage": usage, **answer}, indent=1))
        print(dest.stem, who.get(answer["pick"], "tie"), flush=True)
        done += 1
        if args.limit and done >= args.limit:
            break


def elo(pairs, iters=500, prior=1.0):
    """atelier.bench.calvino.elo, copied: Bradley-Terry by MM iterations, Elo scale, mean 1500."""
    from collections import Counter
    names = sorted({n for pair in pairs for n in pair})
    if not names:
        return {}
    wins = Counter(w for w, _ in pairs)
    games = Counter(frozenset(p) for p in pairs)
    s = {n: 1.0 for n in names}
    for _ in range(iters):
        new = {}
        for n in names:
            denom = sum(g / (s[n] + s[m]) for pair, g in games.items() if n in pair
                        for m in pair if m != n) + prior / (s[n] + 1.0)
            new[n] = (wins[n] + prior / 2) / denom
        mean = math.exp(sum(math.log(v) for v in new.values()) / len(new))
        s = {n: v / mean for n, v in new.items()}
    return {n: round(1500 + 400 * math.log10(s[n])) for n in names}


def fit(args):
    v1 = json.loads((KIT / "pairs.json").read_text())
    rows = [(r["city"], r["winner"], r["painter_b"] if r["winner"] == r["painter_a"] else r["painter_a"])
            for r in v1 if r.get("winner") in (r["painter_a"], r["painter_b"])]
    new = []
    scores = {}
    for f in sorted(PAIRS.glob("*.json")):
        a = json.loads(f.read_text())
        for L, n in a["painters"].items():
            scores.setdefault(n, []).append(a["scores"][L])
        if a["pick"] == "tie":
            continue
        w = a["painters"][a["pick"]]
        new.append((a["city"], w, next(n for n in a["painters"].values() if n != w)))
    allp = rows + new
    board = {"elo": elo([(w, l) for _, w, l in allp]), "new_pairs": len(new), "v1_pairs": len(rows)}
    rng = random.Random(1)
    cs = sorted({c for c, _, _ in allp})
    by = {c: [(w, l) for cc, w, l in allp if cc == c] for c in cs}
    samples = []
    for _ in range(args.boot):
        pick = [rng.choice(cs) for _ in cs]
        samples.append(elo([p for c in pick for p in by[c]], iters=200))
    board["elo_ci"] = {n: [sorted(s.get(n, 0) for s in samples)[int(.025 * args.boot)],
                           sorted(s.get(n, 0) for s in samples)[int(.975 * args.boot) - 1]]
                       for n in board["elo"]}
    wins = {}
    for _, w, l in new:
        wins.setdefault(w, [0, 0]); wins.setdefault(l, [0, 0])
        wins[w][0] += 1; wins[w][1] += 1; wins[l][1] += 1
    board["won_new_pairs"] = wins
    board["mean_score_new_pairs"] = {n: round(sum(v) / len(v), 2) for n, v in scores.items()}
    (KIT / "board.json").write_text(json.dumps(board, indent=1))
    for n, e in sorted(board["elo"].items(), key=lambda x: -x[1]):
        print(f"{n:10} {e:5}  {board['elo_ci'][n]}  {wins.get(n, '')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--anchors", default="neon,fable,astra,sol")
    ap.add_argument("--new", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--boot", type=int, default=300)
    args = ap.parse_args()
    fit(args) if args.fit else judge(args)
