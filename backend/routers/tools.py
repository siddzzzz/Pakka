from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.db import CustomTool, get_db
from backend.services.tool_forge import (
    delete_custom_tool,
    execute_custom_tool,
    serialize_custom_tool,
    upsert_custom_tool,
)

router = APIRouter(prefix="/api/tools", tags=["tool-forge"])


@router.get("")
def list_custom_tools(db: Session = Depends(get_db)):
    rows = db.query(CustomTool).order_by(CustomTool.usage_count.desc(), CustomTool.created_at.desc()).all()
    return {"tools": [serialize_custom_tool(t) for t in rows]}


@router.post("")
def create_custom_tool(payload: Dict[str, Any], db: Session = Depends(get_db)):
    row, err = upsert_custom_tool(
        db=db,
        name=str(payload.get("name") or ""),
        description=str(payload.get("description") or ""),
        tool_kind=str(payload.get("tool_kind") or "python_sandbox"),
        parameters=payload.get("parameters") if isinstance(payload.get("parameters"), dict) else {},
        code=str(payload.get("code") or ""),
        url_template=str(payload.get("url_template") or ""),
        trigger_event=str(payload.get("trigger_event") or "manual"),
    )
    if err or row is None:
        raise HTTPException(status_code=400, detail=err or "Invalid tool definition")
    return serialize_custom_tool(row)


@router.post("/{tool_id}/run")
def run_custom_tool_endpoint(tool_id: str, payload: Dict[str, Any], db: Session = Depends(get_db)):
    args = payload.get("args") if isinstance(payload.get("args"), dict) else payload
    res = execute_custom_tool(db, tool_id, args)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "Tool execution failed")
    return res


@router.delete("/{tool_id}")
def delete_custom_tool_endpoint(tool_id: str, db: Session = Depends(get_db)):
    if not delete_custom_tool(db, tool_id):
        raise HTTPException(status_code=404, detail="Tool not found")
    return {"deleted": True, "id": tool_id}
