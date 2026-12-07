"""Keep the Key/Token glossary (CONTEXT.md) in docs, comments, UI and program strings.

Key is what the owner gives callers to call the AI service; Token is the subscription credential
Bridge uses for Codex/Claude quota. Both are written in English. Historical receipts, CHANGELOG,
tests and this glossary itself are not checked.
"""
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
CJK = r"[　-〿㐀-鿿＀-￯]"
TEXT = re.compile(r"\.(md|py|js|ts|html|ps1)$")
SKIP = re.compile(r"^(docs/qa/|docs/concurrency-evidence/|CHANGELOG\.md$|CONTEXT\.md$|tools/lint_glossary\.py$"
                  r"|tools/scan_secrets\.py$)|(^|/)tests?/|-20\d\d-\d\d-\d\d")
RULES = [
    (re.compile("金鑰"), "write Key, not 金鑰"),
    (re.compile(r"長效 ?(token|Token|Key|API)"), "write Key or Token, without 長效"),
    (re.compile(r"管理 ?token"), "write console session, not 管理 token"),
    (re.compile(r"\bclient (API )?[Kk]ey"), "write Key, not client key"),
    (re.compile(r"API Key"), "write Key for the Bridge Key, or '<vendor> API key' for a vendor's"),
]
UPPER = re.compile(r"(?<![A-Za-z0-9_\-$.])KEY(?![A-Za-z0-9_=\-])")
LOWER = re.compile(r"(?<=" + CJK + r") ?key(?![A-Za-z0-9_\-=`(.\[/])|(?<![A-Za-z0-9_\-$.`/\[\"'])(?<!API )key(?= ?" + CJK + ")")


def violations(name, text):
    errors = []
    for number, line in enumerate(text.splitlines(), 1):
        for pattern, message in RULES:
            if pattern.search(line):
                errors.append(f"{name}:{number}: {message}")
        if re.search(CJK, line):
            if UPPER.search(line.replace("PRIMARY KEY", "")):
                errors.append(f"{name}:{number}: write Key, not KEY")
            if LOWER.search(line):
                errors.append(f"{name}:{number}: write Key (capitalized) in prose")
    return errors


def check(root=ROOT):
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    errors = []
    for name in names:
        path = root / name
        if name and TEXT.search(name) and not SKIP.search(name) and path.is_file():
            errors.extend(violations(name, path.read_text(encoding="utf-8")))
    return errors


if __name__ == "__main__":
    errors = check()
    for error in errors:
        print(error)
    if errors:
        raise SystemExit(1)
    print("Key/Token glossary: passed.")
