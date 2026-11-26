"""Count handwritten Python production lines, excluding comments and docstrings."""

import ast
import hashlib
import io
import json
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def metrics(path):
    source = path.read_text(encoding="utf-8-sig")
    lines = source.splitlines()
    excluded = set()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if (
            isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body
            and isinstance(node.body[0], ast.Expr)
        ):
            value = node.body[0].value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                excluded.update(range(node.body[0].lineno, node.body[0].end_lineno + 1))
    code = set()
    ignored = {
        tokenize.COMMENT,
        tokenize.NL,
        tokenize.NEWLINE,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.ENDMARKER,
        tokenize.ENCODING,
    }
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type not in ignored:
            for number in range(token.start[0], token.end[0] + 1):
                if number not in excluded and number <= len(lines) and lines[number - 1].strip():
                    code.add(number)
    return {
        "file": path.relative_to(ROOT).as_posix(),
        "physical": len(lines),
        "code": len(code),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def main():
    files = [ROOT / "run.py"] + sorted((ROOT / "shared_ledger").glob("*.py"))
    production = [metrics(path) for path in files]
    result = {
        "definition": "Handwritten Python application only; excludes comments, docstrings, "
        "tests, tools, generated files, references and third-party code",
        "production": production,
        "total": {key: sum(row[key] for row in production) for key in ["physical", "code"]},
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["total"]["code"] <= 1500:
        raise SystemExit("Production code must exceed 1500 lines")


if __name__ == "__main__":
    main()
