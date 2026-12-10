# SRDS Studio Architecture

```text
SRDS Studio/
├── backend/srds/
│   ├── server.py       FastAPI routes and workflow coordination
│   ├── agents/         Requirements extraction, architecture, and contract checks
│   ├── inference/      Optional hosted and local model adapters
│   └── workflow/       Live progress and isolated validation
├── frontend/           React source, Vite configuration, and built browser assets
├── data/               Local SQLite project catalog and checkpoints
├── docs/               Architecture and handoff notes
├── scripts/            Launcher and release builder
├── tests/              Backend and workflow checks
└── run.bat             Windows launcher
```

The browser connects to FastAPI on loopback. FastAPI persists project state in SQLite and coordinates agent calls through LangGraph. Existing installations keep using their root database if present. New installations create a database in `data/`.

Requirements extraction and architecture work locally. Optional enhancement and agreement checks use the configured inference provider. Docker executes generated business-rule code in a separate, network-disabled sandbox. The generated application database is separate from the workspace database.

The portable Windows release includes prebuilt browser assets, a Python runtime, and the application dependencies. It ships with an empty data folder and a credential template.
