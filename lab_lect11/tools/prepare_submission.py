"""Xuất thư mục mới có hash; yêu cầu source và báo cáo đã được kiểm chứng."""

import argparse
import hashlib
import json
from pathlib import Path

from common import ROOT, configure_utf8, source_hashes, write_json


def main():
    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "output/submission/lab_lect11"
    )
    args = parser.parse_args()
    hashes = source_hashes()
    verified = json.loads((ROOT / "docs/verification.json").read_text(encoding="utf-8"))
    if not verified.get("passed") or verified["source_hashes"] != hashes:
        raise RuntimeError("Source changed; run tools/verify.py again")
    report = ROOT / "output/pdf/lab11-design-report.pdf"
    report_evidence = json.loads(
        (ROOT / "docs/report-verification.json").read_text(encoding="utf-8")
    )
    if (
        report_evidence["source_hashes"] != hashes
        or report_evidence["pdf_sha256"]
        != hashlib.sha256(report.read_bytes()).hexdigest()
    ):
        raise RuntimeError("Report is stale; run tools/build_report.py again")
    names = [
        *hashes,
        "docs/verification.json",
        "docs/demo-evidence.json",
        "docs/demo-output.txt",
        "docs/report-verification.json",
        "output/pdf/lab11-design-report.pdf",
    ]
    standalone_path = ROOT / "docs/submission-verification.json"
    if standalone_path.exists():
        standalone = json.loads(standalone_path.read_text(encoding="utf-8"))
        if (
            standalone.get("passed")
            and standalone["source_hashes"] == hashes
            and all(
                (ROOT / name).is_file()
                and hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
                for name, digest in standalone["files"].items()
            )
        ):
            names.append("docs/submission-verification.json")
        else:
            print(
                "[INFO] Bằng chứng standalone cũ không khớp; cần kiểm chứng lại bản xuất."
            )
    target = args.output_dir.resolve()
    # Không cho ghi bộ xuất vào source, venv hoặc thay thế thư mục đã có.
    for folder in ("order_service_lab", "tests", "tools", "docs", ".venv"):
        protected = ROOT / folder
        if target == protected or protected in target.parents:
            raise ValueError(
                "Submission output must be outside source/environment directories"
            )
    target.mkdir(parents=True, exist_ok=False)
    manifest = {}
    for name in names:
        data = (ROOT / name).read_bytes()
        output = target / name
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
        manifest[name] = hashlib.sha256(data).hexdigest()
    write_json(target / "SHA256SUMS.json", manifest)
    print(target)


if __name__ == "__main__":
    main()
