"""All routes under /api/v1."""
from fastapi import APIRouter

from app.api.v1 import admin, auth, challenges, events, teams, users

api_router = APIRouter(prefix="/api/v1")
for router in (auth.router, users.router, users.notifications, teams.router, teams.invitations, challenges.event_router,
               challenges.router, challenges.files_router, events.router, admin.router, admin.certificates, admin.public):
    api_router.include_router(router)
