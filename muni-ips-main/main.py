from fastapi import FastAPI, Depends, HTTPException, Request, status
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from database import SessionLocal, Device, Personnel, DeviceHistory, SystemUser, Settings, engine, Base
from pydantic import BaseModel
from datetime import datetime, timedelta
from typing import Optional, List
import uvicorn
import requests

# Security Imports
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from passlib.context import CryptContext
from jose import JWTError, jwt

# --- SECURITY CONFIG ---
SECRET_KEY = "tu_clave_secreta_super_segura" # Cambiar en produccion
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 600 # Long session for dev

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)

# --- INITIALIZE APP ---
app = FastAPI(title="Muni Inventory System")

# Init DB
Base.metadata.create_all(bind=engine)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- DEPENDENCIES ---
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- AUTH HELPERS ---
def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password):
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if token is None:
        raise credentials_exception
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    user = db.query(SystemUser).filter(SystemUser.username == username).first()
    if user is None:
        raise credentials_exception
    return user

async def get_current_active_user(current_user: SystemUser = Depends(get_current_user)):
    return current_user

# Helper for optional auth
async def get_current_user_optional(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    if not token:
        return None
    try:
        return await get_current_user(token, db)
    except:
        return None

# --- SEED USERS ---
@app.on_event("startup")
def startup_event():
    db = SessionLocal()
    # Admin
    if not db.query(SystemUser).filter(SystemUser.username == "admin").first():
        admin_user = SystemUser(
            username="admin", 
            hashed_password=get_password_hash("admin123"),
            role="admin",
            full_name="Administrador Sistema"
        )
        db.add(admin_user)
    
    # Viewer
    if not db.query(SystemUser).filter(SystemUser.username == "visor").first():
        viewer_user = SystemUser(
            username="visor", 
            hashed_password=get_password_hash("visor123"),
            role="viewer",
            full_name="Usuario Visualizador"
        )
        db.add(viewer_user)
    
    # Init Default Settings
    if not db.query(Settings).filter(Settings.key_name == "enable_personnel").first():
        db.add(Settings(key_name="enable_personnel", value="true", description="Habilitar módulo de Personal"))

    if not db.query(Settings).filter(Settings.key_name == "enable_patrimonial").first():
        db.add(Settings(key_name="enable_patrimonial", value="true", description="Habilitar código patrimonial"))
    
    if not db.query(Settings).filter(Settings.key_name == "server_ip").first():
        db.add(Settings(key_name="server_ip", value="127.0.0.1", description="Dirección IP del Servidor"))

    db.commit()
    db.close()

# --- PYDANTIC MODELS ---

class Token(BaseModel):
    access_token: str
    token_type: str
    role: str

class DeviceCheckin(BaseModel):
    mac_address: str
    hostname: str
    ip_address: str
    cpu_info: Optional[str] = None
    ram_info: Optional[str] = None
    disk_info: Optional[str] = None
    os_info: Optional[str] = None
    user_logged: Optional[str] = None
    area_suggestion: Optional[str] = None
    ssd_storage: Optional[str] = None
    hdd_storage: Optional[str] = None
    antivirus_status: Optional[str] = None
    antivirus_status: Optional[str] = None
    connection_speed: Optional[float] = None

class DeviceResponse(DeviceCheckin):
    # Include all fields from Checkin + Status + Assignment
    id: int
    area: Optional[str] = None
    last_seen: Optional[datetime] = None
    last_registration_date: Optional[datetime] = None
    manual_status: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    device_type: Optional[str] = None
    location: Optional[str] = None
    assigned_to_personnel_id: Optional[int] = None
    patrimonial_code: Optional[str] = None
    
    class Config:
        from_attributes = True

class DeviceUpdate(BaseModel):
    area: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    device_type: Optional[str] = None
    location: Optional[str] = None
    manual_status: Optional[str] = None
    
# In-memory storage for pending registrations (IP -> {name, area, timestamp})
# In production, use Redis or DB. For this local app, memory is fine.
pending_registrations = {}

class PendingSetup(BaseModel):
    full_name: Optional[str] = None
    dni: Optional[str] = None
    area: str
    patrimonial_code: Optional[str] = None

class AreaUpdate(BaseModel):
    area: str

class PersonnelCreate(BaseModel):
    full_name: str
    dni: Optional[str] = None
    area: str
    role: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    assigned_device_mac: Optional[str] = None

class DeviceUpdate(BaseModel):
    area: Optional[str] = None
    assigned_to_personnel_id: Optional[int] = None
    patrimonial_code: Optional[str] = None

class PersonnelResponse(PersonnelCreate):
    id: int
    class Config:
        from_attributes = True

class SystemUserCreate(BaseModel):
    username: str
    password: str
    full_name: str
    role: str # admin, viewer

class SystemUserResponse(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    created_at: datetime
    class Config:
        from_attributes = True

class SettingUpdate(BaseModel):
    value: str

class SettingResponse(BaseModel):
    key_name: str
    value: str
    description: Optional[str] = None
    class Config:
        from_attributes = True

# --- AUTH ENDPOINTS ---

@app.post("/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(SystemUser).filter(SystemUser.username == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username, "role": user.role}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer", "role": user.role}

@app.get("/users/me")
async def read_users_me(current_user: SystemUser = Depends(get_current_active_user)):
    return {"username": current_user.username, "role": current_user.role, "full_name": current_user.full_name}

# --- DEVICE ENDPOINTS ---

@app.post("/api/checkin")
def checkin_device(device_data: DeviceCheckin, request: Request, db: Session = Depends(get_db)):
    """Recibe datos del agente instalado en la PC."""
    client_ip = request.client.host
    
    # Check for pending registration by IP
    pending_data = pending_registrations.pop(client_ip, None) # Get and remove
    
    # Fallback: If agent connects via LAN IP (e.g. 192.168...) but user registered via localhost (127.0.0.1)
    if not pending_data and client_ip != "127.0.0.1":
         pending_data = pending_registrations.pop("127.0.0.1", None)
         if not pending_data:
             # Try IPv6 localhost just in case
             pending_data = pending_registrations.pop("::1", None)
    
    device = db.query(Device).filter(Device.mac_address == device_data.mac_address).first()
    
    if not device:
        device = Device()
        device.mac_address = device_data.mac_address
        # ... (rest of creation)
        device.hostname = device_data.hostname
        device.ip_address = device_data.ip_address
        device.cpu_info = device_data.cpu_info
        device.ram_info = device_data.ram_info
        device.disk_info = device_data.disk_info
        device.os_info = device_data.os_info
        device.user_logged = device_data.user_logged
        device.last_seen = datetime.now()
        
        # Set additional fields if provided
        if device_data.ssd_storage: device.ssd_storage = device_data.ssd_storage
        if device_data.hdd_storage: device.hdd_storage = device_data.hdd_storage
        if device_data.antivirus_status: device.antivirus_status = device_data.antivirus_status
        if device_data.connection_speed: device.connection_speed = device_data.connection_speed
            
        db.add(device)
    else:
        # Update existing
        device.hostname = device_data.hostname
        device.ip_address = device_data.ip_address
        device.cpu_info = device_data.cpu_info
        device.ram_info = device_data.ram_info
        device.disk_info = device_data.disk_info
        device.os_info = device_data.os_info
        device.user_logged = device_data.user_logged
        device.last_seen = datetime.now()
        
        if device_data.ssd_storage: device.ssd_storage = device_data.ssd_storage
        if device_data.hdd_storage: device.hdd_storage = device_data.hdd_storage
        if device_data.antivirus_status: device.antivirus_status = device_data.antivirus_status
        if device_data.connection_speed: device.connection_speed = device_data.connection_speed
        
    db.commit()
    db.refresh(device) # Refresh to get ID if new

    # --- AUTO-REGISTER from Pending Data (Run for BOTH New and Existing) ---
    # Moved here so it applies even if device already existed!
    if pending_data:
        # 1. Capture old state for logs
        old_area = device.area
        current_owner_name = "Sin Asignar"
        if device.assigned_to_personnel_id:
            old_p = db.query(Personnel).filter(Personnel.id == device.assigned_to_personnel_id).first()
            if old_p: current_owner_name = old_p.full_name

        # 2. Apply Changes
        device.area = pending_data['area']
        device.last_registration_date = datetime.now()
        
        # Asset Tag Logic (Only update if empty - "Single Registration")
        if pending_data.get('patrimonial_code') and not device.patrimonial_code:
            device.patrimonial_code = pending_data.get('patrimonial_code')

        # Check Personnel Setting
        personnel_setting = db.query(Settings).filter(Settings.key_name == "enable_personnel").first()
        is_personnel_active = personnel_setting.value == 'true' if personnel_setting else True

        new_person_name = "" # Helper for logs

        if is_personnel_active:
            # Create personnel link
            new_person = Personnel(
                full_name=pending_data['full_name'],
                dni=pending_data.get('dni'),
                area=pending_data['area'],
                role="Usuario General",
                assigned_device_mac=device.mac_address
            )
            db.add(new_person)
            
            # CRITICAL: Flush to get the new_person.id
            db.flush() 
            device.assigned_to_personnel_id = new_person.id
            new_person_name = new_person.full_name
        else:
            # If disabled, do NOT touch personnel assignment
            # Should we clear it? User says "tampoco de usuario a anonimo", implying preserve existing?
            # But if it's a NEW setup, it remains None.
            new_person_name = "N/A (Module Disabled)"
        
        # 3. Log History
        user_name = "Setup/Auto"
        
        if old_area != device.area:
            log_device_history(db, device.mac_address, "area_change", old_area, device.area, user_name)
            
        if is_personnel_active:
            log_device_history(db, device.mac_address, "assignment_change", current_owner_name, new_person_name, user_name)

        # Re-commit to save person and device updates
        db.commit()
        db.refresh(device)

    # Logic for Periodic Re-verification (e.g., every 3 months = 90 days)
    requires_setup = False
    
    # If we just consumed pending data, we are setup!
    if pending_data:
        requires_setup = False
    else:
        now = datetime.now()
        if not device.last_registration_date:
            # Never registered properly or migration
            requires_setup = True
        elif (now - device.last_registration_date).days > 90:
            # Expired, requires re-verification
            requires_setup = True

        # If area is "Sin Asignar", force setup regardless of date
        if device.area == "Sin Asignar":
            requires_setup = True
        
    return {"status": "ok", "area": device.area, "requires_setup": requires_setup}

@app.post("/api/pending-setup")
def register_pending_setup(data: PendingSetup, request: Request):
    """Stores registration intent from Setup Page before Agent runs"""
    client_ip = request.client.host
    pending_registrations[client_ip] = {
        "full_name": data.full_name,
        "dni": data.dni,
        "area": data.area,
        "patrimonial_code": data.patrimonial_code,
        "timestamp": datetime.now()
    }
    return {"status": "pending", "ip": client_ip, "message": "Waiting for agent checkin"}

@app.get("/api/device-check-status")
def check_device_status(request: Request, db: Session = Depends(get_db)):
    """Check if device (by IP) has already registered asset tag"""
    client_ip = request.client.host
    # This is a bit weak since IPs change, but it's the best we have for the Web Setup page 
    # before the Agent runs.
    device = db.query(Device).filter(Device.ip_address == client_ip).first()
    
    has_patrimonial = False
    if device and device.patrimonial_code:
        has_patrimonial = True
        
    return {"has_patrimonial": has_patrimonial}

@app.get("/api/devices", response_model=List[DeviceResponse])
def get_devices(db: Session = Depends(get_db)):
    return db.query(Device).all()

@app.put("/api/devices/{mac_address}/area")
def update_area(mac_address: str, area_data: AreaUpdate, 
                current_user: Optional[SystemUser] = Depends(get_current_user_optional), # Optional Auth for Setup
                db: Session = Depends(get_db)):
    
    # Logic: If it comes from Setup Page (No Auth), enforce 3-month rule restriction
    # If it comes from Admin Dashboard (Auth Admin), allow override.

    device = db.query(Device).filter(Device.mac_address == mac_address).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    is_admin = current_user and current_user.role == 'admin'
    
    # CHECK RESTRICTION (90 Days)
    if not is_admin:
        # If device has an area assigned, check if it's eligible for re-registration
        if device.area != "Sin Asignar" and device.last_registration_date:
             days_since = (datetime.now() - device.last_registration_date).days
             if days_since < 90:
                 raise HTTPException(status_code=403, detail=f"Este equipo ya se encuentra registrado. Próxima verificación en {90 - days_since} días.")
        
        # If allowable (either > 90 days, or Area="Sin Asignar", or last_reg is None), proceed.
    
    old_area = device.area
    device.area = area_data.area
    device.last_registration_date = datetime.now() # Update registration timer
    
    # Log Change
    user_name = current_user.username if current_user else "Setup/System"
    # Log even if it seems same? No, only if changed. But if old was 'Sin Asignar' and new is 'Sin Asignar', no need.
    if old_area != device.area:
        print(f"DEBUG LOG: Changing area from {old_area} to {device.area} for {mac_address} by {user_name}")
        log_device_history(db, mac_address, "area_change", old_area, device.area, user_name)

    db.commit()
    return {"status": "updated", "new_area": device.area}



@app.put("/api/devices/{mac_address}")
def update_device(mac_address: str, update_data: DeviceUpdate, db: Session = Depends(get_db), current_user: SystemUser = Depends(get_current_active_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")
    
    device = db.query(Device).filter(Device.mac_address == mac_address).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    user_name = current_user.username
    updates = update_data.model_dump(exclude_unset=True)
    
    # 1. Update Area
    if 'area' in updates:
        new_area = updates['area']
        if new_area != device.area:
            log_device_history(db, mac_address, "area_change", device.area, new_area, user_name)
            device.area = new_area
            
    # 2. Update Personnel Assignment
    if 'assigned_to_personnel_id' in updates:
        new_pid = updates['assigned_to_personnel_id']
        old_pid = device.assigned_to_personnel_id
        
        # Only process if change occurred
        if new_pid != old_pid:
            # Resolve Old Name
            old_p_name = "Sin Asignar"
            if old_pid is not None:
                op = db.query(Personnel).filter(Personnel.id == old_pid).first()
                if op: old_p_name = op.full_name
            
            # Resolve New Name
            new_p_name = "Sin Asignar"
            if new_pid is not None:
                np = db.query(Personnel).filter(Personnel.id == new_pid).first()
                if np: new_p_name = np.full_name
            
            log_device_history(db, mac_address, "assignment_change", old_p_name, new_p_name, user_name)
            device.assigned_to_personnel_id = new_pid

    # 3. Update Patrimonial Assignment
    if 'patrimonial_code' in updates:
        device.patrimonial_code = updates['patrimonial_code']

    # 4. Other fields
    if 'notes' in updates: device.notes = updates['notes']
    if 'tags' in updates: device.tags = updates['tags']
    if 'device_type' in updates: device.device_type = updates['device_type']
    if 'location' in updates: device.location = updates['location']
    if 'manual_status' in updates: device.manual_status = updates['manual_status']

    db.commit()
    return {"status": "updated"}

@app.delete("/api/devices/{mac_address}")
def delete_device(mac_address: str, 
                  current_user: SystemUser = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    device = db.query(Device).filter(Device.mac_address == mac_address).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    # 1. Unlink Personnel (Set foreign keys to NULL)
    # Check if any personnel is assigned TO this device
    assigned_personnel = db.query(Personnel).filter(Personnel.assigned_device_mac == mac_address).all()
    for person in assigned_personnel:
        person.assigned_device_mac = None
    
    # 2. Delete History (Cascade manually)
    db.query(DeviceHistory).filter(DeviceHistory.device_mac_address == mac_address).delete()
    
    # 3. Delete Device
    db.delete(device)
    db.commit()
    return {"status": "deleted"}

@app.post("/api/devices/{mac_address}/assign")
def assign_device_to_personnel(mac_address: str, assignment: dict, 
                               current_user: SystemUser = Depends(get_current_active_user), # PROTECTED
                               db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")

    device = db.query(Device).filter(Device.mac_address == mac_address).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    personnel_id = assignment.get('personnel_id')
    personnel = db.query(Personnel).filter(Personnel.id == personnel_id).first()
    if not personnel:
        raise HTTPException(status_code=404, detail="Personnel not found")
    
    # Get old personnel name
    old_emp_name = "Sin Asignar"
    if device.assigned_to_personnel_id:
        old_emp = db.query(Personnel).filter(Personnel.id == device.assigned_to_personnel_id).first()
        if old_emp:
            old_emp_name = old_emp.full_name

    device.assigned_to_personnel_id = personnel_id
    personnel.assigned_device_mac = mac_address
    
    # Log History
    log_device_history(db, mac_address, "assignment_change", old_emp_name, personnel.full_name, current_user.username)

    db.commit()
    return {"status": "assigned", "personnel": personnel.full_name}

# --- HISTORY ---

class HistoryResponse(BaseModel):
    id: int
    device_mac_address: str
    action: str
    old_value: Optional[str]
    new_value: Optional[str]
    changed_by: Optional[str]
    timestamp: datetime
    
    class Config:
        from_attributes = True

@app.get("/api/history", response_model=List[HistoryResponse])
def get_device_history(mac: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(DeviceHistory)
    if mac:
        query = query.filter(DeviceHistory.device_mac_address == mac)
    return query.order_by(DeviceHistory.timestamp.desc()).all()

def log_device_history(db: Session, mac: str, action: str, old: str, new: str, user: str):
    # Just add to session. Caller handles commit.
    history = DeviceHistory(
        device_mac_address=mac,
        action=action,
        old_value=str(old) if old is not None else "N/A",
        new_value=str(new) if new is not None else "N/A",
        changed_by=user,
        timestamp=datetime.now()
    )
    db.add(history)

# --- PERSONNEL ---

@app.post("/api/personnel", response_model=PersonnelResponse)
def create_personnel(person: PersonnelCreate, 
                     current_user: Optional[SystemUser] = Depends(get_current_user_optional), # Allow public for Setup
                     db: Session = Depends(get_db)):
    
    # Authenticated users must be Admin. Public users (Setup) act implicitly.
    if current_user and current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")

    db_person = Personnel(
        full_name=person.full_name,
        dni=person.dni,
        area=person.area,
        role=person.role,
        email=person.email,
        phone=person.phone,
        assigned_device_mac=person.assigned_device_mac
    )
    db.add(db_person)
    db.commit()
    db.refresh(db_person)

    # Logic to link Device BACK to Personnel (Bi-directional) and Log History
    if person.assigned_device_mac:
        device = db.query(Device).filter(Device.mac_address == person.assigned_device_mac).first()
        if device:
            # 1. Capture Old Assignment for History
            current_owner_name = "Sin Asignar"
            if device.assigned_to_personnel_id:
                old_p = db.query(Personnel).filter(Personnel.id == device.assigned_to_personnel_id).first()
                if old_p: current_owner_name = old_p.full_name
            
            # 2. Update Device Link
            device.assigned_to_personnel_id = db_person.id
            
            # 3. Log History
            # Only log if there was a real change (though here we are creating new personnel, so it's always a change)
            user_name = current_user.username if current_user else "Setup/System"
            log_device_history(db, person.assigned_device_mac, "assignment_change", current_owner_name, person.full_name, user_name)
            
            db.commit()

    return db_person

class BulkDeleteRequest(BaseModel):
    mac_addresses: List[str]

@app.post("/api/devices/bulk-delete")
def bulk_delete_devices(data: BulkDeleteRequest, 
                        current_user: SystemUser = Depends(get_current_active_user),
                        db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    deleted_count = 0
    errors = []
    
    for mac in data.mac_addresses:
        device = db.query(Device).filter(Device.mac_address == mac).first()
        if not device:
            errors.append(f"Device {mac} not found")
            continue
        
        # 1. Unlink Personnel
        assigned_personnel = db.query(Personnel).filter(Personnel.assigned_device_mac == mac).all()
        for person in assigned_personnel:
            person.assigned_device_mac = None
        
        # 2. Delete History
        db.query(DeviceHistory).filter(DeviceHistory.device_mac_address == mac).delete()
        
        # 3. Delete Device
        db.delete(device)
        deleted_count += 1
    
    db.commit()
    return {"status": "completed", "deleted_count": deleted_count, "errors": errors}

@app.get("/api/personnel", response_model=List[PersonnelResponse])
def get_personnel(db: Session = Depends(get_db)):
    return db.query(Personnel).all()

@app.delete("/api/personnel/{person_id}")
def delete_personnel(person_id: int, 
                     current_user: SystemUser = Depends(get_current_active_user),
                     db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    person = db.query(Personnel).filter(Personnel.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Personnel not found")
    
    # Unlink devices first to avoid constraint errors if any (though usually nullable)
    # Personnel has assigned_device relationship.
    # If a device is assigned TO this person, we should clear that assignment.
    devices = db.query(Device).filter(Device.assigned_to_personnel_id == person_id).all()
    for d in devices:
        d.assigned_to_personnel_id = None
    
    db.delete(person)
    db.commit()
    return {"status": "deleted"}

class BulkDeletePersonnelRequest(BaseModel):
    personnel_ids: List[int]

@app.post("/api/personnel/bulk-delete")
def bulk_delete_personnel(data: BulkDeletePersonnelRequest, 
                          current_user: SystemUser = Depends(get_current_active_user),
                          db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    deleted_count = 0
    errors = []
    
    for pid in data.personnel_ids:
        person = db.query(Personnel).filter(Personnel.id == pid).first()
        if not person:
            errors.append(f"Personnel ID {pid} not found")
            continue
        
        # 1. Unlink Devices (Set assigned_to_personnel_id = None)
        devices = db.query(Device).filter(Device.assigned_to_personnel_id == pid).all()
        for d in devices:
            d.assigned_to_personnel_id = None
            
        # 2. Delete Personnel
        db.delete(person)
        deleted_count += 1
    
    db.commit()
    return {"status": "completed", "deleted_count": deleted_count, "errors": errors}

# --- SYSTEM USERS ---

@app.post("/api/users", response_model=SystemUserResponse)
def create_system_user(user: SystemUserCreate, 
                       current_user: SystemUser = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # Check if exists
    if db.query(SystemUser).filter(SystemUser.username == user.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")

    new_user = SystemUser(
        username=user.username,
        hashed_password=get_password_hash(user.password),
        full_name=user.full_name,
        role=user.role
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.get("/api/users", response_model=List[SystemUserResponse])
def get_system_users(current_user: SystemUser = Depends(get_current_active_user), db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    return db.query(SystemUser).all()

@app.delete("/api/users/{user_id}")
def delete_system_user(user_id: int, 
                       current_user: SystemUser = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    user_to_delete = db.query(SystemUser).filter(SystemUser.id == user_id).first()
    if not user_to_delete:
        raise HTTPException(status_code=404, detail="User not found")
    
    if user_to_delete.id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")

    db.delete(user_to_delete)
    db.commit()
    return {"status": "deleted"}

# --- SETTINGS ---

@app.get("/api/settings", response_model=List[SettingResponse])
def get_settings(db: Session = Depends(get_db)):
    return db.query(Settings).all()

@app.put("/api/settings/{key}", response_model=SettingResponse)
def update_setting(key: str, setting: SettingUpdate, 
                   current_user: SystemUser = Depends(get_current_active_user),
                   db: Session = Depends(get_db)):
    if current_user.role != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized")
    
    db_setting = db.query(Settings).filter(Settings.key_name == key).first()
    if not db_setting:
        db_setting = Settings(key_name=key, value=setting.value)
        db.add(db_setting)
    else:
        db_setting.value = setting.value
        
    db.commit()
    db.refresh(db_setting)
    return db_setting

# --- AREAS ---
AREAS_LIST = [
    "UNIDAD DE TRÁMITE DOCUMENTARIO Y ARCHIVO", "PROCURADURIA PÚBLICA MUNICIPAL", "DIVISION DE DEFENSA CIVIL",
    "DIVISION PROGRAMA DE VASO DE LECHE", "GERENCIA MUNICIPAL", "OFICINA GENERAL DE SECRETARIA",
    "UNIDAD DE RR.PP E IMAGEN INSTITUCIONAL", "OFICINA GENERAL DE ADMINISTRACION Y FINANZAS",
    "OFICINA GENERAL DE ADMINISTRACION TRIBUTARIA", "OFICINA GENERAL DE ASESORIA JURIDICA",
    "OFICINA GENERAL DE PLANIFICACION PRESUPUESTO Y RACIONALIZACION", "UNIDAD DE PERSONAL",
    "UNIDAD DE TESORERIA", "UNIDAD DE ABASTECIMIENTO Y CONTROL PATRIMONIAL", "UNIDAD DE CONTABILIDAD",
    "UNIDAD DE SISTEMAS", "UNIDAD DE COBRANZAS COACTIVAS",
    "UNIDAD DE PLANIFICACION, RACIONALIZACION Y ESTADISTICA",
    "GERENCIA DE SERVICIOS A LA CIUDAD, AMBIENTE Y SEGURIDAD PÚBLICA",
    "SUB GERENCIA DE DESARROLLO HUMANO Y PARTICIPACION VECINAL", "GERENCIA DE INVERSION PÚBLICA",
    "GERENCIA DE DESARROLLO SOCIAL Y ECONOMICO", "SUB GERENCIA DE INVERSION DE OBRAS PRIVADAS",
    "SUB GERENCIA DE REGISTRO CIVIL", "CORREDOR TURISTICO Y HUMEDALES",
    "SERVICIOS GENERALES Y MANTENIMIENTO", "GERENCIA DE DESARROLLO URBANO Y TRANSPORTE",
    "ORGANO DE CONTROL INSTITUCIONAL", "REGULARIZACIÓN DE ESTADO CIVIL", "ALCALDIA",
    "SUB GERENCIA DE PLANTEAMIENTO URBANO Y CATASTRO", "DEFENSORIA DEL VECINO",
    "INSTITUTO VIAL PROVINCIAL", "SUB GERENCIA DE ESTUDIOS Y FORMULACIÓN DE PROYECTOS",
    "SUB GERENCIA DE INVERSIÓN DE OBRAS PÚBLICAS", "AUDITORIO", "MESA DE PARTES",
    "SUB GERENCIA DE SEGURIDAD PÚBLICA", "PARQUE ZONAL",
    "CENTRO DE FAENAMIENTO DE ANIMALES DE ABASTO", "DIVISION SISFOH",
    "SUB GERENCIA AMBIENTAL MUNICIPAL", "DIVISION DE LIMPIEZA PÚBLICA",
    "DIVISION DE PARQUES Y JARDINES", "DIVISION DE SERENAZGO", "DIVISION DE POLICIA MUNICIPAL",
    "SUB GERENCIA DE TRANSPORTE Y SEGURIDAD VIAL", "DIVISION DE TRANSPORTE Y TRANSITO",
    "DIVISION DE LICENCIAS Y CONTROL DE VEHICULOS MENORES", "DIVISION DE FISCALIZACION AL TRANSPORTE",
    "DIVISION DEMUNA", "DIVISION OMAPED", "DIVISION CIAM", "DIVISION DE PARTICIPACION VECINAL",
    "DIVISION DE SALUD, EDUCACION Y DEPORTE", "SUB GERENCIA DE DESARROLLO ECONOMICO",
    "ESTADIO MUNICIPAL", "CENTRO CULTURAL MUNICIPAL", "DIVISION DE COMERCIALIZACION",
    "MERCADO MUNICIPAL", "DIVISION DE TURISMO", "DIVISION DE FOMENTO A LA MICRO Y PEQUEÑA EMPRESA",
    "SUB GERENCIA DE PROGRAMAS ASISTENCIALES DE LUCHA CONTRA LA POBREZA", "DIVISION DE COMEDORES",
    "AREA DE REMUNERACION", "AREA DE ESCALAFON Y CONTROL", "AREA DE BIENESTAR SOCIAL",
    "AREA DE CONTROL PATRIMONIAL", "AREA DE ALMACEN", "UNIDAD DE REGISTRO Y RECAUDACION TRIBUTARIA",
    "UNIDAD DE FISCALIZACION", "UNIDAD DE PRESUPUESTO",
    "UNIDAD DE PROGRAMACION MULTIANUAL DE INVERSIONES", "ADMINISTRACION PUBLICA MERCADO 2",
    "BORDE COSTERO"
]

@app.get("/api/areas")
def get_areas():
    return AREAS_LIST

@app.get("/api/lookup-dni/{dni}")
def lookup_dni(dni: str):
    """Lookup DNI from external API (Peru RENIEC)"""
    try:
        url = f"https://api.apis.net.pe/v1/dni?numero={dni}"
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            full_name = f"{data.get('nombres', '')} {data.get('apellidoPaterno', '')} {data.get('apellidoMaterno', '')}".strip()
            return {"full_name": full_name, "dni": dni}
        else:
            raise HTTPException(status_code=404, detail="DNI not found or API error")
    except requests.RequestException as e:
        raise HTTPException(status_code=500, detail=f"Error connecting to DNI API: {str(e)}")

# --- STATIC & HTML ---
app.mount("/static", StaticFiles(directory="static"), name="static")
from fastapi.responses import FileResponse

@app.get("/")
async def read_root(): return FileResponse('static/setup.html')

@app.get("/dashboard")
async def read_dashboard(): return FileResponse('static/dashboard.html')

@app.get("/login")
async def read_login(): return FileResponse('static/login.html')

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)
