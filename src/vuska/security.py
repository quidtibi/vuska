from fastapi import Security, HTTPException, status, Depends
from fastapi.security import APIKeyHeader, HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import Optional
from .database import get_db
from .models.station import Station
from .models.user import User, UserRole
from .config import get_settings
from .auth import decode_access_token

settings = get_settings()
api_key_header = APIKeyHeader(name=settings.api_key_header, auto_error=False)
bearer_scheme = HTTPBearer(auto_error=False)

async def get_current_station(
    api_key: str = Security(api_key_header),
    db: Session = Depends(get_db)
) -> Station:
    """
    Verifica l'API key e restituisce la stazione autenticata.
    Usato per gli endpoint di scrittura.
    """
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key mancante"
        )

    station = db.query(Station).filter(Station.api_key == api_key).first()

    if not station:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key non valida"
        )

    if not station.abilitata:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Stazione disabilitata"
        )

    return station

async def get_optional_station(
    api_key: str = Security(api_key_header),
    db: Session = Depends(get_db)
) -> Station | None:
    """
    Verifica opzionale dell'API key.
    Usato per endpoint di lettura che potrebbero essere pubblici.
    """
    if not api_key:
        return None

    station = db.query(Station).filter(Station.api_key == api_key).first()
    return station if station and station.abilitata else None

# ============================================================================
# JWT Authentication (per utenti)
# ============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
    db: Session = Depends(get_db)
) -> User:
    """
    Verifica il JWT token e restituisce l'utente autenticato.
    Usato per endpoint che richiedono autenticazione utente.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT mancante",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Decodifica token
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT non valido o scaduto",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Estrai username
    username: Optional[str] = payload.get("sub")
    if not username:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT malformato",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Trova utente
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Utente non trovato"
        )

    # Verifica che sia attivo
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Utente disabilitato"
        )

    return user

async def get_optional_user(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Verifica opzionale del JWT token.
    Restituisce l'utente se autenticato, None altrimenti.
    """
    if not credentials:
        return None

    payload = decode_access_token(credentials.credentials)
    if not payload:
        return None

    username: Optional[str] = payload.get("sub")
    if not username:
        return None

    user = db.query(User).filter(User.username == username).first()
    return user if user and user.is_active else None

# ============================================================================
# Permission Checkers
# ============================================================================

async def require_root(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Verifica che l'utente autenticato sia ROOT.
    """
    if current_user.role != UserRole.ROOT.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Richiesti privilegi ROOT"
        )
    return current_user

async def require_editor(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Verifica che l'utente autenticato sia almeno EDITOR.
    (ROOT ha sempre accesso)
    """
    if current_user.role not in [UserRole.ROOT.value, UserRole.EDITOR.value]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Richiesti privilegi EDITOR o superiori"
        )
    return current_user

def check_station_permission(user: User, station_id: int) -> None:
    """
    Verifica che un utente EDITOR abbia accesso a una specifica stazione.
    ROOT ha sempre accesso.

    Raises HTTPException se l'utente non ha accesso.
    """
    # ROOT può accedere a tutto
    if user.role == UserRole.ROOT.value:
        return

    # EDITOR può accedere solo alle sue stazioni
    if user.role == UserRole.EDITOR.value:
        station_ids = [s.id for s in user.stations]
        if station_id not in station_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Non hai accesso alla stazione {station_id}"
            )
    else:
        # Altri ruoli non hanno accesso
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permessi insufficienti"
        )
