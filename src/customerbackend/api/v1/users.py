from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import random
from ...db.session import get_db
from ...models import User, VerificationCode, VerificationCodeType, RefreshToken, UserRole
from ...schemas import UserCreate, UserLogin, UserResponse, TokenResponse, VerifyEmailRequest, RefreshTokenRequest
from ...core.security import get_password_hash, verify_password, create_access_token, create_refresh_token, verify_token, get_current_user
from ...services.email_service import send_verification_email

router = APIRouter(prefix="/api", tags=["users"])

def generate_verification_code() -> str:
    return str(random.randint(100000, 999999))

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(user_data: UserCreate, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")
    
    # Check if it's the first user
    user_count = db.query(User).count()
    is_first_user = user_count == 0
    
    hashed_password = get_password_hash(user_data.password)
    new_user = User(
        first_name=user_data.first_name,
        last_name=user_data.last_name,
        organization=user_data.organization,
        email=user_data.email,
        hashed_password=hashed_password,
        role=UserRole.ADMIN if is_first_user else UserRole.USER
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    code = generate_verification_code()
    expires_at = datetime.utcnow() + timedelta(minutes=15)
    verification_code = VerificationCode(
        user_id=new_user.id,
        code=code,
        code_type=VerificationCodeType.EMAIL_VERIFICATION,
        expires_at=expires_at
    )
    db.add(verification_code)
    db.commit()
    
    send_verification_email(user_data.email, code)
    
    return new_user

@router.post("/login", response_model=TokenResponse)
def login(credentials: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_verified:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Email not verified")
    
    access_token_data = {
        "user_id": user.id,
        "email": user.email,
        "role": user.role.value,
        "must_reset_password": user.must_reset_password
    }
    access_token = create_access_token(data=access_token_data)
    refresh_token = create_refresh_token(data={"user_id": user.id})
    
    expires_at = datetime.utcnow() + timedelta(days=7)
    new_refresh_token = RefreshToken(
        user_id=user.id,
        token=refresh_token,
        expires_at=expires_at
    )
    db.add(new_refresh_token)
    db.commit()
    
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)

@router.post("/verify-email", status_code=status.HTTP_200_OK)
def verify_email(request: VerifyEmailRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    verification_code = db.query(VerificationCode).filter(
        VerificationCode.user_id == user.id,
        VerificationCode.code == request.code,
        VerificationCode.code_type == VerificationCodeType.EMAIL_VERIFICATION,
        VerificationCode.expires_at > datetime.utcnow()
    ).first()
    
    if not verification_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification code")
    
    user.is_verified = True
    db.delete(verification_code)
    db.commit()
    
    return {"message": "Email verified successfully"}

@router.post("/refresh-token", response_model=TokenResponse)
def refresh_token(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    payload = verify_token(request.refresh_token)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    
    user_id = payload.get("user_id")
    refresh_token_record = db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.token == request.refresh_token,
        RefreshToken.expires_at > datetime.utcnow()
    ).first()
    
    if not refresh_token_record:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")
    
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    access_token_data = {
        "user_id": user.id,
        "email": user.email,
        "role": user.role.value,
        "must_reset_password": user.must_reset_password
    }
    new_access_token = create_access_token(data=access_token_data)
    new_refresh_token = create_refresh_token(data={"user_id": user.id})
    
    db.delete(refresh_token_record)
    expires_at = datetime.utcnow() + timedelta(days=7)
    new_refresh_token_record = RefreshToken(
        user_id=user.id,
        token=new_refresh_token,
        expires_at=expires_at
    )
    db.add(new_refresh_token_record)
    db.commit()
    
    return TokenResponse(access_token=new_access_token, refresh_token=new_refresh_token)

@router.get("/me", response_model=UserResponse)
def get_current_user_info(current_user: User = Depends(get_current_user)):
    return current_user
