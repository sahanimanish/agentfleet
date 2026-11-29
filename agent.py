"""ADK CLI entry point (`adk run` / `adk web`) exposing `root_agent`."""

from dotenv import load_dotenv

from app.orchestrator import Orchestrator

load_dotenv()

_orchestrator = Orchestrator()
_session = _orchestrator.get_or_create_session("adk_cli_default")
_session._sync_api_key_env()
_session._ensure_coordinator()

root_agent = _session._coordinator
