from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from .config import get_settings

settings = get_settings()

# Password hashing context
# Usa pbkdf2_sha256 come default per evitare il limite dei 72 byte di bcrypt,
# mantenendo bcrypt_sha256/bcrypt per eventuali hash legacy.
pwd_context = CryptContext(
    schemes=["pbkdf2_sha256", "bcrypt_sha256", "bcrypt"],
    deprecated=["bcrypt_sha256", "bcrypt"],
    pbkdf2_sha256__default_rounds=200000,
)

# JWT settings
SECRET_KEY = getattr(settings, 'secret_key', "your-secret-key-here-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 ore

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica una password contro il suo hash"""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    print(f"Hashing password: {password}")
    """Crea un hash della password"""
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Crea un JWT access token.

    Args:
        data: Dati da includere nel token (es. {"sub": username, "role": role})
        expires_delta: Durata custom del token (default: 24 ore)

    Returns:
        Token JWT firmato
    """
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def decode_access_token(token: str) -> Optional[dict]:
    """
    Decodifica e verifica un JWT token.

    Args:
        token: Token JWT da decodificare

    Returns:
        Payload del token se valido, None altrimenti
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None
