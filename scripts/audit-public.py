#!/usr/bin/env python3
"""Reject generated/private data from the Git index (also used in CI)."""
from pathlib import Path
import re
import subprocess
from phk110lib import ROOT

files = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "--cached", "-z"]).decode().split("\0")
extensions = {".md", ".txt", ".json", ".xml", ".patch", ".toml", ".py", ".sh", ".c",
              ".mk", ".bp", ".rc", ".prop", ".fstab", ".flags", ".yml", ".yaml"}
special = {".gitignore", "LICENSE", "NOTICE"}
patterns = [rb"gh[pousr]_[A-Za-z0-9]{20,}", rb"github_pat_[A-Za-z0-9_]{20,}",
            rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", rb"AWSAccess" rb"KeyId=",
            rb"[?&](?:Signature|sign)=[^\s]+", rb"/" rb"home/[^/\s]+/", rb"/" rb"mnt/[a-z]/",
            rb"[A-Za-z]:\\(?:tools|Users)\\"]
errors = []
for name in filter(None, files):
    path = ROOT / name
    # Check staged bytes, not a possibly newer or ignored working copy.
    mode = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-s", "--", name]).split()[0]
    data = subprocess.check_output(["git", "-C", str(ROOT), "show", f":{name}"])
    if mode == b"120000" or name.split("/", 1)[0] in {"inputs", ".work", "out", "dist", "stock", "device-backup"}:
        errors.append(f"generated path or symlink: {name}")
    if path.suffix not in extensions and path.name not in special:
        errors.append(f"unexpected file type: {name}")
    if len(data) > 512 * 1024 or b"\0" in data:
        errors.append(f"large or binary file: {name}")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        errors.append(f"non-text file: {name}")
    if any(re.search(pattern, data) for pattern in patterns):
        errors.append(f"credential or local private path pattern: {name}")
    if "/recovery/root/vendor/" in name and name != "devices/yarp/udon/recovery/root/vendor/etc/vintf/manifest.xml":
        errors.append(f"unexpected vendor payload: {name}")
if errors:
    raise SystemExit("\n".join(errors))
print(f"Public-source audit passed: {len(list(filter(None, files)))} text files, no generated firmware payloads.")
