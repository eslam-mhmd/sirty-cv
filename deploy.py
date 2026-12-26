#!/usr/bin/env python3
"""Deploy Sirty (index.html) as a Cloudflare Worker named `sirty`.

The whole site is one static HTML file; the worker just serves it.
Uses the Muse Cloudflare connector CLI. No secrets in this file.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent
WORKER_NAME = "sirty"


def main():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    worker = (
        "const HTML = " + json.dumps(html, ensure_ascii=False) + ";\n"
        "export default { async fetch() {\n"
        "  return new Response(HTML, { headers: {\n"
        "    'content-type': 'text/html; charset=utf-8',\n"
        "    'cache-control': 'public, max-age=300'\n"
        "  }});\n"
        "}};\n"
    )
    code = f"""async () => {{
      const metadata = {{ main_module: "worker.js", compatibility_date: "2026-12-01" }};
      const form = new FormData();
      form.append("metadata", new Blob([JSON.stringify(metadata)], {{ type: "application/json" }}));
      form.append("worker.js", new Blob([{json.dumps(worker)}], {{ type: "application/javascript+module" }}), "worker.js");
      const up = await cloudflare.request({{ method: "PUT",
        path: `/accounts/${{accountId}}/workers/scripts/{WORKER_NAME}`, body: form }});
      const sub = await cloudflare.request({{ method: "POST",
        path: `/accounts/${{accountId}}/workers/scripts/{WORKER_NAME}/subdomain`,
        body: {{ enabled: true }} }});
      return {{ uploaded: up.success, id: up.result && up.result.id,
                subdomain_enabled: sub.success, bytes: {len(worker)} }};
    }}"""
    out = subprocess.run(
        ["/opt/hatch/bin/cloudflare", "execute", "--arguments-json",
         json.dumps({"code": code})],
        capture_output=True, text=True, timeout=300,
    )
    print(out.stdout[-1500:])
    if out.returncode != 0:
        print(out.stderr[-1500:])
        raise SystemExit("deploy failed")


if __name__ == "__main__":
    main()
