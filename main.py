import os
import hashlib
import hmac
import ipaddress
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Literal
import jwt
from fastapi import FastAPI, Depends, HTTPException, Header, Cookie, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool, field_validator
from pwdlib import PasswordHash
from sqlalchemy import create_engine, String, Integer, BigInteger, ForeignKey, Boolean, DateTime, Float, UniqueConstraint, CheckConstraint, select, update, delete, text, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./firasah.db')
SECRET = os.getenv('SECRET_KEY', '')
engine = create_engine(DATABASE_URL, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {})
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password: Mapped[str] = mapped_column(String(255))
class Child(Base):
    __tablename__ = 'children'
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    name: Mapped[str] = mapped_column(String(80))
    age: Mapped[int] = mapped_column(Integer)
    screen_time: Mapped[bool] = mapped_column(Boolean, default=False)
    apps: Mapped[bool] = mapped_column(Boolean, default=False)
    websites: Mapped[bool] = mapped_column(Boolean, default=False)
    sessions: Mapped[bool] = mapped_column(Boolean, default=False)
class Activity(Base):
    __tablename__ = 'activities'
    id: Mapped[int] = mapped_column(primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey('children.id', ondelete='CASCADE'), index=True)
    category: Mapped[str] = mapped_column(String(20))
    minutes: Mapped[float] = mapped_column(Float)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(20))

class CloudUser(Base):
    __tablename__ = 'cloud_users'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(10))

class CloudSession(Base):
    __tablename__ = 'cloud_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    refresh_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[int] = mapped_column(BigInteger)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

class FamilyChildProfile(Base):
    """Fictional unpaired profile; never proof of guardianship or consent."""
    __tablename__ = 'family_child_profiles'
    __table_args__ = (CheckConstraint('age BETWEEN 1 AND 17', name='ck_family_profile_age'),
                      CheckConstraint('importance BETWEEN 0 AND 100', name='ck_family_profile_importance'))
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parent_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    name: Mapped[str] = mapped_column(String(80))
    age: Mapped[int] = mapped_column(Integer)
    importance: Mapped[int] = mapped_column(Integer, default=50)
    created_at: Mapped[int] = mapped_column(BigInteger)

class FamilySetupAuthorization(Base):
    __tablename__ = 'family_setup_authorizations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parent_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[int] = mapped_column(BigInteger)
    used: Mapped[bool] = mapped_column(Boolean, default=False)

class FamilyDeviceSession(Base):
    __tablename__ = 'family_device_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_id: Mapped[str] = mapped_column(ForeignKey('family_child_profiles.id', ondelete='CASCADE'), index=True)
    credential_hash: Mapped[str] = mapped_column(String(64))
    device_name: Mapped[str] = mapped_column(String(80))
    expires_at: Mapped[int] = mapped_column(BigInteger)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

class SyntheticInvitation(Base):
    __tablename__ = 'synthetic_invitations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parent_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    child_id: Mapped[str | None] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20))

class SyntheticRelationship(Base):
    __tablename__ = 'synthetic_relationships'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    invitation_id: Mapped[str] = mapped_column(ForeignKey('synthetic_invitations.id', ondelete='CASCADE'), unique=True)
    parent_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    child_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

class SyntheticDevice(Base):
    __tablename__ = 'synthetic_devices'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    relationship_id: Mapped[str] = mapped_column(ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), index=True)
    credential_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[int] = mapped_column(BigInteger)
    daily_usage: Mapped[bool] = mapped_column(Boolean, default=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class SyntheticBatch(Base):
    __tablename__ = 'synthetic_batches'
    __table_args__ = (UniqueConstraint('device_id', 'batch_id', name='uq_synthetic_device_batch'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('synthetic_devices.id', ondelete='CASCADE'), index=True)
    batch_id: Mapped[str] = mapped_column(String(64))
    day: Mapped[str] = mapped_column(String(10))
    minutes: Mapped[int] = mapped_column(Integer)
    received_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

class SyntheticDeletedBatch(Base):
    __tablename__ = 'synthetic_deleted_batches'
    __table_args__ = (UniqueConstraint('device_id', 'batch_id', name='uq_synthetic_deleted_device_batch'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey('synthetic_devices.id', ondelete='CASCADE'), index=True)
    batch_id: Mapped[str] = mapped_column(String(64))

class GuardianAuthorization(Base):
    """Verification request only; pairing never grants verified status."""
    __tablename__ = 'guardian_authorizations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    relationship_id: Mapped[str] = mapped_column(ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default='pending')
    requested_at: Mapped[int] = mapped_column(BigInteger)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[int] = mapped_column(BigInteger)

class MonitoringConsent(Base):
    __tablename__ = 'monitoring_consents'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[str] = mapped_column(ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), index=True)
    policy_version: Mapped[str] = mapped_column(String(32))
    event: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'))
    occurred_at: Mapped[int] = mapped_column(BigInteger)

class PrivacyAuditEvent(Base):
    __tablename__ = 'privacy_audit_events'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    relationship_id: Mapped[str] = mapped_column(ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), index=True)
    event: Mapped[str] = mapped_column(String(32))
    occurred_at: Mapped[int] = mapped_column(BigInteger)

class ApiRateLimit(Base):
    __tablename__ = 'api_rate_limits'
    bucket_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[int] = mapped_column(BigInteger, index=True)

class NotificationDevice(Base):
    __tablename__ = 'notification_devices'
    session_id: Mapped[str] = mapped_column(ForeignKey('cloud_sessions.id', ondelete='CASCADE'), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    encrypted_token: Mapped[str] = mapped_column(String(2048))

class NotificationPreference(Base):
    __tablename__ = 'notification_preferences'
    user_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)

class SyntheticNotification(Base):
    __tablename__ = 'synthetic_notifications'
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    parent_id: Mapped[str] = mapped_column(ForeignKey('cloud_users.id', ondelete='CASCADE'), index=True)
    relationship_id: Mapped[str] = mapped_column(ForeignKey('synthetic_relationships.id', ondelete='CASCADE'), index=True)
    created_at: Mapped[int] = mapped_column(BigInteger)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)

def validate_runtime_configuration():
    if os.getenv('FIRASAH_ENV') == 'production':
        if not DATABASE_URL.startswith(('postgresql://', 'postgresql+psycopg://')):
            raise RuntimeError('PostgreSQL is required in production')
        if len(SECRET) < 32:
            raise RuntimeError('A strong SECRET_KEY is required in production')
        if os.getenv('FIRASAH_CLOUD_MODE') == 'synthetic':
            raise RuntimeError('Synthetic cloud mode is not allowed in production')

@asynccontextmanager
async def lifespan(_app):
    validate_runtime_configuration()
    yield

app = FastAPI(title='Firasah API', lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv('FRONTEND_ORIGIN','http://localhost:3000').split(','), allow_methods=['GET','POST','PATCH','DELETE'], allow_headers=['Authorization','Content-Type'], allow_credentials=True)
hasher = PasswordHash.recommended()

def consume_rate_limit(database, scope: str, client: str, maximum: int, period: int, *, now=None):
    """Atomic fixed window; the database stores only a keyed pseudonym."""
    now = int(time.time()) if now is None else int(now)
    if not SECRET or maximum < 1 or period < 1:
        raise ValueError('Invalid limiter configuration')
    window = now // period
    material = f'{scope}\0{client}\0{window}'.encode()
    key = hmac.new(SECRET.encode(), material, hashlib.sha256).hexdigest()
    query = text('''INSERT INTO api_rate_limits (bucket_key, attempts, expires_at)
        VALUES (:key, 1, :expires)
        ON CONFLICT (bucket_key) DO UPDATE SET attempts = api_rate_limits.attempts + 1
        WHERE api_rate_limits.attempts < :maximum RETURNING attempts''')
    with database.begin() as connection:
        result = connection.execute(query, {'key':key, 'expires':(window + 1) * period, 'maximum':maximum}).scalar_one_or_none()
        if secrets.randbelow(100) == 0:
            connection.execute(delete(ApiRateLimit).where(ApiRateLimit.expires_at < now - 60))
    return result is not None


def persistent_limit(scope: str, maximum: int):
    def check(request: Request):
        if os.getenv('VERCEL') == '1':
            forwarded = request.headers.get('x-vercel-forwarded-for', '')
            try:
                client = str(ipaddress.ip_address(forwarded.strip()))
            except ValueError:
                raise HTTPException(503, 'Service temporarily unavailable') from None
        else:
            client = request.client.host if request.client else 'unknown'
        try:
            allowed = consume_rate_limit(engine, scope, client, maximum, 60)
        except Exception:
            raise HTTPException(503, 'Service temporarily unavailable') from None
        if not allowed:
            raise HTTPException(429, 'Too many requests', headers={'Retry-After':'60'})
    return check
def db():
    with Session(engine) as s: yield s
class Credentials(BaseModel):
    email: str
    @field_validator('email')
    @classmethod
    def validate_email(cls, value):
        value = value.strip().lower()
        if os.getenv('FIRASAH_DEMO') == '1' and value == 'parent@firasah.test': return value
        from pydantic import TypeAdapter
        return str(TypeAdapter(EmailStr).validate_python(value))
    password: str = Field(min_length=10, max_length=128)
class ChildInput(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    age: int = Field(ge=1,le=17)
class Preferences(BaseModel):
    screen_time: bool = False
    apps: bool = False
    websites: bool = False
    sessions: bool = False
class ActivityInput(BaseModel):
    category: Literal['screen_time','apps','websites','sessions']
    minutes: float = Field(ge=0,le=1440)
    occurred_at: datetime
    source: Literal['demo','device']
def current_user(authorization: str = Header(default=''), firasah_session: str = Cookie(default=''), s: Session = Depends(db)):
    if not SECRET: raise HTTPException(503, 'SECRET_KEY must be configured')
    try:
        token = authorization[7:] if authorization.startswith('Bearer ') else firasah_session
        payload = jwt.decode(token, SECRET, algorithms=['HS256'])
        user = s.get(User, int(payload['sub']))
        if not user: raise ValueError()
        return user
    except (ValueError, KeyError, jwt.PyJWTError): raise HTTPException(401, 'Invalid or expired session')
def owned(s, uid, cid):
    child = s.scalar(select(Child).where(Child.id == cid, Child.owner_id == uid))
    if not child: raise HTTPException(404, 'Child not found')
    return child
def child_dict(c):
    return {'id':c.id,'name':c.name,'age':c.age,'preferences':{k:getattr(c,k) for k in ('screen_time','apps','websites','sessions')}}
@app.get('/health')
def health(): return {'status':'ok'}
@app.post('/auth/register', status_code=201)
def register(data: Credentials, s: Session = Depends(db)):
    email = data.email.lower()
    if s.scalar(select(User).where(User.email == email)): raise HTTPException(409,'Email already registered')
    s.add(User(email=email,password=hasher.hash(data.password))); s.commit()
    return {'message':'Account created'}
@app.post('/auth/login')
def login(data: Credentials, response: Response, s: Session = Depends(db)):
    user = s.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not hasher.verify(data.password,user.password): raise HTTPException(401,'Invalid credentials')
    if not SECRET: raise HTTPException(503,'SECRET_KEY must be configured')
    token = jwt.encode({'sub':str(user.id),'exp':datetime.now(timezone.utc)+timedelta(hours=1)},SECRET,algorithm='HS256')
    response.set_cookie('firasah_session', token, httponly=True, secure=os.getenv('COOKIE_SECURE','1') == '1', samesite='lax', max_age=3600, path='/')
    return {'access_token':token,'token_type':'bearer'}
@app.get('/auth/me')
def me(firasah_session: str = Cookie(default=''), s: Session = Depends(db)):
    try:
        user = current_user('', firasah_session, s)
        return {'authenticated': True, 'email': user.email}
    except HTTPException:
        return {'authenticated': False}
@app.post('/auth/logout')
def logout(response: Response):
    response.delete_cookie('firasah_session', path='/')
    return {'message':'Signed out'}
@app.get('/children')
def children(u: User = Depends(current_user), s: Session = Depends(db)):
    return [child_dict(c) for c in s.scalars(select(Child).where(Child.owner_id == u.id))]
@app.post('/children',status_code=201)
def add_child(data: ChildInput, u: User = Depends(current_user), s: Session = Depends(db)):
    c=Child(owner_id=u.id,**data.model_dump()); s.add(c); s.commit(); s.refresh(c); return child_dict(c)
@app.patch('/children/{cid}/preferences')
def preferences(cid: int, data: Preferences, u: User = Depends(current_user), s: Session = Depends(db)):
    c=owned(s,u.id,cid)
    for k,v in data.model_dump().items(): setattr(c,k,v)
    s.commit(); return child_dict(c)
@app.delete('/children/{cid}',status_code=204)
def delete_child(cid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    c=owned(s,u.id,cid)
    for a in s.scalars(select(Activity).where(Activity.child_id == cid)): s.delete(a)
    s.delete(c); s.commit()
@app.post('/children/{cid}/activities', status_code=201)
def ingest(cid: int, data: ActivityInput, u: User = Depends(current_user), s: Session = Depends(db)):
    c=owned(s,u.id,cid)
    if data.source == 'device': raise HTTPException(403, 'Device ingestion is not authorized')
    if not getattr(c,data.category): raise HTTPException(403,'Monitoring category is disabled')
    a=Activity(child_id=cid,**data.model_dump()); s.add(a); s.commit(); return {'id':a.id}
@app.get('/children/{cid}/activities')
def activities(cid: int, u: User = Depends(current_user), s: Session = Depends(db)):
    owned(s,u.id,cid)
    return [{'id':a.id,'category':a.category,'minutes':a.minutes,'occurred_at':a.occurred_at,'source':a.source} for a in s.scalars(select(Activity).where(Activity.child_id == cid).order_by(Activity.occurred_at.desc()).limit(500))]

# Isolated, synthetic-only development authentication. This is deliberately
# unavailable by default and cannot authorize child-device data collection.
class CloudCredentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    role: Literal['parent', 'child']

class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    refresh_token: str = Field(min_length=20, max_length=256)

def synthetic_cloud_only():
    if os.getenv('FIRASAH_ENV') != 'development' or os.getenv('FIRASAH_CLOUD_MODE') != 'synthetic':
        raise HTTPException(503, 'Cloud mode is not available')
    if not SECRET:
        raise HTTPException(503, 'Cloud mode is not configured')

def synthetic_access_ttl() -> int:
    if os.getenv('VERCEL_ENV') != 'preview' or os.getenv('HISN_SYNTHETIC_PREVIEW') != '1':
        return 900
    try:
        value = int(os.getenv('HISN_SYNTHETIC_ACCESS_TTL_SECONDS', '900'))
        return value if 10 <= value <= 900 else 900
    except ValueError:
        return 900

def _cloud_access(user: CloudUser, session_id: str) -> str:
    now = int(time.time())
    return jwt.encode({'sub':user.id, 'sid':session_id, 'kind':'cloud_access',
                       'aud':'firasah-cloud-synthetic', 'iat':now, 'exp':now+synthetic_access_ttl()}, SECRET, algorithm='HS256')

def _refresh_hash(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()

def _new_refresh(session_id: str) -> str:
    return session_id + '.' + secrets.token_urlsafe(32)

def cloud_current(authorization: str = Header(default=''), s: Session = Depends(db)):
    synthetic_cloud_only()
    try:
        if not authorization.startswith('Bearer '): raise ValueError()
        payload = jwt.decode(authorization[7:], SECRET, algorithms=['HS256'], audience='firasah-cloud-synthetic', options={'require':['exp','iat','sub','sid']})
        if payload.get('kind') != 'cloud_access': raise ValueError()
        session = s.get(CloudSession, payload['sid'])
        if not session or session.revoked or session.expires_at <= int(time.time()) or session.user_id != payload['sub']:
            raise ValueError()
        user = s.get(CloudUser, session.user_id)
        if not user: raise ValueError()
        return user, session
    except (ValueError, KeyError, jwt.PyJWTError):
        raise HTTPException(401, 'Invalid or expired session')

@app.post('/api/v1/auth/register', status_code=201, dependencies=[Depends(persistent_limit('register', 120))])
def cloud_register(data: CloudCredentials, s: Session = Depends(db)):
    synthetic_cloud_only()
    email = str(data.email).strip().lower()
    if not email.endswith('@example.com'):
        raise HTTPException(400, 'Synthetic example.com accounts only')
    s.add(CloudUser(id=str(uuid.uuid4()), email=email, password_hash=hasher.hash(data.password), role=data.role))
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, 'Account unavailable')
    return {'message':'Synthetic account created', 'synthetic':True}

@app.post('/api/v1/auth/login', dependencies=[Depends(persistent_limit('login', 120))])
def cloud_login(data: CloudCredentials, s: Session = Depends(db)):
    synthetic_cloud_only()
    user = s.scalar(select(CloudUser).where(CloudUser.email == str(data.email).strip().lower()))
    if not user or user.role != data.role or not hasher.verify(data.password, user.password_hash):
        raise HTTPException(401, 'Invalid credentials')
    session_id = str(uuid.uuid4())
    refresh = _new_refresh(session_id)
    s.add(CloudSession(id=session_id, user_id=user.id, refresh_hash=_refresh_hash(refresh), expires_at=int(time.time())+30*86400, revoked=False))
    s.commit()
    return {'access_token':_cloud_access(user, session_id), 'refresh_token':refresh, 'token_type':'bearer', 'synthetic':True}

@app.post('/api/v1/auth/refresh', dependencies=[Depends(persistent_limit('refresh', 120))])
def cloud_refresh(data: RefreshRequest, s: Session = Depends(db)):
    synthetic_cloud_only()
    old = data.refresh_token
    session_id = old.split('.', 1)[0]
    new = _new_refresh(session_id)
    result = s.execute(update(CloudSession).where(CloudSession.id == session_id, CloudSession.refresh_hash == _refresh_hash(old), CloudSession.revoked.is_(False), CloudSession.expires_at > int(time.time())).values(refresh_hash=_refresh_hash(new)))
    if result.rowcount != 1:
        s.rollback()
        raise HTTPException(401, 'Invalid or expired session')
    session = s.get(CloudSession, session_id)
    user = s.get(CloudUser, session.user_id)
    if not user:
        s.rollback()
        raise HTTPException(401, 'Invalid or expired session')
    s.commit()
    return {'access_token':_cloud_access(user, session_id), 'refresh_token':new, 'token_type':'bearer', 'synthetic':True}

@app.get('/api/v1/auth/me')
def cloud_me(identity = Depends(cloud_current)):
    user, _ = identity
    return {'id':user.id, 'email':user.email, 'role':user.role, 'synthetic':True}

@app.post('/api/v1/auth/logout')
def cloud_logout(identity = Depends(cloud_current), s: Session = Depends(db)):
    _, session = identity
    s.execute(delete(NotificationDevice).where(NotificationDevice.session_id == session.id))
    s.execute(update(CloudSession).where(CloudSession.id == session.id).values(revoked=True))
    s.commit()
    return {'message':'Signed out'}

class PairToken(BaseModel):
    model_config = ConfigDict(extra='forbid')
    token: str = Field(min_length=30, max_length=128)

def cloud_role(identity, role):
    user, _ = identity
    if user.role != role: raise HTTPException(403, 'Role not permitted')
    return user

class FamilyProfileCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=80)
    age: int = Field(ge=1, le=17)
    importance: int = Field(default=50, ge=0, le=100)
    @field_validator('name')
    @classmethod
    def clean_name(cls, value):
        if not value.strip(): raise ValueError('Name required')
        return value.strip()

class FamilyProfilePatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = Field(default=None, min_length=1, max_length=80)
    age: int | None = Field(default=None, ge=1, le=17)
    importance: int | None = Field(default=None, ge=0, le=100)
    @field_validator('name')
    @classmethod
    def clean_name(cls, value):
        if value is not None and not value.strip(): raise ValueError('Name required')
        return value.strip() if value is not None else value

def family_profile_view(profile, s):
    count = s.scalar(select(func.count()).select_from(FamilyDeviceSession).where(
        FamilyDeviceSession.profile_id == profile.id, FamilyDeviceSession.revoked.is_(False),
        FamilyDeviceSession.expires_at > int(time.time())))
    return {'id':profile.id, 'name':profile.name, 'age':profile.age,
            'importance':profile.importance, 'device_count':count,
            'device_status':'linked' if count else 'not_connected', 'synthetic':True}

def owned_family_profile(s, parent, profile_id):
    profile = s.scalar(select(FamilyChildProfile).where(FamilyChildProfile.id == profile_id,
                                                        FamilyChildProfile.parent_id == parent.id))
    if not profile: raise HTTPException(404, 'Profile unavailable')
    return profile

@app.get('/api/v1/family/profiles')
def list_family_profiles(identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    return [family_profile_view(row, s) for row in s.scalars(select(FamilyChildProfile).where(
        FamilyChildProfile.parent_id == parent.id).order_by(FamilyChildProfile.created_at, FamilyChildProfile.id))]

@app.post('/api/v1/family/profiles', status_code=201, dependencies=[Depends(persistent_limit('family-profiles', 30))])
def create_family_profile(data: FamilyProfileCreate, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    row = FamilyChildProfile(id=str(uuid.uuid4()), parent_id=parent.id, name=data.name,
                             age=data.age, importance=data.importance, created_at=int(time.time()))
    s.add(row); s.commit()
    return family_profile_view(row, s)

@app.patch('/api/v1/family/profiles/{profile_id}')
def update_family_profile(profile_id: str, data: FamilyProfilePatch, identity = Depends(cloud_current), s: Session = Depends(db)):
    row = owned_family_profile(s, cloud_role(identity, 'parent'), profile_id)
    values = data.model_dump(exclude_unset=True)
    if not values or any(value is None for value in values.values()): raise HTTPException(422, 'Invalid profile update')
    for key, value in values.items(): setattr(row, key, value)
    s.commit()
    return family_profile_view(row, s)

@app.delete('/api/v1/family/profiles/{profile_id}', status_code=204)
def delete_family_profile(profile_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    row = owned_family_profile(s, cloud_role(identity, 'parent'), profile_id)
    s.execute(delete(FamilyDeviceSession).where(FamilyDeviceSession.profile_id == row.id))
    s.delete(row); s.commit()
    return Response(status_code=204)

class FamilySetupCredentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class FamilySetupSelection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    profile_id: str = Field(min_length=36, max_length=36)
    device_name: str = Field(min_length=1, max_length=80)
    confirmed: StrictBool

    @field_validator('confirmed')
    @classmethod
    def require_confirmation(cls, value):
        if not value:
            raise ValueError('Confirmation is required')
        return value

    @field_validator('device_name')
    @classmethod
    def validate_device_name(cls, value):
        if not value.strip():
            raise ValueError('Device name is required')
        return value.strip()

@app.post('/api/v1/family/device-setup', dependencies=[Depends(persistent_limit('family-device-setup', 15))])
def start_family_device_setup(data: FamilySetupCredentials, s: Session = Depends(db)):
    synthetic_cloud_only()
    parent = s.scalar(select(CloudUser).where(CloudUser.email == str(data.email).strip().lower(), CloudUser.role == 'parent'))
    if not parent or not hasher.verify(data.password, parent.password_hash):
        raise HTTPException(401, 'Invalid credentials')
    setup_id = str(uuid.uuid4())
    token = _new_refresh(setup_id)
    expiry = int(time.time()) + 300
    s.add(FamilySetupAuthorization(id=setup_id, parent_id=parent.id, token_hash=_refresh_hash(token), expires_at=expiry, used=False))
    s.commit()
    return {'setup_token':token, 'expires_at':expiry, 'synthetic':True}

def family_setup_current(authorization: str = Header(default=''), s: Session = Depends(db)):
    synthetic_cloud_only()
    token = authorization[7:] if authorization.startswith('Bearer ') else ''
    if len(token) > 256 or '.' not in token: raise HTTPException(401, 'Setup unavailable')
    row = s.get(FamilySetupAuthorization, token.split('.', 1)[0])
    if not row or row.used or row.expires_at <= int(time.time()) or not secrets.compare_digest(row.token_hash, _refresh_hash(token)):
        raise HTTPException(401, 'Setup unavailable')
    return row

@app.get('/api/v1/family/device-setup/profiles')
def family_setup_profiles(setup = Depends(family_setup_current), s: Session = Depends(db)):
    rows = s.scalars(select(FamilyChildProfile).where(FamilyChildProfile.parent_id == setup.parent_id))
    return [{'id':row.id, 'name':row.name, 'age':row.age, 'device_status':family_profile_view(row, s)['device_status'], 'synthetic':True} for row in rows]

@app.post('/api/v1/family/device-setup/complete', status_code=201, dependencies=[Depends(persistent_limit('family-device-complete', 30))])
def complete_family_setup(data: FamilySetupSelection, setup = Depends(family_setup_current), s: Session = Depends(db)):
    profile = s.scalar(select(FamilyChildProfile).where(FamilyChildProfile.id == data.profile_id,
                                                        FamilyChildProfile.parent_id == setup.parent_id))
    if not profile: raise HTTPException(404, 'Profile unavailable')
    consumed = s.execute(update(FamilySetupAuthorization).where(FamilySetupAuthorization.id == setup.id,
        FamilySetupAuthorization.used.is_(False), FamilySetupAuthorization.expires_at > int(time.time())).values(used=True))
    if consumed.rowcount != 1:
        s.rollback(); raise HTTPException(401, 'Setup unavailable')
    device_id = str(uuid.uuid4())
    token = _new_refresh(device_id)
    s.add(FamilyDeviceSession(id=device_id, profile_id=profile.id, credential_hash=_refresh_hash(token),
                              device_name=data.device_name.strip(), expires_at=int(time.time()) + 30*86400, revoked=False))
    try: s.commit()
    except IntegrityError:
        s.rollback(); raise HTTPException(409, 'Setup unavailable') from None
    return {'device_id':device_id, 'device_token':token, 'profile_id':profile.id, 'synthetic':True,
            'real_monitoring_enabled':False}

def family_device_current(authorization: str = Header(default=''), s: Session = Depends(db)):
    synthetic_cloud_only()
    token = authorization[7:] if authorization.startswith('Bearer ') else ''
    if len(token) > 256 or '.' not in token: raise HTTPException(401, 'Device unavailable')
    device = s.get(FamilyDeviceSession, token.split('.', 1)[0])
    if not device or device.revoked or device.expires_at <= int(time.time()) or not secrets.compare_digest(device.credential_hash, _refresh_hash(token)):
        raise HTTPException(401, 'Device unavailable')
    profile = s.get(FamilyChildProfile, device.profile_id)
    if not profile: raise HTTPException(401, 'Device unavailable')
    return device, profile

@app.get('/api/v1/family/device/me')
def family_device_me(identity = Depends(family_device_current)):
    device, profile = identity
    return {'device_id':device.id, 'profile_id':profile.id, 'name':profile.name, 'age':profile.age,
            'synthetic':True, 'real_monitoring_enabled':False}

@app.post('/api/v1/family/device/renew', dependencies=[Depends(persistent_limit('family-device-renew', 30))])
def renew_family_device(identity = Depends(family_device_current), s: Session = Depends(db)):
    device, _ = identity
    previous_hash = device.credential_hash
    new_token = _new_refresh(device.id)
    expires_at = int(time.time()) + 30 * 86400
    changed = s.execute(update(FamilyDeviceSession).where(
        FamilyDeviceSession.id == device.id,
        FamilyDeviceSession.credential_hash == previous_hash,
        FamilyDeviceSession.revoked.is_(False),
        FamilyDeviceSession.expires_at > int(time.time()),
    ).values(credential_hash=_refresh_hash(new_token), expires_at=expires_at))
    if changed.rowcount != 1:
        s.rollback()
        raise HTTPException(401, 'Device unavailable')
    s.commit()
    return {'device_token': new_token, 'expires_at': expires_at, 'synthetic': True}

@app.delete('/api/v1/family/device', status_code=204)
def revoke_own_family_device(identity = Depends(family_device_current), s: Session = Depends(db)):
    device, _ = identity
    current = s.scalar(select(FamilyDeviceSession).where(FamilyDeviceSession.id == device.id).with_for_update())
    if current:
        current.revoked = True
        current.credential_hash = _refresh_hash(_new_refresh(current.id))
        s.commit()
    return Response(status_code=204)

@app.delete('/api/v1/family/devices/{device_id}', status_code=204)
def revoke_family_device(device_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    device = s.scalar(select(FamilyDeviceSession).join(FamilyChildProfile).where(
        FamilyDeviceSession.id == device_id, FamilyChildProfile.parent_id == parent.id).with_for_update())
    if not device: raise HTTPException(404, 'Device unavailable')
    device.revoked = True
    device.credential_hash = _refresh_hash(_new_refresh(device.id))
    s.commit()
    return Response(status_code=204)

@app.get('/api/v1/family/profiles/{profile_id}/devices')
def list_family_devices(profile_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    profile = owned_family_profile(s, cloud_role(identity, 'parent'), profile_id)
    rows = s.scalars(select(FamilyDeviceSession).where(FamilyDeviceSession.profile_id == profile.id,
                                                        FamilyDeviceSession.revoked.is_(False)))
    return [{'id':row.id, 'name':row.device_name, 'expires_at':row.expires_at, 'synthetic':True} for row in rows]

@app.post('/api/v1/pairing/invitations', status_code=201, dependencies=[Depends(persistent_limit('pairing', 120))])
def synthetic_invite(identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    token = secrets.token_urlsafe(32)
    invitation = SyntheticInvitation(id=str(uuid.uuid4()), parent_id=parent.id, child_id=None,
        token_hash=_refresh_hash(token), expires_at=int(time.time())+600, status='open')
    s.add(invitation)
    s.commit()
    return {'invitation_id':invitation.id, 'token':token, 'expires_at':invitation.expires_at, 'synthetic':True}

@app.post('/api/v1/pairing/redeem', dependencies=[Depends(persistent_limit('pairing', 120))])
def synthetic_redeem(data: PairToken, identity = Depends(cloud_current), s: Session = Depends(db)):
    child = cloud_role(identity, 'child')
    token_hash = _refresh_hash(data.token)
    result = s.execute(update(SyntheticInvitation).where(SyntheticInvitation.token_hash == token_hash,
        SyntheticInvitation.status == 'open', SyntheticInvitation.expires_at > int(time.time()))
        .values(status='pending', child_id=child.id))
    if result.rowcount != 1:
        s.rollback()
        raise HTTPException(409, 'Invitation unavailable')
    invitation = s.scalar(select(SyntheticInvitation).where(SyntheticInvitation.token_hash == token_hash))
    s.commit()
    return {'invitation_id':invitation.id, 'status':'pending', 'synthetic':True}

@app.post('/api/v1/pairing/preview', dependencies=[Depends(persistent_limit('pairing', 120))])
def synthetic_preview(data: PairToken, identity = Depends(cloud_current), s: Session = Depends(db)):
    cloud_role(identity, 'child')
    invitation = s.scalar(select(SyntheticInvitation).where(SyntheticInvitation.token_hash == _refresh_hash(data.token), SyntheticInvitation.status == 'open', SyntheticInvitation.expires_at > int(time.time())))
    if not invitation: raise HTTPException(404, 'Invitation unavailable')
    parent = s.get(CloudUser, invitation.parent_id)
    return {'parent_email':parent.email, 'expires_at':invitation.expires_at, 'categories':['fictional daily usage fixtures'], 'synthetic':True}

@app.get('/api/v1/pairing/invitations/{invitation_id}')
def synthetic_invitation_status(invitation_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    invitation = s.scalar(select(SyntheticInvitation).where(SyntheticInvitation.id == invitation_id, SyntheticInvitation.parent_id == parent.id))
    if not invitation: raise HTTPException(404, 'Invitation not found')
    child = s.get(CloudUser, invitation.child_id) if invitation.child_id else None
    return {'status':invitation.status, 'child_email':child.email if child else None, 'expires_at':invitation.expires_at, 'synthetic':True}

@app.post('/api/v1/pairing/{invitation_id}/approve', dependencies=[Depends(persistent_limit('pairing', 120))])
def synthetic_approve(invitation_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    invitation = s.scalar(select(SyntheticInvitation).where(SyntheticInvitation.id == invitation_id, SyntheticInvitation.parent_id == parent.id))
    if not invitation: raise HTTPException(404, 'Invitation not found')
    result = s.execute(update(SyntheticInvitation).where(SyntheticInvitation.id == invitation_id,
        SyntheticInvitation.parent_id == parent.id, SyntheticInvitation.status == 'pending',
        SyntheticInvitation.expires_at > int(time.time())).values(status='approved'))
    if result.rowcount != 1:
        s.rollback()
        raise HTTPException(409, 'Invitation unavailable')
    s.add(SyntheticRelationship(id=str(uuid.uuid4()), invitation_id=invitation.id, parent_id=parent.id, child_id=invitation.child_id, revoked=False))
    s.commit()
    return {'status':'approved', 'synthetic':True}

@app.get('/api/v1/family/children')
def synthetic_children(identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    relationships = s.scalars(select(SyntheticRelationship).where(SyntheticRelationship.parent_id == parent.id, SyntheticRelationship.revoked.is_(False)))
    result = []
    for r in relationships:
        devices = list(s.scalars(select(SyntheticDevice).where(SyntheticDevice.relationship_id == r.id, SyntheticDevice.revoked.is_(False))))
        syncs = [d.last_synced_at.replace(tzinfo=timezone.utc) if d.last_synced_at.tzinfo is None else d.last_synced_at for d in devices if d.last_synced_at is not None]
        child = s.get(CloudUser, r.child_id)
        result.append({'relationship_id':r.id, 'child_id':r.child_id, 'child_email':child.email if child else None,
                       'device_count':len(devices), 'last_sync':max(syncs).isoformat() if syncs else None, 'synthetic':True})
    return result

@app.get('/api/v1/family/relationships')
def synthetic_child_relationships(identity = Depends(cloud_current), s: Session = Depends(db)):
    child = cloud_role(identity, 'child')
    relations = s.scalars(select(SyntheticRelationship).where(SyntheticRelationship.child_id == child.id, SyntheticRelationship.revoked.is_(False)))
    return [{'relationship_id':r.id, 'parent_email':s.get(CloudUser, r.parent_id).email, 'synthetic':True} for r in relations]

class SyntheticDeviceRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    relationship_id: str = Field(min_length=36, max_length=36)

class SyntheticConsent(BaseModel):
    model_config = ConfigDict(extra='forbid')
    device_id: str = Field(min_length=36, max_length=36)
    daily_usage: bool

class SyntheticUsage(BaseModel):
    model_config = ConfigDict(extra='forbid')
    batch_id: str = Field(min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$')
    day: date
    minutes: int = Field(ge=0, le=1440)

@app.post('/api/v1/devices/register', status_code=201)
def synthetic_register_device(data: SyntheticDeviceRequest, identity = Depends(cloud_current), s: Session = Depends(db)):
    child = cloud_role(identity, 'child')
    relation = s.scalar(select(SyntheticRelationship).where(SyntheticRelationship.id == data.relationship_id, SyntheticRelationship.child_id == child.id, SyntheticRelationship.revoked.is_(False)))
    if not relation: raise HTTPException(404, 'Relationship not found')
    device_id = str(uuid.uuid4())
    credential = _new_refresh(device_id)
    s.add(SyntheticDevice(id=device_id, relationship_id=relation.id, credential_hash=_refresh_hash(credential), expires_at=int(time.time())+86400, daily_usage=False, revoked=False))
    s.commit()
    return {'device_id':device_id, 'credential':credential, 'synthetic':True}

@app.post('/api/v1/devices/{device_id}/renew')
def synthetic_renew_device(device_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    child = cloud_role(identity, 'child')
    device = s.get(SyntheticDevice, device_id)
    if not device:
        raise HTTPException(404, 'Device unavailable')
    relation = s.scalar(select(SyntheticRelationship).where(
        SyntheticRelationship.id == device.relationship_id,
        SyntheticRelationship.child_id == child.id,
        SyntheticRelationship.revoked.is_(False)
    ).with_for_update().execution_options(populate_existing=True))
    device = s.scalar(select(SyntheticDevice).where(
        SyntheticDevice.id == device_id, SyntheticDevice.revoked.is_(False)
    ).with_for_update().execution_options(populate_existing=True))
    if not relation or not device or device.relationship_id != relation.id:
        raise HTTPException(404, 'Device unavailable')
    credential = _new_refresh(device.id)
    device.credential_hash = _refresh_hash(credential)
    device.expires_at = int(time.time()) + 86400
    s.commit()
    return {'device_id':device.id, 'credential':credential, 'synthetic':True}


@app.delete('/api/v1/devices/{device_id}')
def synthetic_remove_device(device_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    child = cloud_role(identity, 'child')
    original = s.get(SyntheticDevice, device_id)
    if not original:
        raise HTTPException(404, 'Device unavailable')
    relation = s.scalar(select(SyntheticRelationship).where(
        SyntheticRelationship.id == original.relationship_id,
        SyntheticRelationship.child_id == child.id
    ).with_for_update().execution_options(populate_existing=True))
    device = s.scalar(select(SyntheticDevice).where(
        SyntheticDevice.id == device_id
    ).with_for_update().execution_options(populate_existing=True))
    if not relation or not device or device.relationship_id != relation.id:
        raise HTTPException(404, 'Device unavailable')
    if not device.revoked:
        # Keep a revoked tombstone: a queued upload using this credential cannot
        # recreate deleted activity, and repeated deletes are harmless.
        device.revoked = True
        device.daily_usage = False
        device.credential_hash = _refresh_hash(_new_refresh(device.id))
        device.expires_at = 0
        device.last_synced_at = None
        s.execute(delete(SyntheticBatch).where(SyntheticBatch.device_id == device.id))
        s.execute(delete(SyntheticDeletedBatch).where(SyntheticDeletedBatch.device_id == device.id))
        s.add(PrivacyAuditEvent(id=str(uuid.uuid4()), relationship_id=relation.id,
                                event='device_removed', occurred_at=int(time.time())))
        s.commit()
    return {'removed':True, 'synthetic':True}

@app.put('/api/v1/monitoring/preferences')
def synthetic_consent(data: SyntheticConsent, identity = Depends(cloud_current), s: Session = Depends(db)):
    child = cloud_role(identity, 'child')
    device = s.scalar(select(SyntheticDevice).join(SyntheticRelationship).where(SyntheticDevice.id == data.device_id, SyntheticRelationship.child_id == child.id, SyntheticRelationship.revoked.is_(False), SyntheticDevice.revoked.is_(False)))
    if not device: raise HTTPException(404, 'Device not found')
    device.daily_usage = data.daily_usage
    s.commit()
    return {'daily_usage':device.daily_usage, 'synthetic':True}

def synthetic_device(authorization: str = Header(default=''), x_cloud_authorization: str = Header(default=''), s: Session = Depends(db)):
    synthetic_cloud_only()
    child, session = cloud_current(authorization=x_cloud_authorization, s=s)
    cloud_role((child, session), 'child')
    if not authorization.startswith('Bearer '): raise HTTPException(401, 'Invalid device credential')
    token = authorization[7:]
    if len(token) > 256: raise HTTPException(401, 'Invalid device credential')
    device = s.get(SyntheticDevice, token.split('.', 1)[0])
    if not device or not secrets.compare_digest(device.credential_hash, _refresh_hash(token)):
        raise HTTPException(401, 'Invalid device credential')
    relation = s.get(SyntheticRelationship, device.relationship_id)
    if relation and relation.child_id != child.id:
        raise HTTPException(403, 'Device or consent unavailable')
    if not relation or relation.revoked or device.revoked or not device.daily_usage:
        raise HTTPException(403, 'Device or consent unavailable')
    if device.expires_at <= int(time.time()):
        raise HTTPException(401, 'Device credential expired')
    return device, relation, session


def fictional_retention_days():
    try:
        days = int(os.getenv('HISN_SYNTHETIC_RETENTION_DAYS', '90'))
        if not 1 <= days <= 3650:
            raise ValueError()
        return days
    except ValueError:
        raise HTTPException(503, 'Retention configuration unavailable') from None


def expire_device_fixtures(s: Session, device: SyntheticDevice, now: int):
    cutoff = now - fictional_retention_days() * 86400
    rows = list(s.scalars(select(SyntheticBatch).where(
        SyntheticBatch.device_id == device.id,
        SyntheticBatch.received_at.is_not(None), SyntheticBatch.received_at <= cutoff)))
    for row in rows:
        s.add(SyntheticDeletedBatch(id=str(uuid.uuid4()), device_id=device.id, batch_id=row.batch_id))
        s.delete(row)
    if rows:
        s.add(PrivacyAuditEvent(id=str(uuid.uuid4()), relationship_id=device.relationship_id,
                                event='activity_expired', occurred_at=now))
    return len(rows)


def cleanup_parent_fixtures(s: Session, parent_id: str):
    # Called on access, not a guarantee of scheduled deletion. Locks follow the
    # same relationship -> device order as ingestion and device removal.
    relations = list(s.scalars(select(SyntheticRelationship).where(
        SyntheticRelationship.parent_id == parent_id,
        SyntheticRelationship.revoked.is_(False)).order_by(SyntheticRelationship.id).with_for_update()))
    changed = 0
    for relation in relations:
        devices = list(s.scalars(select(SyntheticDevice).where(
            SyntheticDevice.relationship_id == relation.id).order_by(SyntheticDevice.id).with_for_update()))
        for device in devices:
            changed += expire_device_fixtures(s, device, int(time.time()))
    if changed:
        s.commit()


@app.post('/api/v1/internal/retention')
def preview_retention_cleanup(authorization: str = Header(default=''), s: Session = Depends(db)):
    # Preview only. Vercel Cron executes on production deployments; no job is
    # registered here and a separately authorized Preview scheduler is needed.
    if os.getenv('VERCEL_ENV') != 'preview' or os.getenv('HISN_SYNTHETIC_PREVIEW') != '1':
        raise HTTPException(404, 'Not found')
    synthetic_cloud_only()
    token = os.getenv('HISN_PREVIEW_CLEANUP_TOKEN', '')
    if len(token) < 32 or not secrets.compare_digest(authorization, 'Bearer ' + token):
        raise HTTPException(401, 'Unauthorized')
    now = int(time.time())
    cutoff = now - fictional_retention_days() * 86400
    candidates = s.execute(select(SyntheticDevice.relationship_id, SyntheticDevice.id)
        .join(SyntheticBatch, SyntheticBatch.device_id == SyntheticDevice.id)
        .where(SyntheticBatch.received_at.is_not(None), SyntheticBatch.received_at <= cutoff)
        .distinct().order_by(SyntheticDevice.relationship_id, SyntheticDevice.id).limit(200)).all()
    deleted = 0
    for relation_id, device_id in candidates:
        relation = s.scalar(select(SyntheticRelationship).where(SyntheticRelationship.id == relation_id).with_for_update())
        device = s.scalar(select(SyntheticDevice).where(SyntheticDevice.id == device_id).with_for_update())
        if relation and device and device.relationship_id == relation.id:
            deleted += expire_device_fixtures(s, device, now)
    unknown = s.scalar(select(func.count()).select_from(SyntheticBatch).where(SyntheticBatch.received_at.is_(None))) or 0
    s.commit()
    return {'deleted':deleted, 'unknown_timestamp_count':unknown,
            'batch_limit':200, 'synthetic':True}

@app.post('/api/v1/usage/batches', dependencies=[Depends(persistent_limit('sync', 240))])
def synthetic_ingest(data: SyntheticUsage, identity = Depends(synthetic_device), s: Session = Depends(db)):
    # Never accept arbitrary child/device records through the fictional-consent
    # prototype. A real ingestion path requires a separately verified gate.
    from synthetic_fixtures import fixture_for_batch
    if fixture_for_batch(data.batch_id) != (data.day, data.minutes):
        raise HTTPException(422, 'Only fixed synthetic fixtures are accepted')
    checked_device, checked_relation, checked_session = identity
    # The identity-map object may be refreshed by the locking query below.
    # Preserve the verified credential hash before that refresh so a renewal
    # committed after authentication invalidates this in-flight request.
    authenticated_credential_hash = checked_device.credential_hash
    session = s.scalar(select(CloudSession).where(
        CloudSession.id == checked_session.id
    ).with_for_update().execution_options(populate_existing=True))
    if not session or session.revoked or session.expires_at <= int(time.time()):
        raise HTTPException(401, 'Invalid or expired session')
    # Serialize ingestion with revocation/consent updates on PostgreSQL and
    # refresh objects already loaded during credential verification. A request
    # authorized before revocation must not write after revocation commits.
    relation = s.scalar(select(SyntheticRelationship).where(
        SyntheticRelationship.id == checked_relation.id
    ).with_for_update().execution_options(populate_existing=True))
    device = s.scalar(select(SyntheticDevice).where(
        SyntheticDevice.id == checked_device.id
    ).with_for_update().execution_options(populate_existing=True))
    if (not relation or relation.revoked or not device or device.revoked
            or device.relationship_id != relation.id or not device.daily_usage):
        raise HTTPException(403, 'Device or consent unavailable')
    if not secrets.compare_digest(device.credential_hash, authenticated_credential_hash):
        raise HTTPException(401, 'Invalid device credential')
    if device.expires_at <= int(time.time()):
        raise HTTPException(401, 'Device credential expired')
    expired = expire_device_fixtures(s, device, int(time.time()))
    if expired:
        s.flush()
    tombstone = s.scalar(select(SyntheticDeletedBatch).where(
        SyntheticDeletedBatch.device_id == device.id, SyntheticDeletedBatch.batch_id == data.batch_id))
    if tombstone:
        if expired:
            s.commit()
        raise HTTPException(409, 'Batch no longer available')
    existing = s.scalar(select(SyntheticBatch).where(SyntheticBatch.device_id == device.id, SyntheticBatch.batch_id == data.batch_id))
    if existing:
        if existing.day != data.day.isoformat() or existing.minutes != data.minutes: raise HTTPException(409, 'Batch identifier already used')
        device.last_synced_at = datetime.now(timezone.utc)
        s.commit()
        return {'acknowledged':data.batch_id, 'synthetic':True}
    s.add(SyntheticBatch(id=str(uuid.uuid4()), device_id=device.id, batch_id=data.batch_id, day=data.day.isoformat(), minutes=data.minutes, received_at=int(time.time())))
    device.last_synced_at = datetime.now(timezone.utc)
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        # A concurrent worker may have committed the identical batch first.
        # Treat that as the same acknowledgement, but never acknowledge a
        # conflicting payload or bypass a revocation after the rollback.
        fresh = s.get(SyntheticDevice, device.id)
        relation = s.get(SyntheticRelationship, fresh.relationship_id) if fresh else None
        if not fresh or not relation or fresh.revoked or relation.revoked or not fresh.daily_usage or fresh.expires_at <= int(time.time()):
            raise HTTPException(403, 'Device or consent unavailable')
        existing = s.scalar(select(SyntheticBatch).where(SyntheticBatch.device_id == fresh.id, SyntheticBatch.batch_id == data.batch_id))
        if existing and existing.day == data.day.isoformat() and existing.minutes == data.minutes:
            return {'acknowledged':data.batch_id, 'synthetic':True}
        raise HTTPException(409, 'Batch identifier already used')
    return {'acknowledged':data.batch_id, 'synthetic':True}

@app.get('/api/v1/family/usage')
def synthetic_usage(identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    cleanup_parent_fixtures(s, parent.id)
    rows = s.execute(select(SyntheticBatch, SyntheticDevice.relationship_id).join(SyntheticDevice).join(SyntheticRelationship).where(SyntheticRelationship.parent_id == parent.id, SyntheticRelationship.revoked.is_(False)).order_by(SyntheticBatch.day.desc()).limit(500))
    return [{'day':r.day, 'minutes':r.minutes, 'relationship_id':relationship_id, 'synthetic':True} for r, relationship_id in rows]


@app.get('/api/v1/family/children/{relationship_id}/analysis')
def synthetic_analysis(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    relation = s.scalar(select(SyntheticRelationship).where(
        SyntheticRelationship.id == relationship_id,
        SyntheticRelationship.parent_id == parent.id,
        SyntheticRelationship.revoked.is_(False)))
    if not relation:
        raise HTTPException(404, 'Relationship unavailable')
    cleanup_parent_fixtures(s, parent.id)
    rows = s.execute(select(SyntheticBatch.day, func.sum(SyntheticBatch.minutes))
        .join(SyntheticDevice, SyntheticDevice.id == SyntheticBatch.device_id)
        .where(SyntheticDevice.relationship_id == relation.id, SyntheticDevice.revoked.is_(False))
        .group_by(SyntheticBatch.day).order_by(SyntheticBatch.day.desc()).limit(60)).all()
    from analysis import summarize_history
    result = summarize_history([(date.fromisoformat(day), minutes) for day, minutes in rows])
    return {**result, 'synthetic':True, 'data_source':'fictional_fixtures'}

class NotificationPreferenceInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled: bool

class AdultSmokeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    language: Literal['ar', 'en']

@app.get('/api/v1/dev/synthetic-analysis-evaluation', dependencies=[Depends(persistent_limit('synthetic-analysis-evaluation', 10))])
def synthetic_analysis_evaluation(identity = Depends(cloud_current)):
    cloud_role(identity, 'parent')
    from multifeature_analysis import evaluate_synthetic
    return evaluate_synthetic()

@app.post('/api/v1/dev/adult-gemini-smoke', dependencies=[Depends(persistent_limit('adult-gemini-smoke', 6))])
async def adult_gemini_smoke(data: AdultSmokeRequest, x_adult_developer_token: str = Header(default='')):
    expected = os.getenv('HISN_ADULT_DEVELOPER_TOKEN', '')
    if (os.getenv('VERCEL_ENV') != 'preview' or os.getenv('HISN_ADULT_GEMINI_PREVIEW') != '1'
            or len(expected) < 32 or not hmac.compare_digest(expected.encode(), x_adult_developer_token.encode())):
        raise HTTPException(404, 'Not found')
    key = os.getenv('GEMINI_API_KEY', '')
    if not key: raise HTTPException(503, 'Developer provider unavailable')
    from adult_testing.gemini_text import AdultGeminiText, ProviderError
    import httpx
    prompt = ('Give one brief greeting for an adult software developer.' if data.language == 'en'
              else 'قدم تحية قصيرة لمطور برمجيات بالغ.')
    try:
        async with httpx.AsyncClient() as client:
            parts = []
            async for chunk in AdultGeminiText(key, client).stream([('user', prompt)]):
                parts.append(chunk)
                if sum(map(len, parts)) > 2000:
                    raise ProviderError('Response too long')
        if not parts: raise ProviderError('Empty response')
        return {'response':''.join(parts), 'adult_developer_only':True}
    except (ProviderError, ValueError):
        raise HTTPException(503, 'Developer provider unavailable') from None

@app.get('/api/v1/notifications/preferences')
def notification_preferences(identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    pref = s.get(NotificationPreference, parent.id)
    return {'enabled':bool(pref and pref.enabled), 'synthetic':True}

@app.put('/api/v1/notifications/preferences')
def set_notification_preferences(data: NotificationPreferenceInput, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    pref = s.get(NotificationPreference, parent.id)
    if pref: pref.enabled = data.enabled
    else: s.add(NotificationPreference(user_id=parent.id, enabled=data.enabled))
    s.commit()
    return {'enabled':data.enabled, 'synthetic':True}

@app.get('/api/v1/notifications')
def notification_history(identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    rows = s.scalars(select(SyntheticNotification).join(SyntheticRelationship).where(
        SyntheticNotification.parent_id == parent.id, SyntheticRelationship.revoked.is_(False))
        .order_by(SyntheticNotification.created_at.desc()).limit(100))
    return [{'id':row.id, 'relationship_id':row.relationship_id, 'created_at':row.created_at,
             'read':row.is_read, 'synthetic':True} for row in rows]

@app.post('/api/v1/notifications/{notification_id}/read')
def mark_notification_read(notification_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    row = s.scalar(select(SyntheticNotification).join(SyntheticRelationship).where(
        SyntheticNotification.id == notification_id, SyntheticNotification.parent_id == parent.id,
        SyntheticRelationship.revoked.is_(False)))
    if not row: raise HTTPException(404, 'Notification unavailable')
    row.is_read = True
    s.commit()
    return {'read':True, 'synthetic':True}

@app.post('/api/v1/notifications/analysis/{relationship_id}', dependencies=[Depends(persistent_limit('notification-analysis', 20))])
def notify_fictional_analysis(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    result = synthetic_analysis(relationship_id, identity, s)
    if result.get('status') != 'ready' or result.get('indicator') == 'low':
        return {'created':False, 'synthetic':True}
    row = SyntheticNotification(id=str(uuid.uuid4()), parent_id=parent.id, relationship_id=relationship_id,
                                created_at=int(time.time()), is_read=False)
    s.add(row)
    s.commit()
    return {'created':True, 'id':row.id, 'synthetic':True}

@app.delete('/api/v1/family/relationships/{relationship_id}')
def synthetic_revoke(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    user, _ = identity
    relation = s.scalar(select(SyntheticRelationship).where(SyntheticRelationship.id == relationship_id, (SyntheticRelationship.parent_id == user.id) | (SyntheticRelationship.child_id == user.id)))
    if not relation: raise HTTPException(404, 'Relationship not found')
    s.execute(delete(SyntheticNotification).where(SyntheticNotification.relationship_id == relation.id))
    relation.revoked = True
    s.commit()
    return {'revoked':True, 'synthetic':True}


def guardian_relationship(s: Session, relationship_id: str, user: CloudUser):
    relation = s.scalar(select(SyntheticRelationship).where(
        SyntheticRelationship.id == relationship_id,
        SyntheticRelationship.revoked.is_(False),
        (SyntheticRelationship.parent_id == user.id) | (SyntheticRelationship.child_id == user.id)))
    if not relation:
        raise HTTPException(404, 'Relationship unavailable')
    return relation


def guardian_view(authorization):
    status = authorization.status
    if status in ('pending', 'verified') and authorization.expires_at <= int(time.time()):
        status = 'expired'
    return {'status':status, 'requested_at':authorization.requested_at,
            'expires_at':authorization.expires_at, 'updated_at':authorization.updated_at,
            'verification_available':False, 'synthetic':True}


@app.post('/api/v1/guardian/{relationship_id}/requests', status_code=201)
def guardian_request(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    relation = guardian_relationship(s, relationship_id, parent)
    if relation.parent_id != parent.id:
        raise HTTPException(404, 'Relationship unavailable')
    existing = s.scalar(select(GuardianAuthorization).where(GuardianAuthorization.relationship_id == relation.id).with_for_update())
    if existing:
        raise HTTPException(409, 'Authorization request already exists')
    now = int(time.time())
    record = GuardianAuthorization(id=str(uuid.uuid4()), relationship_id=relation.id,
                                   status='pending', requested_at=now, updated_at=now,
                                   expires_at=now + 30 * 86400)
    s.add(record)
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, 'Authorization request already exists') from None
    return guardian_view(record)


@app.get('/api/v1/guardian/{relationship_id}')
def guardian_status(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    user, _ = identity
    guardian_relationship(s, relationship_id, user)
    record = s.scalar(select(GuardianAuthorization).where(GuardianAuthorization.relationship_id == relationship_id))
    if not record:
        raise HTTPException(404, 'Authorization request unavailable')
    return guardian_view(record)


@app.delete('/api/v1/guardian/{relationship_id}')
def guardian_withdraw(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    user, _ = identity
    guardian_relationship(s, relationship_id, user)
    record = s.scalar(select(GuardianAuthorization).where(GuardianAuthorization.relationship_id == relationship_id).with_for_update())
    if not record:
        raise HTTPException(404, 'Authorization request unavailable')
    record.status = 'revoked'
    record.updated_at = int(time.time())
    s.commit()
    return guardian_view(record)


class ConsentApproval(BaseModel):
    model_config = ConfigDict(extra='forbid')
    policy_version: str = Field(min_length=1, max_length=32)
    daily_usage: Literal[True]


def consent_view(s: Session, relationship_id: str):
    record = s.scalar(select(MonitoringConsent).where(MonitoringConsent.relationship_id == relationship_id).order_by(MonitoringConsent.id.desc()).limit(1))
    policy = os.getenv('HISN_MONITORING_POLICY_VERSION', '1')
    guardian = s.scalar(select(GuardianAuthorization).where(GuardianAuthorization.relationship_id == relationship_id))
    if not record:
        status = 'not_approved'
    elif record.event == 'withdrawn':
        status = 'withdrawn'
    elif not guardian or guardian.status != 'verified' or guardian.expires_at <= int(time.time()):
        status = 'guardian_unverified'
    elif record.policy_version != policy:
        status = 'reconsent_required'
    else:
        status = 'active'
    return {'status': status, 'policy_version': policy,
            'recorded_policy_version': record.policy_version if record else None,
            'recorded_at': record.occurred_at if record else None,
            'real_upload_enabled': False, 'synthetic': True}


@app.post('/api/v1/real-monitoring/{relationship_id}/consent', status_code=201)
def real_monitoring_consent(relationship_id: str, data: ConsentApproval, identity = Depends(cloud_current), s: Session = Depends(db)):
    parent = cloud_role(identity, 'parent')
    relation = guardian_relationship(s, relationship_id, parent)
    if relation.parent_id != parent.id:
        raise HTTPException(404, 'Relationship unavailable')
    guardian = s.scalar(select(GuardianAuthorization).where(GuardianAuthorization.relationship_id == relationship_id).with_for_update())
    if not guardian or guardian.status != 'verified' or guardian.expires_at <= int(time.time()):
        raise HTTPException(403, 'Verified guardian required')
    if data.policy_version != os.getenv('HISN_MONITORING_POLICY_VERSION', '1'):
        raise HTTPException(409, 'Monitoring policy changed')
    s.add(MonitoringConsent(relationship_id=relationship_id, policy_version=data.policy_version,
                            event='approved', actor_id=parent.id, occurred_at=int(time.time())))
    s.commit()
    return consent_view(s, relationship_id)


@app.get('/api/v1/real-monitoring/{relationship_id}/consent')
def real_monitoring_consent_status(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    user, _ = identity
    guardian_relationship(s, relationship_id, user)
    return consent_view(s, relationship_id)


@app.delete('/api/v1/real-monitoring/{relationship_id}/consent')
def real_monitoring_consent_withdraw(relationship_id: str, identity = Depends(cloud_current), s: Session = Depends(db)):
    user, _ = identity
    guardian_relationship(s, relationship_id, user)
    s.add(MonitoringConsent(relationship_id=relationship_id, policy_version=os.getenv('HISN_MONITORING_POLICY_VERSION', '1'),
                            event='withdrawn', actor_id=user.id, occurred_at=int(time.time())))
    s.commit()
    return consent_view(s, relationship_id)


class DeleteSyntheticAccount(BaseModel):
    model_config = ConfigDict(extra='forbid')
    password: str = Field(min_length=1, max_length=128)


@app.delete('/api/v1/auth/account', dependencies=[Depends(persistent_limit('account-delete', 20))])
def delete_synthetic_account(data: DeleteSyntheticAccount, identity = Depends(cloud_current), s: Session = Depends(db)):
    user, checked_session = identity
    if not hasher.verify(data.password, user.password_hash):
        raise HTTPException(401, 'Invalid credentials')
    # Lock sessions before relationship/device rows, matching the ingestion
    # lock order. In-flight uploads must finish before deletion commits.
    sessions = list(s.scalars(select(CloudSession).where(CloudSession.user_id == user.id)
                              .order_by(CloudSession.id).with_for_update().execution_options(populate_existing=True)))
    current = next((session for session in sessions if session.id == checked_session.id), None)
    if not current or current.revoked or current.expires_at <= int(time.time()):
        raise HTTPException(401, 'Invalid or expired session')
    relationships = list(s.scalars(select(SyntheticRelationship).where(
        (SyntheticRelationship.parent_id == user.id) | (SyntheticRelationship.child_id == user.id)
    ).order_by(SyntheticRelationship.id).with_for_update()))
    for relation in relationships:
        s.execute(delete(SyntheticNotification).where(SyntheticNotification.relationship_id == relation.id))
        devices = list(s.scalars(select(SyntheticDevice).where(
            SyntheticDevice.relationship_id == relation.id
        ).order_by(SyntheticDevice.id).with_for_update()))
        ids = [device.id for device in devices]
        if ids:
            s.execute(delete(SyntheticBatch).where(SyntheticBatch.device_id.in_(ids)))
            s.execute(delete(SyntheticDeletedBatch).where(SyntheticDeletedBatch.device_id.in_(ids)))
            s.execute(delete(SyntheticDevice).where(SyntheticDevice.id.in_(ids)))
        s.execute(delete(MonitoringConsent).where(MonitoringConsent.relationship_id == relation.id))
        s.execute(delete(GuardianAuthorization).where(GuardianAuthorization.relationship_id == relation.id))
        s.execute(delete(PrivacyAuditEvent).where(PrivacyAuditEvent.relationship_id == relation.id))
        s.execute(delete(SyntheticRelationship).where(SyntheticRelationship.id == relation.id))
        s.execute(delete(SyntheticInvitation).where(SyntheticInvitation.id == relation.invitation_id))
    s.execute(delete(MonitoringConsent).where(MonitoringConsent.actor_id == user.id))
    s.execute(delete(SyntheticInvitation).where(
        (SyntheticInvitation.parent_id == user.id) | (SyntheticInvitation.child_id == user.id)))
    s.execute(delete(NotificationDevice).where(NotificationDevice.user_id == user.id))
    s.execute(delete(NotificationPreference).where(NotificationPreference.user_id == user.id))
    s.execute(delete(SyntheticNotification).where(SyntheticNotification.parent_id == user.id))
    profile_ids = select(FamilyChildProfile.id).where(FamilyChildProfile.parent_id == user.id)
    s.execute(delete(FamilyDeviceSession).where(FamilyDeviceSession.profile_id.in_(profile_ids)))
    s.execute(delete(FamilySetupAuthorization).where(FamilySetupAuthorization.parent_id == user.id))
    s.execute(delete(FamilyChildProfile).where(FamilyChildProfile.parent_id == user.id))
    s.execute(delete(CloudSession).where(CloudSession.user_id == user.id))
    s.execute(delete(CloudUser).where(CloudUser.id == user.id))
    s.commit()
    return {'deleted': True, 'synthetic': True}
