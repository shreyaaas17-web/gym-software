# Gym-Software
All-in-one gym management platform backend built with FastAPI and PostgreSQL, designed to handle users, dieticians, gym owners, admins, workouts, messaging, and payments.

## Fitness companion (Phase 1)

Apply the additive schema migration before using the member fitness endpoints:

```powershell
alembic upgrade head
```

The fitness profile and workout planner work without an AI service. AI chat,
meal suggestions, and exercise education stay disabled unless an
OpenAI-compatible chat-completions endpoint is configured in `.env`:

```env
AI_API_BASE_URL=
AI_API_KEY=
AI_MODEL=
AI_TIMEOUT_SECONDS=30
```

`AI_API_BASE_URL` should be the API base URL (for example, ending in `/v1`);
`AI_API_KEY` is optional for local endpoints and required by providers that
authenticate with a bearer key. No provider is selected or contacted by
default, and no credentials belong in source control. The member must
explicitly enable AI data-sharing consent in their fitness profile before
profile preferences or prompts are sent to that endpoint.

Member endpoints are under `/api/v1/fitness`: profile, AI status, conversations,
exercise catalog/guides, diet plans, workout generation, and saved plans.
Generated workout plans reuse the existing deterministic workout planner.
Meal suggestions are general information, not medical nutrition advice; they
do not include calorie prescriptions. Members can delete saved plans and
conversations.

## Project structure

```text
Gym-Software-main/
├── app/            FastAPI backend (api, core, models, schemas, services, ws)
├── alembic/        Database migrations
├── frontend/       Static website served at /site (index.html, app.js, css, img, lib)
├── scripts/        Maintenance and developer tools (seeding, schema, routes, checks)
├── tests/          Automated tests
├── docs/           Project notes and generated route list
├── seed.py         Sample data loader
├── requirements.txt
└── .env.example    Copy to .env and fill in your own values
```

Install runtime and development dependencies with:

```powershell
python -m pip install -r requirements-dev.txt
```

For production, install only `requirements.txt`. Apply migrations before starting
the application or running `seed.py`; startup does not create tables or seed
data:

```powershell
alembic upgrade head
uvicorn app.main:app
```

For local development, run the backend from this folder with `uvicorn app.main:app --reload`, then open
`http://127.0.0.1:8000/site/`. Scripts in `scripts/` load `.env` automatically, so
run them from this folder too, for example `python scripts/show_schema.py`.

Container setup, background workers, health probes, production release and
backup/restore steps are documented in [DEPLOY.md](./DEPLOY.md).
