# Working in this repository

Read [GLOSSARY.md](GLOSSARY.md) before naming anything, because its terms are the identifiers. Read the relevant record in `docs/adr` before changing the shape of anything. `README.md` covers running, testing and deploying.

## Layout

Both apps are grouped by feature. A feature is a part of the product, and its folder owns everything about that part.

**API**, in `apps/api/src/truck_routing`:

- `features/<feature>/domain.py` holds rules in plain Python. It imports no framework and makes no requests.
- `http.py` holds a feature's endpoints, and `schemas.py` the shapes of its requests and responses.
- An adapter to an outside service sits in the feature it serves, such as `features/routes/tomtom.py`.
- `platform/` holds what every feature shares. It never imports a feature.
- `api.py` joins the endpoints, and `src/entry.py` is the only file that knows about Cloudflare.
- Tests are in `apps/api/tests`, in the same folders as the code. They are not beside it, because everything in `src` is deployed.

**Web**, in `apps/web/src`:

- `features/<feature>/` holds components, logic and their tests side by side.
- `features/trip-page` puts the other features together. Files in `routes/` only connect a URL to a page.
- `shared/` holds helpers that several features use and that belong to none.
- `components/ui` comes from the shadcn CLI, and `api/generated` from Orval. Do not edit either by hand.

Features may import each other, but never in a circle. Import the file you need: there are no index files that re-export.

## File names

Use hyphen-case for every file and folder, React components included. oxlint enforces it for the web app. The exceptions are names that a tool requires:

- Python modules and packages that are imported, because `import` cannot read a hyphen. Python scripts that are only run use hyphens.
- `test_*.py`, `conftest.py`, `__init__.py`, `__root.tsx`, `README.md`, `GLOSSARY.md` and `AGENTS.md`

## Before you finish

- Run `pnpm format`, `pnpm lint`, `pnpm typecheck` and `pnpm test`.
- Run `pnpm codegen` after changing an endpoint or a schema, and commit the result.
- Change the risk rules in both apps together, with a case in `fixtures/risk-cases.json`.
- Never store or record TomTom's answers (ADR 0002).
