<div align="center">

<img src="entity-assistant.jpg" alt="Entity Assistant" width="180">

# Entity Assistant

[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5?style=for-the-badge)](https://hacs.xyz/)
[![Release](https://img.shields.io/github/v/release/Steven-D-Morgan/hass-entity-assistant?style=for-the-badge&color=41BDF5&label=Release)](https://github.com/Steven-D-Morgan/hass-entity-assistant/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Steven-D-Morgan/hass-entity-assistant/total?style=for-the-badge&color=41BDF5&label=Downloads)](https://github.com/Steven-D-Morgan/hass-entity-assistant/releases)

</div>

> [!IMPORTANT]
> ### $\color{red}{\textsf{Requires Home Assistant 2024.11.0 or newer}}$
> $\color{red}{\textbf{Current release (2.0.3)}}$ — minimum Home Assistant **2024.11.0**

<div align="center">

A Home Assistant custom integration that exports your registry — entities,
devices, or areas — to a CSV file, complete with `entity_id`, area, floor,
labels, device metadata, current state, and more. Edit the export in any
spreadsheet and **import it back** to rename, relabel, and reorganize in bulk
*(new in 2.0 — see [Importing edits back](#importing-edits-back))*.
Also identifies and removes orphaned entities, orphaned devices, and empty areas.

</div>

## What it exports

Choose an `export_type`: **entities** (default), **devices**, **areas**,
**floors**, or **labels**.

### Entities (one row per entity)

| Column | Description |
| --- | --- |
| `entity_id` | The entity ID (e.g. `light.kitchen`) |
| `registry_id` | Stable registry ULID — survives an `entity_id` rename; the round-trip key |
| `name` | Friendly name (user override, falling back to the original) |
| `original_name` | Name assigned by the integration |
| `icon` | Icon override (`mdi:…`), blank if none set |
| `platform` | Integration that created the entity (e.g. `hue`, `mqtt`) |
| `config_entry` | Title of the config entry it belongs to |
| `device_id` | Registry ID of the parent device |
| `device_name` | Device name (user override, falling back to the original) |
| `device_manufacturer` | Device manufacturer |
| `device_model` | Device model |
| `area_id` | Effective area ID (entity override, falling back to the device) |
| `area_name` | Effective area name |
| `floor` | Floor the area belongs to |
| `labels` | Labels assigned to the entity |
| `aliases` | Voice/Assist aliases, `", "`-joined |
| `categories` | Category assignments as `scope:category_id`, `", "`-joined |
| `entity_category` | `config`, `diagnostic`, or blank |
| `device_class` | Device class (e.g. `temperature`, `motion`) |
| `unit_of_measurement` | Unit, if any |
| `state` | Current state at export time |
| `available` | `true`/`false` (blank if not currently provided) |
| `last_changed` | When the state last changed (ISO 8601) |
| `last_changed_days` | Days since the last state change |
| `stale` | `true` if flagged stale (see below) |
| `stale_reason` | Why it's stale — e.g. `unavailable, orphaned` |
| `enabled` | `true` / `false` |
| `disabled_by` | Why it's disabled, if applicable |
| `hidden_by` | Why it's hidden, if applicable |
| `unique_id` | Integration-assigned unique ID |

### Devices (one row per device, including devices with no entities)

`device_id`, `name`, `name_by_user`, `manufacturer`, `model`, `sw_version`,
`hw_version`, `area_id`, `area_name`, `floor`, `labels`, `config_entries`,
`via_device_id`, `entity_count`, `available_entity_count`, `disabled_by`,
`stale`, `stale_reason`.

### Areas (one row per area)

`area_id`, `name`, `icon`, `floor_id`, `floor`, `labels`, `aliases`,
`device_count`, `entity_count`, `picture`, `stale`, `stale_reason`.

### Floors (one row per floor)

`floor_id`, `name`, `level`, `icon`, `aliases`, `area_count` (number of areas
assigned to the floor).

### Labels (one row per label)

`label_id`, `name`, `color`, `icon`, `description`, `entity_count`,
`device_count`, `area_count` (how many entities, devices, and areas the label is
assigned to — `0` across all three means the label is unused).

> **Multi-value columns** (`labels`, `aliases`, `categories`) are joined with
> `", "` in CSV. A label or alias that itself contains a comma is therefore
> ambiguous to split back apart — a CSV limitation; the `json`/`yaml`
> `output_format`s round-trip these losslessly.

Floors and labels have no `stale` flag — filter on `area_count` (or the label
usage counts) being `0` to find unused ones.

### Finding stale entities/devices

Every export includes a `stale` flag and a `stale_reason` column that spells out
*why* something is flagged, so you can sort/filter in your spreadsheet or pull
only the offenders with `stale_only: true`.

| Export type | `stale_reason` values |
| --- | --- |
| entities | `unavailable` (state is unavailable/unknown), `orphaned` (its config entry/integration is gone), `restored` (in the registry but not provided since the last restart; shown as `restored (entry: <state>)` when the owning integration is not loaded, e.g. `setup_retry`), `not_changed_<N>d` (no state change in `stale_days` days) |
| devices | `orphaned` (all config entries gone), `no_entities` (excludes Bluetooth-only scanner devices), `all_unavailable` |
| areas | `empty` (no devices or entities) |

`stale_days` (default 30) controls the `not_changed_<N>d` threshold. A row can
have multiple reasons, comma-separated.

> **Note:** `not_changed_<N>d` is derived from `state.last_changed`, which Home
> Assistant resets on every restart. If your instance restarts more often than
> `stale_days` (nightly-update setups often do), this reason will never fire; the
> other stale reasons are unaffected.

## Installation

### Via HACS (recommended)

1. Open HACS, search for **Entity Assistant**, install it, and restart Home
   Assistant.
2. Continue with **Add the integration** below.

If Entity Assistant hasn't appeared in your HACS catalog yet, you can add it as
a **Custom repository** instead: in HACS, **Integrations → ⋮ → Custom
repositories**, add `https://github.com/Steven-D-Morgan/hass-entity-assistant`
with category **Integration**, then install and restart as above.

### Manual

1. Copy the `custom_components/entity_assistant` folder into your Home Assistant
   `config/custom_components/` directory. The result should be
   `config/custom_components/entity_assistant/`.
2. Restart Home Assistant.

### Add the integration

Go to **Settings → Devices & Services → Add Integration**, search for
**Entity Assistant**, and add it. (It's a single-instance integration with no
configuration — this just registers the export service and shows the card in
your integrations list.)

## Using it

Four ways to export, all sharing the [options](#options) below:

- **Export entity list** button — one click. Press **Configure** on the
  integration to set its defaults (export type, filename, output format, the
  filters, UTF-8 BOM); they apply on the next press, no reload.
- **`export_csv`** service — for automations and scripts. Writes a file and
  returns `{path, row_count}`, or set `return_data: true` to get
  `{columns, rows, row_count, truncated}` back with no file written.
- **`get_download_url`** service — returns a signed, time-limited URL for a
  no-auth dashboard or browser download. Adds `expires` and `download_filename`.
  Response only.
- **HTTP endpoint** at `/api/entity_assistant/export.csv` — authenticated
  (signed URL, or a [long-lived token](https://www.home-assistant.io/docs/authentication/#your-account-profile)).
  Every option below works as a query flag (multi-value ones comma-separated).

**Registry cleanup:** the **Export orphaned entities** button writes only the
stale rows to `entity_export_stale.csv`, and the admin-only **`remove_orphaned`**
service previews by default (`dry_run: true`) or deletes orphaned
entities/devices and empty areas with `confirm: true` (returns counts + ID
lists). Removals aren't undoable — back up first.

### Importing edits back

> [!NOTE]
> **New in 2.0.** `import_changes` shipped with 2.0.0. Everything in this
> section applies to 2.0.0 and later — update to the latest release in HACS
> first. Everything else in this README works on any 1.x release too.

The admin-only **`import_changes`** service reads an edited CSV or JSON file
from the config directory and applies the changes back to the registries.
Export a type, edit it in a spreadsheet, drop the file in `/config`, and import
it:

```yaml
service: entity_assistant.import_changes
data:
  filename: entities.csv
  # dry_run defaults to true — you get a preview first
```

Review the preview, then re-run with `confirm: true` to apply. How it behaves:

- **Patch semantics.** Only [writable columns](#import-fields) are applied, only
  on the rows your file contains. **Nothing is ever removed** — import only
  updates (and, opt-in, creates). Deletion stays in `remove_orphaned`.
- **Round-trip safe.** Re-importing an unedited export changes nothing; each
  cell is compared to its current value, so only the cells you actually edited
  become writes.
- **Keyed by stable id** — `registry_id` for entities (the ULID that survives
  `entity_id` renames), `device_id` / `area_id` / `floor_id` / `label_id` for
  the rest. Entities fall back to `entity_id` with a warning if `registry_id`
  is absent. Rows whose key matches nothing are reported and skipped.
- **Auto-create by name** — with `create_missing: true`, label/area/floor names
  that don't exist yet are created and assigned in the same commit.
- **Admin-only, previewed, and snapshotted** — a pre-change snapshot is captured
  automatically before any `confirm: true` apply.
- **Comma caveat.** `labels` and `aliases` are comma-joined, so a label/area/floor
  *name* that itself contains a comma can't survive an *edited* multi-value cell.
  Avoid commas in those names, or edit such rows with the dedicated services.

Not yet supported (coming in the 2.0 line): `entity_id` renames via import, bulk
enable/disable/hide, and editing `categories`.

<a id="import-fields"></a>
**Writable columns** (others, like `state` or counts, are ignored; a blank cell
clears a clearable field):

| Type | Columns you can edit |
| --- | --- |
| entities | `name`, `icon`, `area_id` or `area_name`, `labels`, `aliases` |
| devices | `name_by_user`, `area_id` or `area_name`, `labels` |
| areas | `name`, `icon`, `picture`, `floor_id` or `floor`, `labels`, `aliases` |
| floors | `name`, `level`, `icon`, `aliases` |
| labels | `name`, `color`, `icon`, `description` |

**`import_changes` fields:** `filename` (required, in the config dir), `format`
(`auto`/`csv`/`json`), `import_type` (`auto` or a specific type), `create_missing`
(`false`), `dry_run` (`true`), `confirm` (`false`).

> **Worked examples** — filtered exports, JSON/YAML, column presets, sorting,
> dashboard download links, inline template-sensor data, bulk edits via import,
> and orphan cleanup — are in **[COOKBOOK.md](COOKBOOK.md)**.

### Undoing a change

> [!NOTE]
> **New in 2.1.** `undo` / `undo_last` restore the before-values recorded for an
> applied change. Update to the latest release in HACS first.

Since 1.9, every committed change plan records a **journal** of the field values
it changed and returns a `journal_id`. Two admin-only services replay that
journal in reverse:

```yaml
# Reverse the most recent change — previews first (dry_run defaults to true)
service: entity_assistant.undo_last
```

```yaml
# Reverse a specific change by its journal id
service: entity_assistant.undo
data:
  journal_id: 01J…     # from a service response or the changes-applied event
  confirm: true
```

- **Updates only.** The journal records field edits (names, icons, areas, labels,
  aliases, …), so undo reverses the edits made by `import_changes` and the
  bulk-edit services. **Removals are not journaled and cannot be undone** — a
  Home Assistant backup is the only way back from a removal.
- **Conflict-aware.** If a field changed since the original commit, that row is
  reported as a conflict and skipped, so undo never clobbers a newer edit. Pass
  `force: true` to restore it anyway.
- **Previewed, snapshotted, re-undoable.** Like every mutation it defaults to a
  dry run, captures a pre-change snapshot on apply, and journals its own work, so
  undoing an undo is a redo. `undo_last` walks back one change at a time.

**`undo_last` fields:** `force` (`false`), `dry_run` (`true`), `confirm` (`false`).
**`undo` fields:** `journal_id` (required), `force` (`false`), `dry_run` (`true`),
`confirm` (`false`).

### Bulk edits: area, floor, and labels

> [!NOTE]
> **New in 2.1.** `assign_area`, `set_area_floor`, and `bulk_labels` apply a
> filtered registry edit in one call. Update to the latest release in HACS first.

Three admin-only services turn the shared filter into one-call chores on the
mutation spine — **dry-run by default**, `confirm: true` to apply, a pre-change
snapshot captured on apply, and **fully reversible** via `undo` / `undo_last`
(every change is journaled):

```yaml
# Move every light currently in the Hallway into the Living Room (previews first)
service: entity_assistant.assign_area
data:
  domains: [light]
  areas: [Hallway]
  area: Living Room
```

```yaml
# Put several areas on the Ground floor, creating it if needed
service: entity_assistant.set_area_floor
data:
  areas: [Kitchen, Hallway, Living Room]
  floor: Ground
  create_missing: true
  confirm: true
```

```yaml
# Add the "Critical" label to all binary_sensors, creating the label if needed
service: entity_assistant.bulk_labels
data:
  operation: add
  labels: [Critical]
  domains: [binary_sensor]
  create_missing: true
  confirm: true
```

- **`assign_area`** moves the filtered entities and/or devices (`scope`, default
  both) to `area` (an id or name; `create_missing: true` creates it). Domain and
  staleness filters narrow entities only; devices match by area and label.
- **`set_area_floor`** sets `floor` (id or name; `create_missing: true` creates
  it) on each area in `areas`.
- **`bulk_labels`** does `operation: add` / `remove` / `replace` of `labels`
  across `scope` (entities and devices by default; add `areas` to also label the
  named areas). `create_missing: true` auto-creates labels for `add` / `replace`.

All three return `counts`, a `journal_id` (pass it to `undo`), and a `warnings`
list for names they couldn't resolve. Previews list the exact `updates`
(`{object_type, key, field, from, to}`) before you commit.

### Options

All optional. Shared by `export_csv`, `get_download_url`, and the HTTP endpoint
unless a row says otherwise.

| Field | Default | Description |
| --- | --- | --- |
| `export_type` | `entities` | `entities`, `devices`, `areas`, `floors`, or `labels` |
| `output_format` | `csv` | `csv`, `json`, or `yaml`; JSON/YAML are lossless (values verbatim, no BOM/formula guard) and set the download `Content-Type`/extension |
| `columns` | — | Ordered subset of columns; unknown names dropped, full set used if none valid. Overrides `preset` |
| `preset` | — | Named set: `minimal` (all types), `identity` (entities), `stale` (entities/devices) |
| `sort_by` / `sort_dir` | — / `asc` | Sort by any column, `asc`/`desc` (stable, sorts as text) |
| `include_disabled` | `true` | Include disabled entities/devices |
| `include_hidden` | `true` | Include hidden entities |
| `only_enabled` | `false` | Exclude everything disabled/hidden |
| `domains` | — | Only these entity domains (entities type) |
| `areas` | — | Only these areas (by area id or name) |
| `stale_only` | `false` | Only rows flagged stale (see [above](#finding-stale-entitiesdevices)) |
| `stale_days` | `30` | Threshold for the `not_changed_<N>d` reason |
| `utf8_bom` | `false` | UTF-8 BOM so Excel on Windows renders non-ASCII (CSV only) |
| `filename` | `entity_export.csv` | **`export_csv` only** — bare filename (no path separators); the file lands in `/config/entity_assistant/<filename>`. Admin-only. |
| `return_data` / `max_rows` | `false` / `1000` | **`export_csv` only** — return rows inline instead of writing a file, capped at `max_rows` |
| `expires` | `300` | **`get_download_url` only** — signed-URL lifetime (seconds) |
| `download_filename` | — | **`get_download_url` / HTTP** — browser save name; sanitized to a basename, extension from `output_format` |

## Automations

- **`last_export` sensor** — a timestamp sensor on the Entity Assistant device,
  updated on every successful export, with `row_count`, `path`, `export_type`,
  and `triggered_by` attributes. If an export fails, the state stays pinned to
  the last successful timestamp and four additional attributes appear:
  `last_error`, `last_error_at`, `last_error_type`, and
  `last_error_triggered_by`.
- **`entity_assistant_export_completed` event** — fired after each successful
  export with `path`, `row_count`, `export_type`, and `triggered_by`. Use it
  to, e.g., email the file once it's written.
- **`entity_assistant_export_failed` event** — fired after each failed export
  with `path`, `error`, `error_type`, `export_type`, and `triggered_by`. Use
  it to alert on disk-full or permission problems without scraping the log.
- **`entity_assistant_orphaned_removed` event** — fired after each removal with
  `entities_removed`, `devices_removed`, `areas_removed`, and the corresponding
  ID lists.
- **`entity_assistant_changes_applied` event** — fired after any registry change
  plan is committed (a confirmed `remove_orphaned`, `remove_entities`,
  `import_changes`, `assign_area`, `set_area_floor`, or `bulk_labels`, plus an
  `undo` / `undo_last`) with `producer`, `triggered_by`, `counts`
  (`created`/`updated`/`removed`/`failed`), `object_types`, the affected id
  lists, and `journal_id` — pass that `journal_id` to the `undo` service to
  reverse the change. A stable contract for reacting to bulk edits.

## Notes

- Exports reflect the **registries**, so they include entities/devices even
  when their integration is temporarily offline.
- Cell values starting with `=`, `+`, `-`, `@`, tab, or newline are
  automatically prefixed to prevent spreadsheet formula injection.
- File writes are restricted to the config directory to prevent path traversal.
- The HTTP endpoint is authenticated because it exposes your registry layout.

## Recipes

Task-driven recipes (filtered exports, dashboard download links, orphan
cleanup with a backup, failure alerts, and more) live in
[COOKBOOK.md](COOKBOOK.md).

## Changelog

Per-version release notes live in [CHANGELOG.md](CHANGELOG.md).

## Roadmap

See [ROADMAP.md](ROADMAP.md) for recommended future capabilities — where this
integration could grow from a read-only exporter into a genuine registry
assistant. It's a recommendation, not a commitment.
