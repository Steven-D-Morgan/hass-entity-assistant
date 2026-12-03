"""Bulk registry mutations for Entity Assistant: assign area/floor and curate labels."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar, floor_registry as fr, label_registry as lr

from .change_plan import ChangePlan, FieldChange, NewRef
from .const import (
    ATTR_AREA,
    ATTR_AREAS,
    ATTR_CONFIRM,
    ATTR_CREATE_MISSING,
    ATTR_DOMAINS,
    ATTR_ENTITIES,
    ATTR_FLOOR,
    ATTR_LABELS,
    ATTR_OPERATION,
    ATTR_RESTORED_ONLY,
    ATTR_SCOPE,
    ATTR_STALE_DAYS,
    ATTR_STALE_ONLY,
    DEFAULT_MAX_ROWS,
    LABEL_OP_ADD,
    LABEL_OP_REMOVE,
    OBJECT_AREA,
    OBJECT_DEVICE,
    OBJECT_ENTITY,
    SCOPE_AREAS,
    SCOPE_DEVICES,
    SCOPE_ENTITIES,
    SERVICE_ASSIGN_AREA,
    SERVICE_BULK_LABELS,
    SERVICE_SET_AREA_FLOOR,
)
from .filters import iter_filtered_devices, iter_filtered_entities
from .resolve import _Resolver, _warn
from .spine import async_commit_plan, async_require_admin


def _entity_filter_kwargs(data: Any, *, labels: list[str] | None) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "entity_ids": data.get(ATTR_ENTITIES),
        "domains": data.get(ATTR_DOMAINS),
        "areas": data.get(ATTR_AREAS),
        "labels": labels,
        "stale_only": data[ATTR_STALE_ONLY],
        "stale_days": data[ATTR_STALE_DAYS],
        "restored_only": data[ATTR_RESTORED_ONLY],
    }
    return kwargs


def _resolve_area_destination(
    hass: HomeAssistant, resolver: _Resolver, value: str, warnings: list[dict[str, Any]]
) -> str | NewRef | None:
    if ar.async_get(hass).async_get_area(value) is not None:
        return value
    return resolver.resolve_area(value, warnings, 0, "")


def _resolve_floor_destination(
    hass: HomeAssistant, resolver: _Resolver, value: str, warnings: list[dict[str, Any]]
) -> str | NewRef | None:
    if fr.async_get(hass).async_get_floor(value) is not None:
        return value
    return resolver.resolve_floor(value, warnings, 0, "")


def _target_area_ids(
    hass: HomeAssistant, selectors: list[str], warnings: list[dict[str, Any]]
) -> list[str]:
    area_reg = ar.async_get(hass)
    by_name: dict[str, str] = {}
    for area in area_reg.areas.values():
        by_name.setdefault(area.name.casefold(), area.id)
    ids: list[str] = []
    seen: set[str] = set()
    for selector in selectors:
        if area_reg.async_get_area(selector) is not None:
            area_id: str | None = selector
        else:
            area_id = by_name.get(selector.casefold())
        if area_id is None:
            warnings.append(_warn(None, "", ATTR_AREAS, f"area {selector!r} not found; skipped"))
            continue
        if area_id not in seen:
            seen.add(area_id)
            ids.append(area_id)
    return ids


def _resolve_label_operand(
    hass: HomeAssistant,
    resolver: _Resolver,
    values: list[str],
    warnings: list[dict[str, Any]],
) -> set[str | NewRef]:
    label_reg = lr.async_get(hass)
    resolved: set[str | NewRef] = set()
    for value in values:
        if value in label_reg.labels:
            resolved.add(value)
            continue
        ref = resolver.resolve_label(value, warnings, 0, "")
        if ref is not None:
            resolved.add(ref)
    return resolved


def _existing_label_ids(
    hass: HomeAssistant, values: list[str], warnings: list[dict[str, Any]]
) -> set[str]:
    label_reg = lr.async_get(hass)
    by_name: dict[str, str] = {}
    for label in label_reg.labels.values():
        by_name.setdefault(label.name.casefold(), label.label_id)
    ids: set[str] = set()
    for value in values:
        if value in label_reg.labels:
            ids.add(value)
        elif value.casefold() in by_name:
            ids.add(by_name[value.casefold()])
        else:
            warnings.append(_warn(None, "", ATTR_LABELS, f"label {value!r} not found; skipped"))
    return ids


def _apply_label_op(
    operation: str, current: set[str], operand: set[str | NewRef]
) -> set[str | NewRef]:
    base: set[str | NewRef] = set(current)
    if operation == LABEL_OP_ADD:
        return base | operand
    if operation == LABEL_OP_REMOVE:
        return {label for label in base if label not in operand}
    return set(operand)


def _label_no_op(new: set[str | NewRef], current: set[str]) -> bool:
    if any(isinstance(item, NewRef) for item in new):
        return False
    return new == current


def _collect_label_change(
    updates: list[FieldChange],
    operation: str,
    operand: set[str | NewRef],
    object_type: str,
    key: str,
    current: set[str],
) -> None:
    new = _apply_label_op(operation, current, operand)
    if _label_no_op(new, current):
        return
    updates.append(FieldChange(object_type, key, "labels", from_=set(current), to=new))


def compile_assign_area(
    hass: HomeAssistant, call: ServiceCall
) -> tuple[ChangePlan, list[dict[str, Any]]]:
    value = str(call.data[ATTR_AREA]).strip()
    if not value:
        raise HomeAssistantError("assign_area requires a non-empty 'area'")
    create_missing: bool = call.data[ATTR_CREATE_MISSING]
    scope: list[str] = call.data[ATTR_SCOPE]
    label_filter: list[str] | None = call.data.get(ATTR_LABELS)
    warnings: list[dict[str, Any]] = []
    resolver = _Resolver(hass, create_missing=create_missing)
    dest = _resolve_area_destination(hass, resolver, value, warnings)
    updates: list[FieldChange] = []
    if dest is not None:
        dest_id = dest if isinstance(dest, str) else None
        if SCOPE_ENTITIES in scope:
            for entity in iter_filtered_entities(
                hass, **_entity_filter_kwargs(call.data, labels=label_filter)
            ):
                if dest_id is not None and entity.area_id == dest_id:
                    continue
                updates.append(
                    FieldChange(OBJECT_ENTITY, entity.id, "area_id", from_=entity.area_id, to=dest)
                )
        if SCOPE_DEVICES in scope:
            for device in iter_filtered_devices(
                hass, areas=call.data.get(ATTR_AREAS), labels=label_filter
            ):
                if dest_id is not None and device.area_id == dest_id:
                    continue
                updates.append(
                    FieldChange(OBJECT_DEVICE, device.id, "area_id", from_=device.area_id, to=dest)
                )
    plan = ChangePlan(producer=SERVICE_ASSIGN_AREA, creates=resolver.creates, updates=updates)
    return plan, warnings


def compile_set_area_floor(
    hass: HomeAssistant, call: ServiceCall
) -> tuple[ChangePlan, list[dict[str, Any]]]:
    value = str(call.data[ATTR_FLOOR]).strip()
    if not value:
        raise HomeAssistantError("set_area_floor requires a non-empty 'floor'")
    create_missing: bool = call.data[ATTR_CREATE_MISSING]
    selectors: list[str] = call.data[ATTR_AREAS]
    warnings: list[dict[str, Any]] = []
    resolver = _Resolver(hass, create_missing=create_missing)
    dest = _resolve_floor_destination(hass, resolver, value, warnings)
    updates: list[FieldChange] = []
    if dest is not None:
        dest_id = dest if isinstance(dest, str) else None
        area_reg = ar.async_get(hass)
        for area_id in _target_area_ids(hass, selectors, warnings):
            area = area_reg.async_get_area(area_id)
            if area is None:
                continue
            if dest_id is not None and area.floor_id == dest_id:
                continue
            updates.append(
                FieldChange(OBJECT_AREA, area_id, "floor_id", from_=area.floor_id, to=dest)
            )
    plan = ChangePlan(producer=SERVICE_SET_AREA_FLOOR, creates=resolver.creates, updates=updates)
    return plan, warnings


def compile_bulk_labels(
    hass: HomeAssistant, call: ServiceCall
) -> tuple[ChangePlan, list[dict[str, Any]]]:
    operation: str = call.data[ATTR_OPERATION]
    operands: list[str] = call.data[ATTR_LABELS]
    create_missing: bool = call.data[ATTR_CREATE_MISSING]
    scope: list[str] = call.data[ATTR_SCOPE]
    warnings: list[dict[str, Any]] = []
    resolver = _Resolver(hass, create_missing=create_missing and operation != LABEL_OP_REMOVE)

    if operation == LABEL_OP_REMOVE:
        operand: set[str | NewRef] = set(_existing_label_ids(hass, operands, warnings))
    else:
        operand = _resolve_label_operand(hass, resolver, operands, warnings)

    updates: list[FieldChange] = []

    if SCOPE_ENTITIES in scope:
        for entity in iter_filtered_entities(hass, **_entity_filter_kwargs(call.data, labels=None)):
            _collect_label_change(
                updates, operation, operand, OBJECT_ENTITY, entity.id, set(entity.labels)
            )
    if SCOPE_DEVICES in scope:
        for device in iter_filtered_devices(hass, areas=call.data.get(ATTR_AREAS)):
            _collect_label_change(
                updates, operation, operand, OBJECT_DEVICE, device.id, set(device.labels)
            )
    if SCOPE_AREAS in scope:
        area_selectors: list[str] = call.data.get(ATTR_AREAS) or []
        if not area_selectors:
            warnings.append(
                _warn(
                    None,
                    "",
                    ATTR_AREAS,
                    "scope includes 'areas' but no areas were named; no areas changed",
                )
            )
        area_reg = ar.async_get(hass)
        for area_id in _target_area_ids(hass, area_selectors, warnings):
            area = area_reg.async_get_area(area_id)
            if area is not None:
                _collect_label_change(
                    updates, operation, operand, OBJECT_AREA, area_id, set(area.labels)
                )

    plan = ChangePlan(producer=SERVICE_BULK_LABELS, creates=resolver.creates, updates=updates)
    return plan, warnings


def bulk_response(
    plan: ChangePlan,
    warnings: list[dict[str, Any]],
    result: Any,
    *,
    dry_run: bool,
    cap: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "dry_run": dry_run,
        "producer": plan.producer,
        "warning_count": len(warnings),
        "warnings": warnings[:cap],
    }
    if dry_run or result is None:
        preview = plan.to_response(dry_run=True, cap=cap)
        base["counts"] = preview["counts"]
        base["object_types"] = preview["object_types"]
        base["creates"] = preview["creates"]
        base["updates"] = preview["updates"]
        base["truncated"] = preview["truncated"]
    else:
        applied = result.to_response(cap=cap)
        base["counts"] = applied["counts"]
        base["object_types"] = plan.object_types()
        base["created_ids"] = applied["created_ids"]
        base["updated_keys"] = applied["updated_keys"]
        base["errors"] = applied["errors"]
        base["journal_id"] = applied["journal_id"]
    return base


async def _preview_or_commit(
    hass: HomeAssistant,
    call: ServiceCall,
    plan: ChangePlan,
    warnings: list[dict[str, Any]],
) -> ServiceResponse:
    if not call.data[ATTR_CONFIRM]:
        return bulk_response(plan, warnings, None, dry_run=True)
    result = await async_commit_plan(hass, plan, triggered_by="service", context=call.context)
    return bulk_response(plan, warnings, result, dry_run=False)


async def async_handle_assign_area(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    await async_require_admin(hass, call.context)
    plan, warnings = compile_assign_area(hass, call)
    return await _preview_or_commit(hass, call, plan, warnings)


async def async_handle_set_area_floor(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    await async_require_admin(hass, call.context)
    plan, warnings = compile_set_area_floor(hass, call)
    return await _preview_or_commit(hass, call, plan, warnings)


async def async_handle_bulk_labels(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    await async_require_admin(hass, call.context)
    plan, warnings = compile_bulk_labels(hass, call)
    return await _preview_or_commit(hass, call, plan, warnings)
