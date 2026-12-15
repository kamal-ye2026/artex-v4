from __future__ import annotations

import csv
import io
import json
import os
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./artex_dev.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
JWT_SECRET = os.environ.get("JWT_SECRET", "")
if len(JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be set to at least 32 characters. Copy .env.example to .env.")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "20")) * 1024 * 1024
UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="viewer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    row_count: Mapped[int] = mapped_column(Integer)
    columns: Mapped[list] = mapped_column(JSON)
    records: Mapped[list] = mapped_column(JSON)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100))
    detail: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

Base.metadata.create_all(engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def audit(db: Session, user: User, action: str, detail: str = ""):
    db.add(AuditLog(actor_id=user.id, action=action, detail=detail[:500]))
    db.commit()

def make_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user.id), "role": user.role, "iat": now,
                       "exp": now + timedelta(minutes=JWT_EXPIRE_MINUTES)},
                      JWT_SECRET, algorithm="HS256")

def current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(status_code=401, detail="Invalid or expired access token",
                                 headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except Exception:
        raise unauthorized
    user = db.get(User, user_id)
    if not user:
        raise unauthorized
    return user

def require_roles(*roles: str):
    def checker(user: User = Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user
    return checker

class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)
    role: str = "viewer"

app = FastAPI(title="ARTEX V4 API", version="4.0.0",
              description="Authorized data analysis workspace. Use only data you own or are permitted to process.")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:8000").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False,
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Authorization", "Content-Type"])

@app.on_event("startup")
def seed_admin():
    username, password = os.getenv("ADMIN_USERNAME"), os.getenv("ADMIN_PASSWORD")
    if username and password:
        with SessionLocal() as db:
            existing = db.scalar(select(User).where(User.username == username))
            if not existing:
                db.add(User(username=username, password_hash=password_hash.hash(password), role="admin"))
                db.commit()

@app.get("/", response_class=HTMLResponse)
def home():
    return (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ARTEX V4 API", "version": "4.0.0"}

@app.post("/api/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == form.username))
    if not user or not password_hash.verify(form.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    return {"access_token": make_token(user), "token_type": "bearer",
            "user": {"id": user.id, "username": user.username, "role": user.role}}

@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "username": user.username, "role": user.role}

@app.post("/api/users", status_code=201)
def create_user(payload: UserCreate, db: Session = Depends(get_db),
                admin: User = Depends(require_roles("admin"))):
    if payload.role not in {"admin", "analyst", "viewer"}:
        raise HTTPException(400, "Role must be admin, analyst, or viewer")
    if db.scalar(select(User).where(User.username == payload.username)):
        raise HTTPException(409, "Username already exists")
    user = User(username=payload.username, password_hash=password_hash.hash(payload.password), role=payload.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    audit(db, admin, "user.created", f"user_id={user.id}; role={user.role}")
    return {"id": user.id, "username": user.username, "role": user.role}

@app.get("/api/users")
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    users = db.scalars(select(User).order_by(User.id)).all()
    return [{"id": u.id, "username": u.username, "role": u.role, "created_at": u.created_at} for u in users]

def parse_upload(filename: str, raw: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    suffix = Path(filename).suffix.lower()
    try:
        decoded = raw.decode("utf-8-sig")
        if suffix == ".csv":
            rows = list(csv.DictReader(io.StringIO(decoded)))
            columns = list(rows[0].keys()) if rows else []
        elif suffix == ".json":
            obj = json.loads(decoded)
            if isinstance(obj, dict):
                obj = obj.get("records", [obj])
            if not isinstance(obj, list) or any(not isinstance(x, dict) for x in obj):
                raise ValueError("JSON must be an array of objects or an object containing a records array")
            rows = obj
            columns = list(dict.fromkeys(k for row in rows for k in row.keys()))
        else:
            raise ValueError("Only .csv and .json files are supported")
        if not rows:
            raise ValueError("The file contains no data rows")
        if len(rows) > 100000:
            raise ValueError("Maximum supported rows per file: 100,000")
        return columns, rows
    except (UnicodeDecodeError, json.JSONDecodeError, csv.Error) as exc:
        raise ValueError(f"Could not parse file: {exc}") from exc

@app.post("/api/datasets", status_code=201)
async def upload_dataset(file: UploadFile = File(...), db: Session = Depends(get_db),
                         user: User = Depends(require_roles("admin", "analyst"))):
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File exceeds {MAX_UPLOAD_BYTES // (1024*1024)} MB limit")
    try:
        columns, records = parse_upload(file.filename or "dataset", raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    safe_records = json.loads(json.dumps(records, ensure_ascii=False, default=str))
    dataset = Dataset(filename=Path(file.filename or "dataset").name, row_count=len(safe_records),
                      columns=columns, records=safe_records, owner_id=user.id)
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    audit(db, user, "dataset.uploaded", f"dataset_id={dataset.id}; rows={dataset.row_count}")
    return {"id": dataset.id, "filename": dataset.filename, "rows": dataset.row_count, "columns": columns}

@app.get("/api/datasets")
def list_datasets(db: Session = Depends(get_db), user: User = Depends(current_user)):
    items = db.scalars(select(Dataset).order_by(Dataset.created_at.desc())).all()
    return [{"id": d.id, "filename": d.filename, "rows": d.row_count, "columns": d.columns,
             "created_at": d.created_at, "owner_id": d.owner_id} for d in items]

@app.get("/api/datasets/{dataset_id}")
def get_dataset(dataset_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Dataset, dataset_id)
    if not d:
        raise HTTPException(404, "Dataset not found")
    return {"id": d.id, "filename": d.filename, "rows": d.row_count, "columns": d.columns,
            "records": d.records[:1000], "truncated": d.row_count > 1000}

@app.get("/api/datasets/{dataset_id}/analysis")
def analyze_dataset(dataset_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Dataset, dataset_id)
    if not d:
        raise HTTPException(404, "Dataset not found")
    report = {"dataset_id": d.id, "filename": d.filename, "rows": d.row_count, "columns": {}}
    for col in d.columns:
        vals = [r.get(col) for r in d.records if r.get(col) not in (None, "")]
        numeric = []
        for v in vals:
            try:
                if isinstance(v, bool):
                    continue
                numeric.append(float(str(v).replace(",", "")))
            except (ValueError, TypeError):
                pass
        if len(numeric) >= max(3, int(len(vals) * 0.7)):
            ordered = sorted(numeric)
            q1 = ordered[len(ordered)//4]
            q3 = ordered[(3*len(ordered))//4]
            iqr = q3 - q1
            outliers = [x for x in numeric if x < q1 - 1.5*iqr or x > q3 + 1.5*iqr]
            report["columns"][col] = {
                "type": "numeric", "count": len(numeric), "mean": round(statistics.mean(numeric), 4),
                "median": round(statistics.median(numeric), 4), "min": min(numeric), "max": max(numeric),
                "stdev": round(statistics.stdev(numeric), 4) if len(numeric) > 1 else 0,
                "outlier_count": len(outliers)
            }
        else:
            counts = Counter(str(v) for v in vals)
            report["columns"][col] = {"type": "categorical", "count": len(vals),
                                      "unique": len(counts), "top_values": counts.most_common(10)}
    audit(db, user, "dataset.analyzed", f"dataset_id={d.id}")
    return report

@app.delete("/api/datasets/{dataset_id}")
def delete_dataset(dataset_id: int, db: Session = Depends(get_db),
                   user: User = Depends(require_roles("admin"))):
    d = db.get(Dataset, dataset_id)
    if not d:
        raise HTTPException(404, "Dataset not found")
    name = d.filename
    db.delete(d)
    db.commit()
    audit(db, user, "dataset.deleted", f"dataset_id={dataset_id}; filename={name}")
    return {"deleted": dataset_id}

@app.get("/api/audit")
def audit_logs(limit: int = 100, db: Session = Depends(get_db),
               user: User = Depends(require_roles("admin"))):
    limit = max(1, min(limit, 500))
    rows = db.execute(select(AuditLog, User.username).join(User, User.id == AuditLog.actor_id)
                      .order_by(AuditLog.created_at.desc()).limit(limit)).all()
    return [{"id": log.id, "username": username, "action": log.action,
             "detail": log.detail, "created_at": log.created_at} for log, username in rows]
