This repository runs three services together:

- `db`: PostgreSQL 16
- `users`: Django app on `http://127.0.0.1:8000`
- `recruitment`: Django app on `http://127.0.0.1:8001`

Both Django projects use the shared root `requirements.txt`, so local development can stay on a single virtual environment at `hrms\venv`.

Typical Docker startup from the repository root:

```powershell
docker --version
docker compose version
docker compose up --build
```

Typical local Python setup:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run one project at a time:

```powershell
.\users\run_8000.ps1
.\recruitment\run_8001.ps1
```

Run both local servers together:

```powershell
.\start_all.ps1
```

`start_all.bat` is the Windows launcher for the same flow.

On the first Docker boot, Compose builds both Python images, waits for PostgreSQL, applies the migrations for `users` and `recruitment`, and then starts both development servers.

Useful commands:

```powershell
docker compose down
docker compose down -v
docker compose up --build
docker compose exec users python manage.py createsuperuser
docker compose exec recruitment python manage.py createsuperuser
docker compose run --rm users-migrate
docker compose run --rm recruitment-migrate
```

If the database should start before the app containers:

```powershell
docker compose up -d db
docker compose run --rm users-migrate
docker compose run --rm recruitment-migrate
docker compose up --build users recruitment
```

The local `.env` files are still used. In Docker, the compose file overrides the database host and database name so both apps connect to the shared `db` container. Media files are stored in named Docker volumes, and `.env` files stay out of the Docker build context.
