# Changelog

Changelog for the Entity Assistant integration. Newest version at the top.
Follows [Semantic Versioning](https://semver.org/): MAJOR.MINOR.PATCH.

## 2.1.0 — unreleased

Undo plus the first **bulk editors** on the mutation spine. The `undo` /
`undo_last` services make good on the safety spine's undo promise (1.9 roadmap
item) by replaying the per-commit journal recorded since 1.9.0; `assign_area`,
`set_area_floor`, and `bulk_labels` turn the shared filter into one-call registry
chores. Additive and backward compatible — five new admin-only services and their
translations; no existing service, export column, or storage schema changed.

- **New `entity_assistant.undo_last` service.** Reverses the most recent applied
  change — the newest journal entry not already undone — by restoring the
  before-values recorded at commit time. Rides the mutation spine: **dry-run by
  default**, explicit `confirm: true` to apply, **admin-only**, and a pre-change
  snapshot is captured automatically.
- **New `entity_assistant.undo` service.** Same, but targets a specific change by
  its `journal_id` (returned by every mutating service and carried on the
  `entity_assistant_changes_applied` event). Pass `force: true` to re-undo an
  entry that was already undone.
- **Updates only.** Undo restores changed fields (name, icon, area, labels,
  aliases, level, …), coercing journal-stored values back to the registry's own
  container types (sets for labels and area/floor aliases, lists for entity
  aliases). **Removals are not journaled and cannot be undone** — a Home
  Assistant backup remains the only recovery path for a removal.
- **Conflict-aware.** Before restoring a field, undo compares the live value to
  what the original commit wrote; if it changed since (a newer edit, a reload),
  that row is reported as a conflict and skipped so undo never clobbers newer
  work. `force: true` applies anyway. The dry-run preview lists the conflicts and
  the skipped count before you commit.
- **Re-undoable (redo).** An undo journals its own changes and marks the original
  entry undone, so undoing an undo is a redo, and `undo_last` walks back through
  history one change at a time.
- **Internals:** new `undo.py` (`compile_undo`, `undo_response`,
  `async_handle_undo`) building the inverse plan from the stored journal record
  and committing it through the existing `async_commit_plan`; `store.py` gains
  `get_journal`, `latest_undoable_journal`, and `mark_journal_undone`, plus an
  `undone_by` field on journal records. No new runtime dependency.
- **i18n:** the two new services (names, descriptions, and their `journal_id`,
  `force`, `dry_run`, `confirm` fields) added to `strings.json` and all 13 locale
  files (English in the 12 non-English files until backfilled).
- **Tests:** `test_undo.py` — scalar and set (labels) round-trips restoring the
  exact registry container type, dry-run default, undo by `journal_id`, unknown
  id raises, conflict skip + `force` override, the mark-undone/redo walk, the
  nothing-to-undo response, and admin gating.

- **New `entity_assistant.assign_area` service.** Moves the filtered set of
  entities and/or devices to an area in one call — the most common post-install
  chore. Select targets with the shared filter (`entities`, `domains`, `areas`,
  `labels`, `stale_only`, `restored_only`) and a `scope` of entities, devices, or
  both; `create_missing: true` auto-creates the destination area by name. Rides
  the spine (**dry-run by default**, `confirm: true` to apply, **admin-only**,
  auto-snapshot) and is **fully reversible** — each move is a journaled field
  change, so `undo_last` puts it back.
- **New `entity_assistant.set_area_floor` service.** Assigns one or more areas to
  a floor, with `create_missing: true` to auto-create the floor by name. Same
  spine guarantees; fully reversible.
- **New `entity_assistant.bulk_labels` service.** Curates labels across entities,
  devices, and areas with `operation: add` (set-union), `remove` (set-difference),
  or `replace` (set exactly). `create_missing: true` auto-creates labels by name
  (add/replace); `scope` chooses the registries (entities and devices by default,
  areas when named). The lowest-risk mutation, and fully reversible.
- **Internals:** new `bulk.py` (`compile_assign_area`, `compile_set_area_floor`,
  `compile_bulk_labels` + handlers) builds `FieldChange` plans from `filters.py`
  and the lifted `_Resolver`, committing through the existing `async_commit_plan`;
  reversibility, snapshots, journaling, and the `entity_assistant_changes_applied`
  event all come from the spine. No new runtime dependency.
- **i18n:** the three new services and all their fields added to `strings.json`
  and all 13 locale files (English in the 12 non-English files until backfilled).
- **Tests:** `test_bulk.py` — dry-run previews, entity/device moves, area/floor
  assignment, label add/remove/replace, auto-create, unknown-target warnings,
  no-op skipping, area-scope labeling, and full round-trip reversibility via
  `undo_last` for all three services.

- **Internal — shared filter + resolver modules (A2 groundwork).** New
  `filters.py` (`iter_filtered_entities` / `iter_filtered_devices` plus the
  `FILTER_FIELDS` service-schema fragment) centralizes domain / area / label /
  stale / restored matching for the bulk-edit services to come; area matching,
  the device-inherited effective-area lookup, and the staleness rule now have one
  home shared with the exporter. `_Resolver` (name→id with opt-in create) moved
  out of `importer.py` into a new `resolve.py` so bulk producers can reuse it
  without a circular import. No user-facing change — exports and imports behave
  identically (the export row builders are untouched).

## 2.0.3 — 2026-11-15

Two bug fixes around the 2.0.2 export-path confinement, plus the
documentation catch-up that was already due, plus a test-infra fix for
a pytest plugin-order flake that started failing CI on 2026-11-16.

- **Export button no longer fails silently.** `button.py`'s
  `EntityExportButton.async_press` and `ExportOrphanedButton.async_press`
  wrapped `async_run_export` in a bare `except Exception: return`. Any
  failure — a permission error, a disk-full `OSError`, the new
  `vol.Invalid` from a stale stored filename — was swallowed with no
  log, so users pressing the button saw nothing happen and had no way
  to find out why. Both handlers now `_LOGGER.exception(...)` before
  returning, and `sensor.entity_assistant_last_export` still records
  the failure via `EVENT_EXPORT_FAILED` as it did before.
- **Stored options filenames are normalized to bare basenames.** Users
  who configured `filename: exports/entities.csv` in the options flow
  pre-2.0.2 had the value persist through the upgrade; after 2.0.2 made
  `export_csv` reject anything containing `/` or `..`, every button
  press on those installs raised `vol.Invalid` (silently, per the bug
  above). `_options_from_entry` now reduces the stored value to its
  basename, and the options flow does the same on save so new input
  with separators is cleaned up at the source. `DEFAULT_FILENAME` is
  used when the reduction yields an empty string.
- **`import_changes.filename` example rewritten.** `services.yaml`
  (Frenck's post-approval nit on hacs/default#13008) showed
  `exports/entities.csv`. Changed to `entity_assistant/entities.csv`
  so the service dialog's example matches the path exports now land at,
  and the "export → edit → import from the same folder" workflow reads
  the way it works.
- **Cookbook "weekly snapshot" recipe fixed.** `COOKBOOK.md`'s dated
  snapshot automation passed `filename: "exports/entities_{{ ... }}.csv"`,
  which 2.0.2 made a hard error. The template is now a bare
  `entities_{{ ... }}.csv`, and the follow-up sentence describes the
  real `/config/entity_assistant/` landing spot plus the bare-filename
  rule so copy-pasters know why.
- **CI: pin the `snapshot` fixture to `HomeAssistantSnapshotExtension`.**
  `tests/conftest.py` now overrides the `snapshot` fixture to always use
  the HA extension (dirname → `tests/snapshots/`). Pytest fixture
  precedence is "last plugin registered wins," and pip's install order
  flipped between 2026-11-09 and 2026-11-16 so that plain `syrupy`
  started winning over `pytest_homeassistant_custom_component`. Syrupy's
  default looks in `tests/__snapshots__/`, which does not exist in this
  repo (the move to `tests/snapshots/` happened in commit `a9226a8`),
  so all 10 snapshot tests failed with "Snapshot does not exist" on
  every push. The explicit fixture override makes the choice
  deterministic regardless of plugin load order.
- **Deprecation warnings on export.py stay deferred.** The HA 2027.9
  (mapping access on `device_registry.devices`) and 2027.10
  (`DeviceEntry.config_entries`) removals still log warnings; current HA
  has not yet shipped the replacement APIs (iterating `dev_reg.devices`
  returns keys, not entries; `DeviceEntry.config_entry_id` does not exist
  yet). The 2.0.1 deferral stands — this will be revisited when HA ships
  the replacements, well before 2027.9.

## 2.0.2 — 2026-11-04

Four fixes flagged in the HACS submission review round 2 on hacs/default#13008
by `@frenck`. Three are hardening, the last is a doc catch-up.

- **`export_csv` is now admin-only.** Pre-2.0.2, any logged-in user could call
  `export_csv` with `filename: configuration.yaml`, `secrets.yaml` or
  `.storage/core.config_entries` and `write_export` would open that path with
  `"w"`, overwriting core files with the exported CSV. `handle_export_csv` now
  calls `async_require_admin(hass, call.context)` at the top — covers both
  the file-writing path and the `return_data: true` path (which also exposes
  registry data that HA keeps admin-only).
- **Exports are confined to `/config/entity_assistant/`.** `resolve_path`
  (export path) no longer accepts relative subpaths or absolute paths. It
  accepts a **bare filename** (no `/`, `\`, or `..`); anything else raises
  `vol.Invalid`. The file is written to
  `hass.config.path("entity_assistant")/<filename>`, which the integration
  creates on first write. Core config files can no longer be targeted,
  period. **Breaking:** automations that passed
  `filename: exports/entities.csv` or an absolute path must switch to a bare
  filename; the file now lands in `/config/entity_assistant/` instead of
  wherever the old path pointed.
- **Import file resolution kept its old semantics.** `import_changes` still
  reads files from anywhere inside the config directory (so the "export,
  edit, drop back in `/config`, import" workflow is unchanged). The import
  side uses a new `resolve_import_path` helper with the pre-2.0.2
  realpath+containment check — admin-only and executed inside the executor,
  as before, so the event-loop concern from frenck's item 3 does not apply.
- **`get_download_url` is now admin-only.** Hands out a signed URL to the
  registry export (config entry titles often contain account emails, plus
  unique IDs and device details). Changed from `@callback` to `async` and
  calls `async_require_admin` at the top.
- **HTTP download endpoint checks admin.** `EntityExportView.get` now rejects
  non-admin requests with a 403 before building the export. Works for
  logged-in users and for signed URLs (HA attaches `request["hass_user"]`
  for both).
- **`resolve_path` no longer blocks the event loop.** The pre-2.0.2 version
  called `os.path.realpath` twice (two stat walks) on the event loop from
  `async_run_export` — fired on every button press and every service
  call. The new version does pure string handling (no stat calls), which is
  cheap enough that executor dispatch isn't needed. The actual file write
  still happens in the executor, as before.
- **README install section leads with HACS catalog search.** The pre-2.0.2
  install flow walked users through adding the integration as a custom
  repository first. Now that the hacs/default submission is in flight, the
  canonical path is "open HACS, search for Entity Assistant, install." The
  custom-repository instructions are still there as a fallback.
- **README version banner updated to 2.0.2** — the stale
  "Current release (1.9.2) / Release candidate (2.0.0rc2)" lines from before
  the 2.0.0 cut are gone.

### i18n

Updated `strings.json` and `translations/en.json`:
- `export_csv` description now says the file lands in `/config/entity_assistant/`
  and the service is admin-only.
- `filename` field description describes the bare-filename rule.
The 12 non-English translations will carry the English string until a
backfill lands.

### Services YAML

`services.yaml` `export_csv.filename` description and example rewritten to
match the bare-filename rule.

## 2.0.1 — 2026-11-03

Regression fix on 2.0.0 and the point-fix that shipped as 1.9.3.
Commit `646fd8a` ("Fix deprecated device registry access in export.py")
was premature on both fronts and both halves are reverted here. Users on
2.0.0 (and 1.9.3) should upgrade — device/area/label exports and the
orphan scan currently raise `AttributeError`, not warn.

- **Restored `dev_reg.devices.values()` at all five iteration sites** in
  `export.py` — `_build_device_rows`, `_build_area_rows`,
  `_build_label_rows`, and the two loops in `scan_orphaned`. On current
  Home Assistant, iterating `dev_reg.devices` directly yields keys
  (device_id strings) rather than `DeviceEntry` objects, so every row
  builder was raising `AttributeError: 'str' object has no attribute
  'area_id'` (or `.id`, `.labels`).
- **Restored iteration over `device.config_entries`** in
  `_build_device_rows` and `scan_orphaned`. `DeviceEntry` does not yet
  expose `config_entry_id` on current HA — accessing it raised
  `AttributeError: 'DeviceEntry' object has no attribute
  'config_entry_id'. Did you mean: 'config_entries'?`. The two sites
  that read it now iterate `device.config_entries` the way they did on
  1.9.2 and earlier.
- **Deferred the HA 2027.9 / 2027.10 deprecations.** The underlying
  warnings `#7` was chasing (mapping access on `device_registry.devices`
  going away in HA 2027.9.0, and `DeviceEntry.config_entries` going away
  in HA 2027.10.0) will log again until HA ships the replacement APIs;
  this will be revisited before 2027.9. On today's HA, `.values()` and
  `.config_entries` are still the correct patterns.
- **Tests:** the CI test matrix that broke on 2.0.0 (37 failures in
  `test_export.py`, `test_import.py`, `test_remove_orphaned.py`,
  `test_spine.py`) passes again.

## 2.0.0 — 2026-10-30

Final cut of the 2.0 "import" milestone (see the rc1 entry below for the
full feature set). Folds in the 1.9.3 deprecation fix and clears a lingering
registry entry left behind by pre-1.9.0 installations.

- **Future-proofs the export path (#7).** All `device_registry.devices`
  mapping access and `DeviceEntry.config_entries` reads in `export.py` moved
  to the HA 2027.9/2027.10 replacements. Full detail is in the 1.9.3 entry
  below.
- **Cleans up stale platform entities left by previous versions.** On every
  config entry setup, the integration now scans the entity registry for its
  own entries and removes any whose `unique_id` isn't one the current build
  registers. Fixes the ghost `button.entity_assistant_remove_orphaned_entries`
  that pre-1.9.0 installs left behind when commit `8a11f48` removed the
  button class — the button stayed in the UI as `unavailable, restored` and
  did nothing when pressed, which read as "`remove_orphaned` doesn't work".
  Current valid suffixes: `_export_csv`, `_export_orphaned`. Logs an INFO
  line per removed entity. Only touches entities whose `platform ==
  entity_assistant`; other integrations' entities are not affected.

## 1.9.3 — 2026-10-30

Compatibility-only point release on the 1.9 line. Clears the Home Assistant
deprecation warnings coming out of `export.py` so the 1.9.x series stays quiet
in the log through HA 2027.9 and 2027.10. No behavior changes, no new services,
no schema changes — drop-in from 1.9.2. (Published out of chronological order
alongside the 2.0 release candidates so users not ready for 2.0 can stay on 1.9
without a deprecation cliff.)

- **Future-proofs the export path (#7).** Two upcoming HA removals surfaced as
  eight deprecation warnings from `export.py` on HA 2026.10:
  - `device_registry.devices` as a mapping (`.values()` / `.get()`) is going
    away in **HA 2027.9.0**. The device, area, label and orphan rollups now
    iterate `dev_reg.devices` directly.
  - `DeviceEntry.config_entries` is going away in **HA 2027.10.0** because a
    device belongs to a single config entry. The config-entry title, the
    scanner-only-domain check, and the orphaned-device scan now read
    `DeviceEntry.config_entry_id` and do a single lookup.
  - Export output is unchanged — same columns, same values, same snapshot
    behavior. Only the API calls underneath changed.
- **Thanks** to **@geobrando** for the clean report with log excerpts, line
  numbers and the exact HA removal versions.

## 2.0.0rc2 — 2026-10-13

Re-cut of 2.0.0rc1 — no functional change. rc1 was tagged on a commit whose
`ruff format` check was failing in CI; the fix was formatting only (collapsed
call sites, f-string quote style). rc2 carries the identical feature set with a
clean lint/format run. Issued as a fresh tag so anyone who installed rc1 gets a
normal update rather than a deleted tag. See the rc1 notes below for the full
feature list.

## 2.0.0rc1 — 2026-10-08

Release candidate for the **2.0 "import" milestone** — the release that earns
the name. Export → edit in any spreadsheet → import back through the full gate.
Backward compatible: every existing service keeps its exact contract, no export
column changed, and the only additions are one new admin-only service and its
translations. Tagged as a pre-release pending field validation before a final
2.0.0.

- **New `entity_assistant.import_changes` service.** Reads a CSV or JSON file
  from inside the config directory (the `resolve_path` traversal guard applies)
  and applies the edits back to the registries. **Patch semantics**: only a
  whitelisted set of writable columns are applied, only to the rows present in
  the file, and **nothing is ever removed**. Rides the mutation spine:
  **dry-run by default**, explicit `confirm: true` to apply, **admin-only**, and
  a pre-change snapshot is captured automatically.
  - **Keyed by the stable id column** per type: `registry_id` (entities),
    `device_id`, `area_id`, `floor_id`, `label_id`. Entities fall back to
    `entity_id` with a warning when `registry_id` is absent. Rows whose key
    matches no registry object are reported and skipped.
  - **Round-trip safe**: re-importing an unedited export produces an empty plan.
    Each file cell is compared against the current exported value, so only cells
    you actually changed become writes.
  - **Writable columns** — entities: `name`, `icon`, area (`area_id` or
    `area_name`), `labels`, `aliases`; devices: `name_by_user`, area, `labels`;
    areas: `name`, `icon`, `picture`, floor (`floor_id` or `floor`), `labels`,
    `aliases`; floors: `name`, `level`, `icon`, `aliases`; labels: `name`,
    `color`, `icon`, `description`. Read-only columns (state, counts, stale, …)
    are ignored. An empty cell clears a clearable field.
  - **Auto-create by name** (`create_missing: true`, off by default): label,
    area, and floor names that don't resolve to an existing object are created
    and referenced in the same commit. Off by default, unknown names are
    reported and skipped.
  - **Parser hardening for real spreadsheet round-trips**: accepts a UTF-8 BOM
    (`utf-8-sig`), sniffs `,`/`;`/tab delimiters, strips the export's
    formula-sanitization tab prefix, accepts JSON as a list of row objects, and
    returns a **per-row warning report** in the preview instead of failing the
    whole file.
  - **Type auto-detection** from the file's id column, overridable with
    `import_type`; **format auto-detection** from the extension/content,
    overridable with `format`.
  - **Known limitation:** multi-value cells (`labels`, `aliases`) are
    comma-joined, so a label/area/floor *name* that itself contains a comma
    can't survive an *edited* multi-value cell (it would split into pieces, and
    with `create_missing` would spawn new labels). An unedited round-trip is
    unaffected. Avoid commas in names, or adjust those rows with the dedicated
    services.
  - Not in this release (deferred within the 2.0 milestone): `entity_id` renames
    (needs the reference-scan preview), bulk enable/disable/hide via import, and
    `categories` import.
- **Internals:** new `importer.py` engine (`read_import_file`, `compile_import`,
  `async_handle_import`) compiling to the shared change plan. The spine's
  `NewRef` resolver now recurses into sets/lists/dicts so auto-created labels
  resolve inside the `labels` set; `json_safe` renders `NewRef`s inside sets.
  Multi-value writes match the registry's own container type — entity `aliases`
  is written as a `list` (Home Assistant's `list[AliasEntry]` model), area/floor
  `aliases` and all `labels` as a `set` — and file cells are normalized the same
  way as the canonical export they're compared against, so an unedited round-trip
  stays an empty plan even for values with surrounding whitespace.
- **i18n:** the new service (name, description, and its `filename`, `format`,
  `import_type`, `create_missing`, `dry_run`, `confirm` fields) added to
  `strings.json` and all 13 locales (English in the 12 non-English files until
  backfilled).
- **Tests:** `test_import.py` — name/icon updates, dry-run default, the
  empty-plan round-trip, JSON import, blank-clears-a-field, area assign by id and
  by name (auto-create), labels by name (auto-create), unknown-key and
  missing-label warnings, `entity_id` fallback, read-only columns ignored,
  device/label/floor/area types, explicit type override, file-not-found, and
  admin gating.

## 1.9.2 — 2026-10-04

Adds a gated, opt-in way to remove registry clutter that `remove_orphaned` can't
reach (follow-up to #5). Backward compatible — one new admin-only service, with
no change to any existing service or export.

- **New `entity_assistant.remove_entities` service.** Removes registry entities
  matching a filter — by `domains` and/or `restored_only` (entities in the
  registry but not provided since the last restart, e.g. automations/scripts
  deleted from YAML, or transient iBeacon trackers). Rides the mutation spine:
  **dry-run by default**, explicit `confirm: true` to apply, **admin-only**, and
  a pre-commit snapshot is captured automatically.
  - **Safety guard:** entities whose owning config entry is present but **not
    loaded** (e.g. an integration in `setup_retry` while a device is offline) are
    always skipped, so a temporarily-down integration's entities are never
    removed. A call with no filter removes nothing.
  - Removals are not journaled/undoable (same as `remove_orphaned`); the
    auto-snapshot and a Home Assistant backup are the recovery paths.
- **Internals:** `compile_remove_entities` on the spine plus the shared
  `async_handle_mutation` wrapper (no bespoke handler), and a reusable
  `entity_is_restored` predicate in `export.py`.
- **i18n:** the new service (name, description, and its `domains`,
  `restored_only`, `dry_run`, `confirm` fields) added to `strings.json` and all
  13 locales (English in the 12 non-English files until backfilled).
- **Tests:** `test_remove_entities.py` — domain filter, `restored_only` filter,
  the not-loaded-entry guard, dry-run vs confirm, no-filter-removes-nothing, and
  admin gating.

## 1.9.1 — 2026-10-04

Stale and orphan detection accuracy, from a detailed real-install report
([#5](https://github.com/Steven-D-Morgan/hass-entity-assistant/issues/5),
HA 2026.9, ~5,100 entities). Classifier-only refinements — no new service, no
export-column change, fully backward compatible.

- **`restored` now distinguishes a broken integration from a leftover.** An
  entity whose owning config entry is present but not loaded (e.g. `setup_retry`
  while a device is offline and reconnecting) is reported as
  `restored (entry: setup_retry)` instead of a bare `restored`, so a transiently
  unavailable integration's entities aren't mistaken for deletable clutter. Bare
  `restored` is kept when the owning entry is loaded or gone.
- **Bluetooth scanner devices are no longer flagged `no_entities`.** Devices
  whose config entries all belong to the `bluetooth` integration (local adapters
  and remote BLE proxies) legitimately have no entities and are excluded from the
  `no_entities` device stale reason. Entity-less devices from other integrations
  are still flagged.
- **Documented the `not_changed_<N>d` restart limitation.** It is derived from
  `state.last_changed`, which Home Assistant resets on every restart, so an
  install that restarts more often than `stale_days` can never trip it. Called
  out in the README; a recorder-backed age is tracked for a future release.
- **Unchanged on purpose:** `remove_orphaned` still removes only entries whose
  config entry is gone. The report's broader clutter (transient iBeacon
  entities, deleted automations/scripts) is a *destructive* scope expansion that
  belongs behind the mutation spine as a gated, opt-in producer — planned, not
  shipped here.
- **Tests:** entity staleness annotates `restored (entry: …)` for a non-loaded
  owning entry and stays bare for a loaded one; a `bluetooth`-only entity-less
  device is not `no_entities` while a non-bluetooth one still is.

## 1.9.0rc1 — 2026-10-03

Release candidate for the **safety spine** milestone (1.9). Foundational and
backward compatible: every existing service keeps its exact contract, the one
shipped mutation (`remove_orphaned`) behaves identically, and no export column or
existing service field changed. The only additions are internal (the change-plan
spine, the snapshot/journal store) plus one new, admin-only, read-only service
(`capture_snapshot`) and its translations. Tagged as a pre-release pending field
validation before a final 1.9.0.

- **Change-plan spine (internal foundation).** Every registry mutation now
  compiles to one shared model — a list of `{object_type, key, field, from, to}`
  updates plus explicit creates/removes — and flows through a single
  `dry_run` → preview → `confirm` → commit pipeline with per-row error handling,
  loop-yielding in chunks (so a large commit doesn't starve the event loop), and
  a captured before-value journal. This is the actuator that bulk edits, import
  (2.0), and lint fixes (2.1+) will all ride. It adds **no** new user-facing
  mutating service yet.
- **Admin enforcement is now shared.** The admin check (resolve the calling
  user, require admin, raise `Unauthorized`; automation/system calls with no
  user are still allowed) moved from an inline guard into the spine and applies
  to every mutating path.
- **`remove_orphaned` rides the spine.** Its scan became a read-only
  `scan_orphaned`, and its apply now goes through the shared commit path — gaining
  the chunked/journaled/snapshot-ready commit for free. **Its behavior is
  unchanged**: same `dry_run`/`confirm` one-knob, same 8-key response, same
  `entity_assistant_orphaned_removed` event on apply (and silent on dry-run).
- **New `entity_assistant_changes_applied` event** — fired after any committed
  change plan (currently a confirmed `remove_orphaned`) with `producer`,
  `triggered_by`, `counts`, `object_types`, affected id lists, and `journal_id`.
  A documented, stable contract for reacting to bulk edits. `remove_orphaned`
  now fires **both** this and its legacy event on apply.
- **Unified snapshot + journal store (the spine's storage).** The two no-op
  commit seams now persist to Home Assistant's own `helpers.storage.Store`
  (`.storage/entity_assistant.snapshots` and `.storage/entity_assistant.journal`,
  owner-only, atomic writes, no new dependency):
  - **Pre-commit auto-snapshot.** Before any confirmed commit mutates the
    registries, a point-in-time baseline of the touched registries is captured
    (scoped to the plan's object types) by reusing the existing export
    serializer — so every snapshot is JSON-safe and diff-able by stable id.
    Previews/dry-runs capture nothing.
  - **Per-commit journal of before-values.** Each commit records the fields it
    changed (before → after, sanitized to JSON-safe types) and returns a real
    `journal_id`, now carried by `entity_assistant_changes_applied`. This is the
    record the coming `undo` replays. Removals are intentionally **not**
    journaled (they are not undoable — a backup is the only complete undo).
  - **New `capture_snapshot` service** — admin-only, response-optional. Saves a
    manual baseline before a big change, with an optional `label` and an
    optional `export_types` subset (defaults to all registries). Reads the
    registries only; it never modifies anything.
  - **keep-last-N retention** (5 snapshots, 20 journals), enforced on every
    write and re-applied on load. Hardcoded this round; configurable retention
    and snapshot-management services are deferred to a later milestone.
  - **Teardown.** `async_remove_entry` deletes only the integration's own
    snapshot/journal files on uninstall; unload flushes pending writes. The
    HTTP view still persists until restart (HA exposes no view-unregister).
- **Registry APIs verified** against Home Assistant core 2026.9.3 for all five
  object types (entity/device/area/floor/label create, update, and remove),
  including the entity `aliases` list, `labels` set, and `categories` dict shapes.
- **Internals:** new `change_plan.py` (pure, JSON-serializable model with
  capping and an `inverted()` for the coming undo; its `_json_safe` is now the
  public `json_safe`), `spine.py` (guard, `MUTATION_FIELDS`, commit engine +
  dispatch, generic service wrapper, and the now-filled snapshot/journal seams),
  and `store.py` (the two `Store`-backed snapshot + journal managers, the
  `capture_snapshot` body, retention, and teardown). No new runtime dependency.
- **i18n:** the new `capture_snapshot` service (name, description, and its
  `label` / `export_types` fields) is added to `strings.json` and all 13 locale
  files (English in the 12 non-English files until backfilled), so the
  locale-parity CI check stays green.
- **Tests:** `test_change_plan.py` (pure model — serialization, capping,
  inversion, validation guards), `test_spine.py` (commit across all five
  object types, entity-ULID resolution, `NewRef` auto-create, removes, chunking,
  best-effort partial failure, the applied event, admin gating, and the
  preview/confirm wrapper), and `test_store.py` (auto-snapshot on confirm only,
  pre-mutation capture, real-`journal_id` recording, set→list sanitization,
  keep-last-N, reload round-trips, `capture_snapshot` admin gating, and
  teardown), plus a dual-event test on `remove_orphaned`. The existing
  `remove_orphaned` suite is unchanged and passes as the migration proof.

## 1.8.2 — 2026-09-24

The bulk of the **round-trip-ready export** milestone (1.8): structured output
formats, column selection, sorting, inline data return, per-run download names,
registry-aware service forms, and a configurable export button. Additive and
backward compatible — `csv`, the default columns, and the existing row order are
all unchanged, so every existing service call, signed URL, HTTP request, and
automation keeps working exactly as before.

- **New `output_format` option** — `csv` (default), `json`, or `yaml` — on the
  `export_csv` and `get_download_url` services and the HTTP endpoint. JSON and
  YAML emit a list of one object per row, preserving column order — the lossless
  shape a future `import_changes` will read back. (NDJSON from the roadmap was
  intentionally dropped.)
  - `json` uses the stdlib; `yaml` uses PyYAML, which ships in Home Assistant
    core — still no third-party requirement in the manifest.
  - The CSV-only formula-injection guard and the Excel UTF-8 BOM are **not**
    applied to JSON/YAML, so their values are verbatim. `utf8_bom` is now
    documented as CSV-only.
- **HTTP endpoint** sets the response `Content-Type`
  (`text/csv` / `application/json` / `application/yaml`) and the download
  filename extension (`.csv` / `.json` / `.yaml`) from `output_format`.
- **New `sort_by` / `sort_dir` options** — sort rows by any column,
  `asc` (default) or `desc`, with a stable sort. Unknown columns are ignored
  (default order preserved); values sort as text. Available on both services and
  the HTTP endpoint.
- **New `return_data` option on `export_csv`** — returns
  `{columns, rows, row_count, truncated}` directly in the service response with
  no file written, for template sensors and dashboards. `rows` is capped by
  `max_rows` (default 1000); `truncated` flags when more were available.
- **New `download_filename` option on `get_download_url`** (and the HTTP
  endpoint) — sets the browser's saved filename via `Content-Disposition`,
  sanitized to a bare basename with the extension taken from `output_format`.
  Dated names like `entities_2026-09-24` stop overwriting each other.
- **New `columns` / `preset` options** — `columns` outputs an exact, reordered
  subset (unknown names dropped, full set used if none are valid); `preset`
  picks a named set per export type (`minimal`, `identity`, `stale`). `columns`
  overrides `preset`, and `sort_by` may still reference a column you didn't
  output. Available on both services and the HTTP endpoint.
- **Nicer service form (UI only):** `areas` now uses the Home Assistant area
  picker and `domains` a multi-select with common domains plus custom values,
  instead of hand-typed YAML lists. No behavior or API change — the same
  options still work from YAML, automations, and query strings.
- **Options flow for the export button** — press **Configure** on the
  integration to set the **Export entity list** button's defaults (export type,
  filename, output format, include/only-enabled flags, stale filtering, UTF-8
  BOM), stored on the config entry. The button reads them at press time, so
  changes apply with no reload. Defaults are unchanged for anyone who doesn't
  configure it.
- **Onboarding & migration groundwork:** a one-time notification after first
  setup points to the button, services, and Configure; and an
  `async_migrate_entry` stub plus a compat policy are in place so the config
  entry / options can evolve safely later. Neither changes existing behavior.
- **Internals:** `write_csv` was generalized to `serialize_export` (format
  dispatch) + `write_export` (plain text write); `rows_to_csv` is unchanged and
  `rows_to_json` / `rows_to_yaml` were added. Every row value is now normalized
  to a string before serialization, so `StrEnum` registry fields (e.g.
  `hidden_by`, `device_class`) serialize cleanly under YAML too.
- **Tests:** serializer round-trips (JSON/YAML), format dispatch, the
  no-formula-sanitization guarantee, `.json`/`.yaml` file writes, HTTP
  `Content-Type`/extension per format, sort direction + unknown-column fallback,
  column selection / presets, the download-name sanitizer (path + injection),
  inline `return_data`, the options flow, and the migration / onboarding paths.
- **i18n:** the new service fields (`output_format`, `sort_by`, `sort_dir`,
  `columns`, `preset`, `return_data`, `max_rows`, `download_filename`) and the
  options-flow strings are added to `strings.json` and all 13 locale files
  (English in the 12 non-English files until backfilled), so the locale-parity
  CI check stays green.

## 1.8.1 — 2026-09-24

More of the **round-trip-ready export** milestone (1.8): two new export types
that complete registry coverage. Additive only.

- **New `floors` export type** — one row per floor: `floor_id`, `name`,
  `level`, `icon`, `aliases`, `area_count` (number of areas on the floor).
- **New `labels` export type** — one row per label: `label_id`, `name`,
  `color`, `icon`, `description`, and `entity_count` / `device_count` /
  `area_count` usage tallies (all three `0` means the label is unused).
- Both types are offered by the `export_type` selector on the `export_csv` and
  `get_download_url` services and accepted by the HTTP endpoint — they flow
  through the shared `EXPORT_TYPES` list, so every trigger path picks them up.
  Floors and labels carry no `stale` flag; filter on a `0` count to find
  unused ones.
- **Tests:** build coverage for both types (fields and counts) and CSV
  column-contract snapshots for their headers/columns.
- **i18n:** the English `export_type` service description now lists floor and
  label; the 12 non-English service descriptions still read "entity, device,
  or area" until backfilled (the translated dropdown shows the raw option
  values in every locale, so both types are already selectable everywhere).

## 1.8.0 — 2026-09-24

The first slice of the **round-trip-ready export** milestone (1.8): stable
keys and writable-column completeness, so a future `import_changes` can key
rows unambiguously and round-trip every user-editable field. Additive only —
no removals, no behavior change to existing columns.

- **Entity export** gains four columns:
  - `registry_id` — the stable registry ULID (`RegistryEntry.id`). It survives
    an `entity_id` rename, making it the key the import path will match rows on.
  - `icon` — the entity's icon override (blank when unset).
  - `aliases` — voice/Assist aliases, `", "`-joined. Home Assistant 2026.9
    changed the entity alias model to a list that can carry a non-string
    "computed name" sentinel; the exporter filters to real string aliases, so
    it stays correct on both that core and older ones where aliases were a
    plain `set[str]`.
  - `categories` — category assignments serialized as `scope:category_id`,
    `", "`-joined.
- **Area export** gains an `icon` column (the area's icon override).
- **Docs:** README documents the new columns and the comma-in-name limitation
  of the `", "`-joined multi-value columns (`labels`, `aliases`, `categories`),
  which a later structured (JSON) output format will round-trip losslessly.
- **Tests:** new coverage for the stable key, the writable fields, area icon,
  and the alias/category serializers (including sentinel filtering). The CSV
  column-contract snapshots were regenerated for the added columns.

## 1.7.1 — 2026-09-13

- **CI:** committed the missing `tests/snapshots/test_snapshots.ambr` file so
  the six 1.7 snapshot tests actually pass. `pytest-homeassistant-custom-component`
  overrides syrupy's default snapshot directory to `snapshots/` (no
  underscores), so the file has to live at `tests/snapshots/`, not the
  syrupy-default `tests/__snapshots__/`. No integration behavior change.
- Bumped Dependabot-managed CI action versions: `actions/checkout` 4 → 7,
  `actions/setup-python` 5 → 7, `softprops/action-gh-release` 2 → 3.

## 1.7.0 — 2026-09-09

The **trust gate** milestone from the roadmap: tests, CI, and safety gating
on the one shipped mutation. No new user-facing features.

- **Safety:** `remove_orphaned` now defaults to `dry_run: true`, returning
  the would-remove lists without touching the registries. Applying requires
  explicit `confirm: true`, and the caller must be an admin — a
  non-admin call raises `Unauthorized`. Automations that called the service
  bare will now preview instead of mutate; opt back into the old behavior
  with `confirm: true`.
- **Tests:** first real pytest suite (`pytest-homeassistant-custom-component`)
  covering row generation, staleness classification, `ExportOptions` filters,
  path-traversal guard, HTTP endpoint auth, admin gating, the button, and
  translation key parity across all 13 locales. syrupy golden-file snapshots
  lock down the CSV column contract so any column addition, reorder, or
  rename fails CI and forces a deliberate `--snapshot-update`.
- **CI:** new `ci.yml` running ruff (check + format) and mypy strict on every
  push/PR — mirrors HA core's ruff selection (`B, C, E, F, I, N, RUF, S, UP,
  W`) with a 100-char line length. Dependabot enabled for the
  `github-actions` ecosystem, weekly. Python 3.13 required (`requires-python`
  bumped) — HA 2026.9+ parses on 3.13/3.14 only.
- **HTTP:** download responses now send `Cache-Control: no-store` so
  registry data isn't cached by browsers or intermediaries. Shorter safe
  default `expires` (120s) on signed URLs.
- **Source hygiene:** stripped all comments from the integration source;
  design notes live in the private code-notes doc so the shipped package
  stays lean.

## 1.6.2 — 2026-09-04

- **Reliability:** wrapped every export trigger (services, buttons, HTTP
  endpoint) in explicit error handling. A disk-full, permission, or path
  error now surfaces as an actionable log message instead of a raw traceback,
  and the sensor no longer silently ignores the failure.
- Added `entity_assistant_export_failed` event fired on any failing export,
  carrying `path`, `error`, `error_type`, `export_type`, and `triggered_by`
  so automations can react to failures the same way they already react to
  `entity_assistant_export_completed`.
- The **Last export** sensor now records the most recent failure as four
  attributes (`last_error`, `last_error_at`, `last_error_type`,
  `last_error_triggered_by`) while keeping its state pinned to the last
  **successful** export timestamp. Attributes survive a restart via
  `RestoreEntity`.
- The HTTP endpoint now returns a clean `500` with the exception class name
  on failure instead of a Home Assistant error page, and fires the same
  failure event so the sensor stays consistent across trigger paths.

## 1.6.1 — 2026-09-01

- **Security:** CSV formula-injection hardening — cell values starting with
  `=`, `+`, `-`, `@`, tab, or newline are now prefixed with a tab character so
  spreadsheet applications treat them as text instead of executable formulas.
  Always on; no opt-in needed.
- Added opt-in **UTF-8 BOM** (`utf8_bom`) option to the `export_csv`,
  `get_download_url` services, and the HTTP endpoint. When enabled, the CSV
  starts with a UTF-8 byte order mark so Excel on Windows renders non-ASCII
  characters correctly. Default off.
- Removed the **Remove orphaned entries** button to prevent accidental presses.
  The `entity_assistant.remove_orphaned` service remains available for
  intentional use from Developer Tools or automations.
- All 13 translations updated with the new `utf8_bom` field strings.

## 1.6.0 — 2026-09-01

- Added **Export orphaned entities** button — writes only stale rows
  (orphaned, unavailable, restored, not changed) to `entity_export_stale.csv`.
- Added **Remove orphaned entries** button — deletes orphaned entities (config
  entry removed), orphaned devices (all config entries removed), and empty
  areas (no devices or entities) from the Home Assistant registries.
- Added `entity_assistant.remove_orphaned` service with optional response
  support, returning `{entities_removed, devices_removed, areas_removed,
  entity_ids, device_ids, area_ids}`.
- New `entity_assistant_orphaned_removed` event fired after each removal.
- All 13 translations updated with the new service strings.

## 1.5.1 — 2026-08-28

- Backfilled the `stale_only` and `stale_days` service field labels and
  descriptions into all 12 non-English translations (German, French, Spanish,
  Italian, Dutch, Portuguese (Brazil), Polish, Russian, Norwegian Bokmål,
  Swedish, Czech, Simplified Chinese), closing the gap noted in 1.5.0.
- Docs: the HTTP endpoint's query-flag list was missing `stale_only` and
  `stale_days`, which it has accepted since 1.5.0.

## 1.5.0 — 2026-08-28

- Added **stale detection** for entities, devices, and areas, with a
  `stale` flag and a categorized `stale_reason` column so end users can see
  *why* a row is flagged:
  - Entities: `unavailable`, `orphaned` (config entry/integration gone),
    `restored` (not provided since restart), `not_changed_<N>d`.
  - Devices: `orphaned`, `no_entities`, `all_unavailable`.
  - Areas: `empty` (no devices or entities).
- Added entity columns `available`, `last_changed`, `last_changed_days`, and
  device column `available_entity_count`.
- Added `stale_only` filter and `stale_days` option (default 30) to the
  `export_csv` and `get_download_url` services and the HTTP endpoint.
- Packaging: each release now ships an `entity_assistant.zip` asset, built by a
  new `release` workflow, and `hacs.json` sets `zip_release` so HACS installs
  from that asset instead of fetching files one at a time. This also makes
  GitHub's download counter reflect real installs — added a Downloads badge to
  the README. Versions 1.4.2 and earlier are unaffected and still install the
  old way, since HACS reads `hacs.json` from the version being installed.
- Note: the 12 non-English translations fall back to English for the two new
  service fields until backfilled.

## 1.4.2 — 2026-07-07

- Fixed a setup crash (`ModuleNotFoundError: homeassistant.helpers.device_info`)
  in the button and sensor platforms — import `DeviceInfo` from
  `homeassistant.helpers.device_registry` instead.

## 1.4.1 — 2026-07-07

- Added UI translations for the config flow and both services in 12 common
  Home Assistant languages: German, French, Spanish, Italian, Dutch,
  Portuguese (Brazil), Polish, Russian, Norwegian Bokmål, Swedish, Czech, and
  Simplified Chinese.

## 1.4.0 — 2026-07-07

- Added a `get_download_url` service returning a **signed, time-limited URL**
  so the download endpoint is click-to-download from a dashboard (no auth
  header needed).
- Added a **`last_export` timestamp sensor** on the Entity Assistant device
  (attributes: `row_count`, `path`, `export_type`, `triggered_by`), restored
  across restarts.
- Fire an **`entity_assistant_export_completed`** event after every export.
- Added **export types**: `entities` (default), `devices` (incl. devices with
  no entities), and `areas`.
- Added **richer columns**: `labels`, `floor`, and `config_entry` for entities;
  full metadata for devices/areas.
- Added **filters**: `domains`, `areas`, and `only_enabled`; the HTTP endpoint
  and signed URL honor the same options.
- Added CI: `hassfest` + HACS validation GitHub Actions. Set `integration_type`
  to `service` and moved brand icons to
  `custom_components/entity_assistant/brand/` so HACS validation passes.
- Refactored `export.py` around an `ExportOptions` dataclass and
  `async_run_export`; added `sensor.py`.

## 1.3.0 — 2026-07-07

- Added an **Export entity list** button entity, attached to a new
  "Entity Assistant" service device, so the export can be triggered from the
  UI or automations without Developer Tools.
- Added an authenticated **HTTP download endpoint** at
  `/api/entity_assistant/export.csv` (supports `include_disabled` /
  `include_hidden` query flags) for fetching the CSV directly.
- Refactored shared export logic into `export.py` (used by the service, the
  button, and the HTTP view); added `button.py` and `http.py`.
- manifest.json: declare `http` dependency, add the `button` platform.

## 1.2.1 — 2026-07-07

- Added brand icon assets (`brand/icon.png` 256×256, `brand/icon@2x.png`
  512×512) for submission to the home-assistant/brands repo so the logo shows
  in the integrations list.

## 1.2.0 — 2026-07-07

- Added HACS support: `hacs.json` at the repo root so the integration can be
  installed as a HACS custom repository.
- Updated README with HACS installation instructions.

## 1.1.0 — 2026-07-07

- Added a config flow so the integration appears in **Settings → Devices &
  Services** and is addable via **Add Integration** (single-instance).
- Replaced YAML setup (`async_setup`) with config-entry setup
  (`async_setup_entry` / `async_unload_entry`); the `export_csv` service now
  registers on entry setup and is removed on unload.
- Added `strings.json` and `translations/en.json` for the add-integration
  dialog.
- Updated README: install is now UI-based (no `configuration.yaml` entry).

## 1.0.0 — 2026-07-07

- Initial release.
- New `entity_assistant.export_csv` service that exports the full entity
  registry to a CSV file (one row per entity: `entity_id`, name, platform,
  device name/manufacturer/model, effective area, entity category, device
  class, unit, current state, enabled/disabled/hidden flags, unique_id).
- Optional service parameters: `filename`, `include_disabled`,
  `include_hidden`.
- Output path restricted to the config directory (path-traversal guard);
  parent subfolders created automatically; file I/O runs in the executor.
- Service returns `{path, entity_count}` as a response.
