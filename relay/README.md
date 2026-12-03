---
title: IHC training dataset upload relay
sdk: docker
app_port: 7860
pinned: false
---

# Upload relay for the shared training dataset

The Great IHC Leap Forward can save checked tissue outlines as training
examples (Set up > Training data). This small service lets any lab send its
examples to **one private Hugging Face dataset** with one button and no
Hugging Face account, while nobody but the dataset's owner can change or
delete anything in it.

How: the relay holds the owner's write token as a Space secret and uses it
for one thing only, opening a **pull request** that adds files to the
dataset. It checks the contributor code, the size, the folder layout, the
file types, that each `example.json` is schema 1 and holds no folder paths,
and that no file already in the dataset would be overwritten. The owner
reviews each pull request and merges it, or closes it.

Contributors never see the token. The app's source is public, which is why
the token is not in the app.

## Setting it up (the dataset owner, once)

1. **Account and organisation.** Sign in at huggingface.co. Create an
   organisation for the lab (Settings > Organizations > New), so the dataset
   does not belong to one person.
2. **The dataset.** In the organisation: New > Dataset, name it (for
   example `ihc-brain-sections`), visibility **Private**. Upload
   `DATASET_CARD.md` from this folder as the dataset's `README.md`, and edit
   who may use the data. Leave Community > Pull requests switched on.
3. **A token.** Settings > Access Tokens > Create new token > Fine-grained.
   Give it **write** access to that one dataset repository and nothing else.
4. **Where the relay runs.** Either one works; the code is the same.
   - **Render (free).** At render.com sign in with GitHub, New > Web
     Service, pick this repository, **Root Directory** `relay`, Runtime
     **Docker**, plan **Free**. The free plan sleeps after 15 minutes idle,
     so the first upload after a pause waits about a minute while it wakes;
     the app waits up to 5 minutes.
   - **Hugging Face Docker Space** (needs a paid Hugging Face plan since
     2026). In the organisation: New > Space, SDK **Docker**, visibility
     **Public** (the code is this folder and harmless; the secrets stay
     hidden). Upload the files of this folder: `README.md`, `Dockerfile`,
     `requirements.txt`, `app.py`, `contrib.py`.
5. **Secrets and variables** (Render: the service's Environment page, all as
   environment variables; Space: Settings > Variables and secrets):
   - secret `HF_TOKEN`: the token from step 3
   - secret `CONTRIBUTOR_CODES`: one or more codes, comma-separated, for
     example `nmbu-fish-7,partner-lab-2`. Hand one code to each lab; to stop
     a lab, remove its code.
   - variable `DATASET`: `<organisation>/<dataset name>`
   - optional variables `MAX_MB` (default 200) and `PER_HOUR` (uploads per
     code per hour, default 20)
6. **Check it.** Open the relay's address (Render:
   `https://<service>.onrender.com/`; Space: `https://<org>-<space>.hf.space/`):
   it answers `{"relay": "ok", ...}`.
7. **The app.** In every contributing study: Set up > Training data, switch
   on Save training examples, put the relay's address in Dataset upload
   address and the lab's code in Contributor code.

## Reviewing contributions

Each upload is a pull request on the dataset titled with the study's token
and the number of files. Open it, look at a few `image.png` / `mask.png`
pairs, and merge. A contribution can never replace an existing file: a
corrected outline arrives as a new version folder `v<N+1>`, and a file that is
already in the dataset is left out of the pull request. Two pull requests that
are still open can carry the same file (the same upload sent twice before
either was merged): merge one and close the other.

## Running the tests

`python tests/test_relay.py` from the repository root (needs `fastapi`,
`httpx` and `python-multipart` for the endpoint tests).
