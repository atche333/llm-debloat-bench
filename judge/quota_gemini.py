"""Find each model's free-tier limits: send tiny requests until the first 429, then print
the quota Google says was exceeded (metric + limit). Usage:
  GEMINI_API_KEY=... python3 judge/quota_gemini.py [max_requests_per_model] [model ...]"""
import json, os, sys, time, urllib.request, urllib.error
KEY = os.environ["GEMINI_API_KEY"]
N = int(sys.argv[1]) if len(sys.argv) > 1 else 15
MODELS = sys.argv[2:] or ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.5-flash"]
BODY = json.dumps({"contents": [{"parts": [{"text": "Reply with the word ok."}]}],
                   "generationConfig": {"maxOutputTokens": 512}}).encode()
for model in MODELS:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={KEY}"
    ok, t0 = 0, time.time()
    for i in range(N):
        try:
            urllib.request.urlopen(urllib.request.Request(url, data=BODY, headers={"content-type": "application/json"}), timeout=60).read()
            ok += 1
        except urllib.error.HTTPError as e:
            err = json.loads(e.read() or b"{}").get("error", {})
            quotas = []
            for d in err.get("details", []):
                for v in d.get("violations", []):
                    quotas.append(f"{v.get('quotaId') or v.get('quotaMetric')} limit={v.get('quotaValue')}")
                if d.get("retryDelay"):
                    quotas.append("retry after " + d["retryDelay"])
            print(f"{model:26s} {ok} ok, then HTTP {e.code}: {'; '.join(quotas) or err.get('message', '')[:150]}")
            break
        except Exception as e:
            print(f"{model:26s} {ok} ok, then {type(e).__name__}"); break
    else:
        print(f"{model:26s} {ok}/{N} ok in {time.time() - t0:.0f}s, no limit hit yet")
