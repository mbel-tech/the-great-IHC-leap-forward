"""The upload relay: one endpoint that turns a contribution into a pull request.

Runs as a Hugging Face Docker Space. The owner's write token lives in the
Space's secrets (HF_TOKEN) and is used for exactly one thing: opening a pull
request that ADDS files to the dataset. Nothing here can change or delete a
file already in the dataset, and nothing is merged without the owner.

Environment (Space secrets / variables):
  HF_TOKEN            write token of the dataset's owner (secret)
  DATASET             the dataset repo id, e.g. my-lab/ihc-brain-sections
  CONTRIBUTOR_CODES   comma-separated codes handed to contributing labs (secret)
  MAX_MB              largest upload accepted, default 200
  PER_HOUR            uploads per code per hour, default 20

Problem reports (POST /report, see report.py), independent of the above:
  GITHUB_TOKEN        fine-grained token: Issues read/write on REPORT_REPO only (secret)
  REPORT_REPO         the private repository the issues go to, e.g. my-lab/ihc-crash-reports
  REPORTS_PER_HOUR    reports per sender per hour, default 10
  REPORTS_PER_DAY     reports in all per day, default 200
"""

import os
import threading
import time

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool

import contrib
import report as RP

DATASET = os.environ.get("DATASET", "")
CODES = {c.strip() for c in os.environ.get("CONTRIBUTOR_CODES", "").split(",") if c.strip()}
MAX_BYTES = int(float(os.environ.get("MAX_MB", "200")) * 2 ** 20)
LIMIT = contrib.RateLimit(int(os.environ.get("PER_HOUR", "20")))
EXISTING_TTL_S = 300
REPORT_REPO = os.environ.get("REPORT_REPO", "")
REPORT_LIMITS = RP.Limits(int(os.environ.get("REPORTS_PER_HOUR", "10")),
                          int(os.environ.get("REPORTS_PER_DAY", "200")))

app = FastAPI(title="Training dataset upload relay")


def hf_api():
    from huggingface_hub import HfApi
    return HfApi(token=os.environ.get("HF_TOKEN"))


_existing = {"at": 0.0, "files": set()}
_lock = threading.Lock()


def existing_files(api):
    """The dataset's files on its main branch, cached for five minutes."""
    with _lock:
        if time.monotonic() - _existing["at"] > EXISTING_TTL_S:
            _existing["files"] = set(api.list_repo_files(DATASET, repo_type="dataset"))
            _existing["at"] = time.monotonic()
        return _existing["files"]


@app.get("/")
def hello():
    return {"relay": "ok", "dataset": DATASET,
            "reports": bool(REPORT_REPO and os.environ.get("GITHUB_TOKEN"))}


def github():
    return RP.GitHub(os.environ.get("GITHUB_TOKEN", ""), REPORT_REPO)


def _sender(request):
    # Render and Spaces sit behind a proxy that APPENDS the address it saw to
    # X-Forwarded-For, so the last entry is the one a sender cannot choose
    # (anything to its left they may have written themselves). Used only for
    # the hourly cap, hashed, in memory.
    fwd = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    return fwd[-1] if fwd else (request.client.host if request.client else "?")


async def _read_capped(request, limit):
    """The body, refusing past `limit` bytes as they arrive (a chunked request
    has no Content-Length to check first)."""
    got = bytearray()
    async for chunk in request.stream():
        got += chunk
        if len(got) > limit:
            raise HTTPException(413, "the report is too large")
    return bytes(got)


@app.post("/report")
async def report(request: Request):
    if not REPORT_REPO or not os.environ.get("GITHUB_TOKEN"):
        raise HTTPException(503, "the relay is not set up for problem reports yet")
    # JSON only: a plain form post from some web page cannot reach this
    # without the browser asking first.
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "reports are sent as application/json")
    size = request.headers.get("content-length")
    if size and size.isdigit() and int(size) > RP.MAX_BYTES:
        raise HTTPException(413, "the report is too large")
    raw = await _read_capped(request, RP.MAX_BYTES)
    try:
        checked = RP.check(raw)
    except RP.Refused as e:
        raise HTTPException(400, str(e))
    if not REPORT_LIMITS.allow(_sender(request)):
        raise HTTPException(429, "too many reports in a short time; the app will try again later")
    try:
        # The GitHub calls block: off the event loop, so /contribute and other
        # reports are not held up behind them.
        await run_in_threadpool(RP.file_report, checked, github())
    except Exception:                                       # noqa: BLE001
        # Nothing about the report or the token goes back to the sender.
        raise HTTPException(502, "the report could not be filed just now; try again later")
    return {"filed": True}


@app.post("/contribute")
async def contribute(code: str = Form(...), bundle: UploadFile = File(...)):
    if not DATASET or not CODES:
        raise HTTPException(503, "the relay is not set up yet (DATASET, CONTRIBUTOR_CODES)")
    blob = await bundle.read(MAX_BYTES + 1)
    api = hf_api()
    try:
        files = contrib.check(blob, CODES, code, existing_files(api), MAX_BYTES)
    except contrib.Refused as e:
        status = 403 if str(e) == "unknown contributor code" else 400
        raise HTTPException(status, str(e))
    if not LIMIT.allow(code):
        raise HTTPException(429, "too many uploads with this code in the last hour; try later")
    if not files:
        # Everything in it is in the dataset already: nothing to add, and the
        # app may record it as shared.
        return {"pr": None, "files": 0}
    from huggingface_hub import CommitOperationAdd
    examples = sorted({p.split("/")[1] for p, _d in files})
    token = examples[0].split("_", 1)[0] if examples else "?"
    info = api.create_commit(
        repo_id=DATASET, repo_type="dataset",
        operations=[CommitOperationAdd(path_in_repo=p, path_or_fileobj=d) for p, d in files],
        commit_message="Add %d example file(s) from study %s" % (len(files), token),
        commit_description="%d example folder(s): %s" % (len(examples), ", ".join(examples[:20])),
        create_pr=True)
    return {"pr": getattr(info, "pr_url", None) or str(info), "files": len(files)}
