from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    label_registry as lr,
)
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.entity_assistant import spine
from custom_components.entity_assistant.change_plan import ChangePlan, FieldChange
from custom_components.entity_assistant.const import (
    DOMAIN,
    OBJECT_ENTITY,
    OBJECT_LABEL,
    SERVICE_UNDO,
    SERVICE_UNDO_LAST,
)


def _seed(hass: HomeAssistant) -> dict:
    integration = MockConfigEntry(domain="undo_test", title="Undo")
    integration.add_to_hass(hass)
    area = ar.async_get(hass).async_create("Living Room")
    label = lr.async_get(hass).async_create("Cozy")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=integration.entry_id,
        identifiers={("undo_test", "d1")},
        name="Lamp Device",
    )
    entity = er.async_get(hass).async_get_or_create(
        "light",
        "undo_test",
        "lamp_1",
        config_entry=integration,
        device_id=device.id,
        original_name="Lamp",
    )
    return {
        "area_id": area.id,
        "label_id": label.label_id,
        "entity_id": entity.entity_id,
        "registry_id": entity.id,
    }


def _rename_label_plan(label_id: str, to: str, *, frm: str = "Cozy") -> ChangePlan:
    return ChangePlan(
        producer="test",
        updates=[FieldChange(OBJECT_LABEL, label_id, "name", from_=frm, to=to)],
    )


async def _call_undo_last(hass: HomeAssistant, **data) -> dict:
    return await hass.services.async_call(
        DOMAIN, SERVICE_UNDO_LAST, data, blocking=True, return_response=True
    )


async def test_undo_last_restores_scalar(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await spine.async_commit_plan(
        hass, _rename_label_plan(seed["label_id"], "Warm"), triggered_by="test"
    )
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Warm"

    response = await _call_undo_last(hass, confirm=True)

    assert response["found"] is True
    assert response["skipped"] == 0
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Cozy"


async def test_undo_last_dry_run_changes_nothing(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await spine.async_commit_plan(
        hass, _rename_label_plan(seed["label_id"], "Warm"), triggered_by="test"
    )

    response = await _call_undo_last(hass)

    assert response["dry_run"] is True
    assert response["counts"]["updated"] == 1
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Warm"


async def test_undo_restores_labels_as_a_set(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    plan = ChangePlan(
        producer="test",
        updates=[
            FieldChange(
                OBJECT_ENTITY, seed["registry_id"], "labels", from_=set(), to={seed["label_id"]}
            )
        ],
    )
    await spine.async_commit_plan(hass, plan, triggered_by="test")
    assert er.async_get(hass).async_get(seed["entity_id"]).labels == {seed["label_id"]}

    await _call_undo_last(hass, confirm=True)

    restored = er.async_get(hass).async_get(seed["entity_id"]).labels
    assert restored == set()
    assert isinstance(restored, set)


async def test_undo_by_journal_id(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    result = await spine.async_commit_plan(
        hass, _rename_label_plan(seed["label_id"], "Warm"), triggered_by="test"
    )

    response = await hass.services.async_call(
        DOMAIN,
        SERVICE_UNDO,
        {"journal_id": result.journal_id, "confirm": True},
        blocking=True,
        return_response=True,
    )

    assert response["journal_id"] == result.journal_id
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Cozy"


async def test_undo_unknown_journal_id_raises(hass: HomeAssistant, setup_integration) -> None:
    _seed(hass)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_UNDO,
            {"journal_id": "does_not_exist"},
            blocking=True,
            return_response=True,
        )


async def test_conflict_is_skipped_without_force(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await spine.async_commit_plan(
        hass, _rename_label_plan(seed["label_id"], "Warm"), triggered_by="test"
    )
    lr.async_get(hass).async_update(seed["label_id"], name="Hot")

    response = await _call_undo_last(hass, confirm=True)

    assert response["skipped"] == 1
    assert response["conflicts"][0]["field"] == "name"
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Hot"


async def test_force_applies_over_conflict(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await spine.async_commit_plan(
        hass, _rename_label_plan(seed["label_id"], "Warm"), triggered_by="test"
    )
    lr.async_get(hass).async_update(seed["label_id"], name="Hot")

    response = await _call_undo_last(hass, confirm=True, force=True)

    assert response["counts"]["updated"] == 1
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Cozy"


async def test_undo_last_marks_record_so_it_is_not_reused(
    hass: HomeAssistant, setup_integration
) -> None:
    seed = _seed(hass)
    await spine.async_commit_plan(
        hass, _rename_label_plan(seed["label_id"], "Warm"), triggered_by="test"
    )
    store = hass.data[DOMAIN + "_store"]

    first = await _call_undo_last(hass, confirm=True)
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Cozy"
    assert store.get_journal(first["journal_id"]).get("undone_by")

    second = await _call_undo_last(hass, confirm=True)
    assert second["journal_id"] != first["journal_id"]
    assert lr.async_get(hass).async_get_label(seed["label_id"]).name == "Warm"


async def test_nothing_to_undo(hass: HomeAssistant, setup_integration) -> None:
    _seed(hass)
    response = await _call_undo_last(hass, confirm=True)
    assert response["found"] is False
    assert response["counts"]["updated"] == 0


async def test_undo_last_non_admin_rejected(hass: HomeAssistant, setup_integration) -> None:
    seed = _seed(hass)
    await spine.async_commit_plan(
        hass, _rename_label_plan(seed["label_id"], "Warm"), triggered_by="test"
    )
    mock_user = MagicMock()
    mock_user.is_admin = False
    hass.auth.async_get_user = AsyncMock(return_value=mock_user)

    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_UNDO_LAST,
            {"confirm": True},
            context=Context(user_id="non_admin"),
            blocking=True,
            return_response=True,
        )
