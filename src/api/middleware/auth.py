"""
JWT Authentication Middleware
Token-based authentication for protected endpoints
"""

from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from jose import JWTError, jwt
from datetime import datetime, timedelta
from typing import Optional

from config.config import get_config_instance
from src.utilities.logging_setup import get_logger

logger = get_logger(__name__)


class JWTAuthMiddleware(BaseHTTPMiddleware):
    """
    JWT authentication middleware
    Validates JWT tokens for protected routes
    """

    def __init__(self, app, config=None):
        super().__init__(app)
        self.config = config or get_config_instance()
        self.public_paths = [
            '/api/health',
            '/api/docs',
            '/api/redoc',
            '/api/openapi.json',
            '/'
        ]

    async def dispatch(self, request: Request, call_next):
        """Process request and validate JWT token"""

        # Skip authentication for public paths
        if any(request.url.path.startswith(path) for path in self.public_paths):
            return await call_next(request)

        # Get token from header
        auth_header = request.headers.get('Authorization')

        if not auth_header or not auth_header.startswith('Bearer '):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing or invalid authorization header",
                headers={"WWW-Authenticate": "Bearer"}
            )

        token = auth_header.split(' ')[1]

        try:
            # Decode and validate token
            payload = jwt.decode(
                token,
                self.config.security.jwt_secret_key,
                algorithms=[self.config.security.jwt_algorithm]
            )

            # Add user info to request state
            request.state.user = payload

        except JWTError as e:
            logger.warning(f"JWT validation failed: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
                headers={"WWW-Authenticate": "Bearer"}
            )

        return await call_next(request)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token

    Args:
        data: Data to encode in token
        expires_delta: Token expiration time

    Returns:
        Encoded JWT token
    """
    config = get_config_instance()
    to_encode = data.copy()

    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=config.security.jwt_access_token_expire_minutes)

    to_encode.update({"exp": expire})

    encoded_jwt = jwt.encode(
        to_encode,
        config.security.jwt_secret_key,
        algorithm=config.security.jwt_algorithm
    )

    return encoded_jwt


def verify_token(token: str) -> dict:
    """
    Verify and decode JWT token

    Args:
        token: JWT token string

    Returns:
        Decoded token payload

    Raises:
        JWTError: If token is invalid
    """
    config = get_config_instance()

    payload = jwt.decode(
        token,
        config.security.jwt_secret_key,
        algorithms=[config.security.jwt_algorithm]
    )

    return payload

