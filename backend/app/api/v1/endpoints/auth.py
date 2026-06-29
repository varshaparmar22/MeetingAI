from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Response, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api import deps
from app.core.config import settings
from app.api.v1.schemas.auth import (
    UserCreate, UserResponse, UserLogin, LoginSuccessResponse,
    TokenRefreshResponse, MessageResponse, Token, UserUpdate, PasswordChange
)
from app.infrastructure.models import User
from app.services.auth_service import auth_service
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.core.exceptions import UserAlreadyExistsException
from app.core.limiter import limiter

router = APIRouter()

@router.post("/register", response_model=LoginSuccessResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def register(request: Request, response: Response, user_in: UserCreate, db: Session = Depends(deps.get_db)):
    user = auth_service.register_user(db, user_in=user_in)

    # Auto-login the new user: issue tokens + set refresh cookie (mirrors /login).
    access_token = create_access_token(subject=user.id)
    refresh_token = create_refresh_token(subject=user.id)
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.IS_PRODUCTION,
        samesite="lax",
        path="/api/v1/auth",
        max_age=604800,  # 7 days
    )

    return LoginSuccessResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )

@router.post("/login", response_model=LoginSuccessResponse)
@limiter.limit("10/minute")
def login(
    request: Request,
    response: Response,
    credentials: UserLogin,
    db: Session = Depends(deps.get_db)
):
    user = auth_service.authenticate_user(
        db, email=credentials.email, password=credentials.password
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect email or password"
        )
    
    access_token = create_access_token(subject=user.id)
    refresh_token = create_refresh_token(subject=user.id)
    
    # Set HttpOnly Cookie for Refresh Token
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.IS_PRODUCTION,  # In production must be HTTPS; browsers allow secure cookies on localhost
        samesite="lax",
        path="/api/v1/auth",  # Scoped to auth endpoints for security
        max_age=604800  # 7 days
    )
    
    return LoginSuccessResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )

@router.post("/login-oauth2", response_model=Token)
def login_oauth2(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(deps.get_db)
):
    """
    OAuth2 compatible token login, for Swagger UI validation support.
    """
    user = auth_service.authenticate_user(
        db, email=form_data.username, password=form_data.password
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Incorrect email or password"
        )
    
    access_token = create_access_token(subject=user.id)
    return Token(access_token=access_token, token_type="bearer")

@router.post("/refresh", response_model=TokenRefreshResponse)
def refresh_token(request: Request, response: Response):
    refresh_token = request.cookies.get("refresh_token")
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing"
        )
    
    payload = decode_token(refresh_token)
    token_type = payload.get("type")
    user_id = payload.get("sub")
    
    if token_type != "refresh" or user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )
        
    # Generate new access token
    new_access_token = create_access_token(subject=user_id)
    
    # Optionally rotate refresh token
    new_refresh_token = create_refresh_token(subject=user_id)
    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=settings.IS_PRODUCTION,
        samesite="lax",
        path="/api/v1/auth",
        max_age=604800
    )
    
    return TokenRefreshResponse(access_token=new_access_token, token_type="bearer")

@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: UserResponse = Depends(deps.get_current_user)):
    return current_user

@router.put("/me", response_model=UserResponse)
def update_current_user(
    user_in: UserUpdate,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    return auth_service.update_profile(db, user=current_user, user_in=user_in)

@router.post("/change-password", response_model=MessageResponse)
@limiter.limit("5/minute")
def change_password(
    request: Request,
    body: PasswordChange,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    auth_service.change_password(
        db,
        user=current_user,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return MessageResponse(message="Password updated successfully")

@router.post("/logout", response_model=MessageResponse)
def logout(response: Response):
    response.set_cookie(
        key="refresh_token",
        value="",
        httponly=True,
        secure=settings.IS_PRODUCTION,
        samesite="lax",
        path="/api/v1/auth",
        max_age=0  # Expire immediately
    )
    return MessageResponse(message="Successfully logged out")
