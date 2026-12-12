#!/usr/bin/env python3
"""Scan files for content that should not leave the OPC boundary.

Usage:
  lark_sensitivity_scan.py FILE [FILE...] [--json] [--redact OUT]
Exit code is always 0; the caller decides based on findings.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

PATTERNS = [
    ("L3", "api_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}")),
    ("L3", "bearer", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{10,}")),
    ("L3", "secret_assignment", re.compile(r"(?i)\b(api[_-]?key|secret|password|access[_-]?token)\b\s*[:=]\s*\S{6,}")),
    ("L3", "long_hex", re.compile(r"\b[0-9a-fA-F]{32,}\b")),
    ("L2", "private_ip", re.compile(r"\b(?:192\.168|10\.|172\.(?:1[6-9]|2[0-9]|3[01]))\.\d{1,3}\.\d{1,3}\b")),
    ("L2", "home_path", re.compile(r"(?:/home/eye|~/\.hermes|/Users/[^/\s]+)(?:/[^\s\"'`)]*)?")),
    ("L2", "email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("L2", "phone", re.compile(r"\b09\d{8}\b")),
    ("L2", "taiwan_id", re.compile(r"\b[A-Z][12]\d{8}\b")),
    ("L1", "board_id", re.compile(r"\bt_[0-9a-z]{6,}\b")),
    ("L1", "session_id", re.compile(r"\bsession[_-]?id\b", re.I)),
    ("L1", "profile_path", re.compile(r"profiles/(?:secretary|coordinator|researcher|writer|builder|runes-holder|aeon-builder|opencode-researcher)\b")),
]

MASK_TYPES = {t for _, t, _ in PATTERNS}


def mask(value: str) -> str:
    v = value.strip()
    if len(v) <= 8:
        return v[:2] + "***"
    return v[:4] + "…" + f"({len(v)} chars)"


def scan_text(text: str) -> list[dict]:
    findings = []
    for line_no, line in enumerate(text.splitlines(), 1):
        for sev, typ, rx in PATTERNS:
            for m in rx.finditer(line):
                findings.append({
                    "severity": sev,
                    "type": typ,
                    "line": line_no,
                    "preview": mask(m.group(0)),
                })
    return findings


def redact_text(text: str) -> tuple[str, int]:
    out = text
    count = 0
    for _, typ, rx in PATTERNS:
        def repl(m):
            nonlocal count
            count += 1
            return f"<{typ.upper()}>"
        out = rx.sub(repl, out)
    return out, count


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--redact", metavar="OUT")
    args = ap.parse_args()

    all_findings = []
    texts = {}
    for path in args.files:
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except Exception as e:
            all_findings.append({"severity": "L2", "type": "unreadable", "line": 0, "preview": f"{path}: {e}"})
            continue
        texts[path] = text
        for f in scan_text(text):
            f["file"] = path
            all_findings.append(f)

    order = {"L3": 3, "L2": 2, "L1": 1}
    max_sev = max((order[f["severity"]] for f in all_findings), default=0)

    if args.redact:
        combined = "\n\n".join(texts.get(p, "") for p in args.files)
        redacted, n = redact_text(combined)
        with open(args.redact, "w", encoding="utf-8") as f:
            f.write(redacted)
        print(f"redacted {n} span(s) -> {args.redact}", file=sys.stderr)

    result = {
        "files": args.files,
        "max_severity": {3: "L3", 2: "L2", 1: "L1"}.get(max_sev, "none"),
        "findings": all_findings,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        if not all_findings:
            print("clean")
        else:
            print(f"max_severity={result['max_severity']} findings={len(all_findings)}")
            for f in all_findings[:30]:
                print(f"  {f['severity']} {f['type']} line {f['line']}: {f['preview']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
