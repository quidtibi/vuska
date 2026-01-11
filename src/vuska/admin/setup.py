"""
Setup e configurazione di SQLAdmin.
"""
from sqladmin import Admin
from starlette.middleware.sessions import SessionMiddleware
from ..database import engine
from ..config import get_settings
from .auth import AdminAuth
from .views import UserAdmin, StationAdmin, MeasureTypeAdmin, AutoFetchConfigAdmin, ChangeLogAdmin


def create_admin(app):
    """
    Crea e configura l'istanza di SQLAdmin.

    Args:
        app: FastAPI application instance

    Returns:
        Admin: SQLAdmin instance configurata
    """
    settings = get_settings()

    # Aggiungi SessionMiddleware per gestire le sessioni (necessario per auth)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        session_cookie="admin_session",
        max_age=86400,  # 24 ore
        same_site="lax",
        https_only=False  # In produzione mettere True se usi HTTPS
    )

    # Crea SQLAdmin instance
    admin = Admin(
        app,
        engine,
        title="Vuska Admin",
        authentication_backend=AdminAuth(secret_key=settings.secret_key),
        logo_url=None  # Puoi aggiungere un logo
    )

    # Registra i ModelView
    admin.add_view(StationAdmin)
    admin.add_view(MeasureTypeAdmin)
    admin.add_view(AutoFetchConfigAdmin)
    admin.add_view(ChangeLogAdmin)
    admin.add_view(UserAdmin)

    return admin
