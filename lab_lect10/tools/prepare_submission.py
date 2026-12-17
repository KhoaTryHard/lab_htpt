"""Xuất bộ nộp gọn từ đúng source/bằng chứng đã kiểm chứng."""

import argparse
import hashlib
from pathlib import Path

from common import (
    ROOT,
    configure_utf8,
    digest,
    read_json,
    save_json,
    validate_manifest,
    verified_inputs,
)

STANDALONE = "evidence/standalone-verification.json"


def json_bytes(value):
    import json

    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def submission_content():
    evidence, hashes = verified_inputs()
    pdf = ROOT / "output/pdf/lab10-design-report.pdf"
    report = read_json(ROOT / "docs/report-metadata.json")
    if (
        report["source_hashes"] != hashes
        or report["verification_hash"] != digest(ROOT / "docs/verification.json")
        or report["pdf_hash"] != digest(pdf)
    ):
        raise RuntimeError("Report stale: run tools/build_report.py")
    mapping = {
        name: ROOT / name
        for name in (
            ".gitattributes",
            ".gitignore",
            "pyproject.toml",
            "requirements.txt",
        )
    }
    for folder in ("secure_group_lab", "tests"):
        mapping.update(
            {
                p.relative_to(ROOT).as_posix(): p
                for p in sorted((ROOT / folder).glob("*.py"))
            }
        )
    mapping.update(
        {
            "README.md": ROOT / "docs/submission-readme.md",
            "HUONG_DAN_TRINH_BAY.md": ROOT / "docs/sample-traces.md",
            "BaoCao_Lab10.pdf": pdf,
            "evidence/tests.txt": ROOT / "docs/evidence/tests.txt",
        }
    )
    for name in ("console.txt", "summary.txt", "summary.json"):
        mapping[f"evidence/{name}"] = ROOT / "docs/evidence/slide39" / name
    content = {name: path.read_bytes() for name, path in mapping.items()}
    compact = {
        "passed": evidence["passed"],
        "verified_at": evidence["verified_at"],
        "python": evidence["python"],
        "cryptography": evidence["cryptography"],
        "checks": evidence["checks"],
        "complexity": evidence["complexity"],
        "secret_scan": evidence["secret_scan"],
        "source_hashes": {
            name: hashlib.sha256(data).hexdigest()
            for name, data in content.items()
            if name.endswith(".py") or name in ("requirements.txt", "pyproject.toml")
        },
    }
    content["evidence/verification.json"] = json_bytes(compact)
    return content


def content_hashes(content):
    return {
        name: hashlib.sha256(data).hexdigest() for name, data in sorted(content.items())
    }


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "output/submission/lab_lect10"
    )
    parser.add_argument(
        "--require-verified",
        action="store_true",
        help="Chỉ xuất bộ cuối khi bản độc lập đã được kiểm chứng",
    )
    args = parser.parse_args()
    content = submission_content()
    base_hashes = content_hashes(content)
    standalone_path = ROOT / "docs/submission-verification.json"
    matched = False
    if standalone_path.is_file():
        standalone = read_json(standalone_path)
        matched = (
            standalone.get("passed") is True and standalone.get("files") == base_hashes
        )
        if matched:
            compact = {
                key: standalone[key]
                for key in ("passed", "verified_at", "fresh_venv", "tests", "files")
            }
            compact["demo_passed"] = standalone["demo"]["passed"]
            compact["cleanup"] = (
                standalone["demo"]["cleanup"]["ok"]
                and standalone["demo"]["outside_cleanup"]["ok"]
            )
            content[STANDALONE] = json_bytes(compact)
    if args.require_verified and not matched:
        raise RuntimeError(
            "Verify a fresh export with tools/verify_submission.py before exporting the final submission"
        )
    output = args.output_dir.resolve()
    if output.exists():
        raise ValueError("Output must be a new directory")
    if output == ROOT or (
        ROOT in output.parents
        and not any(
            output.is_relative_to(ROOT / allowed)
            for allowed in ("tmp", "output/submission")
        )
    ):
        raise ValueError(
            "Use a new directory under tmp/ or output/submission/, or outside source"
        )
    for name, data in content.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if digest(target) != hashlib.sha256(data).hexdigest():
            raise RuntimeError(f"Copy mismatch: {name}")
    save_json(output / "SHA256SUMS.json", content_hashes(content))
    validate_manifest(output)
    if not matched:
        print(
            "Bản xuất kiểm tra: cần chạy tools/verify_submission.py trước khi xuất bộ cuối."
        )
    print(output)


if __name__ == "__main__":
    main()
