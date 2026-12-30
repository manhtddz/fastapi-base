from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.deps import get_auth_user
from app.api.routes import auth, health, students, users
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging

setup_logging()

# No debug=settings.debug: in debug mode Starlette answers a 500 with its traceback page and skips
# the Exception handler, so the error never reached the log. The traceback still prints in the uvicorn console.
app = FastAPI(title=settings.app_name)
register_exception_handlers(app)

if settings.cors_origins:
    # Bearer tokens travel in a header, not a cookie, so no allow_credentials.
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])

app.include_router(health.router)
app.include_router(auth.router, prefix="/api/v1")

# Every route below needs a valid token. Public routes go in a router without this.
protected = [Depends(get_auth_user)]
app.include_router(users.router, prefix="/api/v1", dependencies=protected)
app.include_router(students.router, prefix="/api/v1", dependencies=protected)

if settings.storage_driver == "local":
    # Serves LocalStorage.url() links. Every file under storage_local_dir becomes public, as Laravel's "public" disk.
    Path(settings.storage_local_dir).mkdir(parents=True, exist_ok=True)
    app.mount(settings.storage_local_url, StaticFiles(directory=settings.storage_local_dir), name="files")
