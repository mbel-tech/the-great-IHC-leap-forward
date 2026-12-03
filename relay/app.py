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
"""

import os
import threading
import time

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

import contrib

DATASET = os.environ.get("DATASET", "")
CODES = {c.strip() for c in os.environ.get("CONTRIBUTOR_CODES", "").split(",") if c.strip()}
MAX_BYTES = int(float(os.environ.get("MAX_MB", "200")) * 2 ** 20)
LIMIT = contrib.RateLimit(int(os.environ.get("PER_HOUR", "20")))
EXISTING_TTL_S = 300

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
    return {"relay": "ok", "dataset": DATASET}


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
