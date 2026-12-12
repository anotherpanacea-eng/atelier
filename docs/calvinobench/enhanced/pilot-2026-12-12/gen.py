"""Call Nano Banana 3 (Gemini API) once and log the call. Stdlib only.

    GEMINI_API_KEY=... python3 gen.py --prompt prompt.txt --out out.png [--image in.png ...] --log generations.jsonl
"""
import argparse, base64, hashlib, json, os, sys, time, urllib.request

MODEL = "gemini-nano-banana-3"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

def sha(b): return hashlib.sha256(b).hexdigest()

ap = argparse.ArgumentParser()
ap.add_argument("--prompt", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--image", action="append", default=[])
ap.add_argument("--aspect", default="16:9")
ap.add_argument("--size", default="2K")
ap.add_argument("--log", required=True)
ap.add_argument("--tag", default="")
a = ap.parse_args()
prompt = open(a.prompt, encoding="utf-8").read()
parts = [{"text": prompt}]
inputs = []
for p in a.image:
    b = open(p, "rb").read()
    inputs.append({"file": os.path.basename(p), "sha256": sha(b)})
    parts.append({"inline_data": {"mime_type": "image/png", "data": base64.b64encode(b).decode()}})
body = {"contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseModalities": ["IMAGE"],
                             "imageConfig": {"aspectRatio": a.aspect, "imageSize": a.size}}}
req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                             headers={"Content-Type": "application/json",
                                      "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=170) as r:
        resp = json.load(r)
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read()[:800].decode(errors="replace")); sys.exit(1)
dt = round(time.time() - t0, 1)
img = None; text = []
for c in resp.get("candidates", []):
    for p in c.get("content", {}).get("parts", []):
        d = p.get("inlineData") or p.get("inline_data")
        if d: img = (d.get("mimeType") or d.get("mime_type"), base64.b64decode(d["data"]))
        elif "text" in p: text.append(p["text"])
if not img:
    print("NO IMAGE", json.dumps(resp)[:1500]); sys.exit(1)
ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}.get(img[0], ".bin")
out = os.path.splitext(a.out)[0] + ext
open(out, "wb").write(img[1])
rec = {"tag": a.tag, "model": MODEL, "route": "gemini-api (Mac keychain key)", "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "seconds": dt, "aspect": a.aspect, "size": a.size, "prompt": prompt, "inputs": inputs,
       "output": {"file": os.path.basename(out), "mime": img[0], "sha256": sha(img[1])},
       "usage": resp.get("usageMetadata", {}), "model_text": text}
with open(a.log, "a") as f: f.write(json.dumps(rec) + "\n")
print(json.dumps({"out": out, "sec": dt, "usage": rec["usage"]}))
