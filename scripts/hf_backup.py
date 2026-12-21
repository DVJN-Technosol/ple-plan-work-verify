# Copyright 2026 PLE harness authors. Apache-2.0 (see ../LICENSE).
"""Continuous backup of our work products to a PRIVATE Hugging Face repo.

Run on the dev VM so nothing is lost if the VM/session dies:

    export HF_TOKEN=...            # a write token; NEVER commit or print it
    python scripts/hf_backup.py --interval 300        # push every 5 min
    python scripts/hf_backup.py                        # one-shot push

What it pushes: our own code + outputs (harness, submission.yaml, artifacts/,
trajectory.json, run logs, notes). What it NEVER pushes: the token, env/key
files, the vendored public kit clone, caches, and git internals -- see
IGNORE below. Do NOT point --path at raw Kaggle Competition-Use-Only data; the
public google-research/ple dev tasks are fine but we only ever back up our own
work. The repo is created PRIVATE and stays private unless the user decides
otherwise.
"""

import argparse
import os
import sys
import time

from huggingface_hub import HfApi

# Never upload these (glob patterns, matched anywhere in the tree).
IGNORE = [
    ".git/*", ".git",
    "kit/*", "kit",            # the vendored public PLE kit clone (not our work)
    "*.env", "local.env", "*.key", "*.pem",
    "*HF_TOKEN*", "*token*.txt", "*token*.json",
    "__pycache__/*", "*.pyc", ".venv/*", ".p/*",
    ".DS_Store",
]


def token():
  tok = os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_TOKEN")
  if not tok:
    sys.exit("error: set HF_TOKEN in the environment (never commit it).")
  return tok


def sync(api, path, repo, tok):
  api.create_repo(repo, repo_type="dataset", private=True, exist_ok=True, token=tok)
  api.upload_folder(
      folder_path=path,
      repo_id=repo,
      repo_type="dataset",
      ignore_patterns=IGNORE,
      commit_message=f"backup {time.strftime('%Y-%m-%d %H:%M:%S')}",
      token=tok,
  )


def main():
  ap = argparse.ArgumentParser()
  ap.add_argument(
      "--path",
      default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
      help="folder to back up (default: the harness repo root)",
  )
  ap.add_argument("--repo", default=os.environ.get("HF_BACKUP_REPO", "DVijayan/ple-backup"))
  ap.add_argument("--interval", type=float, default=0,
                  help="seconds between pushes; 0 = one-shot")
  args = ap.parse_args()
  tok, api = token(), HfApi()
  while True:
    try:
      sync(api, args.path, args.repo, tok)
      print(f"[hf_backup] synced {args.path} -> {args.repo} (dataset, private)")
    except Exception as exc:  # pylint: disable=broad-except
      print(f"[hf_backup] push failed: {type(exc).__name__}: {exc}", file=sys.stderr)
    if args.interval <= 0:
      break
    time.sleep(args.interval)


if __name__ == "__main__":
  main()
