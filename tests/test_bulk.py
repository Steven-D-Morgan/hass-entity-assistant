from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
    label_registry as lr,
)
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.entity_assistant.const import (
    DOMAIN,
    SERVICE_ASSIGN_AREA,
    SERVICE_BULK_LABELS,
    SERVICE_SET_AREA_FLOOR,
    SERVICE_UNDO_LAST,
)


def _seed(hass: HomeAssistant) -> dict:
    integration = MockConfigEntry(domain="bulk_test", title="Bulk")
    integration.add_to_hass(hass)
    kitchen = ar.async_get(hass).async_create("Kitchen")
    office = ar.async_get(hass).async_create("Office")
    ground = fr.async_get(hass).async_create("Ground")
    cozy = lr.async_get(hass).async_create("Cozy")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=integration.entry_id,
        identifiers={("bulk_test", "d1")},
        name="Device",
    )
    dr.async_get(hass).async_update_device(device.id, area_id=kitchen.id)
    light = er.async_get(hass).async_get_or_create(
        "light",
        "bulk_test",
        "l1",
        config_entry=integration,
        device_id=device.id,
        original_name="Light",
    )
    switch = er.async_get(hass).async_get_or_create(
        "switch", "bulk_test", "s1", config_entry=integration, original_name="Switch"
    )
    er.async_get(hass).async_update_entity(
        switch.entity_id, area_id=office.id, labels={cozy.label_id}
    )
    return {
        "kitchen": kitchen.id,
        "office": office.id,
        "ground": ground.floor_id,
        "cozy": cozy.label_id,
        "device": device.id,
        "light": light.entity_id,
        "switch": switch.entity_id,
    }


async def _call(hass: HomeAssistant, service: str, **data) -> dict:
    return await hass.services.async_call(
        DOMAIN, service, data, blocking=True, return_response=True
    )


def _area_id_by_name(hass: HomeAssistant, name: str) -> str | None:
    for area in ar.async_get(hass).areas.values():
        if area.name == name:
            return area.id
    return None


def _floor_id_by_name(hass: HomeAssistant, name: str) -> str | None:
    for floor in fr.async_get(hass).floors.values():
        if floor.name == name:
            return floor.floor_id
    return None


def _label_id_by_name(hass: HomeAssistant, name: str) -> str | None:
    for label in lr.async_get(hass).labels.values():
        if label.name == name:
            return label.label_id
    return None


async def test_assign_area_dry_run_previews_only(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    response = await _call(
        hass, SERVICE_ASSIGN_AREA, area=seed["office"], domains=["light"], scope=["entities"]
    )
    assert response["dry_run"] is True
    assert response["counts"]["updated"] == 1
    assert er.async_get(hass).async_get(seed["light"]).area_id is None


async def test_assign_area_moves_entity_on_confirm(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    response = await _call(
        hass,
        SERVICE_ASSIGN_AREA,
        area=seed["office"],
        domains=["light"],
        scope=["entities"],
        confirm=True,
    )
    assert er.async_get(hass).async_get(seed["light"]).area_id == seed["office"]
    assert response["journal_id"]


async def test_assign_area_moves_device(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass,
        SERVICE_ASSIGN_AREA,
        area=seed["office"],
        areas=[seed["kitchen"]],
        scope=["devices"],
        confirm=True,
    )
    assert dr.async_get(hass).async_get(seed["device"]).area_id == seed["office"]


async def test_assign_area_auto_creates_destination(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    response = await _call(
        hass,
        SERVICE_ASSIGN_AREA,
        area="Garage",
        domains=["light"],
        scope=["entities"],
        create_missing=True,
        confirm=True,
    )
    assert response["counts"]["created"] == 1
    garage = _area_id_by_name(hass, "Garage")
    assert garage is not None
    assert er.async_get(hass).async_get(seed["light"]).area_id == garage


async def test_assign_area_unknown_destination_warns(
    hass: HomeAssistant, setup_integration
) -> None:
    _seed(hass)
    response = await _call(
        hass, SERVICE_ASSIGN_AREA, area="Nowhere", domains=["light"], scope=["entities"]
    )
    assert response["warning_count"] >= 1
    assert response["counts"]["updated"] == 0


async def test_assign_area_is_undoable(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass,
        SERVICE_ASSIGN_AREA,
        area=seed["office"],
        domains=["light"],
        scope=["entities"],
        confirm=True,
    )
    assert er.async_get(hass).async_get(seed["light"]).area_id == seed["office"]
    await _call(hass, SERVICE_UNDO_LAST, confirm=True)
    assert er.async_get(hass).async_get(seed["light"]).area_id is None


async def test_set_area_floor_sets_floor(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    response = await _call(
        hass, SERVICE_SET_AREA_FLOOR, areas=[seed["kitchen"]], floor=seed["ground"], confirm=True
    )
    assert ar.async_get(hass).async_get_area(seed["kitchen"]).floor_id == seed["ground"]
    assert response["journal_id"]


async def test_set_area_floor_auto_creates_floor(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    response = await _call(
        hass,
        SERVICE_SET_AREA_FLOOR,
        areas=["Office"],
        floor="Upstairs",
        create_missing=True,
        confirm=True,
    )
    assert response["counts"]["created"] == 1
    upstairs = _floor_id_by_name(hass, "Upstairs")
    assert upstairs is not None
    assert ar.async_get(hass).async_get_area(seed["office"]).floor_id == upstairs


async def test_set_area_floor_unknown_area_warns(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    response = await _call(hass, SERVICE_SET_AREA_FLOOR, areas=["Ghost"], floor=seed["ground"])
    assert response["warning_count"] >= 1
    assert response["counts"]["updated"] == 0


async def test_set_area_floor_is_undoable(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass, SERVICE_SET_AREA_FLOOR, areas=[seed["kitchen"]], floor=seed["ground"], confirm=True
    )
    assert ar.async_get(hass).async_get_area(seed["kitchen"]).floor_id == seed["ground"]
    await _call(hass, SERVICE_UNDO_LAST, confirm=True)
    assert ar.async_get(hass).async_get_area(seed["kitchen"]).floor_id is None


async def test_bulk_labels_add(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="add",
        labels=[seed["cozy"]],
        domains=["light"],
        scope=["entities"],
        confirm=True,
    )
    assert er.async_get(hass).async_get(seed["light"]).labels == {seed["cozy"]}


async def test_bulk_labels_remove_by_name(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="remove",
        labels=["Cozy"],
        entities=[seed["switch"]],
        scope=["entities"],
        confirm=True,
    )
    assert er.async_get(hass).async_get(seed["switch"]).labels == set()


async def test_bulk_labels_replace_clears(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="replace",
        labels=[],
        entities=[seed["switch"]],
        scope=["entities"],
        confirm=True,
    )
    assert er.async_get(hass).async_get(seed["switch"]).labels == set()


async def test_bulk_labels_auto_creates_label(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    response = await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="add",
        labels=["NewTag"],
        entities=[seed["light"]],
        scope=["entities"],
        create_missing=True,
        confirm=True,
    )
    assert response["counts"]["created"] == 1
    new_label = _label_id_by_name(hass, "NewTag")
    assert new_label is not None
    assert new_label in er.async_get(hass).async_get(seed["light"]).labels


async def test_bulk_labels_add_missing_without_create_warns(
    hass: HomeAssistant, setup_integration
) -> None:
    seed = _seed(hass)
    response = await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="add",
        labels=["Ghost"],
        entities=[seed["light"]],
        scope=["entities"],
    )
    assert response["warning_count"] >= 1
    assert response["counts"]["updated"] == 0


async def test_bulk_labels_scope_areas(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="add",
        labels=[seed["cozy"]],
        areas=["Kitchen"],
        scope=["areas"],
        confirm=True,
    )
    assert seed["cozy"] in ar.async_get(hass).async_get_area(seed["kitchen"]).labels


async def test_bulk_labels_no_op_when_already_present(
    hass: HomeAssistant, setup_integration
) -> None:
    seed = _seed(hass)
    response = await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="add",
        labels=[seed["cozy"]],
        entities=[seed["switch"]],
        scope=["entities"],
    )
    assert response["counts"]["updated"] == 0


async def test_bulk_labels_is_undoable(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await _call(
        hass,
        SERVICE_BULK_LABELS,
        operation="add",
        labels=[seed["cozy"]],
        entities=[seed["light"]],
        scope=["entities"],
        confirm=True,
    )
    assert er.async_get(hass).async_get(seed["light"]).labels == {seed["cozy"]}
    await _call(hass, SERVICE_UNDO_LAST, confirm=True)
    restored = er.async_get(hass).async_get(seed["light"]).labels
    assert restored == set()
    assert isinstance(restored, set)
