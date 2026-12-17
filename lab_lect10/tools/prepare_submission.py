"""Xuất source/báo cáo/bằng chứng khớp hash vào thư mục mới."""

import argparse
import shutil

from common import ROOT, configure_utf8, digest, read_json, save_json, verified_inputs


def main():
    from pathlib import Path

    configure_utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "output/submission/lab_lect10"
    )
    args = parser.parse_args()
    evidence, hashes = verified_inputs()
    pdf = "output/pdf/lab10-design-report.pdf"
    report = read_json(ROOT / "docs/report-metadata.json")
    if (
        report["source_hashes"] != hashes
        or report["verification_hash"] != digest(ROOT / "docs/verification.json")
        or report["pdf_hash"] != digest(ROOT / pdf)
    ):
        raise RuntimeError("Report stale: run tools/build_report.py")
    names = sorted(
        set(hashes)
        | set(evidence["evidence_hashes"])
        | {"docs/verification.json", "docs/report-metadata.json", pdf}
    )
    standalone_path = ROOT / "docs/submission-verification.json"
    if standalone_path.is_file():
        standalone = read_json(standalone_path)
        current = {name: digest(ROOT / name) for name in names}
        if standalone.get("passed") is True and standalone.get("files") == current:
            names.append("docs/submission-verification.json")
        else:
            print(
                "Previous standalone verification is stale; omitted. Verify this export again."
            )
    output = args.output_dir.resolve()
    if output.exists():
        raise ValueError("Output must be a new directory")
    if (
        output == ROOT
        or ROOT in output.parents
        and not any(
            output.is_relative_to(ROOT / allowed)
            for allowed in ("tmp", "output/submission")
        )
    ):
        raise ValueError(
            "Use a directory under tmp/ or output/submission/, or outside source"
        )
    manifest = {}
    for name in names:
        source, target = ROOT / name, output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        manifest[name] = digest(source)
        if digest(target) != manifest[name]:
            raise RuntimeError(f"Copy mismatch: {name}")
    save_json(output / "SHA256SUMS.json", manifest)
    print(output)


if __name__ == "__main__":
    main()
