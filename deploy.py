#!/usr/bin/env python3
"""Deploy Sirty (index.html + worker.js + demo/*.webp) as a Cloudflare Worker named `sirty`.

The page is one static HTML file embedded in the worker. The six template
demo images live in a Workers KV namespace (`sirty-demo`) and are served
under /demo/ — embedding them in the worker code would exceed the
connector CLI's argument-size limit. Uses the Muse Cloudflare connector
CLI. No secrets in this file.
"""
import base64
import gzip
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent
WORKER_NAME = "sirty"
KV_TITLE = "sirty-demo"


def execute(code):
    out = subprocess.run(
        ["/opt/hatch/bin/cloudflare", "execute", "--arguments-json",
         json.dumps({"code": code})],
        capture_output=True, text=True, timeout=300,
    )
    if out.returncode != 0:
        print(out.stdout[-1500:])
        print(out.stderr[-1500:])
        raise SystemExit("cloudflare execute failed")
    envelope = json.loads(out.stdout)
    return json.loads(envelope["content"][0]["text"])


def ensure_namespace():
    code = f"""async () => {{
      const list = await cloudflare.request({{ method: "GET",
        path: `/accounts/${{accountId}}/storage/kv/namespaces` }});
      const found = (list.result || []).find(n => n.title === "{KV_TITLE}");
      if (found) return {{ id: found.id, created: false }};
      const made = await cloudflare.request({{ method: "POST",
        path: `/accounts/${{accountId}}/storage/kv/namespaces`,
        body: {{ title: "{KV_TITLE}" }} }});
      return {{ id: made.result.id, created: true }};
    }}"""
    result = execute(code)
    print("kv namespace:", result)
    return result["id"]


def upload_demo_images(namespace_id):
    for f in sorted((ROOT / "demo").glob("*.webp")):
        b64 = base64.b64encode(f.read_bytes()).decode()
        code = f"""async () => {{
          const bytes = Uint8Array.from(atob({json.dumps(b64)}), c => c.charCodeAt(0));
          const up = await cloudflare.request({{ method: "PUT",
            path: `/accounts/${{accountId}}/storage/kv/namespaces/{namespace_id}/values/{f.name}`,
            body: bytes, contentType: "image/webp" }});
          return {{ key: "{f.name}", success: up.success, bytes: bytes.length }};
        }}"""
        print("kv put:", execute(code))


def upload_worker(namespace_id):
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    worker_src = (ROOT / "worker.js").read_text(encoding="utf-8")
    assert "__SIRTY_HTML_GZ_B64__" in worker_src
    # The connector CLI has an argument-size limit, so the page ships
    # gzip-compressed inside the worker and is decompressed at runtime.
    html_b64 = base64.b64encode(
        gzip.compress(html.encode("utf-8"), 9)).decode()
    worker = worker_src.replace("__SIRTY_HTML_GZ_B64__", html_b64)
    code = f"""async () => {{
      const settings = await cloudflare.request({{ method: "GET",
        path: `/accounts/${{accountId}}/workers/scripts/{WORKER_NAME}/settings` }});
      const metadata = {{ main_module: "worker.js", compatibility_date: "2026-12-01",
        bindings: [{{ type: "kv_namespace", name: "DEMO",
                      namespace_id: "{namespace_id}" }},
                   {{ type: "durable_object_namespace", name: "CODES",
                      class_name: "SirtyCodes" }}] }};
      if (!(settings.result && settings.result.migration_tag)) {{
        metadata.migrations = {{ new_tag: "v1",
          new_sqlite_classes: ["SirtyCodes"] }};
      }}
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
    print("worker:", execute(code))


def main():
    namespace_id = ensure_namespace()
    upload_demo_images(namespace_id)
    upload_worker(namespace_id)


if __name__ == "__main__":
    main()
