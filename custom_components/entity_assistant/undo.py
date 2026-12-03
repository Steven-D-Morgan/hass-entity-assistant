"""Undo support for the Entity Assistant mutation spine."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
    label_registry as lr,
)

from .change_plan import ChangePlan, FieldChange, json_safe
from .const import (
    ATTR_CONFIRM,
    ATTR_FORCE,
    ATTR_JOURNAL_ID,
    DATA_STORE,
    DEFAULT_MAX_ROWS,
    OBJECT_AREA,
    OBJECT_DEVICE,
    OBJECT_ENTITY,
    OBJECT_FLOOR,
    OBJECT_LABEL,
)
from .spine import async_commit_plan, async_require_admin

_MISSING = object()


def _live_object(hass: HomeAssistant, object_type: str, key: str) -> Any:
    if object_type == OBJECT_ENTITY:
        return er.async_get(hass).entities.get_entry(key)
    if object_type == OBJECT_DEVICE:
        return dr.async_get(hass).async_get(key)
    if object_type == OBJECT_AREA:
        return ar.async_get(hass).async_get_area(key)
    if object_type == OBJECT_FLOOR:
        return fr.async_get(hass).async_get_floor(key)
    if object_type == OBJECT_LABEL:
        return lr.async_get(hass).async_get_label(key)
    return None


def _coerce_restore(value: Any, current: Any) -> Any:
    if isinstance(current, set):
        return set(value) if value else set()
    if isinstance(current, list):
        return list(value) if value else []
    return value


def _conflict(change: dict[str, Any], reason: str, expected: Any, actual: Any) -> dict[str, Any]:
    return {
        "object_type": change["object_type"],
        "key": change["key"],
        "field": change["field"],
        "reason": reason,
        "expected": expected,
        "actual": actual,
    }


def compile_undo(
    hass: HomeAssistant, record: dict[str, Any], *, force: bool
) -> tuple[ChangePlan, list[dict[str, Any]]]:
    updates: list[FieldChange] = []
    conflicts: list[dict[str, Any]] = []
    for change in record["changes"]:
        object_type = change["object_type"]
        key = change["key"]
        field = change["field"]
        obj = _live_object(hass, object_type, key)
        if obj is None:
            conflicts.append(_conflict(change, "object no longer exists", change["to"], None))
            continue
        current = getattr(obj, field, _MISSING)
        if current is _MISSING:
            conflicts.append(_conflict(change, "field is no longer present", change["to"], None))
            continue
        current_safe = json_safe(current)
        if current_safe == change["from"]:
            continue
        if not force and current_safe != change["to"]:
            conflicts.append(
                _conflict(change, "value changed since the commit", change["to"], current_safe)
            )
            continue
        updates.append(
            FieldChange(
                object_type,
                key,
                field,
                from_=current,
                to=_coerce_restore(change["from"], current),
            )
        )
    return ChangePlan(producer=f"undo:{record['producer']}", updates=updates), conflicts


def _nothing_to_undo(dry_run: bool) -> dict[str, Any]:
    return {
        "dry_run": dry_run,
        "found": False,
        "counts": {"created": 0, "updated": 0, "removed": 0},
        "object_types": [],
        "updates": [],
        "conflicts": [],
        "skipped": 0,
    }


def undo_response(
    record: dict[str, Any],
    plan: ChangePlan,
    conflicts: list[dict[str, Any]],
    result: Any,
    *,
    dry_run: bool,
    cap: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "dry_run": dry_run,
        "found": True,
        "journal_id": record["journal_id"],
        "producer": record["producer"],
        "created_at": record["created_at"],
        "already_undone": bool(record.get("undone_by")),
        "conflicts": conflicts[:cap],
        "skipped": len(conflicts),
    }
    if dry_run or result is None:
        preview = plan.to_response(dry_run=True, cap=cap)
        base["counts"] = preview["counts"]
        base["object_types"] = preview["object_types"]
        base["updates"] = preview["updates"]
        base["truncated"] = preview["truncated"]
    else:
        applied = result.to_response(cap=cap)
        base["counts"] = applied["counts"]
        base["object_types"] = plan.object_types()
        base["updated_keys"] = applied["updated_keys"]
        base["errors"] = applied["errors"]
        base["undo_journal_id"] = applied["journal_id"]
    return base


async def async_handle_undo(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    await async_require_admin(hass, call.context)
    store = hass.data.get(DATA_STORE)
    if store is None:
        raise HomeAssistantError("Entity Assistant storage is not available")
    force: bool = call.data[ATTR_FORCE]
    dry_run = not call.data[ATTR_CONFIRM]
    journal_id: str | None = call.data.get(ATTR_JOURNAL_ID)
    if journal_id is None:
        record = store.latest_undoable_journal()
        if record is None:
            return _nothing_to_undo(dry_run)
    else:
        record = store.get_journal(journal_id)
        if record is None:
            raise HomeAssistantError(f"No journal entry with id {journal_id!r}")
        if record.get("undone_by") and not force:
            raise HomeAssistantError(
                f"Journal {journal_id!r} was already undone; pass force: true to replay it"
            )
    plan, conflicts = compile_undo(hass, record, force=force)
    if dry_run or plan.is_empty:
        return undo_response(record, plan, conflicts, None, dry_run=dry_run)
    result = await async_commit_plan(hass, plan, triggered_by="service", context=call.context)
    if result.updated_keys:
        store.mark_journal_undone(record["journal_id"], result.journal_id or "")
    return undo_response(record, plan, conflicts, result, dry_run=False)
