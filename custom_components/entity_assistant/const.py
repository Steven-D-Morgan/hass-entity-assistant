"""Constants for the Entity Assistant integration."""

from homeassistant.const import Platform

DOMAIN = "entity_assistant"

PLATFORMS = [Platform.BUTTON, Platform.SENSOR]

SERVICE_EXPORT_CSV = "export_csv"
SERVICE_GET_DOWNLOAD_URL = "get_download_url"
SERVICE_REMOVE_ORPHANED = "remove_orphaned"
SERVICE_CAPTURE_SNAPSHOT = "capture_snapshot"
SERVICE_REMOVE_ENTITIES = "remove_entities"
SERVICE_IMPORT_CHANGES = "import_changes"
SERVICE_UNDO = "undo"
SERVICE_UNDO_LAST = "undo_last"
SERVICE_ASSIGN_AREA = "assign_area"
SERVICE_SET_AREA_FLOOR = "set_area_floor"
SERVICE_BULK_LABELS = "bulk_labels"

ATTR_FILENAME = "filename"
ATTR_INCLUDE_DISABLED = "include_disabled"
ATTR_INCLUDE_HIDDEN = "include_hidden"
ATTR_ONLY_ENABLED = "only_enabled"
ATTR_EXPORT_TYPE = "export_type"
ATTR_DOMAINS = "domains"
ATTR_AREAS = "areas"
ATTR_ENTITIES = "entities"
ATTR_LABELS = "labels"
ATTR_EXPIRES = "expires"
ATTR_DOWNLOAD_FILENAME = "download_filename"
ATTR_STALE_ONLY = "stale_only"
ATTR_STALE_DAYS = "stale_days"
ATTR_UTF8_BOM = "utf8_bom"
ATTR_OUTPUT_FORMAT = "output_format"
ATTR_SORT_BY = "sort_by"
ATTR_SORT_DIR = "sort_dir"
ATTR_COLUMNS = "columns"
ATTR_PRESET = "preset"
ATTR_RETURN_DATA = "return_data"
ATTR_MAX_ROWS = "max_rows"
ATTR_DRY_RUN = "dry_run"
ATTR_CONFIRM = "confirm"
ATTR_SNAPSHOT_LABEL = "label"
ATTR_EXPORT_TYPES = "export_types"
ATTR_RESTORED_ONLY = "restored_only"
ATTR_CREATE_MISSING = "create_missing"
ATTR_FORMAT = "format"
ATTR_IMPORT_TYPE = "import_type"
ATTR_JOURNAL_ID = "journal_id"
ATTR_FORCE = "force"
ATTR_AREA = "area"
ATTR_FLOOR = "floor"
ATTR_SCOPE = "scope"
ATTR_OPERATION = "operation"

SCOPE_ENTITIES = "entities"
SCOPE_DEVICES = "devices"
SCOPE_AREAS = "areas"
ASSIGN_SCOPES = [SCOPE_ENTITIES, SCOPE_DEVICES]
LABEL_SCOPES = [SCOPE_ENTITIES, SCOPE_DEVICES, SCOPE_AREAS]
DEFAULT_ASSIGN_SCOPE = [SCOPE_ENTITIES, SCOPE_DEVICES]
DEFAULT_LABEL_SCOPE = [SCOPE_ENTITIES, SCOPE_DEVICES]

LABEL_OP_ADD = "add"
LABEL_OP_REMOVE = "remove"
LABEL_OP_REPLACE = "replace"
LABEL_OPERATIONS = [LABEL_OP_ADD, LABEL_OP_REMOVE, LABEL_OP_REPLACE]

DEFAULT_FILENAME = "entity_export.csv"
DEFAULT_STALE_FILENAME = "entity_export_stale.csv"
EXPORT_SUBDIR = "entity_assistant"
DEFAULT_EXPIRES = 120
DEFAULT_STALE_DAYS = 30
DEFAULT_MAX_ROWS = 1000

EXPORT_TYPE_ENTITIES = "entities"
EXPORT_TYPE_DEVICES = "devices"
EXPORT_TYPE_AREAS = "areas"
EXPORT_TYPE_FLOORS = "floors"
EXPORT_TYPE_LABELS = "labels"
EXPORT_TYPES = [
    EXPORT_TYPE_ENTITIES,
    EXPORT_TYPE_DEVICES,
    EXPORT_TYPE_AREAS,
    EXPORT_TYPE_FLOORS,
    EXPORT_TYPE_LABELS,
]
DEFAULT_EXPORT_TYPE = EXPORT_TYPE_ENTITIES

IMPORT_FORMAT_AUTO = "auto"
IMPORT_FORMAT_CSV = "csv"
IMPORT_FORMAT_JSON = "json"
IMPORT_FORMATS = [IMPORT_FORMAT_AUTO, IMPORT_FORMAT_CSV, IMPORT_FORMAT_JSON]
DEFAULT_IMPORT_FORMAT = IMPORT_FORMAT_AUTO

IMPORT_TYPE_AUTO = "auto"
IMPORT_TYPES = [IMPORT_TYPE_AUTO, *EXPORT_TYPES]
DEFAULT_IMPORT_TYPE = IMPORT_TYPE_AUTO

KEY_COLUMN = {
    EXPORT_TYPE_ENTITIES: "registry_id",
    EXPORT_TYPE_DEVICES: "device_id",
    EXPORT_TYPE_AREAS: "area_id",
    EXPORT_TYPE_FLOORS: "floor_id",
    EXPORT_TYPE_LABELS: "label_id",
}

OUTPUT_FORMAT_CSV = "csv"
OUTPUT_FORMAT_JSON = "json"
OUTPUT_FORMAT_YAML = "yaml"
OUTPUT_FORMATS = [OUTPUT_FORMAT_CSV, OUTPUT_FORMAT_JSON, OUTPUT_FORMAT_YAML]
DEFAULT_OUTPUT_FORMAT = OUTPUT_FORMAT_CSV

OUTPUT_FORMAT_CONTENT_TYPES = {
    OUTPUT_FORMAT_CSV: "text/csv",
    OUTPUT_FORMAT_JSON: "application/json",
    OUTPUT_FORMAT_YAML: "application/yaml",
}

SORT_DIR_ASC = "asc"
SORT_DIR_DESC = "desc"
SORT_DIRS = [SORT_DIR_ASC, SORT_DIR_DESC]
DEFAULT_SORT_DIR = SORT_DIR_ASC

ATTR_ONBOARDED = "onboarded"
ONBOARDING_NOTIFICATION_ID = f"{DOMAIN}_onboarding"

EVENT_EXPORT_COMPLETED = "entity_assistant_export_completed"
EVENT_EXPORT_FAILED = "entity_assistant_export_failed"
EVENT_ORPHANED_REMOVED = "entity_assistant_orphaned_removed"
EVENT_CHANGES_APPLIED = "entity_assistant_changes_applied"

OBJECT_ENTITY = "entity"
OBJECT_DEVICE = "device"
OBJECT_AREA = "area"
OBJECT_FLOOR = "floor"
OBJECT_LABEL = "label"
OBJECT_TYPES = [OBJECT_ENTITY, OBJECT_DEVICE, OBJECT_AREA, OBJECT_FLOOR, OBJECT_LABEL]
CREATABLE_TYPES = frozenset({OBJECT_AREA, OBJECT_FLOOR, OBJECT_LABEL})
REMOVABLE_TYPES = frozenset({OBJECT_ENTITY, OBJECT_DEVICE, OBJECT_AREA})

OBJECT_TO_EXPORT = {
    OBJECT_ENTITY: EXPORT_TYPE_ENTITIES,
    OBJECT_DEVICE: EXPORT_TYPE_DEVICES,
    OBJECT_AREA: EXPORT_TYPE_AREAS,
    OBJECT_FLOOR: EXPORT_TYPE_FLOORS,
    OBJECT_LABEL: EXPORT_TYPE_LABELS,
}

DEFAULT_CHUNK_SIZE = 50

DATA_STORE = f"{DOMAIN}_store"
STORAGE_VERSION = 1
STORAGE_MINOR_VERSION = 1
STORAGE_KEY_SNAPSHOTS = f"{DOMAIN}.snapshots"
STORAGE_KEY_JOURNAL = f"{DOMAIN}.journal"
STORE_SAVE_DELAY = 2.0
DEFAULT_KEEP_SNAPSHOTS = 5
DEFAULT_KEEP_JOURNAL = 20
TRIGGER_AUTO = "auto"
TRIGGER_MANUAL = "manual"

DOWNLOAD_URL = "/api/entity_assistant/export.csv"
DOWNLOAD_FILENAME_BASE = "entity_export"
DOWNLOAD_FILENAME = "entity_export.csv"

ENTITY_COLUMNS = [
    "entity_id",
    "registry_id",
    "name",
    "original_name",
    "icon",
    "platform",
    "config_entry",
    "device_id",
    "device_name",
    "device_manufacturer",
    "device_model",
    "area_id",
    "area_name",
    "floor",
    "labels",
    "aliases",
    "categories",
    "entity_category",
    "device_class",
    "unit_of_measurement",
    "state",
    "available",
    "last_changed",
    "last_changed_days",
    "stale",
    "stale_reason",
    "enabled",
    "disabled_by",
    "hidden_by",
    "unique_id",
]

DEVICE_COLUMNS = [
    "device_id",
    "name",
    "name_by_user",
    "manufacturer",
    "model",
    "sw_version",
    "hw_version",
    "area_id",
    "area_name",
    "floor",
    "labels",
    "config_entries",
    "via_device_id",
    "entity_count",
    "available_entity_count",
    "disabled_by",
    "stale",
    "stale_reason",
]

AREA_COLUMNS = [
    "area_id",
    "name",
    "icon",
    "floor_id",
    "floor",
    "labels",
    "aliases",
    "device_count",
    "entity_count",
    "picture",
    "stale",
    "stale_reason",
]

FLOOR_COLUMNS = [
    "floor_id",
    "name",
    "level",
    "icon",
    "aliases",
    "area_count",
]

LABEL_COLUMNS = [
    "label_id",
    "name",
    "color",
    "icon",
    "description",
    "entity_count",
    "device_count",
    "area_count",
]

COLUMNS_BY_TYPE = {
    EXPORT_TYPE_ENTITIES: ENTITY_COLUMNS,
    EXPORT_TYPE_DEVICES: DEVICE_COLUMNS,
    EXPORT_TYPE_AREAS: AREA_COLUMNS,
    EXPORT_TYPE_FLOORS: FLOOR_COLUMNS,
    EXPORT_TYPE_LABELS: LABEL_COLUMNS,
}

COLUMN_PRESETS = {
    EXPORT_TYPE_ENTITIES: {
        "minimal": ["entity_id", "name", "area_name", "state"],
        "identity": ["entity_id", "registry_id", "unique_id", "platform", "device_id"],
        "stale": ["entity_id", "name", "stale", "stale_reason"],
    },
    EXPORT_TYPE_DEVICES: {
        "minimal": ["device_id", "name", "area_name", "manufacturer", "model"],
        "stale": ["device_id", "name", "stale", "stale_reason"],
    },
    EXPORT_TYPE_AREAS: {
        "minimal": ["area_id", "name", "floor", "device_count", "entity_count"],
    },
    EXPORT_TYPE_FLOORS: {
        "minimal": ["floor_id", "name", "level", "area_count"],
    },
    EXPORT_TYPE_LABELS: {
        "minimal": ["label_id", "name", "color", "entity_count", "device_count", "area_count"],
    },
}

PRESET_NAMES = sorted({name for presets in COLUMN_PRESETS.values() for name in presets})
