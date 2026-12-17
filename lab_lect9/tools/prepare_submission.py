"""Xuat bo nop moi theo allowlist, chi khi source khop ban da nghiem thu."""

import argparse
import hashlib
import json
import secrets
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from verify import ROOT, configure_utf8, source_hashes


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    evidence = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    hashes = source_hashes()
    if evidence.get("passed") is not True or evidence["source_hashes"] != hashes:
        raise RuntimeError("source differs from verified version; run tools/verify.py")
    names = [*hashes, "docs/verification.json", "output/pdf/lab9-design-report.pdf"]
    # Ket qua kiem tra ban xuat co the duoc bo sung khi co san.
    if (ROOT / "docs/submission-verification.json").is_file():
        standalone = json.loads(
            (ROOT / "docs/submission-verification.json").read_text(encoding="utf-8")
        )
        matches = standalone.get("passed") and standalone["source_hashes"] == hashes
        for name, digest in standalone["files"].items():
            if name == "docs/submission-verification.json":
                continue
            if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
                matches = False
        if matches:
            names.append("docs/submission-verification.json")
        else:
            print(
                "Previous standalone evidence omitted; verify the new export with tools/verify_submission.py.",
                file=sys.stderr,
            )
    current = datetime.now(timezone(timedelta(hours=7)))
    output = (
        args.output_dir
        or ROOT
        / "output/submission"
        / f"{current:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
        / "lab_lect9"
    ).resolve()
    if output.exists():
        raise ValueError("submission output must be a new directory")
    for folder in ("secure_rpc_lab", "tests", "tools", "docs", ".venv"):
        source = (ROOT / folder).resolve()
        if output == source or source in output.parents:
            raise ValueError("output must not be inside source/environment directories")
    manifest = {}
    for name in names:
        source = ROOT / name
        data = source.read_bytes()
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        digest = hashlib.sha256(data).hexdigest()
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"copy checksum mismatch: {name}")
        manifest[name] = digest
    (output / "SHA256SUMS.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(output)


if __name__ == "__main__":
    main()
