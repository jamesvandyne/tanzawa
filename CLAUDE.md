# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Tanzawa is a Django (GeoDjango/SpatiaLite) IndieWeb blogging system (Micropub, Webmention, feeds, check-ins, trips/maps). Python 3.15, SQLite with SpatiaLite, Stimulus + Tailwind v4 frontend.

## Commands

Python (run from repo root; `manage.py` lives in `apps/`):

```bash
python apps/manage.py migrate
python apps/manage.py runserver 0.0.0.0:8000
pytest                                   # config in tox.ini; DJANGO_SETTINGS_MODULE=tests.settings, pythonpath=apps
pytest tests/test_public/test_photo_map_view.py::test_name   # single test
pytest -m "not slow"                     # what CI runs
tox -e lint                              # flake8 + black --check + isort --check-only
tox -e fmt                               # black + isort (line length 120)
tox -e typecheck                         # mypy apps (check_untyped_defs on)
tox -e imports                           # import-linter (layering contracts in pyproject.toml)
```

CI runs plain `tox` (py315, flake8, typecheck, lint, imports). flake8 max-complexity is 10.

Frontend (in `front/`; compiled output is committed under `static/` and `front/src/themes/*/static/`, so rebuild and commit it when changing JS/CSS/templates' Tailwind classes):

```bash
npm run build        # vendor + css + theme + webpack (production)
npm start            # tailwind watch for the dashboard CSS
```

Env is read from the file named by `ENV_FILE` (`.env`, see `.env.sample`; tests use `.env.tox`). Local setup is easiest via Docker (see README).

## Architecture

Imports are top-level package names (`from data.post import models`), because `apps/` is on the path. Code is layered; keep dependencies pointing downward:

- `data/` — Django models and migrations only (one Django app per area: entry, post, files, indieweb, streams, trips, settings, wordpress, plugins). Custom managers such as `visible_for_user(user_id)` live here.
- `domain/` — business logic with no HTTP: `queries.py` (read-side, returns querysets/dataclasses) and `operations.py` (writes). Put new query logic here, not in views.
- `application/` — use-cases that orchestrate several domain pieces or external services (create/update entry, Bridgy, open graph, IndieWeb extraction).
- `interfaces/` — delivery layer: `public/` (visitor-facing views and URLs), `dashboard/` (authenticated admin UI, HTMX-driven), `admin/` (Django admin registrations), `commands/` (management commands), `common/` (middleware, forms, templatetags). Views should stay thin and call `domain`/`application`.
Layering is strict and one-directional: `interfaces → application → domain → data`. A layer may only import from layers below it. Plugins sit above `interfaces` and may import anything from it down (a plugin could override an interface), but nothing outside of a plugin may import one, and plugins may not import each other. `core` sits below `data`; only `core/urls.py` imports upwards. import-linter enforces this (`tox -e imports`): fix a violation by moving code, not by adding to `ignore_imports`. Every package needs an `__init__.py`, or import-linter does not check it.

Views may run their own queries, but wrap them in private functions (`_get_...`) and prefer moving them into `domain` over time.

New code goes in a new `domain` module. If it is only relevant to plugin functionality, put it in the plugin instead, and have the plugin follow the same internal layering.

- `core/` — settings, constants (e.g. `Visibility`), base models (`TimestampModel`), root urls.
- `templates/` — shared Django templates (`public/...`, dashboard), plus `tanzawa_plugin/*/templates` for plugins.

Model naming: `T*` tables (`TPost`, `TEntry`, `TFile`), `M*` lookup/master tables (`MPostStatuses`, `MPostKinds`). A `TPost` is the generic post envelope; `TEntry` is its content (one-to-one, `ref_t_entry`), with kind-specific rows such as check-ins and locations.

**Visibility is a recurring concern**: public queries must respect post status (`MPostStatuses.published`), `Visibility` (PUBLIC/UNLISTED/PRIVATE), and exclude UNLISTED from listings for anonymous users. Reuse `visible_for_user` rather than re-deriving filters.

### Plugins

Any directory in `apps/tanzawa_plugin/` with an `__init__.py` is auto-added to `INSTALLED_APPS` (see `core/settings.py`). Each plugin is a self-contained Django app (models, migrations, views, urls, admin_urls, `plugin.py`, templates) wired in via `PluginMiddleware`. Docs: `docs/plugins/`.

### Themes and frontend

- Public JS entry is `front/src/public.js` with Stimulus controllers in `front/src/public_controllers/`; dashboard uses `front/src/application.js` + `front/src/controllers/`. Webpack outputs to `static/js/`.
- Dashboard CSS: `front/css/style.css` → `static/tailwind/style.css`. Public theme CSS: `front/src/themes/<theme>/style.css` → `<theme>/static/<theme>/style.css` (Tailwind v4, colors in `@theme`). Theme asset rules in `front/src/themes/README.md`.
- Maps use Leaflet via Stimulus controllers.

## Code conventions

- Import modules, not the functions or classes inside them: `from domain.indieweb import utils`, then `utils.render_attachment(...)`, not `from domain.indieweb.utils import render_attachment`. This includes the standard library and third-party packages.
- If two modules share a name, or one clashes with a local name, alias it with its package: `from domain.indieweb import utils as indieweb_utils`.
- Exception: re-exports in an `__init__.py`.
- Existing code is mixed. Follow this in lines you add or change, but don't convert other imports in an unrelated commit.

## Testing conventions

- Tests live in `tests/` (`unit`, `integration`, `functional`, and per-area `test_*` dirs); factories are in `tests/factories/`, use them instead of building models by hand.
- Freeze time with the `time_machine` autouse fixture only — do not use freezegun.
- Mark slow tests with `@pytest.mark.slow`.

## Git / PRs

- Do not add the "Generated with Claude Code" footer to PR bodies.
- Commit subjects are in the imperative mood ("Add photo map", not "Added").
- One thing per commit, and each commit is atomic. Never mix refactoring with functional changes in the same commit.
- Clean up mistakes by rewriting history (fixup/amend/rebase) rather than adding "fix typo" commits.
