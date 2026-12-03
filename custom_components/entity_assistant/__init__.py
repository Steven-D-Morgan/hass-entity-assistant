"""The Entity Assistant integration."""

from __future__ import annotations

from datetime import timedelta
import logging
from urllib.parse import urlencode

from homeassistant.components import persistent_notification
from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.network import NoURLAvailableError, get_url
import voluptuous as vol

from .bulk import async_handle_assign_area, async_handle_bulk_labels, async_handle_set_area_floor
from .const import (
    ASSIGN_SCOPES,
    ATTR_AREA,
    ATTR_AREAS,
    ATTR_COLUMNS,
    ATTR_CREATE_MISSING,
    ATTR_DOMAINS,
    ATTR_DOWNLOAD_FILENAME,
    ATTR_ENTITIES,
    ATTR_EXPIRES,
    ATTR_EXPORT_TYPE,
    ATTR_EXPORT_TYPES,
    ATTR_FILENAME,
    ATTR_FLOOR,
    ATTR_FORCE,
    ATTR_FORMAT,
    ATTR_IMPORT_TYPE,
    ATTR_INCLUDE_DISABLED,
    ATTR_INCLUDE_HIDDEN,
    ATTR_JOURNAL_ID,
    ATTR_LABELS,
    ATTR_MAX_ROWS,
    ATTR_ONBOARDED,
    ATTR_ONLY_ENABLED,
    ATTR_OPERATION,
    ATTR_OUTPUT_FORMAT,
    ATTR_PRESET,
    ATTR_RESTORED_ONLY,
    ATTR_RETURN_DATA,
    ATTR_SCOPE,
    ATTR_SNAPSHOT_LABEL,
    ATTR_SORT_BY,
    ATTR_SORT_DIR,
    ATTR_STALE_DAYS,
    ATTR_STALE_ONLY,
    ATTR_UTF8_BOM,
    DATA_STORE,
    DEFAULT_ASSIGN_SCOPE,
    DEFAULT_EXPIRES,
    DEFAULT_EXPORT_TYPE,
    DEFAULT_FILENAME,
    DEFAULT_IMPORT_FORMAT,
    DEFAULT_IMPORT_TYPE,
    DEFAULT_LABEL_SCOPE,
    DEFAULT_MAX_ROWS,
    DEFAULT_OUTPUT_FORMAT,
    DEFAULT_SORT_DIR,
    DEFAULT_STALE_DAYS,
    DOMAIN,
    DOWNLOAD_URL,
    EXPORT_TYPES,
    IMPORT_FORMATS,
    IMPORT_TYPES,
    LABEL_OPERATIONS,
    LABEL_SCOPES,
    ONBOARDING_NOTIFICATION_ID,
    OUTPUT_FORMATS,
    PLATFORMS,
    SERVICE_ASSIGN_AREA,
    SERVICE_BULK_LABELS,
    SERVICE_CAPTURE_SNAPSHOT,
    SERVICE_EXPORT_CSV,
    SERVICE_GET_DOWNLOAD_URL,
    SERVICE_IMPORT_CHANGES,
    SERVICE_REMOVE_ENTITIES,
    SERVICE_REMOVE_ORPHANED,
    SERVICE_SET_AREA_FLOOR,
    SERVICE_UNDO,
    SERVICE_UNDO_LAST,
    SORT_DIRS,
)
from .export import ExportOptions, async_run_export, build_export
from .filters import FILTER_FIELDS
from .http import EntityExportView
from .importer import async_handle_import
from .spine import (
    MUTATION_FIELDS,
    async_handle_mutation,
    async_handle_remove_orphaned,
    async_require_admin,
    compile_remove_entities,
)
from .store import EntityAssistantStore, async_get_store, async_remove_storage
from .undo import async_handle_undo

_LOGGER = logging.getLogger(__name__)

_VIEW_REGISTERED = f"{DOMAIN}_view_registered"

_CURRENT_ENTITY_UNIQUE_ID_SUFFIXES = frozenset({"_export_csv", "_export_orphaned"})

REMOVE_ORPHANED_SCHEMA = vol.Schema({**MUTATION_FIELDS})

CAPTURE_SNAPSHOT_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_SNAPSHOT_LABEL, default=""): cv.string,
        vol.Optional(ATTR_EXPORT_TYPES): vol.All(cv.ensure_list, [vol.In(EXPORT_TYPES)]),
    }
)

REMOVE_ENTITIES_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_DOMAINS): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_RESTORED_ONLY, default=False): cv.boolean,
        **MUTATION_FIELDS,
    }
)

IMPORT_CHANGES_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_FILENAME): cv.string,
        vol.Optional(ATTR_FORMAT, default=DEFAULT_IMPORT_FORMAT): vol.In(IMPORT_FORMATS),
        vol.Optional(ATTR_IMPORT_TYPE, default=DEFAULT_IMPORT_TYPE): vol.In(IMPORT_TYPES),
        vol.Optional(ATTR_CREATE_MISSING, default=False): cv.boolean,
        **MUTATION_FIELDS,
    }
)

UNDO_LAST_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_FORCE, default=False): cv.boolean,
        **MUTATION_FIELDS,
    }
)

UNDO_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_JOURNAL_ID): cv.string,
        vol.Optional(ATTR_FORCE, default=False): cv.boolean,
        **MUTATION_FIELDS,
    }
)

ASSIGN_AREA_SCHEMA = vol.Schema(
    {
        **FILTER_FIELDS,
        vol.Required(ATTR_AREA): cv.string,
        vol.Optional(ATTR_SCOPE, default=DEFAULT_ASSIGN_SCOPE): vol.All(
            cv.ensure_list, [vol.In(ASSIGN_SCOPES)]
        ),
        vol.Optional(ATTR_CREATE_MISSING, default=False): cv.boolean,
        **MUTATION_FIELDS,
    }
)

SET_AREA_FLOOR_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_AREAS): vol.All(cv.ensure_list, [cv.string]),
        vol.Required(ATTR_FLOOR): cv.string,
        vol.Optional(ATTR_CREATE_MISSING, default=False): cv.boolean,
        **MUTATION_FIELDS,
    }
)

BULK_LABELS_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_OPERATION): vol.In(LABEL_OPERATIONS),
        vol.Optional(ATTR_LABELS, default=list): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_ENTITIES): cv.entity_ids,
        vol.Optional(ATTR_DOMAINS): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_AREAS): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(ATTR_STALE_ONLY, default=False): cv.boolean,
        vol.Optional(ATTR_STALE_DAYS, default=DEFAULT_STALE_DAYS): cv.positive_int,
        vol.Optional(ATTR_RESTORED_ONLY, default=False): cv.boolean,
        vol.Optional(ATTR_SCOPE, default=DEFAULT_LABEL_SCOPE): vol.All(
            cv.ensure_list, [vol.In(LABEL_SCOPES)]
        ),
        vol.Optional(ATTR_CREATE_MISSING, default=False): cv.boolean,
        **MUTATION_FIELDS,
    }
)


_OPTION_FIELDS = {
    vol.Optional(ATTR_EXPORT_TYPE, default=DEFAULT_EXPORT_TYPE): vol.In(EXPORT_TYPES),
    vol.Optional(ATTR_INCLUDE_DISABLED, default=True): cv.boolean,
    vol.Optional(ATTR_INCLUDE_HIDDEN, default=True): cv.boolean,
    vol.Optional(ATTR_ONLY_ENABLED, default=False): cv.boolean,
    vol.Optional(ATTR_DOMAINS): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_AREAS): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_STALE_ONLY, default=False): cv.boolean,
    vol.Optional(ATTR_STALE_DAYS, default=DEFAULT_STALE_DAYS): cv.positive_int,
    vol.Optional(ATTR_UTF8_BOM, default=False): cv.boolean,
    vol.Optional(ATTR_OUTPUT_FORMAT, default=DEFAULT_OUTPUT_FORMAT): vol.In(OUTPUT_FORMATS),
    vol.Optional(ATTR_SORT_BY): cv.string,
    vol.Optional(ATTR_SORT_DIR, default=DEFAULT_SORT_DIR): vol.In(SORT_DIRS),
    vol.Optional(ATTR_COLUMNS): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional(ATTR_PRESET): cv.string,
}

EXPORT_CSV_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_FILENAME, default=DEFAULT_FILENAME): cv.string,
        vol.Optional(ATTR_RETURN_DATA, default=False): cv.boolean,
        vol.Optional(ATTR_MAX_ROWS, default=DEFAULT_MAX_ROWS): cv.positive_int,
        **_OPTION_FIELDS,
    }
)

GET_DOWNLOAD_URL_SCHEMA = vol.Schema(
    {
        vol.Optional(ATTR_EXPIRES, default=DEFAULT_EXPIRES): cv.positive_int,
        vol.Optional(ATTR_DOWNLOAD_FILENAME): cv.string,
        **_OPTION_FIELDS,
    }
)


def _options_from_call(call: ServiceCall) -> ExportOptions:
    domains = call.data.get(ATTR_DOMAINS)
    areas = call.data.get(ATTR_AREAS)
    return ExportOptions(
        export_type=call.data[ATTR_EXPORT_TYPE],
        include_disabled=call.data[ATTR_INCLUDE_DISABLED],
        include_hidden=call.data[ATTR_INCLUDE_HIDDEN],
        only_enabled=call.data[ATTR_ONLY_ENABLED],
        domains=frozenset(domains) if domains else None,
        areas=frozenset(areas) if areas else None,
        stale_only=call.data[ATTR_STALE_ONLY],
        stale_days=call.data[ATTR_STALE_DAYS],
        utf8_bom=call.data[ATTR_UTF8_BOM],
        output_format=call.data[ATTR_OUTPUT_FORMAT],
        sort_by=call.data.get(ATTR_SORT_BY),
        sort_dir=call.data[ATTR_SORT_DIR],
        download_filename=call.data.get(ATTR_DOWNLOAD_FILENAME),
        columns=call.data.get(ATTR_COLUMNS),
        preset=call.data.get(ATTR_PRESET),
    )


def _options_to_query(options: ExportOptions) -> dict[str, str]:
    query = {
        "export_type": options.export_type,
        "include_disabled": str(options.include_disabled).lower(),
        "include_hidden": str(options.include_hidden).lower(),
        "only_enabled": str(options.only_enabled).lower(),
        "stale_only": str(options.stale_only).lower(),
        "stale_days": str(options.stale_days),
        "utf8_bom": str(options.utf8_bom).lower(),
        "output_format": options.output_format,
        "sort_dir": options.sort_dir,
    }
    if options.sort_by:
        query["sort_by"] = options.sort_by
    if options.download_filename:
        query["download_filename"] = options.download_filename
    if options.columns:
        query["columns"] = ",".join(options.columns)
    if options.preset:
        query["preset"] = options.preset
    if options.domains:
        query["domains"] = ",".join(sorted(options.domains))
    if options.areas:
        query["areas"] = ",".join(sorted(options.areas))
    return query


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.version > 1:
        return False
    return True


@callback
def _async_cleanup_stale_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ent_reg = er.async_get(hass)
    expected = {f"{entry.entry_id}{suffix}" for suffix in _CURRENT_ENTITY_UNIQUE_ID_SUFFIXES}
    for registry_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if registry_entry.platform != DOMAIN:
            continue
        if registry_entry.unique_id in expected:
            continue
        _LOGGER.info(
            "Removing stale %s (unique_id=%s) left by a previous version",
            registry_entry.entity_id,
            registry_entry.unique_id,
        )
        ent_reg.async_remove(registry_entry.entity_id)


@callback
def _async_notify_onboarding(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if entry.data.get(ATTR_ONBOARDED):
        return
    persistent_notification.async_create(
        hass,
        (
            "Entity Assistant is ready.\n\n"
            "- Press the **Export entity list** button on the Entity Assistant "
            "device to write a CSV to your config directory.\n"
            "- Or call the `entity_assistant.export_csv` / `get_download_url` "
            "services for CSV, JSON, or YAML.\n"
            "- Use **Configure** on the integration to set the button's defaults.\n\n"
            "[Documentation](https://github.com/Steven-D-Morgan/hass-entity-assistant)"
        ),
        title="Entity Assistant",
        notification_id=ONBOARDING_NOTIFICATION_ID,
    )
    hass.config_entries.async_update_entry(entry, data={**entry.data, ATTR_ONBOARDED: True})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = EntityAssistantStore(hass, entry)
    await store.async_load()
    hass.data[DATA_STORE] = store

    async def handle_export_csv(call: ServiceCall) -> ServiceResponse:
        await async_require_admin(hass, call.context)
        options = _options_from_call(call)
        if call.data[ATTR_RETURN_DATA]:
            columns, rows = build_export(hass, options)
            max_rows = call.data[ATTR_MAX_ROWS]
            return {
                "columns": columns,
                "rows": rows[:max_rows],
                "row_count": len(rows),
                "truncated": len(rows) > max_rows,
            }
        path, count = await async_run_export(
            hass, options, call.data[ATTR_FILENAME], triggered_by="service"
        )
        return {"path": path, "row_count": count}

    async def handle_get_download_url(call: ServiceCall) -> ServiceResponse:
        await async_require_admin(hass, call.context)
        options = _options_from_call(call)
        expires = call.data[ATTR_EXPIRES]

        query = urlencode(_options_to_query(options))
        path = f"{DOWNLOAD_URL}?{query}"
        signed = async_sign_path(hass, path, timedelta(seconds=expires))

        try:
            url = f"{get_url(hass, prefer_external=True)}{signed}"
        except NoURLAvailableError:
            url = signed

        return {"url": url, "expires_in": expires}

    hass.services.async_register(
        DOMAIN,
        SERVICE_EXPORT_CSV,
        handle_export_csv,
        schema=EXPORT_CSV_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_DOWNLOAD_URL,
        handle_get_download_url,
        schema=GET_DOWNLOAD_URL_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    async def handle_remove_orphaned(call: ServiceCall) -> ServiceResponse:
        return await async_handle_remove_orphaned(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_REMOVE_ORPHANED,
        handle_remove_orphaned,
        schema=REMOVE_ORPHANED_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_capture_snapshot(call: ServiceCall) -> ServiceResponse:
        await async_require_admin(hass, call.context)
        return await async_get_store(hass).async_capture_snapshot(
            label=call.data[ATTR_SNAPSHOT_LABEL],
            export_types=call.data.get(ATTR_EXPORT_TYPES),
            context=call.context,
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_CAPTURE_SNAPSHOT,
        handle_capture_snapshot,
        schema=CAPTURE_SNAPSHOT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_remove_entities(call: ServiceCall) -> ServiceResponse:
        return await async_handle_mutation(hass, call, compile_remove_entities)

    hass.services.async_register(
        DOMAIN,
        SERVICE_REMOVE_ENTITIES,
        handle_remove_entities,
        schema=REMOVE_ENTITIES_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_import_changes(call: ServiceCall) -> ServiceResponse:
        return await async_handle_import(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_IMPORT_CHANGES,
        handle_import_changes,
        schema=IMPORT_CHANGES_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_undo_last(call: ServiceCall) -> ServiceResponse:
        return await async_handle_undo(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_UNDO_LAST,
        handle_undo_last,
        schema=UNDO_LAST_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_undo(call: ServiceCall) -> ServiceResponse:
        return await async_handle_undo(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_UNDO,
        handle_undo,
        schema=UNDO_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_assign_area(call: ServiceCall) -> ServiceResponse:
        return await async_handle_assign_area(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_ASSIGN_AREA,
        handle_assign_area,
        schema=ASSIGN_AREA_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_set_area_floor(call: ServiceCall) -> ServiceResponse:
        return await async_handle_set_area_floor(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_AREA_FLOOR,
        handle_set_area_floor,
        schema=SET_AREA_FLOOR_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def handle_bulk_labels(call: ServiceCall) -> ServiceResponse:
        return await async_handle_bulk_labels(hass, call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_BULK_LABELS,
        handle_bulk_labels,
        schema=BULK_LABELS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )

    if not hass.data.get(_VIEW_REGISTERED):
        hass.http.register_view(EntityExportView(hass))
        hass.data[_VIEW_REGISTERED] = True

    _async_cleanup_stale_entities(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    _async_notify_onboarding(hass, entry)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = bool(await hass.config_entries.async_unload_platforms(entry, PLATFORMS))
    if unload_ok:
        hass.services.async_remove(DOMAIN, SERVICE_EXPORT_CSV)
        hass.services.async_remove(DOMAIN, SERVICE_GET_DOWNLOAD_URL)
        hass.services.async_remove(DOMAIN, SERVICE_REMOVE_ORPHANED)
        hass.services.async_remove(DOMAIN, SERVICE_CAPTURE_SNAPSHOT)
        hass.services.async_remove(DOMAIN, SERVICE_REMOVE_ENTITIES)
        hass.services.async_remove(DOMAIN, SERVICE_IMPORT_CHANGES)
        hass.services.async_remove(DOMAIN, SERVICE_UNDO)
        hass.services.async_remove(DOMAIN, SERVICE_UNDO_LAST)
        hass.services.async_remove(DOMAIN, SERVICE_ASSIGN_AREA)
        hass.services.async_remove(DOMAIN, SERVICE_SET_AREA_FLOOR)
        hass.services.async_remove(DOMAIN, SERVICE_BULK_LABELS)
        store = hass.data.pop(DATA_STORE, None)
        if store is not None:
            await store.async_save_now()
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await async_remove_storage(hass, entry)
