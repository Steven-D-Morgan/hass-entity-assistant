"""Shared registry filtering for Entity Assistant bulk producers."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import (
    area_registry as ar,
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
    label_registry as lr,
)
import voluptuous as vol

from .const import (
    ATTR_AREAS,
    ATTR_DOMAINS,
    ATTR_ENTITIES,
    ATTR_LABELS,
    ATTR_RESTORED_ONLY,
    ATTR_STALE_DAYS,
    ATTR_STALE_ONLY,
    DEFAULT_STALE_DAYS,
)
from .export import (
    area_selector_matches,
    effective_entity_area,
    entity_is_restored,
    entity_stale_reasons,
)

FILTER_FIELDS = {
    vol.Optional(ATTR_ENTITIES): cv.entity_ids,
    vol.Optional(ATTR_DOMAINS): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_AREAS): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_LABELS): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_STALE_ONLY, default=False): cv.boolean,
    vol.Optional(ATTR_STALE_DAYS, default=DEFAULT_STALE_DAYS): cv.positive_int,
    vol.Optional(ATTR_RESTORED_ONLY, default=False): cv.boolean,
}


def _label_ids_for(selectors: list[str] | None, label_reg: lr.LabelRegistry) -> set[str] | None:
    if not selectors:
        return None
    known = set(label_reg.labels)
    by_name = {label.name.casefold(): label.label_id for label in label_reg.labels.values()}
    ids: set[str] = set()
    for selector in selectors:
        if selector in known:
            ids.add(selector)
        else:
            resolved = by_name.get(selector.casefold())
            if resolved is not None:
                ids.add(resolved)
    return ids


@callback
def iter_filtered_entities(
    hass: HomeAssistant,
    *,
    entity_ids: list[str] | None = None,
    domains: list[str] | None = None,
    areas: list[str] | None = None,
    labels: list[str] | None = None,
    stale_only: bool = False,
    stale_days: int = DEFAULT_STALE_DAYS,
    restored_only: bool = False,
    include_disabled: bool = True,
    include_hidden: bool = True,
) -> list[er.RegistryEntry]:
    ent_reg = er.async_get(hass)
    id_set = set(entity_ids) if entity_ids else None
    domain_set = set(domains) if domains else None
    area_set = frozenset(areas) if areas else None
    label_ids = _label_ids_for(labels, lr.async_get(hass))

    result: list[er.RegistryEntry] = []
    for entity in sorted(ent_reg.entities.values(), key=lambda e: e.entity_id):
        if id_set is not None and entity.entity_id not in id_set:
            continue
        if entity.disabled and not include_disabled:
            continue
        if entity.hidden and not include_hidden:
            continue
        if domain_set is not None and entity.domain not in domain_set:
            continue
        if area_set is not None:
            area_id, area_name = effective_entity_area(hass, entity)
            if not area_selector_matches(area_set, area_id, area_name):
                continue
        if label_ids is not None and not (set(entity.labels) & label_ids):
            continue
        if restored_only and not entity_is_restored(hass, entity):
            continue
        if stale_only and not entity_stale_reasons(hass, entity, stale_days):
            continue
        result.append(entity)
    return result


@callback
def iter_filtered_devices(
    hass: HomeAssistant,
    *,
    device_ids: list[str] | None = None,
    areas: list[str] | None = None,
    labels: list[str] | None = None,
    include_disabled: bool = True,
) -> list[dr.DeviceEntry]:
    dev_reg = dr.async_get(hass)
    area_reg = ar.async_get(hass)
    id_set = set(device_ids) if device_ids else None
    area_set = frozenset(areas) if areas else None
    label_ids = _label_ids_for(labels, lr.async_get(hass))

    result: list[dr.DeviceEntry] = []
    for device in sorted(dev_reg.devices.values(), key=lambda d: d.id):
        if id_set is not None and device.id not in id_set:
            continue
        if device.disabled and not include_disabled:
            continue
        if area_set is not None:
            area = area_reg.async_get_area(device.area_id) if device.area_id else None
            if not area_selector_matches(area_set, device.area_id, area.name if area else None):
                continue
        if label_ids is not None and not (set(device.labels) & label_ids):
            continue
        result.append(device)
    return result
