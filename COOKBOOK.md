# Cookbook

Task-driven recipes for Entity Assistant. Each one is a real problem, the exact
service call or automation that solves it, and what you get back. For the full
option reference, see [README.md](README.md); for version history, see
[CHANGELOG.md](CHANGELOG.md); for where the integration is going, see
[ROADMAP.md](ROADMAP.md).

Every recipe uses only what ships today (2.0.x). Forward-looking recipes —
`entity_id` renames, bulk enable/disable/hide via import, `categories` import —
will land here as those features do.

## Slicing your export

### Just the lights in the living room

Filter by domain and area in one call.

```yaml
action: entity_assistant.export_csv
data:
  filename: living_room_lights.csv
  domains: [light]
  areas: [Living Room]
```

Areas accept either the `area_id` (`living_room`) or the display name
(`Living Room`). `domains` only applies when `export_type` is `entities`
(the default).

### Every unavailable, orphaned, or restored entity

Cleanup starts with a list. `stale_only` returns just the rows flagged by
the stale detector.

```yaml
action: entity_assistant.export_csv
data:
  filename: stale.csv
  stale_only: true
  stale_days: 30
```

The `stale_reason` column tells you *why* — `unavailable`, `orphaned`,
`restored`, `not_changed_30d`, or a comma-separated combination.

### A dated weekly snapshot

Run the export on a schedule and stamp the filename so weekly files don't
overwrite each other.

```yaml
alias: Entity Assistant — weekly snapshot
triggers:
  - trigger: time
    at: "03:00:00"
conditions:
  - condition: time
    weekday:
      - sun
actions:
  - action: entity_assistant.export_csv
    data:
      filename: "entities_{{ now().strftime('%Y-%m-%d') }}.csv"
```

The file lands in `/config/entity_assistant/`, which the integration
creates on first write. Since 2.0.2, `export_csv` takes a bare
filename only — a path with `/` or `..` raises `vol.Invalid`.

### A CSV that opens cleanly in Excel

Accented characters (`é`, `ü`, `ø`) render as mojibake in Excel on Windows
unless the file starts with a UTF-8 BOM.

```yaml
action: entity_assistant.export_csv
data:
  filename: entity_export.csv
  utf8_bom: true
```

LibreOffice, Numbers, Google Sheets, and every text-processing tool are fine
without it — flip this on only when Excel is your destination.

### A short sheet with just the columns you want

Every export includes all columns by default. Pass `columns` for an exact,
reordered subset — unknown names are dropped, and the full set is used if none
are valid.

```yaml
action: entity_assistant.export_csv
data:
  filename: entities_short.csv
  columns: [entity_id, name, area_name, state]
```

Or skip the list and use a named `preset`: `minimal` (all types), `identity`
(entities), or `stale` (entities/devices).

```yaml
action: entity_assistant.export_csv
data:
  filename: entities_minimal.csv
  preset: minimal
```

`columns` wins over `preset`, and `sort_by` can still reference a column you
didn't output.

### Sort the export

Sort rows by any column, ascending or descending (stable, sorts as text).

```yaml
action: entity_assistant.export_csv
data:
  filename: by_area.csv
  sort_by: area_name
  sort_dir: asc
```

### List every floor, or find unused labels

`export_type` also covers `floors` and `labels`. Labels carry usage counts, so
a spreadsheet filter on all-zero counts finds labels nothing uses.

```yaml
action: entity_assistant.export_csv
data:
  filename: labels.csv
  export_type: labels
```

Each label row has `entity_count`, `device_count`, and `area_count` — `0` across
all three means it's safe to delete.

## Structured output (JSON & YAML)

### Export as JSON or YAML instead of CSV

`output_format` gives you a lossless list of objects (one per row, column order
preserved) — ideal for tooling or a future re-import.

```yaml
action: entity_assistant.export_csv
data:
  filename: entities.json
  output_format: json
```

Give the filename a matching extension (`.json` / `.yaml`). Unlike CSV, JSON and
YAML values are verbatim — no formula-injection prefix, no BOM.

### Feed a template sensor without touching disk

`return_data: true` returns the rows in the service response instead of writing
a file — no filesystem round-trip.

```yaml
action: entity_assistant.export_csv
data:
  return_data: true
  export_type: entities
  stale_only: true
  columns: [entity_id, stale_reason]
response_variable: stale
```

`stale.rows` is a list of objects, `stale.row_count` the total, and
`stale.truncated` is `true` when there were more than `max_rows` (default 1000).
`output_format` is ignored on this path — you always get structured data.

## Getting the file out of Home Assistant

### A one-click download link on a dashboard

Mint a signed URL and hand it to a button / markdown card. No auth header
needed, works from a phone.

```yaml
action: entity_assistant.get_download_url
data:
  export_type: entities
  expires: 600
response_variable: dl
```

`dl.url` is a `https://<your-ha>/api/entity_assistant/export.csv?...&authSig=…`
URL valid for the number of seconds you pass (default 120). Use it as the
`link` of a button card, or open it directly in a script.

Add `download_filename` to control the saved name (via `Content-Disposition`) —
it's sanitized to a bare basename and gets its extension from `output_format`, so
dated names don't overwrite each other:

```yaml
action: entity_assistant.get_download_url
data:
  output_format: json
  download_filename: "entities_{{ now().strftime('%Y-%m-%d') }}"
response_variable: dl
# downloads as entities_2026-09-24.json
```

### Pull today's export from a shell script

The HTTP endpoint is authenticated. Use a
[long-lived access token](https://www.home-assistant.io/docs/authentication/#your-account-profile)
to fetch from cron, a NAS, or any other script.

```bash
curl -H "Authorization: Bearer <YOUR_TOKEN>" \
  "http://homeassistant.local:8123/api/entity_assistant/export.csv?export_type=devices&only_enabled=true" \
  -o devices.csv
```

Query flags mirror the service options exactly: `export_type`, `output_format`,
`sort_by`, `sort_dir`, `columns`, `preset`, `download_filename`,
`include_disabled`, `include_hidden`, `only_enabled`, `stale_only`, `stale_days`,
`utf8_bom`, `domains`, `areas` (the multi-value ones comma-separated).
`output_format` sets the response `Content-Type` and file extension.

### Email the export after every write

Fire on the `entity_assistant_export_completed` event so you don't have to
guess when the file appeared.

```yaml
alias: Email entity export
triggers:
  - trigger: event
    event_type: entity_assistant_export_completed
actions:
  - action: notify.email_me
    data:
      title: "Entity export ({{ trigger.event.data.row_count }} rows)"
      message: "Written to {{ trigger.event.data.path }}"
      data:
        attachment:
          file: "{{ trigger.event.data.path }}"
```

`triggered_by` on the event tells you whether the export came from the
button, a service call, or the HTTP endpoint — useful if you only want to
attach automated exports and not ad-hoc button presses.

## Configuring the one-click button

### Make the Export entity list button export what you want

The button ships with plain defaults (`entity_export.csv`, all entities, CSV).
Press **Configure** on the integration (Settings → Devices & Services → Entity
Assistant) to change what it writes — export type, filename, output format, the
include/only-enabled flags, stale filtering, and the UTF-8 BOM. The button reads
these at press time, so a change takes effect on the very next press with no
reload. (The **Export orphaned entities** button always exports the stale set.)

This is the no-YAML path: set it once in the UI, then the dashboard button or a
`button.press` automation writes exactly the file you configured.

## Bulk edits via import

> [!NOTE]
> The `import_changes` service shipped in **2.0.0**. The recipes in this section
> need 2.0.0 or later; every other recipe in this cookbook works on any 1.x
> release too.

### Rename and relabel in a spreadsheet, then import

Export the entities, open the CSV in a spreadsheet, edit the writable columns
(`name`, `icon`, `labels`, `aliases`, `area_id`/`area_name`), and save it back
into `/config`. Then preview the changes:

```yaml
action: entity_assistant.import_changes
data:
  filename: entities.csv
response_variable: preview
```

`dry_run` is the default, so this only *previews*. `preview` has `counts`
(`created`/`updated`), `updates` (each `{object_type, key, field, from, to}`),
`rows_matched`/`rows_unmatched`, and a `warnings` list (unknown keys, labels it
couldn't resolve, etc.). When it looks right, apply:

```yaml
action: entity_assistant.import_changes
data:
  filename: entities.csv
  confirm: true
```

Only the cells you changed become writes — re-importing an untouched export does
nothing. Editing a cell to blank clears that field (e.g. an empty `name` removes
a friendly-name override). Import never deletes a row; use `remove_orphaned` /
`remove_entities` for that. Admin only.

### Move a batch of entities into a new area

Add an `area_name` column (or edit the existing one) and let import create the
area for you. Keep only the key column and the column you're changing — patch
semantics ignore everything else.

```text
registry_id,area_name
01J9X...ABC,Workshop
01J9X...DEF,Workshop
```

```yaml
action: entity_assistant.import_changes
data:
  filename: move_to_workshop.csv
  create_missing: true   # create "Workshop" if it doesn't exist yet
  confirm: true
```

Without `create_missing: true`, an area/floor/label name that doesn't exist is
reported in `warnings` and skipped rather than created. The same pattern works
for an area's `floor` column and for `labels`.

### Tag many entities with a label at once

`labels` is the full desired set per row (comma-separated names). List the
labels you want on each entity; missing ones are created when `create_missing`
is on.

```text
registry_id,labels
01J9X...ABC,"Critical, Upstairs"
01J9X...DEF,"Critical"
```

```yaml
action: entity_assistant.import_changes
data:
  filename: tag.csv
  create_missing: true
  confirm: true
```

JSON works too (`filename: tag.json`) — a list of row objects, same column
names. The format and the registry type are auto-detected; override with
`format:` / `import_type:` if needed.

## Bulk edits without a spreadsheet

> [!NOTE]
> `assign_area`, `set_area_floor`, and `bulk_labels` shipped in **2.1.0**. They
> apply a filtered registry edit directly — no CSV round-trip. Every change is
> journaled, so `undo_last` reverses it.

### Move everything in one area into another

Pick the targets with a filter and name the destination. `scope` defaults to both
entities and devices; `create_missing: true` creates the destination area.

```yaml
action: entity_assistant.assign_area
data:
  areas: [Hallway]        # current-area filter (id or name)
  area: Living Room       # destination (id or name)
response_variable: preview
```

`dry_run` is the default, so this previews: `counts`, the `updates`, and any
`warnings`. Apply with `confirm: true`. Narrow further with `domains:` (entities
only), `labels:`, or `stale_only: true`; set `scope: [devices]` to move only
devices.

### Put a set of areas on a floor

```yaml
action: entity_assistant.set_area_floor
data:
  areas: [Kitchen, Hallway, Pantry]
  floor: Ground
  create_missing: true
  confirm: true
```

### Tag, untag, or re-tag in bulk

`operation` is `add` (keep existing, add these), `remove` (take these away), or
`replace` (set exactly these). `create_missing` auto-creates labels by name for
`add` / `replace`.

```yaml
# Add "Critical" to every binary_sensor
action: entity_assistant.bulk_labels
data:
  operation: add
  labels: [Critical]
  domains: [binary_sensor]
  create_missing: true
  confirm: true
```

```yaml
# Strip a retired label from everything that still carries it
action: entity_assistant.bulk_labels
data:
  operation: remove
  labels: [Old Project]
  confirm: true
```

Include areas by adding them to `scope` and naming them: `scope: [entities,
devices, areas]` with `areas: [Garage]` labels the Garage area too. Changed your
mind? `entity_assistant.undo_last` reverses the whole batch.

## Cleaning up orphans

### Preview first, then remove

`remove_orphaned` defaults to `dry_run: true` — it returns the would-remove
lists without touching anything.

```yaml
action: entity_assistant.remove_orphaned
response_variable: preview
```

`preview` contains `entities_removed`, `devices_removed`, `areas_removed`
(counts) and `entity_ids`, `device_ids`, `area_ids`. On a dry run, those
counts describe what *would* be removed. If the list looks right, run it
again with `confirm: true` to apply.

```yaml
action: entity_assistant.remove_orphaned
data:
  confirm: true
```

Both calls require the calling user to be an admin — a non-admin call
raises `Unauthorized`.

### Take a backup before the removal

Removals aren't undoable — the only complete undo is a Home Assistant
backup. Wire one into the same automation.

```yaml
alias: Snapshot then remove orphans
actions:
  - action: backup.create
  - delay: "00:00:30"
  - action: entity_assistant.remove_orphaned
    data:
      confirm: true
```

Use whichever backup service your instance has set up (`backup.create` on
recent core versions). The 30-second delay gives the backup task room to
actually write before the mutation runs.

### Ping my phone when orphans were removed

Listen for `entity_assistant_orphaned_removed` and send yourself the
counts.

```yaml
alias: Orphan cleanup notification
triggers:
  - trigger: event
    event_type: entity_assistant_orphaned_removed
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: Registry cleanup
      message: >-
        Removed {{ trigger.event.data.entities_removed }} entities,
        {{ trigger.event.data.devices_removed }} devices,
        {{ trigger.event.data.areas_removed }} areas.
```

The event fires whether the call came from a service, an automation, or a
future UI trigger — one automation covers all of them.

## Undoing changes

> [!NOTE]
> `undo` / `undo_last` shipped in **2.1.0**. They reverse *updates* — removals
> aren't journaled, so a Home Assistant backup is still the only way back from a
> removal.

### Undo the last change I applied

After an `import_changes` (or any bulk update), reverse it with one call. It
previews by default.

```yaml
action: entity_assistant.undo_last
response_variable: preview
```

`preview` carries the `journal_id` being undone, the `counts`, and any
`conflicts` — fields that changed since the original commit, which are skipped
unless you pass `force: true`. Apply it:

```yaml
action: entity_assistant.undo_last
data:
  confirm: true
```

### Undo one specific change

Every mutating call and every `entity_assistant_changes_applied` event carries a
`journal_id`. Keep it, and you can reverse that exact change later — even after
other edits.

```yaml
action: entity_assistant.undo
data:
  journal_id: 01J…
  confirm: true
```

Undo records its own work, so running `undo_last` again reverses the undo — a
redo.

## Watching the assistant

### Alert me when an export fails

The `last_export` sensor's state stays pinned to the last *successful*
export, so a failure is silent unless you watch the failure event.

```yaml
alias: Entity export failed
triggers:
  - trigger: event
    event_type: entity_assistant_export_failed
actions:
  - action: persistent_notification.create
    data:
      title: Entity export failed
      message: >-
        {{ trigger.event.data.error_type }}: {{ trigger.event.data.error }}
        (path: {{ trigger.event.data.path }})
```

Same pattern works for a mobile push (`notify.mobile_app_*`) or any other
notify service. `error_type` is the exception class name so you can branch
on it — `FileNotFoundError`, `PermissionError`, `OSError` (disk full), etc.
