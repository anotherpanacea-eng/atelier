"""Call Nano Banana 3 (Gemini API) once and log the call, failed or not. Stdlib only.

    GEMINI_API_KEY=... python3 gen.py --prompt prompt.txt --out out.png --log calls.jsonl \
        [--image in.png[=gen/layer.png] ...] [--city CITY_DIR --class E2 --as gen/base.png]
        [--layer-through PASS] [--route NAME]

Every call appends one record to ``--log``. With ``--city`` the output is also copied into the
city folder as ``--as`` and the record is appended to its ``generations.json`` in the format
``python -m atelier.bench.enhanced check`` reads, with each ``--image IN=gen/NAME`` copied into
the folder and logged as kept there (a retry may keep the same file again; a different file
under the same name is refused). Every destination is checked before the request is sent, and
every request that was sent is logged, even if saving its output then fails.
"""
import argparse, base64, hashlib, http.client, json, mimetypes, os, shutil, sys, time, urllib.error, urllib.request

MODEL = "gemini-nano-banana-3"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"


def sha(b):
    return hashlib.sha256(b).hexdigest()


ap = argparse.ArgumentParser()
ap.add_argument("--prompt", required=True, help="a file holding the prompt")
ap.add_argument("--out", required=True, help="output path; the extension follows the reply's type")
ap.add_argument("--image", action="append", default=[], metavar="IN[=gen/NAME]")
ap.add_argument("--aspect", default="16:9")
ap.add_argument("--size", default="2K")
ap.add_argument("--log", required=True, help="JSON Lines file every call is appended to")
ap.add_argument("--tag", default="")
ap.add_argument("--route", default="gemini-api")
ap.add_argument("--city", help="a city folder whose generations.json gets the record")
ap.add_argument("--class", dest="cls", choices=("E1", "E2", "E3"))
ap.add_argument("--as", dest="as_name", help="where the output goes in the city folder, under gen/")
ap.add_argument("--layer-through", help="E3: the last pass of the code layer that was sent")
ap.add_argument("--unused", action="store_true", help="log the call as not used by the picture")
a = ap.parse_args()


def under_gen(name):
    parts = name.split("/")
    return ("\\" not in name and len(parts) >= 2 and parts[0] == "gen" and ".." not in parts
            and "" not in parts and not os.path.isabs(name))


if a.city and not (a.cls and a.as_name and under_gen(a.as_name)):
    ap.error("--city needs --class and --as gen/NAME")
if a.cls == "E3" and a.city and not a.layer_through:
    ap.error("an E3 call needs --layer-through")

prompt = open(a.prompt, encoding="utf-8").read()
parts, inputs = [{"text": prompt}], []
for spec in a.image:
    path, _, kept = spec.partition("=")
    b = open(path, "rb").read()
    rec = {"file": os.path.basename(path), "sha256": sha(b)}
    if kept:
        if not (a.city and under_gen(kept)):
            ap.error(f"{spec}: a kept input needs --city and a name under gen/")
        dest = os.path.join(a.city, kept)
        if os.path.exists(dest) and sha(open(dest, "rb").read()) != rec["sha256"]:
            ap.error(f"{dest} already holds a different file")
        if any(r.get("kept_as") == kept and r["sha256"] != rec["sha256"] for _, r in inputs):
            ap.error(f"two different inputs are kept as {kept}")
        rec["kept_as"] = kept
    inputs.append((path, rec))
    mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
    parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(b).decode()}})

EXTS = (".png", ".jpg", ".webp", ".bin")
for base in [os.path.splitext(a.out)[0]] + ([os.path.join(a.city, os.path.splitext(a.as_name)[0])] if a.city else []):
    for ext in EXTS:
        if os.path.exists(base + ext):
            ap.error(f"{base + ext} exists: outputs are never overwritten")

for log_file in [a.log] + ([os.path.join(a.city, "generations.json")] if a.city else []):
    folder = os.path.dirname(os.path.abspath(log_file))
    if a.city and log_file != a.log:
        os.makedirs(folder, exist_ok=True)
    if not os.path.isdir(folder) or not os.access(folder, os.W_OK):
        ap.error(f"cannot write the log {log_file}")

for path, rec in inputs:     # kept inputs go in before the call, so every record's files exist
    dest = os.path.join(a.city, rec["kept_as"]) if "kept_as" in rec else None
    if dest and not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(path, dest)

record = {"tag": a.tag, "model": MODEL, "route": a.route,
          "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "aspect": a.aspect, "size": a.size, "prompt": prompt, "inputs": [r for _, r in inputs],
          "used": not a.unused}


def finish(rec, code):
    with open(a.log, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    if a.city:
        if a.cls == "E3" and a.layer_through:
            rec_log_extra = {"layer_through": a.layer_through}
        else:
            rec_log_extra = {}
        os.makedirs(a.city, exist_ok=True)
        log_path = os.path.join(a.city, "generations.json")
        log = (json.load(open(log_path, encoding="utf-8")) if os.path.exists(log_path)
               else {"class": a.cls, "generations": []})
        log["generations"].append(rec)
        log.update(rec_log_extra)
        with open(log_path, "w", encoding="utf-8") as f:
            json.dump(log, f, indent=1)
    sys.exit(code)


body = {"contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseModalities": ["IMAGE"],
                             "imageConfig": {"aspectRatio": a.aspect, "imageSize": a.size}}}
req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                             headers={"Content-Type": "application/json",
                                      "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=170) as r:
        raw = r.read()
    resp = json.loads(raw)
    if not isinstance(resp, dict):
        raise ValueError("the reply is not a JSON object")
except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, ValueError) as e:
    record.update(used=False, seconds=round(time.time() - t0, 1),
                  error=f"{getattr(e, 'code', '')} {str(e)[:300]}".strip())
    print("FAILED", record["error"])
    finish(record, 1)
record["seconds"] = round(time.time() - t0, 1)
img, text, problem = None, [], "no image in the reply"
try:
    for c in resp.get("candidates", []):
        for p in c.get("content", {}).get("parts", []):
            d = p.get("inlineData") or p.get("inline_data")
            if d:
                img = (d.get("mimeType") or d.get("mime_type"), base64.b64decode(d["data"]))
            elif "text" in p:
                text.append(p["text"])
except (AttributeError, KeyError, TypeError, ValueError) as e:
    img, problem = None, f"the reply could not be read: {e}"
record["usage"], record["model_text"] = resp.get("usageMetadata", {}), text
if not img:
    record.update(used=False, error=problem)
    print("NO IMAGE", json.dumps(resp)[:1500])
    finish(record, 1)
ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(img[0], ".bin")
out = os.path.splitext(a.out)[0] + ext
record["output"] = {"file": os.path.basename(out), "mime": img[0], "sha256": sha(img[1])}
try:
    with open(out, "xb") as f:      # never overwrite an earlier output
        f.write(img[1])
    if a.city:
        target = os.path.splitext(a.as_name)[0] + ext
        os.makedirs(os.path.join(a.city, os.path.dirname(target)), exist_ok=True)
        with open(os.path.join(a.city, target), "xb") as f:
            f.write(img[1])
        record["output"]["file"] = target
except OSError as e:     # the call was paid for: log it, with the hash of what came back
    record.update(used=False, error=f"saving the output failed: {e}")
    record["output"]["missing"] = True
    print("SAVE FAILED", e)
    finish(record, 1)
print(json.dumps({"out": out, "sec": record["seconds"], "usage": record["usage"]}))
finish(record, 0)
