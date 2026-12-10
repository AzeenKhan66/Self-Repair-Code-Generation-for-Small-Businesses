# SRDS Studio

SRDS Studio is a local requirements and architecture workspace for Booking and Inventory projects. See the [folder map and architecture](docs/ARCHITECTURE.md).

## Windows portable ZIP

Extract the whole ZIP and double-click `run.bat` inside **SRDS Studio**. The launcher starts the server and opens the browser. Keep the command window open while using the app. The core workflow needs no separate Python, Node, Docker, or API key installation.

**Docker Desktop** and the `node:24-bookworm` image are needed for **Run sandbox validation**. The optional model features require a configured hosted key or a local model runtime. **Delete project** moves a project to **Trash**, where it can be restored.

## Run locally on macOS

Install Python 3.12 and Node.js 24 with npm. Open Terminal in the extracted project folder and run:

```bash
bash run-mac.sh setup
bash run-mac.sh
```

Open [SRDS Studio](http://127.0.0.1:8000/). Leave Terminal open while using the app. Press Control+C to stop it. Run setup again if dependencies or frontend code change. If Python 3.12 is installed as `python3`, use `PYTHON=python3 bash run-mac.sh setup`.

The optional enhancement key goes in the `.env` file created during setup. For **Run sandbox validation**, start [Docker Desktop for Mac](https://docs.docker.com/desktop/setup/install/mac-install/) and run `docker pull node:24-bookworm` once. The workspace and architecture builder can start without Docker.

## Run locally on Windows

Use Python 3.12 and a supported Node.js version for Vite 7.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
```

Open two terminals in this folder.

```powershell

.venv/Scripts/python.exe -m uvicorn backend.srds.server:app --host 127.0.0.1 --port 8000
```

```powershell
npm.cmd --prefix frontend run dev
```

Open [the workspace](http://127.0.0.1:5173). **Use example** fills the brief with example text. The Requirements Agent processes the submitted brief locally and needs no credentials. FastAPI stores LangGraph checkpoints in `srds.sqlite`. Keep the app on localhost for this milestone.



For a single-process build, run `npm.cmd --prefix frontend run build` before starting FastAPI and open [the packaged workspace](http://127.0.0.1:8000).

## Verify

```powershell
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m ruff check backend scripts tests
npm.cmd --prefix frontend run build
```

The Requirements Agent uses deterministic language rules for extraction, classification, and ambiguity detection. After confirming requirements, choose **Generate architecture** to run the offline Architect Agent. The Architecture view provides typed database columns, API inputs and responses, planned pages, searchable requirement traceability, and separate PostgreSQL, OpenAPI, and blueprint downloads. Open older saved designs and click **Build typed handoff** to upgrade them. Review open decisions before implementation.

## Optional brief enhancement

Copy `.env.example` to `.env` if the local file is missing. Fill in the enhancement API key and save it. The server reads this file on each enhancement request. Click **Enhance** to send the brief and application type to the configured external AI service. Review the rewrite, answer questions in the fields under **Questions to clarify**, and select **Add answers to brief**. Choose the features you want to include. Extraction and architecture still run locally.

The generator accepts Booking and Inventory CRUD projects on the fixed FastAPI, React, and PostgreSQL template. Enhancement preserves the client's stated decisions, asks about unresolved requirements, and gives measurable acceptance criteria for optional suggestions. Excluded additions are listed under **Outside the supported template**.

### Use a local model

The default `SRDS_AI_PROVIDER=hybrid` uses the hosted service first and tries the local model after a provider failure. A downloaded local model and a running local service are required for the backup.

Install Ollama, start it, and download a model with `ollama pull qwen2.5-coder:7b`. Set `SRDS_AI_PROVIDER=ollama` and `OLLAMA_MODEL=qwen2.5-coder:7b` in `.env`. Refresh the workspace so the interface reflects the new setting. Enhancement and agreement checks use the service on `127.0.0.1:11434`. The hosted configuration remains available with `SRDS_AI_PROVIDER=hosted`. Local agreement checks run the five samples one at a time to reduce memory pressure.

## Agreement checking and sandbox validation

- Select **Check agreement across five interpretations** before extracting, or click **Check agreement** in Review before confirming. The review action saves your draft edits and checks extracted requirements against the saved brief. Fewer than three matches sends unresolved requirements to clarification. The activity sidebar compares first-sample matching with the five-sample threshold and counts recorded answers.
- Use **Back to brief** to revise the input. Creating a revised draft keeps the earlier project available in Recent projects. Use **Back to requirements** from Architecture to see the confirmed list again.
- For an end-to-end sandbox run, make an Inventory project with the brief “Require a unique SKU for each product. Prevent stock adjustments below zero.” Confirm it, generate architecture, then select **Run sandbox validation**. Keep Docker Desktop running and make the `node:24-bookworm` image available locally with `docker pull node:24-bookworm`.
- The sandbox runs requirement-tagged tests against a generated business-rule module for double-booking, duplicate SKUs, and negative stock. It applies a targeted guard after each supported failure and rechecks the result. Reports include the first run, up to three repair cycles, final coverage, and generated source in the architecture JSON.

## Generate a staging application

After confirming requirements and building the architecture, choose **Generate application ZIP**. The ZIP contains a FastAPI backend, React screens, PostgreSQL DDL, and Compose configuration for the operations supported by the blueprint. Review the open design decisions in the handoff. Extract the ZIP and follow its README to launch with Docker Compose.

The progress panel shows real streamed steps with a dotted timeline. Enhancement displays a live draft preview when the configured provider can stream its response. The workspace validates the final output before it enables the editing and acceptance controls.

Production deployment, project-specific accounts, and a multi-brief research benchmark are future increments.
