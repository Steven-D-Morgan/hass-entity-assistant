from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    label_registry as lr,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.entity_assistant.filters import (
    FILTER_FIELDS,
    iter_filtered_devices,
    iter_filtered_entities,
)


def _seed(hass: HomeAssistant) -> dict:
    integration = MockConfigEntry(domain="filters_test", title="Filters")
    integration.add_to_hass(hass)
    area_a = ar.async_get(hass).async_create("Kitchen")
    area_b = ar.async_get(hass).async_create("Office")
    label = lr.async_get(hass).async_create("Cozy")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=integration.entry_id,
        identifiers={("filters_test", "d1")},
        name="Device",
    )
    dr.async_get(hass).async_update_device(device.id, area_id=area_a.id)
    light = er.async_get(hass).async_get_or_create(
        "light",
        "filters_test",
        "l1",
        config_entry=integration,
        device_id=device.id,
        original_name="Light",
    )
    switch = er.async_get(hass).async_get_or_create(
        "switch", "filters_test", "s1", config_entry=integration, original_name="Switch"
    )
    er.async_get(hass).async_update_entity(
        switch.entity_id, area_id=area_b.id, labels={label.label_id}
    )
    return {
        "area_a": area_a.id,
        "area_b": area_b.id,
        "label_id": label.label_id,
        "device_id": device.id,
        "light": light.entity_id,
        "switch": switch.entity_id,
    }


def test_filter_by_domain(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = [e.entity_id for e in iter_filtered_entities(hass, domains=["light"])]
    assert ids == [seed["light"]]


def test_filter_by_area_id_uses_device_inherited_area(
    hass: HomeAssistant, setup_integration
) -> None:
    seed = _seed(hass)
    ids = [e.entity_id for e in iter_filtered_entities(hass, areas=[seed["area_a"]])]
    assert ids == [seed["light"]]


def test_filter_by_area_name(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = [e.entity_id for e in iter_filtered_entities(hass, areas=["Office"])]
    assert ids == [seed["switch"]]


def test_filter_by_label_id(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = [e.entity_id for e in iter_filtered_entities(hass, labels=[seed["label_id"]])]
    assert ids == [seed["switch"]]


def test_filter_by_label_name(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = [e.entity_id for e in iter_filtered_entities(hass, labels=["Cozy"])]
    assert ids == [seed["switch"]]


def test_filter_by_entity_ids(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = [e.entity_id for e in iter_filtered_entities(hass, entity_ids=[seed["switch"]])]
    assert ids == [seed["switch"]]


def test_filter_excludes_disabled_when_requested(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    er.async_get(hass).async_update_entity(seed["light"], disabled_by=er.RegistryEntryDisabler.USER)
    assert iter_filtered_entities(hass, domains=["light"], include_disabled=False) == []
    kept = iter_filtered_entities(hass, domains=["light"], include_disabled=True)
    assert [e.entity_id for e in kept] == [seed["light"]]


def test_stale_only_applies_the_rule(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    assert [
        e.entity_id for e in iter_filtered_entities(hass, domains=["switch"], stale_only=True)
    ] == [seed["switch"]]
    hass.states.async_set(seed["switch"], "on")
    assert iter_filtered_entities(hass, domains=["switch"], stale_only=True) == []


def test_empty_filter_returns_targets(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = {e.entity_id for e in iter_filtered_entities(hass)}
    assert seed["light"] in ids
    assert seed["switch"] in ids


def test_device_filter_by_area(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = [d.id for d in iter_filtered_devices(hass, areas=[seed["area_a"]])]
    assert ids == [seed["device_id"]]


def test_device_filter_by_id(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    ids = [d.id for d in iter_filtered_devices(hass, device_ids=[seed["device_id"]])]
    assert ids == [seed["device_id"]]


def test_filter_fields_schema_keys() -> None:
    keys = {str(key.schema) for key in FILTER_FIELDS}
    assert {"entities", "domains", "areas", "labels", "stale_only", "restored_only"} <= keys
