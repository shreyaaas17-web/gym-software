from datetime import timedelta
import jwt
from app.core.config import settings
from app.core.time import utc_now

ALGORITHM = "HS256"

def create_access_token(subject: str):
    payload = {
        "sub": subject,
        "exp": utc_now() + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=ALGORITHM)

def decode_token(token: str):
    return jwt.decode(
        token,
        settings.JWT_SECRET,
        algorithms=[ALGORITHM]
    )
