# Deployment

The lab has no login. Anyone who can reach it can start experiments and delete data, so keep it on your own machine or behind something that authenticates people.

## On your own machine

Follow the installation steps in the README, build the dashboard once, and run:

```bash
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

This one process serves the dashboard, the API and the mock platforms. Use a single worker: the running experiment is held in memory.

## Docker

```bash
docker build -t viewbot-lab .
```

```bash
docker run --rm --init --ipc=host -p 127.0.0.1:8000:8000 -v viewbot-data:/app/data viewbot-lab
```

The port is published on 127.0.0.1 only. When you change the Playwright version in `requirements.txt`, change the base image in the `Dockerfile` too, because each version needs its own browser build.

## A shared server

Put the lab behind a reverse proxy that handles HTTPS and sign-in, and then:

- keep the server bound to `127.0.0.1`
- add the public host name to `LAB_ALLOWED_HOSTS`
- leave `LAB_TARGET_URL` on loopback. The engine reaches the mock platform directly, not through the proxy

Allow about 1 CPU core and 1 GB of memory for every four sessions open at once, as a starting point.

## Data

Everything is in the SQLite file at `LAB_DATABASE_PATH`. Stop the server before copying it, or use `sqlite3 data/lab.db ".backup copy.db"` while it runs. If the server stops during an experiment, that experiment is marked as interrupted on the next start.
