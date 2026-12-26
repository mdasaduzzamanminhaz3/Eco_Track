# EcoTrack — Backend

Django REST API for EcoTrack, a waste-pickup and recycling platform. Users
schedule pickups, verified recyclers accept and collect them, and users earn
Green Points (redeemable for vouchers) and CO₂-savings credit.

Frontend: [mdasaduzzamanminhaz3/Eco_Track-client](https://github.com/mdasaduzzamanminhaz3/Eco_Track-client)

## Tech stack

- Django 5.2 + Django REST Framework
- Djoser + SimpleJWT (access 60 min, refresh 7 days, rotation + blacklist)
- Channels + Daphne (authenticated WebSocket chat)
- PostgreSQL in production (SQLite for local development)
- WhiteNoise static files, optional Cloudinary media storage

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # then edit values
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

With `DEBUG=True` and no `DATABASE_URL`, a local SQLite database is used.
Waste categories and recycling hubs are seeded by migrations, so a fresh
database works out of the box.

## Environment variables

See `.env.example` for the full list. The important ones:

| Variable | Required | Notes |
| --- | --- | --- |
| `SECRET_KEY` | Production | Fresh random key. The key previously committed to git is public and must never be reused. |
| `DATABASE_URL` | Production | Postgres URL (Railway provides it). |
| `DATABASE_SSL_REQUIRE` | No | Set `True` only if your DB endpoint supports SSL (Railway private networking does not). |
| `DEBUG` | No | `False` in production (default). |
| `ALLOWED_HOSTS` | No | Comma-separated; defaults cover localhost + Railway. |
| `REDIS_URL` | Production | WebSocket channel layer. Falls back to in-memory locally. |
| `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` | For email | SMTP credentials for password-reset email. Port 587 = STARTTLS, 465 = SSL (derived automatically). |
| `SEND_ACTIVATION_EMAIL` | No | Keep `False` until SMTP credentials are set. |
| `CLOUDINARY_URL` | No | Persistent profile-picture storage. Without it uploads use local disk (lost on redeploy). |

## Tests

```bash
SECRET_KEY=test DATABASE_URL=sqlite:///test.db DEBUG=True python manage.py test api chat
```

CI (`.github/workflows/backend.yml`) runs migration checks + tests on every
push and pull request.

## Key API behaviour

- `GET /api/v1/rewards/leaderboard/` is public and returns name + points
  only — never email/phone.
- Pickup status changes only via `accept` / `complete` / `cancel` actions.
  Generic PATCH cannot set `status` or `actual_weight`.
- New recycler signups start unverified. Approve them in Django admin
  (Users → select → "Approve selected recyclers") before they can see the
  pending feed or accept jobs. Pending-feed responses hide customer
  email/phone/exact address/coordinates until a job is accepted.
- Chat WebSocket (`/ws/chat/<pickup_id>/`) requires a JWT access token
  (`ecotrack-jwt` subprotocol or `?token=`), and the user must be a pickup
  participant.
- Points redemption: `POST /api/v1/rewards/redeem/` costs 500 points and
  returns a voucher code.
- Public landing data: `GET /api/v1/stats/`, `GET /api/v1/hubs/`,
  `POST /api/v1/newsletter/`.
- API schema/docs (`/api/v1/schema/docs/`) are staff-only.

## Deployment (Railway)

The `Procfile` web process runs migrations + `collectstatic` before starting
Daphne, so deploys apply schema changes automatically. Set the environment
variables above in the Railway service (Variables tab), including a **new**
`SECRET_KEY`.

### One-time repository cleanup

`.venv/` and `staticfiles/` were committed historically (7,800+ files).
They are now gitignored, but removing the already-tracked copies needs one
local command from a clone of this repo:

```bash
git rm -r --cached .venv staticfiles
git commit -m "chore: stop tracking .venv and staticfiles"
git push
```

This does not delete anything from your disk, and `collectstatic` regenerates
static files at deploy time.

## Fix-all round (2026-12-26)

Pickup completion lock fix, scheduled date/time slot, category dedupe with canonical keys, coalesced chat notifications, QA-account exclusion from public leaderboard/stats.
