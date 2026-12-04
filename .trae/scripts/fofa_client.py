#!/usr/bin/env python3
# FOFA API 客户端（限速 + 多页 + 缓存）
# 用法: python fofa_client.py 'domain="example.com"' --pages 2 --size 100
# 环境变量: FOFA_KEY=<你的 FOFA API key>

import argparse, base64, hashlib, json, os, sys, time, urllib.error, urllib.parse, urllib.request

KEY = os.environ.get("FOFA_KEY", "")
API = "https://fofa.info/api/v1/search/all"
FIELDS = "host,ip,port,title,domain,server,protocol"


def fetch(query, page, size, timeout=30):
    if not KEY:
        print("FOFA_KEY not set", file=sys.stderr)
        return None, None
    qs = urllib.parse.urlencode({
        "key": KEY,
        "qbase64": base64.b64encode(query.encode()).decode(),
        "size": size, "page": page, "fields": FIELDS,
    })
    req = urllib.request.Request(API + "?" + qs, headers={"User-Agent": "redteam-recon/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--pages", type=int, default=2)
    ap.add_argument("--size", type=int, default=100)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    slug = hashlib.md5(args.query.encode()).hexdigest()[:8]
    out = args.out or f"runs/fofa-{slug}.jsonl"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    if os.path.exists(out) and os.path.getsize(out) > 0:
        print(f"[cache] {out} exists", file=sys.stderr)
        return 0

    rows, last_ts = [], 0.0
    for page in range(1, args.pages + 1):
        wait = args.interval - (time.time() - last_ts)
        if wait > 0:
            time.sleep(wait)
        status, data = fetch(args.query, page, args.size)
        if data is None or data.get("error"):
            break
        results = data.get("results") or []
        for item in results:
            if isinstance(item, str):
                item = [item]
            rows.append({
                "host": item[0] if len(item) > 0 else "",
                "ip": item[1] if len(item) > 1 else "",
                "port": item[2] if len(item) > 2 else "",
                "title": item[3] if len(item) > 3 else "",
                "domain": item[4] if len(item) > 4 else "",
                "server": item[5] if len(item) > 5 else "",
                "protocol": item[6] if len(item) > 6 else "",
            })
        if len(results) < args.size:
            break

    with open(out, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"[done] {len(rows)} assets -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
