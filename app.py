"""FastAPI entry point (`uvicorn app:app` or `python app.py`)."""

from app.api.server import create_app, main

app = create_app()

if __name__ == "__main__":
    main()
