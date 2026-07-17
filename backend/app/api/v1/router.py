from fastapi import APIRouter
from app.api.v1.endpoints import auth, workspaces, meetings, billing, employees

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(workspaces.router, prefix="/workspaces", tags=["workspaces"])
api_router.include_router(meetings.router, prefix="/meetings", tags=["meetings"])
api_router.include_router(billing.router, prefix="/billing", tags=["billing"])
api_router.include_router(employees.router, prefix="/employees", tags=["employees"])
