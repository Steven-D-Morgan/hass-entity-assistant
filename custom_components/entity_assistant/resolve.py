"""Name-to-id resolution with opt-in create for Entity Assistant."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, floor_registry as fr, label_registry as lr

from .change_plan import NewRef, ObjectCreate
from .const import OBJECT_AREA, OBJECT_FLOOR, OBJECT_LABEL


def _warn(row: int | None, key: str, column: str, message: str) -> dict[str, Any]:
    return {"row": row, "key": key, "column": column, "message": message}


class _Resolver:
    def __init__(self, hass: HomeAssistant, *, create_missing: bool) -> None:
        self.create_missing = create_missing
        self.creates: list[ObjectCreate] = []
        self._refs: dict[tuple[str, str], str] = {}
        self._labels: dict[str, str] = {}
        for label in lr.async_get(hass).labels.values():
            self._labels.setdefault(label.name.casefold(), label.label_id)
        self._areas: dict[str, str] = {}
        for area in ar.async_get(hass).areas.values():
            self._areas.setdefault(area.name.casefold(), area.id)
        self._floors: dict[str, str] = {}
        for floor in fr.async_get(hass).floors.values():
            self._floors.setdefault(floor.name.casefold(), floor.floor_id)

    def _resolve(
        self,
        kind: str,
        existing: dict[str, str],
        object_type: str,
        name: str,
        warnings: list[dict[str, Any]],
        row: int,
        key: str,
        column: str,
    ) -> str | NewRef | None:
        folded = name.casefold()
        if folded in existing:
            return existing[folded]
        if not self.create_missing:
            warnings.append(
                _warn(
                    row,
                    key,
                    column,
                    f"{kind} '{name}' not found; skipped "
                    "(set create_missing: true to auto-create it)",
                )
            )
            return None
        ref_key = (object_type, folded)
        ref = self._refs.get(ref_key)
        if ref is None:
            ref = f"{object_type}-{len(self._refs)}"
            self._refs[ref_key] = ref
            self.creates.append(ObjectCreate(object_type, temp_ref=ref, fields={"name": name}))
        return NewRef(ref)

    def resolve_label(
        self, name: str, warnings: list[dict[str, Any]], row: int, key: str
    ) -> str | NewRef | None:
        return self._resolve(
            "label", self._labels, OBJECT_LABEL, name, warnings, row, key, "labels"
        )

    def resolve_area(
        self, name: str, warnings: list[dict[str, Any]], row: int, key: str
    ) -> str | NewRef | None:
        return self._resolve(
            "area", self._areas, OBJECT_AREA, name, warnings, row, key, "area_name"
        )

    def resolve_floor(
        self, name: str, warnings: list[dict[str, Any]], row: int, key: str
    ) -> str | NewRef | None:
        return self._resolve("floor", self._floors, OBJECT_FLOOR, name, warnings, row, key, "floor")
