from __future__ import annotations

import ast
import datetime as _dt
import decimal
import fractions
import json
import math
import re
import statistics
import urllib.parse
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.db import CustomTool, now_ist_iso

_ALLOWED_IMPORTS = {
    "math",
    "datetime",
    "re",
    "json",
    "statistics",
    "decimal",
    "fractions",
}

_FORBIDDEN_NAMES = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "__builtins__",
    "__loader__",
    "__spec__",
    "input",
    "breakpoint",
    "globals",
    "locals",
    "vars",
    "dir",
    "getattr",
    "setattr",
    "delattr",
    "type",
    "object",
    "memoryview",
    "os",
    "sys",
    "subprocess",
    "socket",
    "pathlib",
    "shutil",
    "urllib",
    "http",
    "httpx",
    "requests",
}

_SAFE_BUILTINS: Dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "max": max,
    "min": min,
    "pow": pow,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "True": True,
    "False": False,
    "None": None,
}

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,40}$")


def _safe_name(raw: str) -> str:
    s = re.sub(r"[^a-z0-9_]+", "_", (raw or "").strip().lower()).strip("_")
    if not s:
        return ""
    if s[0].isdigit():
        s = f"tool_{s}"
    return s[:40]


def validate_sandbox_code(code: str) -> tuple[bool, str]:
    """
    Strict AST security verifier for agent-authored Python tools.
    Blocks all filesystem, network, subprocess, reflection, and dunder access.
    Requires a `def run(args):` entry point.
    """
    src = (code or "").strip()
    if not src:
        return False, "Tool code is empty."
    if len(src) > 4000:
        return False, "Tool code exceeds 4000 character safety limit."
    try:
        tree = ast.parse(src, mode="exec")
    except SyntaxError as exc:
        return False, f"Syntax error: {exc.msg} (line {exc.lineno})"

    has_run = False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run":
            has_run = True
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in _ALLOWED_IMPORTS:
                    return False, f"Import '{alias.name}' is not allowed in the sandbox."
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in _ALLOWED_IMPORTS:
                return False, f"Import from '{node.module}' is not allowed in the sandbox."
        elif isinstance(node, ast.Name):
            if node.id in _FORBIDDEN_NAMES:
                return False, f"Name '{node.id}' is blocked in the sandbox."
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") or node.attr in _FORBIDDEN_NAMES:
                return False, f"Attribute '{node.attr}' is blocked in the sandbox."
        elif isinstance(node, (ast.AsyncFunctionDef, ast.Global, ast.Nonlocal, ast.Delete, ast.ClassDef)):
            return False, f"Construct '{type(node).__name__}' is not allowed in sandbox tools."

    if not has_run:
        return False, "Tool code must define `def run(args):`."
    return True, "ok"


def serialize_custom_tool(t: CustomTool) -> Dict[str, Any]:
    try:
        schema = json.loads(t.parameters_schema_json or "{}")
    except (json.JSONDecodeError, TypeError, ValueError):
        schema = {}
    return {
        "id": t.id,
        "name": t.name,
        "description": t.description,
        "tool_kind": t.tool_kind,
        "parameters": schema,
        "code": t.code or "",
        "url_template": t.url_template or "",
        "usage_count": int(t.usage_count or 0),
        "last_error": t.last_error,
        "created_at": t.created_at,
        "updated_at": t.updated_at,
    }


def upsert_custom_tool(
    db: Session,
    name: str,
    description: str,
    tool_kind: str = "python_sandbox",
    parameters: Optional[Dict[str, Any]] = None,
    code: str = "",
    url_template: str = "",
) -> tuple[Optional[CustomTool], Optional[str]]:
    clean_name = _safe_name(name)
    if not clean_name or not _NAME_RE.match(clean_name):
        return None, f"Invalid tool name '{name}'. Use lowercase letters/numbers/underscores (3-40 chars)."
    desc = (description or "").strip()[:300]
    if not desc:
        return None, "Tool description is required."

    kind = "url_template" if tool_kind == "url_template" else "python_sandbox"
    if kind == "python_sandbox":
        ok, msg = validate_sandbox_code(code)
        if not ok:
            return None, msg
    else:
        tmpl = (url_template or "").strip()
        if not tmpl.startswith(("https://", "http://")):
            return None, "URL template must start with https:// or http://."

    schema_json = json.dumps(parameters or {}, ensure_ascii=False)
    ts = now_ist_iso()
    existing = db.query(CustomTool).filter(CustomTool.name == clean_name).first()
    if existing:
        existing.description = desc
        existing.tool_kind = kind
        existing.parameters_schema_json = schema_json
        existing.code = code.strip() if kind == "python_sandbox" else ""
        existing.url_template = url_template.strip() if kind == "url_template" else ""
        existing.last_error = None
        existing.updated_at = ts
        db.commit()
        db.refresh(existing)
        return existing, None

    row = CustomTool(
        id=f"ct_{uuid.uuid4().hex[:10]}",
        name=clean_name,
        description=desc,
        tool_kind=kind,
        parameters_schema_json=schema_json,
        code=code.strip() if kind == "python_sandbox" else "",
        url_template=url_template.strip() if kind == "url_template" else "",
        usage_count=0,
        last_error=None,
        created_at=ts,
        updated_at=ts,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, None


def _find_tool(db: Session, identifier: str) -> Optional[CustomTool]:
    ident = (identifier or "").strip()
    if not ident:
        return None
    row = db.query(CustomTool).filter(CustomTool.id == ident).first()
    if row:
        return row
    return db.query(CustomTool).filter(CustomTool.name == _safe_name(ident)).first()


def _safe_import(name: str, *_args: Any, **_kwargs: Any) -> Any:
    root = name.split(".")[0]
    if root not in _ALLOWED_IMPORTS:
        raise ImportError(f"Blocked import: {name}")
    mod_map = {
        "math": math,
        "datetime": _dt,
        "re": re,
        "json": json,
        "statistics": statistics,
        "decimal": decimal,
        "fractions": fractions,
    }
    return mod_map[root]


def execute_custom_tool(
    db: Session,
    identifier: str,
    args: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Safely execute a forged tool inside the AST-validated Python sandbox or render a URL template."""
    tool = _find_tool(db, identifier)
    if tool is None:
        return {"ok": False, "error": f"Custom tool '{identifier}' not found."}

    payload = dict(args or {})
    try:
        if tool.tool_kind == "url_template":
            url = tool.url_template or ""
            for k, v in payload.items():
                url = url.replace(f"{{{k}}}", urllib.parse.quote_plus(str(v)))
            tool.usage_count = int(tool.usage_count or 0) + 1
            tool.last_error = None
            tool.updated_at = now_ist_iso()
            db.commit()
            return {
                "ok": True,
                "tool": tool.name,
                "tool_kind": "url_template",
                "result": {"url": url, "label": tool.description[:40]},
                "action": {"type": "link", "label": tool.name.replace("_", " ").title()[:32], "url": url, "meta": tool.description[:60]},
            }

        ok, msg = validate_sandbox_code(tool.code or "")
        if not ok:
            tool.last_error = msg
            db.commit()
            return {"ok": False, "tool": tool.name, "error": msg}

        builtins_env = dict(_SAFE_BUILTINS)
        builtins_env["__import__"] = _safe_import
        ns: Dict[str, Any] = {
            "__builtins__": builtins_env,
            "math": math,
            "datetime": _dt,
            "re": re,
            "json": json,
            "statistics": statistics,
            "decimal": decimal,
            "fractions": fractions,
        }
        exec(compile(tool.code, f"<pakka_tool:{tool.name}>", "exec"), ns, ns)  # noqa: S102
        fn = ns.get("run")
        if not callable(fn):
            raise ValueError("`run` is not callable")
        result = fn(payload)
        tool.usage_count = int(tool.usage_count or 0) + 1
        tool.last_error = None
        tool.updated_at = now_ist_iso()
        db.commit()
        return {"ok": True, "tool": tool.name, "tool_kind": "python_sandbox", "result": result}
    except Exception as exc:  # noqa: BLE001 — isolate arbitrary sandboxed tool runtime errors
        tool.last_error = str(exc)[:240]
        db.commit()
        return {"ok": False, "tool": tool.name, "error": str(exc)[:240]}


def delete_custom_tool(db: Session, identifier: str) -> bool:
    row = _find_tool(db, identifier)
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def format_custom_tools_for_prompt(db: Session, limit: int = 15) -> str:
    rows = db.query(CustomTool).order_by(CustomTool.usage_count.desc(), CustomTool.created_at.desc()).limit(limit).all()
    if not rows:
        return "(No custom tools forged yet — you may create one with `create_tool` whenever helpful!)"
    out = []
    for t in rows:
        out.append(
            f"- {t.name} ({t.tool_kind}, used {t.usage_count}x): {t.description} | params={t.parameters_schema_json or '{}'}"
        )
    return "\n".join(out)
