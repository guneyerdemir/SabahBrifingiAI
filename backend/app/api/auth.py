"""
SabahBrifingiAI — Kimlik Doğrulama Uç Noktaları (/api/auth)
"""

from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.models.base import get_db
from backend.app.models.retail import RetailUser, RetailTenant
from backend.app.core.auth import (
    verify_password,
    create_access_token,
    get_current_user,
    AuthenticatedUser
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str
    password: str
    tenant_code: Optional[str] = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    tenant_id: str
    tenant_name: str
    username: str
    full_name: str
    role: str
    branch_id: Optional[str] = None


@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Kullanıcı adı ve parola ile güvenli oturum açar ve JWT token üretir."""
    query = db.query(RetailUser).join(RetailTenant)

    if request.tenant_code:
        query = query.filter(RetailTenant.code == request.tenant_code)
        user = query.filter(RetailUser.username == request.username).first()
    else:
        matched_users = query.filter(RetailUser.username == request.username).limit(2).all()
        if len(matched_users) > 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Bu kullanıcı adı birden fazla işletmede kayıtlı. Lütfen şirket kodunu (tenant_code) belirtiniz."
            )
        user = matched_users[0] if matched_users else None

    if not user or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı adı, parola veya şirket kodu hatalı.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu kullanıcı hesabı askıya alınmıştır."
        )

    tenant = user.tenant
    token = create_access_token(
        user_id=user.id,
        tenant_id=user.tenant_id,
        username=user.username,
        role=user.role
    )

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.id,
        tenant_id=user.tenant_id,
        tenant_name=tenant.name if tenant else "SabahBrifingi İşletmesi",
        username=user.username,
        full_name=user.full_name,
        role=user.role,
        branch_id=user.branch_id
    )


@router.get("/me", response_model=AuthenticatedUser)
def get_me(current_user: AuthenticatedUser = Depends(get_current_user)):
    """Mevcut aktif oturum sahibinin bilgilerini döner."""
    return current_user

