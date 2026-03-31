# models.py
import uuid
from datetime import datetime
from sqlalchemy import Boolean, Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from database import Base
from config import API_KEY_EXPIRE_DAYS

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    api_keys = relationship("APIKey", back_populates="owner")

class APIKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    key_hash = Column(String, unique=True, index=True, nullable=False) # Store hash, not plain key
    description = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, default=lambda: datetime.utcnow() + timedelta(days=API_KEY_EXPIRE_DAYS))
    
    user_id = Column(Integer, ForeignKey("users.id"))
    owner = relationship("User", back_populates="api_keys")

    def is_expired(self):
        return self.expires_at < datetime.utcnow()
# crud.py
import uuid
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from passlib.context import CryptContext

import models, schemas
from config import API_KEY_EXPIRE_DAYS

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_password_hash(password: str):
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str):
    return pwd_context.verify(plain_password, hashed_password)

# --- User CRUD ---
def get_user_by_username(db: Session, username: str):
    return db.query(models.User).filter(models.User.username == username).first()

def get_user_by_id(db: Session, user_id: int):
    return db.query(models.User).filter(models.User.id == user_id).first()

def create_user(db: Session, user: schemas.UserCreate):
    hashed_password = get_password_hash(user.password)
    db_user = models.User(username=user.username, hashed_password=hashed_password)
    db.session.add(db_user)
    db.session.commit()
    db.session.refresh(db_user)
    return db_user

# --- API Key CRUD ---
def get_api_key_by_hash(db: Session, key_hash: str):
    return db.query(models.APIKey).filter(models.APIKey.key_hash == key_hash).first()

def create_api_key(db: Session, user_id: int, description: str = None):
    # Generate a unique API key (UUID4 for randomness)
    plain_key = str(uuid.uuid4())
    hashed_key = get_password_hash(plain_key)
    
    expires_at = datetime.utcnow() + timedelta(days=API_KEY_EXPIRE_DAYS)

    db_api_key = models.APIKey(
        user_id=user_id,
        key_hash=hashed_key,
        description=description,
        expires_at=expires_at
    )
    db.session.add(db_api_key)
    db.session.commit()
    db.session.refresh(db_api_key)
    
    # Return the plain key along with other details for the user to store
    return {"db_api_key": db_api_key, "plain_key": plain_key}

def get_user_api_keys(db: Session, user_id: int):
    return db.query(models.APIKey).filter(models.APIKey.user_id == user_id).all()

def deactivate_api_key(db: Session, api_key_id: int, user_id: int):
    db_api_key = db.query(models.APIKey).filter(models.APIKey.id == api_key_id, models.APIKey.user_id == user_id).first()
    if db_api_key:
        db_api_key.is_active = False
        db.session.commit()
        db.session.refresh(db_api_key)
    return db_api_key
# auth.py
from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status, Security
from fastapi.security import OAuth2PasswordBearer, APIKeyHeader
from sqlalchemy.orm import Session

import models, schemas, crud
from database import get_db
from config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES

# --- JWT Authentication ---
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
        token_data = schemas.TokenData(username=username)
    except JWTError:
        raise credentials_exception
    user = crud.get_user_by_username(db, username=token_data.username)
    if user is None:
        raise credentials_exception
    return user

async def get_current_active_user(current_user: models.User = Depends(get_current_user)):
    if not current_user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user")
    return current_user

# --- API Key Authentication ---
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False) # auto_error=False to allow combining with other auth

async def get_api_key_user(api_key: Optional[str] = Security(api_key_header), db: Session = Depends(get_db)):
    if api_key is None:
        return None # No API key provided

    db_api_key = None
    # Iterate through all API keys and verify hash
    # In a real-world scenario with many keys, you might want to optimize this
    # by storing a prefix of the hash for quick lookup or using a more advanced key management system.
    all_api_keys = db.query(models.APIKey).filter(models.APIKey.is_active == True).all()
    for stored_key in all_api_keys:
        if crud.verify_password(api_key, stored_key.key_hash):
            db_api_key = stored_key
            break
    
    if db_api_key is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid API Key")
    
    if not db_api_key.is_active or db_api_key.is_expired():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API Key is inactive or expired")
    
    user = crud.get_user_by_id(db, user_id=db_api_key.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Associated user is inactive or not found")
    
    return user

# --- Combined Authentication Dependency ---
async def get_current_active_user_or_api_key_user(
    current_user: Optional[models.User] = Depends(get_current_user), # Optional JWT user
    api_key_user: Optional[models.User] = Depends(get_api_key_user), # Optional API key user
):
    if current_user:
        return current_user
    if api_key_user:
        return api_key_user
    
    # If neither JWT nor API key provided/valid
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated via JWT or API Key",
        headers={"WWW-Authenticate": "Bearer"},
    )
# main.py
from datetime import timedelta
from typing import List, Optional

from fastapi import FastAPI, Depends, HTTPException, status, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

import models, schemas, crud, auth
from database import engine, get_db
from config import ACCESS_TOKEN_EXPIRE_MINUTES

app = FastAPI(
    title="FastAPI Auth Service",
    description="Service for user registration, login, and API key management.",
    version="1.0.0"
)

# --- Database Initialization ---
@app.on_event("startup")
def on_startup():
    models.Base.metadata.create_all(bind=engine)
    print("Database tables created/checked.")

# --- User Endpoints ---
@app.post("/register", response_model=schemas.UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = crud.get_user_by_username(db, username=user.username)
    if db_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already registered")
    return crud.create_user(db=db, user=user)

@app.post("/token", response_model=schemas.Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = crud.get_user_by_username(db, username=form_data.username)
    if not user or not crud.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = auth.create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/users/me", response_model=schemas.UserResponse)
async def read_users_me(current_user: models.User = Depends(auth.get_current_active_user)):
    return current_user

# --- API Key Endpoints ---
@app.post("/api-keys", response_model=schemas.APIKeyResponse, status_code=status.HTTP_201_CREATED)
async def generate_api_key(
    api_key_create: schemas.APIKeyCreate = schemas.APIKeyCreate(), # Optional description
    current_user: models.User = Depends(auth.get_current_active_user),
    db: Session = Depends(get_db)
):
    result = crud.create_api_key(db=db, user_id=current_user.id, description=api_key_create.description)
    db_api_key = result["db_api_key"]
    plain_key = result["plain_key"]

    # Return the plain key ONCE to the user
    return schemas.APIKeyResponse(
        id=db_api_key.id,
        key=plain_key,
        description=db_api_key.description,
        is_active=db_api_key.is_active,
        created_at=db_api_key.created_at,
        expires_at=db_api_key.expires_at
    )

@app.get("/api-keys", response_model=List[schemas.APIKeyDisplay])
async def list_api_keys(
    current_user: models.User = Depends(auth.get_current_active_user),
    db: Session = Depends(get_db)
):
    keys = crud.get_user_api_keys(db, user_id=current_user.id)
    return keys

@app.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    key_id: int,
    current_user: models.User = Depends(auth.get_current_active_user),
    db: Session = Depends(get_db)
):
    db_api_key = crud.deactivate_api_key(db, api_key_id=key_id, user_id=current_user.id)
    if not db_api_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API Key not found or does not belong to user")
    return Response(status_code=status.HTTP_204_NO_CONTENT)

# --- Protected Endpoint Example ---
@app.get("/protected-data")
async def get_protected_data(
    current_user: models.User = Depends(auth.get_current_active_user_or_api_key_user)
):
    """
    This endpoint is protected and can be accessed using either:
    1. A valid JWT in the Authorization: Bearer header.
    2. A valid API Key in the X-API-Key header.
    """
    return {
        "message": f"Welcome, {current_user.username}! This is sensitive data.",
        "user_id": current_user.id,
        "accessed_at": datetime.utcnow()
    }

# --- Root Endpoint ---
@app.get("/")
async def root():
    return {"message": "Welcome to the FastAPI Auth Service! Check /docs for API documentation."}