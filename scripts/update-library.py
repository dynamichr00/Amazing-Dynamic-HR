import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse

event_path = os.environ.get("GITHUB_EVENT_PATH")
if not event_path:
    raise SystemExit("Missing GitHub event payload")

event = json.loads(Path(event_path).read_text(encoding="utf-8"))
issue = event.get("issue", {})
body = issue.get("body") or ""

def field(name):
    pattern = rf"(?ims)^###\s+{re.escape(name)}\s*\n(.*?)(?=^###\s+|\Z)"
    match = re.search(pattern, body)
    value = match.group(1).strip() if match else ""
    return "" if value.lower() in ("_no response_", "n/a") else value

action = field("Action").lower()
doc_id = field("Document ID")
title = field("Document title")
description = field("Description")
url = field("Public document link")

catalog_path = Path("library.json")
catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
docs = catalog.setdefault("documents", [])

def valid_url(value):
    parsed = urlparse(value)
    return parsed.scheme in ("https", "http") and bool(parsed.netloc)

if action == "add a document":
    if not title or not description or not valid_url(url):
        raise SystemExit("Add requires a title, description, and a public http(s) link.")
    new_id = f"community-{issue.get('number')}"
    if any(d.get("id") == new_id for d in docs):
        raise SystemExit("This submission has already been processed.")
    docs.append({
        "id": new_id,
        "title": title[:180],
        "description": description[:500],
        "url": url,
        "submitted_by": (issue.get("user") or {}).get("login", "unknown")
    })
elif action == "update a document":
    if not doc_id:
        raise SystemExit("Update requires a Document ID.")
    target = next((d for d in docs if d.get("id") == doc_id), None)
    if target is None:
        raise SystemExit("Document ID was not found.")
    if title:
        target["title"] = title[:180]
    if description:
        target["description"] = description[:500]
    if url:
        if not valid_url(url):
            raise SystemExit("The replacement link must be a public http(s) URL.")
        target["url"] = url
    if not (title or description or url):
        raise SystemExit("Provide at least one field to update.")
elif action == "delete a document":
    if not doc_id:
        raise SystemExit("Delete requires a Document ID.")
    before = len(docs)
    catalog["documents"] = [d for d in docs if d.get("id") != doc_id]
    if len(catalog["documents"]) == before:
        raise SystemExit("Document ID was not found.")
else:
    raise SystemExit("Choose Add a document, Update a document, or Delete a document.")

catalog["documents"] = sorted(catalog["documents"], key=lambda d: d.get("title", "").casefold())
catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], check=True)
subprocess.run(["git", "add", "library.json"], check=True)
subprocess.run(["git", "commit", "-m", f"Public library: {action}"], check=True)
subprocess.run(["git", "push"], check=True)
