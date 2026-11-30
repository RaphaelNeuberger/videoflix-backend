# Videoflix Backend

REST API for **Videoflix**, a small video streaming platform. Users register
with their e-mail address, activate the account through a link in an e-mail,
log in and watch videos that are streamed with HLS in 480p, 720p or 1080p.

The backend is built for the Videoflix frontend of the Developer Akademie
([project.Videoflix](https://github.com/Developer-Akademie-Backendkurs/project.Videoflix)).
This repository contains only the backend.

## Features

- Registration with e-mail activation (the account stays inactive until the
  link is used, each link works once)
- Login with **JWT in HttpOnly cookies** (`access_token`, `refresh_token`) –
  the frontend never sees the tokens
- Token refresh, logout with refresh token blacklist
- Password reset by e-mail (links are valid for 24 hours and work once)
- Generic error messages, so nobody can find out which e-mail addresses are
  registered
- Responsive HTML e-mails based on the design templates of the frontend repo
- Video upload in the Django admin; a background job (Django RQ) converts
  every upload with **ffmpeg** into HLS (480p, 720p, 1080p) and grabs a
  thumbnail if none was uploaded
- Video list cached in **Redis**, invalidated automatically on upload,
  change or delete
- HLS playlists and segments only for logged-in users

## Tech stack

Python 3.12 · Django 6 · Django REST Framework · Simple JWT · PostgreSQL ·
Redis · Django RQ · ffmpeg · Gunicorn · WhiteNoise · Docker

## Requirements

- [Docker Desktop](https://docs.docker.com/get-docker/) with Docker Compose
- git

Everything else (Python, PostgreSQL, Redis, ffmpeg) runs inside the
containers.

## Quickstart

```bash
git clone https://github.com/RaphaelNeuberger/videoflix-backend.git
cd videoflix-backend
cp .env.template .env
```

Open `.env` and replace the placeholders (at least `SECRET_KEY`, the
database values and the e-mail settings). Then build and start the project:

```bash
docker compose up --build
```

The entrypoint waits for PostgreSQL, runs the migrations, creates the
superuser from `DJANGO_SUPERUSER_*`, starts the RQ worker and Gunicorn.

- API: <http://127.0.0.1:8000/api/>
- Admin: <http://127.0.0.1:8000/admin/>
- RQ dashboard (admin login required): <http://127.0.0.1:8000/django-rq/>

> **Windows:** `backend.entrypoint.sh` must keep LF line endings. The
> repository enforces this with `.gitattributes`. If the container stops with
> `exec ./backend.entrypoint.sh: no such file or directory`, check the line
> endings of that file.

## Connecting the frontend

1. Clone the [frontend](https://github.com/Developer-Akademie-Backendkurs/project.Videoflix)
   and open it with the VS Code extension **Live Server**.
2. Open the frontend via **`http://127.0.0.1:5500`** (not `localhost`). The
   API runs on `127.0.0.1:8000`; with the same host name the browser sends the
   auth cookies (`SameSite=Lax`).
3. The links in the e-mails point to `FRONTEND_URL`
   (default `http://127.0.0.1:5500`), e.g.
   `/pages/auth/activate.html?uid=…&token=…`.

## Adding videos

1. Log in to the admin with the superuser from `.env`.
2. **Videos → Add video**: title, description, category (shown as genre) and
   the video file. A thumbnail is optional.
3. After saving, the RQ worker converts the video. As soon as `Is ready` is
   checked, the video appears in the frontend. Conversion progress and errors
   are visible in the container log and in the RQ dashboard.

Videos are grouped by `category` in the frontend and sorted by creation date,
newest first. Videos uploaded within the last five days also appear under
"New on Videoflix".

Deleting a video removes the original file, the thumbnail and all HLS files.

## Environment variables

All variables of `.env.template` are used as documented by the Developer
Akademie setup (`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`,
`DB_*`, `REDIS_*`, `EMAIL_*`, `DEFAULT_FROM_EMAIL`, `DJANGO_SUPERUSER_*`).

The following **optional** variables can be added to `.env`:

| Name | Default | Description |
| --- | --- | --- |
| `EMAIL_BACKEND` | `django.core.mail.backends.smtp.EmailBackend` | Set to `django.core.mail.backends.console.EmailBackend` to print the e-mails to the container log instead of sending them (useful without SMTP account). |
| `FRONTEND_URL` | `http://127.0.0.1:5500` | Base URL of the frontend used in the activation and reset links. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5500,http://127.0.0.1:5500` | Origins that may call the API with cookies. |
| `AUTH_COOKIE_SECURE` | `False` | Set to `True` when the API is served via HTTPS. |
| `AUTH_COOKIE_SAMESITE` | `Lax` | SameSite attribute of the auth cookies. |

## API overview

Full documentation: [Videoflix endpoint documentation](https://cdn.developerakademie.com/courses/Backend/EndpointDoku/index.html?name=videoflix)

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| POST | `/api/register/` | – | Create an inactive account and send the activation mail |
| GET | `/api/activate/<uidb64>/<token>/` | – | Activate the account |
| POST | `/api/login/` | – | Log in, sets `access_token` and `refresh_token` cookies |
| POST | `/api/logout/` | refresh cookie | Blacklist the refresh token, delete both cookies |
| POST | `/api/token/refresh/` | refresh cookie | Set a new `access_token` cookie |
| POST | `/api/password_reset/` | – | Send the password reset mail |
| POST | `/api/password_confirm/<uidb64>/<token>/` | – | Set the new password |
| GET | `/api/video/` | access cookie | List all converted videos |
| GET | `/api/video/<movie_id>/<resolution>/index.m3u8` | access cookie | HLS playlist |
| GET | `/api/video/<movie_id>/<resolution>/<segment>/` | access cookie | HLS segment (`000.ts`, …) |

Supported resolutions: `480p`, `720p`, `1080p`. Segment URLs also work
without trailing slash, because the HLS player resolves the segment names of
the playlist relative to the playlist URL.

## Troubleshooting

### No activation or reset e-mail arrives

1. `DEFAULT_FROM_EMAIL` must be a sender address that is **verified at your
   mail provider** (e.g. under *Senders* at Brevo, or the account address at
   Gmail). Many providers accept mails from unverified senders but never
   deliver them, so the container log still shows `Job OK`. A display name is
   allowed: `DEFAULT_FROM_EMAIL=Videoflix <noreply@your-domain.com>`.
2. Check the login data: `EMAIL_HOST_USER` and `EMAIL_HOST_PASSWORD` must be
   the SMTP credentials of the provider (at Brevo the SMTP key starting with
   `xsmtpsib-`, not the API key). Wrong values show
   `SMTPAuthenticationError` in the container log.
3. Remove `EMAIL_BACKEND` from `.env` (or set it to the SMTP backend);
   with the console backend the e-mails are only printed to the log.
4. After changing `.env`, recreate the container: `docker compose up -d`.
5. Look into the spam folder.

### Login fails with "Please check your inputs and try again."

The e-mail address or the password is wrong. If the password is right but
the account is not activated yet, the API answers with a message that asks
to click the activation link.

### A video does not appear in the frontend

The video is shown as soon as the conversion is finished (`Is ready` in the
admin). Errors of ffmpeg are visible in the container log and in the RQ
dashboard.

## Tests and code quality

```bash
docker compose exec web coverage run manage.py test
docker compose exec web coverage report
docker compose exec web flake8
```

The test suite uses an in-memory cache and runs the RQ jobs synchronously.
One test converts a generated clip with the real ffmpeg of the container.

## Project structure

```text
core/          settings and central URL routing
auth_app/      registration, activation, login, logout, password reset
  api/         serializers, views, urls
  authentication.py   JWT authentication from the access cookie
  tasks.py     e-mail jobs for the RQ worker
  utils.py     cookie and link helpers
video_app/     video model, admin, HLS conversion and streaming
  api/         serializers, views, urls
  signals.py   queue conversion on upload, clean up on delete
  tasks.py     ffmpeg conversion job
  utils.py     HLS paths, ffmpeg commands, cache helpers
templates/emails/   HTML and text e-mails
```

## Notes

- `backend.Dockerfile`, `docker-compose.yml`, `backend.entrypoint.sh`,
  `.dockerignore` and `.env.template` are unchanged from the Developer
  Akademie setup.
- Uploaded originals are not publicly reachable; only thumbnails are served
  under `/media/thumbnails/`.
- The frontend was provided by the Developer Akademie.
