from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import random
from ...db.session import get_db
from ...models import User, VerificationCode, VerificationCodeType
from ...schemas import ForgotPasswordRequest, ResetPasswordRequest
from ...core.security import get_password_hash
from ...services.email_service import send_reset_email

router = APIRouter(prefix="/api", tags=["forgot-password"])

def generate_verification_code() -> str:
    return str(random.randint(100000, 999999))

@router.post("/forgot-password", status_code=status.HTTP_200_OK)
def forgot_password(request: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        return {"message": "If the email exists, a reset code has been sent"}
    
    code = generate_verification_code()
    expires_at = datetime.utcnow() + timedelta(minutes=15)
    verification_code = VerificationCode(
        user_id=user.id,
        code=code,
        code_type=VerificationCodeType.PASSWORD_RESET,
        expires_at=expires_at
    )
    db.add(verification_code)
    db.commit()
    
    send_reset_email(user.email, code)
    
    return {"message": "If the email exists, a reset code has been sent"}

@router.post("/reset-password", status_code=status.HTTP_200_OK)
def reset_password(request: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    verification_code = db.query(VerificationCode).filter(
        VerificationCode.user_id == user.id,
        VerificationCode.code == request.code,
        VerificationCode.code_type == VerificationCodeType.PASSWORD_RESET,
        VerificationCode.expires_at > datetime.utcnow()
    ).first()
    
    if not verification_code:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset code")
    
    user.hashed_password = get_password_hash(request.new_password)
    db.delete(verification_code)
    db.commit()
    
    return {"message": "Password reset successfully"}
