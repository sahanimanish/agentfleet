# Agent Fleet Foundry

A modular multi-agent orchestrator platform and web chatbot built with **Google ADK**, **Gemini API (`GEMINI_API_KEY`)**, **FastAPI**, and **React (Vite + Tailwind CSS)**.

## Quick Start

### Option A: Single-Server Production Mode (FastAPI serving React build)
1. **Build the React frontend**:
   ```powershell
   cd frontend
   npm install
   npm run build
   cd ..
   ```
2. **Configure your Gemini API Key**:
   Copy `.env.example` to `.env` and set:
   ```env
   GEMINI_API_KEY=your_actual_key_here
   ```
   *(Or configure it directly inside the Web UI under **Configuration → Gemini API Key**.)*
3. **Run the FastAPI server**:
   ```powershell
   python -m app
   ```
   Then open http://127.0.0.1:5000 in your browser.
   Interactive OpenAPI docs are available at http://127.0.0.1:5000/docs.

### Option B: Development Mode (Hot Reload)
Run the FastAPI backend in one terminal:
```powershell
python -m app
```
And the Vite React dev server (with `/api` proxy) in another:
```powershell
cd frontend
npm run dev
```
Then open http://localhost:5173.

## Extending the Platform

- **Add a Specialist Agent**: Drop a `.md` file into `agents/` or create/upload via **Agents** in the UI.
- **Add a Dynamic Skill**: Create `skills/<skill_name>/SKILL.md` or upload a `.zip`/`.md`/`.py` skill in **Skills**.
- **Add a Custom Tool**: Define a Python function and register it with `ToolRegistry.register(name, fn)` in `app/tools/registry.py`.
- **Add a Slash Directive**: Add an entry to `DIRECTIVE_REGISTRY` in `app/agents/style_directives.py`.
- **Add FastAPI Routes**: Create `app/api/<feature>_routes.py` with `register_<feature>_routes(app, orchestrator)` and register it in `app/api/server.py:create_app()`.
- **Add React Pages**: Add a component in `frontend/src/pages/` and register its route in `frontend/src/App.tsx` and sidebar link in `frontend/src/components/Layout.tsx`.

## Running Tests

```powershell
python -m pytest -v
```
