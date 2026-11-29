# Agent Fleet Foundry

A modular multi-agent orchestrator platform and web chatbot built with **Google ADK**, **Gemini API (`GEMINI_API_KEY`)**, and **Flask**.

## Quick Start

1. **Activate virtual environment & install dependencies** (already created in `.venv`):
   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```
2. **Configure your Gemini API Key**:
   Copy `.env.example` to `.env` and set:
   ```env
   GEMINI_API_KEY=your_actual_key_here
   ```
   *(Or configure it directly inside the Web UI under **Configuration → Gemini API Key**.)*
3. **Run the server**:
   ```powershell
   .\.venv\Scripts\python.exe -m app
   ```
   Then open http://127.0.0.1:5000 in your browser.
4. **Optional ADK CLI**:
   ```powershell
   .\.venv\Scripts\adk.exe web
   ```

## Extending the Platform

The codebase is organized so existing features can be updated and new capabilities plugged in cleanly:

- **Add a Specialist Agent**: Drop a `.md` file into `agents/` (with YAML frontmatter `name`, `description`, `model`, `enabled`, `tools`) or upload via **Agents** in the UI.
- **Add a Dynamic Skill**: Create `skills/<skill_name>/SKILL.md` or upload a `.zip`/`.md`/`.py` skill in **Skills**.
- **Add a Custom Tool**: Define a Python function and register it with `ToolRegistry.register(name, fn)` in `app/tools/registry.py` (used by `RunSession._ensure_coordinator()`).
- **Add a Slash Directive**: Add an entry to `DIRECTIVE_REGISTRY` in `app/agents/style_directives.py`.
- **Add an Execution Mode / Feature Flag**: Add a Pydantic sub-model in `app/models/config.py` (`FeaturesConfig`) and a route or handler in `app/api/config_routes.py`.
- **Add HTTP Routes**: Create `app/api/<feature>_routes.py` with `register_<feature>_routes(app, orchestrator)` and register it in `app/api/server.py:create_app()`.

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe
```
