"""Shared export logic for Entity Assistant."""

from __future__ import annotations

from collections.abc import Iterable
import csv
from dataclasses import dataclass
import io
import json
import logging
import os
from pathlib import Path

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
    label_registry as lr,
)
from homeassistant.util import dt as dt_util
import voluptuous as vol
import yaml

from .const import (
    COLUMN_PRESETS,
    COLUMNS_BY_TYPE,
    DEFAULT_EXPORT_TYPE,
    DEFAULT_OUTPUT_FORMAT,
    DEFAULT_SORT_DIR,
    DEFAULT_STALE_DAYS,
    EVENT_EXPORT_COMPLETED,
    EVENT_EXPORT_FAILED,
    EXPORT_SUBDIR,
    EXPORT_TYPE_AREAS,
    EXPORT_TYPE_DEVICES,
    EXPORT_TYPE_FLOORS,
    EXPORT_TYPE_LABELS,
    OUTPUT_FORMAT_JSON,
    OUTPUT_FORMAT_YAML,
    SORT_DIR_DESC,
)

_LOGGER = logging.getLogger(__name__)

_DEAD_STATES = ("unavailable", "unknown")
_SCANNER_ONLY_DOMAINS = frozenset({"bluetooth"})
_FORMULA_CHARS = frozenset("=+@-\t\r\n")


def _sanitize_csv_value(value: str) -> str:
    if value and value[0] in _FORMULA_CHARS:
        return "\t" + value
    return value


@dataclass(slots=True)
class ExportOptions:
    export_type: str = DEFAULT_EXPORT_TYPE
    include_disabled: bool = True
    include_hidden: bool = True
    only_enabled: bool = False
    domains: frozenset[str] | None = None
    areas: frozenset[str] | None = None
    stale_only: bool = False
    stale_days: int = DEFAULT_STALE_DAYS
    utf8_bom: bool = False
    output_format: str = DEFAULT_OUTPUT_FORMAT
    sort_by: str | None = None
    sort_dir: str = DEFAULT_SORT_DIR
    download_filename: str | None = None
    columns: list[str] | None = None
    preset: str | None = None

    @property
    def want_disabled(self) -> bool:
        return self.include_disabled and not self.only_enabled

    @property
    def want_hidden(self) -> bool:
        return self.include_hidden and not self.only_enabled

    def area_matches(self, area_id: str | None, area_name: str | None) -> bool:
        return area_selector_matches(self.areas, area_id, area_name)


def area_selector_matches(
    selectors: frozenset[str] | None, area_id: str | None, area_name: str | None
) -> bool:
    if selectors is None:
        return True
    return (area_id in selectors) or (area_name is not None and area_name in selectors)


def resolve_path(hass: HomeAssistant, filename: str) -> str:
    name = (filename or "").strip()
    if not name:
        raise vol.Invalid("filename must not be empty")
    if "/" in name or "\\" in name or ".." in Path(name).parts:
        raise vol.Invalid(
            "filename must be a bare filename (no path separators or '..'); "
            "exports always land in /config/" + EXPORT_SUBDIR + "/"
        )
    return os.path.join(hass.config.path(EXPORT_SUBDIR), name)


def resolve_import_path(hass: HomeAssistant, filename: str) -> str:
    config_dir = os.path.realpath(hass.config.config_dir)
    target = os.path.realpath(os.path.join(config_dir, filename))
    if target != config_dir and not target.startswith(config_dir + os.sep):
        raise vol.Invalid(
            f"filename must resolve to a path inside the config directory ({config_dir})"
        )
    return target


def _label_names(label_reg: lr.LabelRegistry, label_ids: set[str] | None) -> str:
    if not label_ids:
        return ""
    names = []
    for label_id in label_ids:
        label = label_reg.async_get_label(label_id)
        names.append(label.name if label else label_id)
    return ", ".join(sorted(names))


def _alias_names(aliases: Iterable[object] | None) -> str:
    if not aliases:
        return ""
    return ", ".join(sorted(alias for alias in aliases if isinstance(alias, str)))


def _category_pairs(categories: dict[str, str] | None) -> str:
    if not categories:
        return ""
    return ", ".join(f"{scope}:{cat_id}" for scope, cat_id in sorted(categories.items()))


def _entity_staleness(
    entity: er.RegistryEntry,
    state: State | None,
    config_entry_missing: bool,
    config_entry_state: str | None,
    stale_days: int,
) -> tuple[list[str], str, str]:
    reasons: list[str] = []
    last_changed_iso = ""
    last_changed_days = ""

    if config_entry_missing:
        reasons.append("orphaned")

    restored_reason = "restored"
    if config_entry_state is not None and config_entry_state != ConfigEntryState.LOADED.value:
        restored_reason = f"restored (entry: {config_entry_state})"

    if state is None:
        if not entity.disabled:
            reasons.append(restored_reason)
    else:
        if state.state in _DEAD_STATES:
            reasons.append("unavailable")
        if state.attributes.get("restored") and not any(
            reason.startswith("restored") for reason in reasons
        ):
            reasons.append(restored_reason)
        if state.last_changed:
            last_changed_iso = state.last_changed.isoformat()
            age_days = max(0, (dt_util.utcnow() - state.last_changed).days)
            last_changed_days = str(age_days)
            if age_days >= stale_days:
                reasons.append(f"not_changed_{stale_days}d")

    return reasons, last_changed_iso, last_changed_days


@callback
def entity_is_restored(hass: HomeAssistant, entity: er.RegistryEntry) -> bool:
    state = hass.states.get(entity.entity_id)
    if state is None:
        return not entity.disabled
    return bool(state.attributes.get("restored"))


@callback
def effective_entity_area(
    hass: HomeAssistant, entity: er.RegistryEntry
) -> tuple[str | None, str | None]:
    area_id = entity.area_id
    if not area_id and entity.device_id:
        device = dr.async_get(hass).async_get(entity.device_id)
        area_id = device.area_id if device else None
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    return area_id, (area.name if area else None)


@callback
def entity_stale_reasons(
    hass: HomeAssistant, entity: er.RegistryEntry, stale_days: int
) -> list[str]:
    config_entry = (
        hass.config_entries.async_get_entry(entity.config_entry_id)
        if entity.config_entry_id
        else None
    )
    config_entry_missing = bool(entity.config_entry_id) and config_entry is None
    config_entry_state = config_entry.state.value if config_entry else None
    state = hass.states.get(entity.entity_id)
    reasons, _, _ = _entity_staleness(
        entity, state, config_entry_missing, config_entry_state, stale_days
    )
    return reasons


@callback
def _build_entity_rows(hass: HomeAssistant, options: ExportOptions) -> list[dict[str, str]]:
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)
    label_reg = lr.async_get(hass)

    rows: list[dict[str, str]] = []

    for entity in sorted(ent_reg.entities.values(), key=lambda e: e.entity_id):
        if entity.disabled and not options.want_disabled:
            continue
        if entity.hidden and not options.want_hidden:
            continue
        if options.domains is not None and entity.domain not in options.domains:
            continue

        device = dev_reg.async_get(entity.device_id) if entity.device_id else None

        area_id = entity.area_id or (device.area_id if device else None)
        area = area_reg.async_get_area(area_id) if area_id else None
        area_name = area.name if area else None

        if not options.area_matches(area_id, area_name):
            continue

        floor = floor_reg.async_get_floor(area.floor_id) if area and area.floor_id else None

        config_entry = (
            hass.config_entries.async_get_entry(entity.config_entry_id)
            if entity.config_entry_id
            else None
        )
        config_entry_missing = bool(entity.config_entry_id) and config_entry is None
        config_entry_state = config_entry.state.value if config_entry else None

        state = hass.states.get(entity.entity_id)
        state_value = state.state if state else ""
        unit = ""
        device_class = entity.device_class or entity.original_device_class or ""
        if state:
            unit = state.attributes.get("unit_of_measurement", "") or ""
            if not device_class:
                device_class = state.attributes.get("device_class", "") or ""

        reasons, last_changed_iso, last_changed_days = _entity_staleness(
            entity, state, config_entry_missing, config_entry_state, options.stale_days
        )

        if options.stale_only and not reasons:
            continue

        if state is None:
            available = ""
        else:
            available = "false" if state.state in _DEAD_STATES else "true"

        rows.append(
            {
                "entity_id": entity.entity_id,
                "registry_id": entity.id,
                "name": entity.name or entity.original_name or "",
                "original_name": entity.original_name or "",
                "icon": entity.icon or "",
                "platform": entity.platform or "",
                "config_entry": config_entry.title if config_entry else "",
                "device_id": entity.device_id or "",
                "device_name": (device.name_by_user or device.name) if device else "",
                "device_manufacturer": device.manufacturer if device else "",
                "device_model": device.model if device else "",
                "area_id": area_id or "",
                "area_name": area_name or "",
                "floor": floor.name if floor else "",
                "labels": _label_names(label_reg, entity.labels),
                "aliases": _alias_names(entity.aliases),
                "categories": _category_pairs(entity.categories),
                "entity_category": entity.entity_category or "",
                "device_class": device_class,
                "unit_of_measurement": unit,
                "state": state_value,
                "available": available,
                "last_changed": last_changed_iso,
                "last_changed_days": last_changed_days,
                "stale": "true" if reasons else "false",
                "stale_reason": ", ".join(reasons),
                "enabled": "false" if entity.disabled else "true",
                "disabled_by": entity.disabled_by or "",
                "hidden_by": entity.hidden_by or "",
                "unique_id": entity.unique_id or "",
            }
        )

    return rows


@callback
def _build_device_rows(hass: HomeAssistant, options: ExportOptions) -> list[dict[str, str]]:
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)
    label_reg = lr.async_get(hass)

    total_counts: dict[str, int] = {}
    available_counts: dict[str, int] = {}
    for entity in ent_reg.entities.values():
        if not entity.device_id:
            continue
        total_counts[entity.device_id] = total_counts.get(entity.device_id, 0) + 1
        state = hass.states.get(entity.entity_id)
        if state and state.state not in _DEAD_STATES:
            available_counts[entity.device_id] = available_counts.get(entity.device_id, 0) + 1

    rows: list[dict[str, str]] = []

    for device in sorted(dev_reg.devices.values(), key=lambda d: d.id):
        if device.disabled and not options.want_disabled:
            continue

        area = area_reg.async_get_area(device.area_id) if device.area_id else None
        area_name = area.name if area else None
        if not options.area_matches(device.area_id, area_name):
            continue

        floor = floor_reg.async_get_floor(area.floor_id) if area and area.floor_id else None

        entry_titles: list[str] = []
        entry_domains: set[str] = set()
        any_entry = False
        for entry_id in device.config_entries:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry:
                any_entry = True
                entry_titles.append(entry.title)
                entry_domains.add(entry.domain)

        total = total_counts.get(device.id, 0)
        available = available_counts.get(device.id, 0)

        reasons: list[str] = []
        if device.config_entries and not any_entry:
            reasons.append("orphaned")
        if total == 0:
            if not (entry_domains and entry_domains <= _SCANNER_ONLY_DOMAINS):
                reasons.append("no_entities")
        elif available == 0:
            reasons.append("all_unavailable")

        if options.stale_only and not reasons:
            continue

        rows.append(
            {
                "device_id": device.id,
                "name": device.name or "",
                "name_by_user": device.name_by_user or "",
                "manufacturer": device.manufacturer or "",
                "model": device.model or "",
                "sw_version": device.sw_version or "",
                "hw_version": device.hw_version or "",
                "area_id": device.area_id or "",
                "area_name": area_name or "",
                "floor": floor.name if floor else "",
                "labels": _label_names(label_reg, device.labels),
                "config_entries": ", ".join(sorted(entry_titles)),
                "via_device_id": device.via_device_id or "",
                "entity_count": str(total),
                "available_entity_count": str(available),
                "disabled_by": device.disabled_by or "",
                "stale": "true" if reasons else "false",
                "stale_reason": ", ".join(reasons),
            }
        )

    return rows


@callback
def _build_area_rows(hass: HomeAssistant, options: ExportOptions) -> list[dict[str, str]]:
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)
    label_reg = lr.async_get(hass)

    device_counts: dict[str, int] = {}
    for device in dev_reg.devices.values():
        if device.area_id:
            device_counts[device.area_id] = device_counts.get(device.area_id, 0) + 1

    entity_counts: dict[str, int] = {}
    for entity in ent_reg.entities.values():
        area_id = entity.area_id
        if not area_id and entity.device_id:
            device = dev_reg.async_get(entity.device_id)
            area_id = device.area_id if device else None
        if area_id:
            entity_counts[area_id] = entity_counts.get(area_id, 0) + 1

    rows: list[dict[str, str]] = []

    for area in sorted(area_reg.areas.values(), key=lambda a: a.name):
        if not options.area_matches(area.id, area.name):
            continue

        floor = floor_reg.async_get_floor(area.floor_id) if area.floor_id else None

        devices = device_counts.get(area.id, 0)
        entities = entity_counts.get(area.id, 0)

        reasons: list[str] = []
        if devices == 0 and entities == 0:
            reasons.append("empty")

        if options.stale_only and not reasons:
            continue

        rows.append(
            {
                "area_id": area.id,
                "name": area.name,
                "icon": area.icon or "",
                "floor_id": area.floor_id or "",
                "floor": floor.name if floor else "",
                "labels": _label_names(label_reg, area.labels),
                "aliases": _alias_names(area.aliases),
                "device_count": str(devices),
                "entity_count": str(entities),
                "picture": area.picture or "",
                "stale": "true" if reasons else "false",
                "stale_reason": ", ".join(reasons),
            }
        )

    return rows


@callback
def _build_floor_rows(hass: HomeAssistant, options: ExportOptions) -> list[dict[str, str]]:
    area_reg = ar.async_get(hass)
    floor_reg = fr.async_get(hass)

    area_counts: dict[str, int] = {}
    for area in area_reg.areas.values():
        if area.floor_id:
            area_counts[area.floor_id] = area_counts.get(area.floor_id, 0) + 1

    rows: list[dict[str, str]] = []

    for floor in sorted(floor_reg.floors.values(), key=lambda f: f.name):
        rows.append(
            {
                "floor_id": floor.floor_id,
                "name": floor.name,
                "level": str(floor.level) if floor.level is not None else "",
                "icon": floor.icon or "",
                "aliases": _alias_names(floor.aliases),
                "area_count": str(area_counts.get(floor.floor_id, 0)),
            }
        )

    return rows


@callback
def _build_label_rows(hass: HomeAssistant, options: ExportOptions) -> list[dict[str, str]]:
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)
    label_reg = lr.async_get(hass)

    entity_usage: dict[str, int] = {}
    for entity in ent_reg.entities.values():
        for label_id in entity.labels:
            entity_usage[label_id] = entity_usage.get(label_id, 0) + 1

    device_usage: dict[str, int] = {}
    for device in dev_reg.devices.values():
        for label_id in device.labels:
            device_usage[label_id] = device_usage.get(label_id, 0) + 1

    area_usage: dict[str, int] = {}
    for area in area_reg.areas.values():
        for label_id in area.labels:
            area_usage[label_id] = area_usage.get(label_id, 0) + 1

    rows: list[dict[str, str]] = []

    for label in sorted(label_reg.labels.values(), key=lambda lbl: lbl.name):
        rows.append(
            {
                "label_id": label.label_id,
                "name": label.name,
                "color": label.color or "",
                "icon": label.icon or "",
                "description": label.description or "",
                "entity_count": str(entity_usage.get(label.label_id, 0)),
                "device_count": str(device_usage.get(label.label_id, 0)),
                "area_count": str(area_usage.get(label.label_id, 0)),
            }
        )

    return rows


def _resolve_selected_columns(options: ExportOptions, full_columns: list[str]) -> list[str] | None:
    requested: list[str] | None = None
    columns = options.columns
    preset = options.preset
    if columns:
        requested = columns
    elif preset:
        requested = COLUMN_PRESETS.get(options.export_type, {}).get(preset)
    if requested is None:
        return None
    seen: set[str] = set()
    selected: list[str] = []
    for col in requested:
        if col in full_columns and col not in seen:
            seen.add(col)
            selected.append(col)
    return selected or None


@callback
def build_export(
    hass: HomeAssistant, options: ExportOptions
) -> tuple[list[str], list[dict[str, str]]]:
    if options.export_type == EXPORT_TYPE_DEVICES:
        rows = _build_device_rows(hass, options)
    elif options.export_type == EXPORT_TYPE_AREAS:
        rows = _build_area_rows(hass, options)
    elif options.export_type == EXPORT_TYPE_FLOORS:
        rows = _build_floor_rows(hass, options)
    elif options.export_type == EXPORT_TYPE_LABELS:
        rows = _build_label_rows(hass, options)
    else:
        rows = _build_entity_rows(hass, options)
    rows = [{key: str(value) for key, value in row.items()} for row in rows]
    columns = COLUMNS_BY_TYPE[options.export_type]
    sort_by = options.sort_by
    if sort_by is not None and sort_by in columns:
        rows.sort(key=lambda row: row[sort_by], reverse=options.sort_dir == SORT_DIR_DESC)
    selected = _resolve_selected_columns(options, columns)
    if selected is not None:
        columns = selected
        rows = [{col: row[col] for col in selected} for row in rows]
    return columns, rows


def rows_to_csv(columns: list[str], rows: list[dict[str, str]], utf8_bom: bool = False) -> str:
    buffer = io.StringIO()
    if utf8_bom:
        buffer.write("﻿")
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: _sanitize_csv_value(v) for k, v in row.items()})
    return buffer.getvalue()


def rows_to_json(rows: list[dict[str, str]]) -> str:
    return json.dumps(rows, indent=2, ensure_ascii=False) + "\n"


def rows_to_yaml(rows: list[dict[str, str]]) -> str:
    dumped: str = yaml.safe_dump(
        list(rows), default_flow_style=False, allow_unicode=True, sort_keys=False
    )
    return dumped


def serialize_export(
    columns: list[str],
    rows: list[dict[str, str]],
    output_format: str,
    utf8_bom: bool = False,
) -> str:
    if output_format == OUTPUT_FORMAT_JSON:
        return rows_to_json(rows)
    if output_format == OUTPUT_FORMAT_YAML:
        return rows_to_yaml(rows)
    return rows_to_csv(columns, rows, utf8_bom=utf8_bom)


def write_export(path: str, content: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(content)


@callback
def fire_export_failed(
    hass: HomeAssistant,
    options: ExportOptions,
    triggered_by: str,
    path: str,
    err: BaseException,
) -> None:
    _LOGGER.error(
        "Entity Assistant export failed (export_type=%s, triggered_by=%s, path=%r): %s: %s",
        options.export_type,
        triggered_by,
        path,
        type(err).__name__,
        err,
    )
    hass.bus.async_fire(
        EVENT_EXPORT_FAILED,
        {
            "path": path,
            "error": str(err),
            "error_type": type(err).__name__,
            "export_type": options.export_type,
            "triggered_by": triggered_by,
        },
    )


async def async_run_export(
    hass: HomeAssistant,
    options: ExportOptions,
    filename: str,
    triggered_by: str,
) -> tuple[str, int]:
    path = ""
    try:
        path = resolve_path(hass, filename)
        columns, rows = build_export(hass, options)
        content = serialize_export(columns, rows, options.output_format, options.utf8_bom)
        await hass.async_add_executor_job(write_export, path, content)
    except Exception as err:
        fire_export_failed(hass, options, triggered_by, path, err)
        raise

    hass.bus.async_fire(
        EVENT_EXPORT_COMPLETED,
        {
            "path": path,
            "row_count": len(rows),
            "export_type": options.export_type,
            "triggered_by": triggered_by,
        },
    )
    return path, len(rows)


@callback
def scan_orphaned(hass: HomeAssistant) -> tuple[list[str], list[str], list[str]]:
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)

    orphaned_entities: list[str] = []
    for entity in list(ent_reg.entities.values()):
        if (
            entity.config_entry_id
            and hass.config_entries.async_get_entry(entity.config_entry_id) is None
        ):
            orphaned_entities.append(entity.entity_id)

    orphaned_devices: list[str] = []
    for device in list(dev_reg.devices.values()):
        if device.config_entries and not any(
            hass.config_entries.async_get_entry(eid) for eid in device.config_entries
        ):
            orphaned_devices.append(device.id)

    orphaned_entity_set = set(orphaned_entities)
    orphaned_device_set = set(orphaned_devices)

    device_area_counts: dict[str, int] = {}
    for device in dev_reg.devices.values():
        if device.id in orphaned_device_set:
            continue
        if device.area_id:
            device_area_counts[device.area_id] = device_area_counts.get(device.area_id, 0) + 1

    entity_area_counts: dict[str, int] = {}
    for entity in ent_reg.entities.values():
        if entity.entity_id in orphaned_entity_set:
            continue
        area_id = entity.area_id
        if not area_id and entity.device_id:
            if entity.device_id in orphaned_device_set:
                continue
            device = dev_reg.async_get(entity.device_id)
            area_id = device.area_id if device else None
        if area_id:
            entity_area_counts[area_id] = entity_area_counts.get(area_id, 0) + 1

    empty_areas: list[str] = []
    for area in list(area_reg.areas.values()):
        if device_area_counts.get(area.id, 0) == 0 and entity_area_counts.get(area.id, 0) == 0:
            empty_areas.append(area.id)

    return orphaned_entities, orphaned_devices, empty_areas
