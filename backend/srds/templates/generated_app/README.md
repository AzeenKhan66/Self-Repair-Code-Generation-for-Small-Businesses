# Generated staging application

Extract this ZIP, keep its generated .env file, start Docker, and run:

```bash
docker compose up --build
```

Open http://127.0.0.1:8080. The staging app uses its own PostgreSQL database and stores data in a dedicated Compose volume. Run `docker compose down` to stop it.

The interface includes the actions mapped in the approved blueprint. Read `backend/blueprint.json` for requirement links and unresolved design decisions. `backend/openapi.json` is the API contract. This is a local staging project. Put project-specific access controls in place before sharing access.

Each bundle has a new database password. Keep its .env with this application and out of source control.
