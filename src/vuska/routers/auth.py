from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, UserRole, Station
from ..schemas.auth import Token, UserLogin, UserCreate, UserResponse, UserUpdate, UserWithStations, ChangePassword
from ..auth import verify_password, get_password_hash, create_access_token
from ..security import get_current_user, require_root
from typing import List

router = APIRouter(prefix="/auth", tags=["authentication"])

@router.post("/login", response_model=Token)
async def login(
    credentials: UserLogin,
    db: Session = Depends(get_db)
):
    """
    Login con username e password.
    Ritorna un JWT token valido per 24 ore.
    """
    # Trova utente
    user = db.query(User).filter(User.username == credentials.username).first()

    # Verifica credenziali
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username o password non validi",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verifica che l'utente sia attivo
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Utente disabilitato"
        )

    # Crea token JWT
    access_token = create_access_token(
        data={"sub": user.username, "role": user.role}
    )

    return {"access_token": access_token, "token_type": "bearer"}

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Crea un nuovo utente (solo ROOT).

    - ROOT: può fare tutto, nessuna stazione assegnata
    - EDITOR: può modificare solo le stazioni assegnate
    """
    # Verifica se username già esiste
    existing_user = db.query(User).filter(User.username == user_data.username).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username già in uso"
        )

    # Crea nuovo utente
    new_user = User(
        username=user_data.username,
        password_hash=get_password_hash(user_data.password),
        role=user_data.role.value,
        is_active=True
    )

    # Se EDITOR, assegna le stazioni
    if user_data.role == UserRole.EDITOR and user_data.station_ids:
        stations = db.query(Station).filter(Station.id.in_(user_data.station_ids)).all()
        if len(stations) != len(user_data.station_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Una o più stazioni non trovate"
            )
        new_user.stations = stations

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return UserResponse(
        id=new_user.id,
        username=new_user.username,
        role=new_user.role,
        is_active=new_user.is_active,
        created_at=new_user.created_at,
        updated_at=new_user.updated_at,
        station_ids=[s.id for s in new_user.stations]
    )

@router.get("/me", response_model=UserWithStations)
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Ottieni informazioni sull'utente corrente.
    """
    # Ricarica l'utente con le stazioni
    user = db.query(User).filter(User.id == current_user.id).first()

    stations_data = [
        {
            "id": station.id,
            "name": getattr(station, "name", None) or getattr(station, "nome", None),
            "enabled": getattr(station, "enabled", None) if hasattr(station, "enabled") else getattr(station, "abilitata", None)
        }
        for station in user.stations
    ]

    return UserWithStations(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        station_ids=[s.id for s in user.stations],
        stations=stations_data
    )

@router.post("/change-password")
async def change_password(
    password_data: ChangePassword,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Cambia la password dell'utente corrente.

    Richiede autenticazione. L'utente deve fornire la password corrente
    e la nuova password.
    """
    # Verifica password corrente
    if not verify_password(password_data.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password corrente non valida"
        )

    # Aggiorna password
    current_user.password_hash = get_password_hash(password_data.new_password)
    db.commit()

    return {"message": "Password aggiornata con successo"}

@router.get("/users", response_model=List[UserResponse])
async def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Lista tutti gli utenti (solo ROOT).
    """
    users = db.query(User).all()

    return [
        UserResponse(
            id=user.id,
            username=user.username,
            role=user.role,
            is_active=user.is_active,
            created_at=user.created_at,
            updated_at=user.updated_at,
            station_ids=[s.id for s in user.stations]
        )
        for user in users
    ]

@router.get("/users/{user_id}", response_model=UserWithStations)
async def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Ottieni dettagli di un utente specifico (solo ROOT).
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Utente non trovato"
        )

    stations_data = [
        {
            "id": station.id,
            "name": getattr(station, "name", None) or getattr(station, "nome", None),
            "enabled": getattr(station, "enabled", None) if hasattr(station, "enabled") else getattr(station, "abilitata", None)
        }
        for station in user.stations
    ]

    return UserWithStations(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        station_ids=[s.id for s in user.stations],
        stations=stations_data
    )

@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Aggiorna un utente (solo ROOT).
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Utente non trovato"
        )

    # Aggiorna password se fornita
    if user_data.password:
        user.password_hash = get_password_hash(user_data.password)

    # Aggiorna role se fornito
    if user_data.role:
        user.role = user_data.role.value

    # Aggiorna is_active se fornito
    if user_data.is_active is not None:
        user.is_active = user_data.is_active

    # Aggiorna stazioni se fornite
    if user_data.station_ids is not None:
        stations = db.query(Station).filter(Station.id.in_(user_data.station_ids)).all()
        if len(stations) != len(user_data.station_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Una o più stazioni non trovate"
            )
        user.stations = stations

    db.commit()
    db.refresh(user)

    return UserResponse(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        station_ids=[s.id for s in user.stations]
    )

@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_root)
):
    """
    Elimina un utente (solo ROOT).
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Utente non trovato"
        )

    # Non permettere di eliminare se stesso
    if user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Non puoi eliminare il tuo stesso account"
        )

    db.delete(user)
    db.commit()

    return None
