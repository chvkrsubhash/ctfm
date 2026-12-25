"""Starts the API."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import api_router
from app.api.v1.auth import DEMO_PASSWORDS, end_sessions
from app.core.raw import Raw
from app.core.config import is_set, settings
from app.core.database import close_db, init_db
from app.core.security import hash_password, verify_password
from app.models import User

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("ctf")


async def make_first_admin() -> None:
    """SUPERADMIN_EMAIL and SUPERADMIN_PASSWORD make the first administrator, or replace a demo password."""
    email, password = settings.SUPERADMIN_EMAIL, settings.SUPERADMIN_PASSWORD
    if not is_set(password) or not is_set(email) or email == "admin@example.com":
        return
    username = settings.SUPERADMIN_USERNAME.lower()
    user = await User.find_one({"$or": [{"email": email.lower()}, {"username": username}]})
    if user is None:
        await User(email=email.lower(), username=username, hashed_password=await hash_password(password),
                   is_verified=True, roles=["participant", "super_admin"]).insert()
        logger.info("Made the first administrator: %s", username)
    elif user.has_role("super_admin") and username in DEMO_PASSWORDS \
            and await verify_password(DEMO_PASSWORDS[username], user.hashed_password):
        await Raw(User).update(
            {"_id": user.id}, {"$set": {"hashed_password": await hash_password(password)}})
        await end_sessions(user.id)
        logger.info("Replaced the demo password of %s", username)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.check()
    await init_db()
    await make_first_admin()
    if not settings.email_enabled:
        logger.warning("RESEND_API_KEY is not set, so the site cannot send email")
    logger.info("Ready. Files are kept in: %s", settings.storage)
    yield
    await close_db()


app = FastAPI(title="CTF Platform API", version=settings.APP_VERSION, lifespan=lifespan,
              docs_url="/api/docs" if settings.DEBUG else None, redoc_url=None,
              openapi_url="/api/openapi.json" if settings.DEBUG else None)

if settings.cors_origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
                       expose_headers=["X-2FA-Required"])


@app.middleware("http")
async def headers(request: Request, call_next):
    size = request.headers.get("content-length", "0")
    most = (settings.MAX_UPLOAD_MB + 1) * 1024 * 1024 if request.url.path.endswith("/files") else 256 * 1024
    if not size.isdigit() or int(size) > most:
        return JSONResponse({"detail": "That is too large"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, error: RequestValidationError):
    """One readable sentence, plus which field it is about."""
    problems = [{"field": str(e["loc"][-1]) if e.get("loc") else "", "message": e["msg"].removeprefix("Value error, ")}
                for e in error.errors()]
    first = problems[0] if problems else {"field": "", "message": "Something in the form is not right"}
    named = first["field"] and first["field"] != "body" and not first["message"].startswith(("Use ", "The ", "Start ", "Registration "))
    text = f"{first['field'].replace('_', ' ').capitalize()}: {first['message'][:1].lower()}{first['message'][1:]}" if named else first["message"]
    return JSONResponse({"detail": text, "problems": problems}, 422)


@app.exception_handler(Exception)
async def unexpected(request: Request, error: Exception):
    logger.exception("Unexpected problem at %s %s", request.method, request.url.path, exc_info=error)
    return JSONResponse({"detail": "Something went wrong on our side. Try again"}, 500)


app.include_router(api_router)


@app.get("/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}
