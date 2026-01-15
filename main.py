import os
from contextlib import asynccontextmanager
from typing import Optional
from datetime import datetime, timedelta
import uuid
import re

from fastapi import FastAPI, Depends, File, UploadFile, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlmodel import Field, Session, SQLModel, create_engine, select, func
import shutil
import bcrypt
import jwt

# --- Configuration ---
JWT_SECRET = os.environ.get("JWT_SECRET", "your-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

# --- Database Models ---
class AdminUser(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True)
    password_hash: str

class Event(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    slug_empresa: str = Field(index=True)
    slug_evento: str = Field(index=True)
    template_path: str
    created_at: Optional[datetime] = Field(default=None)

class InviteGeneration(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="event.id", index=True)
    created_at: Optional[datetime] = Field(default=None)

sqlite_file_name = "database.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"

engine = create_engine(sqlite_url, connect_args={"check_same_thread": False})

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))

def create_jwt_token(username: str) -> str:
    payload = {
        "sub": username,
        "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS),
        "iat": datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_jwt_token(token: str) -> Optional[str]:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload.get("sub")
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

def init_admin(session: Session):
    admin = session.exec(select(AdminUser).where(AdminUser.username == "admin")).first()
    if not admin:
        admin = AdminUser(username="admin", password_hash=hash_password("admin123"))
        session.add(admin)
        session.commit()
        print("✓ Admin criado: username=admin, password=admin123")

# --- App Lifecycle ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    with Session(engine) as session:
        init_admin(session)
    yield

app = FastAPI(lifespan=lifespan)

# --- Configuration ---
UPLOAD_DIR = "static/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# --- Auth Helpers ---
def get_current_admin(request: Request) -> Optional[str]:
    token = request.cookies.get("auth_token")
    if token:
        return verify_jwt_token(token)
    return None

# --- Routes ---

@app.get("/", response_class=HTMLResponse)
async def landing_page(request: Request, session: Session = Depends(get_session)):
    """Public landing page listing all events"""
    events = session.exec(select(Event)).all()
    events_data = []
    for event in events:
        events_data.append({
            "empresa": event.slug_empresa,
            "evento": event.slug_evento,
            "link": f"/{event.slug_empresa}/{event.slug_evento}",
            "template_url": f"/static/{event.template_path}"
        })
    return templates.TemplateResponse("landing.html", {
        "request": request,
        "events": events_data
    })

@app.get("/admin/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if get_current_admin(request):
        return RedirectResponse(url="/admin", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})

@app.post("/admin/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    session: Session = Depends(get_session)
):
    admin = session.exec(select(AdminUser).where(AdminUser.username == username)).first()
    if not admin or not verify_password(password, admin.password_hash):
        return templates.TemplateResponse("login.html", {"request": request, "error": "Usuário ou senha inválidos"})
    
    token = create_jwt_token(username)
    
    resp = RedirectResponse(url="/admin", status_code=303)
    resp.set_cookie(
        key="auth_token", 
        value=token, 
        httponly=True,
        max_age=JWT_EXPIRATION_HOURS * 3600,
        samesite="lax"
    )
    return resp

@app.get("/admin/logout")
async def logout():
    resp = RedirectResponse(url="/admin/login", status_code=303)
    resp.delete_cookie("auth_token")
    return resp

@app.get("/admin", response_class=HTMLResponse)
async def admin_page(request: Request, session: Session = Depends(get_session)):
    admin_user = get_current_admin(request)
    if not admin_user:
        return RedirectResponse(url="/admin/login", status_code=303)
    
    # Get all events with invite counts
    events = session.exec(select(Event)).all()
    events_data = []
    for event in events:
        count = session.exec(
            select(func.count(InviteGeneration.id)).where(InviteGeneration.event_id == event.id)
        ).one()
        events_data.append({
            "id": event.id,
            "empresa": event.slug_empresa,
            "evento": event.slug_evento,
            "link": f"/{event.slug_empresa}/{event.slug_evento}",
            "convites": count,
            "created_at": event.created_at.strftime("%d/%m/%Y") if event.created_at else "N/A"
        })
    
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "events": events_data,
        "admin": admin_user
    })

def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[\s_-]+', '-', text)
    return text

@app.post("/admin/upload")
async def create_event(
    request: Request,
    company_slug: str = Form(...),
    event_slug: str = Form(...),
    file: UploadFile = File(...),
    session: Session = Depends(get_session)
):
    if not get_current_admin(request):
        raise HTTPException(status_code=401, detail="Não autorizado")
    
    company_slug = slugify(company_slug)
    event_slug = slugify(event_slug)
    
    existing = session.exec(select(Event).where(Event.slug_empresa == company_slug, Event.slug_evento == event_slug)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Evento já existe")

    ext = os.path.splitext(file.filename)[1] or ".png"
    safe_filename = f"{company_slug}_{event_slug}_{uuid.uuid4().hex[:8]}{ext}"
    file_path = os.path.join(UPLOAD_DIR, safe_filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    db_path = f"uploads/{safe_filename}"
    new_event = Event(
        slug_empresa=company_slug, 
        slug_evento=event_slug, 
        template_path=db_path,
        created_at=datetime.utcnow()
    )
    session.add(new_event)
    session.commit()
    
    return RedirectResponse(url="/admin", status_code=303)

@app.delete("/admin/event/{event_id}")
async def delete_event(request: Request, event_id: int, session: Session = Depends(get_session)):
    if not get_current_admin(request):
        raise HTTPException(status_code=401, detail="Não autorizado")
    
    event = session.get(Event, event_id)
    if event:
        file_path = os.path.join("static", event.template_path)
        if os.path.exists(file_path):
            os.remove(file_path)
        # Delete generations first
        gens = session.exec(select(InviteGeneration).where(InviteGeneration.event_id == event_id)).all()
        for g in gens:
            session.delete(g)
        session.delete(event)
        session.commit()
    return {"ok": True}

# --- Public Routes ---

@app.get("/{company_slug}/{event_slug}", response_class=HTMLResponse)
async def editor_page(request: Request, company_slug: str, event_slug: str, session: Session = Depends(get_session)):
    event = session.exec(select(Event).where(Event.slug_empresa == company_slug, Event.slug_evento == event_slug)).first()
    if not event:
        raise HTTPException(status_code=404, detail="Evento não encontrado")
    
    from urllib.parse import quote
    encoded_path = quote(event.template_path, safe='/')
    
    return templates.TemplateResponse("index.html", {
        "request": request, 
        "template_url": f"/static/{encoded_path}",
        "company": company_slug,
        "event": event_slug,
        "event_id": event.id
    })

@app.post("/api/track-generation/{event_id}")
async def track_generation(event_id: int, session: Session = Depends(get_session)):
    event = session.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Evento não encontrado")
    
    gen = InviteGeneration(event_id=event_id, created_at=datetime.utcnow())
    session.add(gen)
    session.commit()
    return {"ok": True}
