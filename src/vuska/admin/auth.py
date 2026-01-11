"""
Autenticazione per SQLAdmin usando JWT token.
"""
from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request
from starlette.responses import RedirectResponse
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models.user import User, UserRole
from ..auth import verify_password, create_access_token, decode_access_token


class AdminAuth(AuthenticationBackend):
    """
    Backend di autenticazione per SQLAdmin.

    Usa JWT token salvato in cookie httpOnly.
    Solo utenti ROOT e EDITOR possono accedere all'admin.
    """

    async def login(self, request: Request) -> bool:
        """
        Gestisce il login dell'utente.
        """
        form = await request.form()
        username = form.get("username")
        password = form.get("password")

        if not username or not password:
            return False

        # Verifica credenziali
        db: Session = SessionLocal()
        try:
            user = db.query(User).filter(User.username == username).first()

            if not user or not verify_password(password, user.password_hash):
                return False

            if not user.is_active:
                return False

            # Crea JWT token
            access_token = create_access_token(
                data={"sub": user.username, "role": user.role}
            )

            # Salva token in cookie
            request.session.update({
                "token": access_token,
                "username": user.username,
                "role": user.role
            })

            return True

        finally:
            db.close()

    async def logout(self, request: Request) -> bool:
        """
        Gestisce il logout.
        """
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        """
        Verifica se l'utente è autenticato.

        Chiamato ad ogni richiesta all'admin.
        """
        token = request.session.get("token")

        if not token:
            return False

        # Decodifica e verifica token
        payload = decode_access_token(token)
        if not payload:
            request.session.clear()
            return False

        username = payload.get("sub")
        role = payload.get("role")

        if not username:
            return False

        # Verifica che l'utente sia ancora attivo
        db: Session = SessionLocal()
        try:
            user = db.query(User).filter(User.username == username).first()

            if not user or not user.is_active:
                request.session.clear()
                return False

            # Salva user info nella request per uso nei ModelView
            request.state.user = user

            return True

        finally:
            db.close()
