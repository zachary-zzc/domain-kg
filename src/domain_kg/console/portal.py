"""Public product pages contain case metadata and never query private KG data."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from domain_kg.console.i18n import language_router
from domain_kg.console.rendering import html
from domain_kg.settings import Settings

PHAGE_ATLAS = "https://phageagent.deepomics.org/phage-kg/atlas/?lang=zh-CN"


def portal_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    router.include_router(language_router(), prefix="/admin")

    def render(request: Request, section: str, title: str) -> HTMLResponse:
        return html(
            "portal.html",
            {
                "title": title,
                "section": section,
                "registration": bool(
                    settings.oidc_client_id and settings.oidc_registration_enabled
                ),
                "ready_for_login": bool(settings.oidc_client_id),
                "has_session": bool(request.cookies.get("domain_kg_session")),
                "phage_atlas": PHAGE_ATLAS,
                "phage_connected": bool(settings.oidc_client_id and settings.phage_demo_kg_id),
            },
        )

    @router.get("/", include_in_schema=False)
    async def home(request: Request) -> HTMLResponse:
        return render(request, "home", "Domain KG")

    @router.get("/knowledge-bases", include_in_schema=False)
    async def catalog(request: Request) -> HTMLResponse:
        return render(request, "catalog", "Knowledge base directory")

    @router.get("/knowledge-bases/phage", include_in_schema=False)
    async def phage(request: Request) -> HTMLResponse:
        return render(request, "phage", "Phage knowledge base")

    @router.get("/guide", include_in_schema=False)
    async def guide(request: Request) -> HTMLResponse:
        return render(request, "guide", "User guide")

    if not settings.oidc_client_id:
        @router.get("/admin", include_in_schema=False)
        async def unavailable_workspace(request: Request) -> HTMLResponse:
            return render(request, "setup", "Workspace")

    return router
