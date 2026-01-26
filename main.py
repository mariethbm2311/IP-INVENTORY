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

# Importaciones de Seguridad
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from passlib.context import CryptContext
from jose import JWTError, jwt

# --- CONFIGURACIÓN DE SEGURIDAD ---
SECRET_KEY = "tu_clave_secreta_super_segura" # Cambiar en produccion
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 600 

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)

# --- INICIALIZAR APP ---
app = FastAPI(title="Muni Inventory System")

# Inicializar BD
Base.metadata.create_all(bind=engine)

# Configuración CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- DEPENDENCIAS ---
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- AUTENTICACIÓN ---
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


async def get_current_user_optional(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    if not token:
        return None
    try:
        return await get_current_user(token, db)
    except:
        return None

# --- USUARIOS  ---
@app.on_event("startup")
def startup_event():
    db = SessionLocal()
    # Administrador
    if not db.query(SystemUser).filter(SystemUser.username == "admin").first():
        admin_user = SystemUser(
            username="admin", 
            hashed_password=get_password_hash("admin123"),
            role="admin",
            full_name="Administrador Sistema"
        )
        db.add(admin_user)
    
    # Visualizador
    if not db.query(SystemUser).filter(SystemUser.username == "visor").first():
        viewer_user = SystemUser(
            username="visor", 
            hashed_password=get_password_hash("visor123"),
            role="viewer",
            full_name="Usuario Visualizador"
        )
        db.add(viewer_user)
    
    # Inicializar Configuraciones Por Defecto
    if not db.query(Settings).filter(Settings.key_name == "enable_personnel").first():
        db.add(Settings(key_name="enable_personnel", value="true", description="Habilitar módulo de Personal"))

    if not db.query(Settings).filter(Settings.key_name == "enable_patrimonial").first():
        db.add(Settings(key_name="enable_patrimonial", value="true", description="Habilitar código patrimonial"))
    
    if not db.query(Settings).filter(Settings.key_name == "server_ip").first():
        db.add(Settings(key_name="server_ip", value="127.0.0.1", description="Dirección IP del Servidor"))

    if not db.query(Settings).filter(Settings.key_name == "dni_api_token").first():
        db.add(Settings(key_name="dni_api_token", value="", description="Token API DNI (apis.net.pe)"))

    db.commit()
    db.close()

# --- MODELOS PYDANTIC ---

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
    connection_speed: Optional[float] = None
    device_type: Optional[str] = "Desktop"
    manual_status: Optional[str] = "auto"

class DeviceResponse(DeviceCheckin):
    id: int
    area: Optional[str] = None
    last_seen: Optional[datetime] = None
    last_registration_date: Optional[datetime] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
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
    assigned_to_personnel_id: Optional[int] = None
    patrimonial_code: Optional[str] = None
    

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

# --- ENDPOINTS DE AUTENTICACIÓN ---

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
 
    pending_data = pending_registrations.pop(client_ip, None) 

    if not pending_data and client_ip != "127.0.0.1":
         pending_data = pending_registrations.pop("127.0.0.1", None)
         if not pending_data:
             
             pending_data = pending_registrations.pop("::1", None)
    
    device = db.query(Device).filter(Device.mac_address == device_data.mac_address).first()
    
    if not device:
        device = Device()
        device.mac_address = device_data.mac_address
        
        device.hostname = device_data.hostname
        device.ip_address = device_data.ip_address
        device.cpu_info = device_data.cpu_info
        device.ram_info = device_data.ram_info
        device.disk_info = device_data.disk_info
        device.os_info = device_data.os_info
        device.user_logged = device_data.user_logged
        device.last_seen = datetime.now()
        
        
        device.device_type = device_data.device_type
        if device_data.manual_status: device.manual_status = device_data.manual_status

        
        if device_data.ssd_storage: device.ssd_storage = device_data.ssd_storage
        if device_data.hdd_storage: device.hdd_storage = device_data.hdd_storage
        if device_data.antivirus_status: device.antivirus_status = device_data.antivirus_status
        if device_data.connection_speed: device.connection_speed = device_data.connection_speed
            
        db.add(device)
    else:
        
        device.hostname = device_data.hostname
        device.ip_address = device_data.ip_address
        device.cpu_info = device_data.cpu_info
        device.ram_info = device_data.ram_info
        device.disk_info = device_data.disk_info
        device.os_info = device_data.os_info
        device.user_logged = device_data.user_logged
        device.last_seen = datetime.now()
        
        if device_data.device_type: device.device_type = device_data.device_type
        if device_data.manual_status: device.manual_status = device_data.manual_status
        
        if device_data.ssd_storage: device.ssd_storage = device_data.ssd_storage
        if device_data.hdd_storage: device.hdd_storage = device_data.hdd_storage
        if device_data.antivirus_status: device.antivirus_status = device_data.antivirus_status
        if device_data.connection_speed: device.connection_speed = device_data.connection_speed
        
    db.commit()
    db.refresh(device) 

    
    if pending_data:
        
        old_area = device.area
        current_owner_name = "Sin Asignar"
        if device.assigned_to_personnel_id:
            old_p = db.query(Personnel).filter(Personnel.id == device.assigned_to_personnel_id).first()
            if old_p: current_owner_name = old_p.full_name

        
        device.area = pending_data['area']
        device.last_registration_date = datetime.now()
        
        
        if pending_data.get('patrimonial_code') and not device.patrimonial_code:
            device.patrimonial_code = pending_data.get('patrimonial_code')

        
        personnel_setting = db.query(Settings).filter(Settings.key_name == "enable_personnel").first()
        is_personnel_active = personnel_setting.value == 'true' if personnel_setting else True

        new_person_name = "" 

        if is_personnel_active:
            
            new_person = Personnel(
                full_name=pending_data['full_name'],
                dni=pending_data.get('dni'),
                area=pending_data['area'],
                role="Usuario General",
                assigned_device_mac=device.mac_address
            )
            db.add(new_person)
            
            db.flush() 
            device.assigned_to_personnel_id = new_person.id
            new_person_name = new_person.full_name
        else:
            
            new_person_name = "N/A (Módulo Deshabilitado)"
        
        
        user_name = "Setup/Auto"
        
        if old_area != device.area:
            log_device_history(db, device.mac_address, "area_change", old_area, device.area, user_name)
            
        if is_personnel_active:
            log_device_history(db, device.mac_address, "assignment_change", current_owner_name, new_person_name, user_name)

        db.commit()
        db.refresh(device)

    
    requires_setup = False
    
    
    if pending_data:
        requires_setup = False
    else:
        now = datetime.now()
        if not device.last_registration_date:
            
            requires_setup = True
        elif (now - device.last_registration_date).days > 90:
            requires_setup = True

        if device.area == "Sin Asignar":
            requires_setup = True
        
    return {"status": "ok", "area": device.area, "requires_setup": requires_setup}

@app.post("/api/pending-setup")
def register_pending_setup(data: PendingSetup, request: Request):
    """Almacena intención de registro desde Página de Configuración antes de que corra el Agente"""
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
    """Verificar si dispositivo (por IP) ya registró código patrimonial"""
    client_ip = request.client.host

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
                current_user: Optional[SystemUser] = Depends(get_current_user_optional), 
                db: Session = Depends(get_db)):
    
   

    device = db.query(Device).filter(Device.mac_address == mac_address).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    is_admin = current_user and current_user.role == 'admin'
    
    
    if not is_admin:
        
        if device.area != "Sin Asignar" and device.last_registration_date:
             days_since = (datetime.now() - device.last_registration_date).days
             if days_since < 90:
                 raise HTTPException(status_code=403, detail=f"Este equipo ya se encuentra registrado. Próxima verificación en {90 - days_since} días.")
        
        
    
    old_area = device.area
    device.area = area_data.area
    device.last_registration_date = datetime.now()
    
    # Registrar Cambio
    user_name = current_user.username if current_user else "Setup/System"
    # Registrar aunque parezca igual? No, solo si cambió. Pero si viejo era 'Sin Asignar' y nuevo es 'Sin Asignar', no es necesario.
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
    
    # 1. Actualizar Área
    if 'area' in updates:
        new_area = updates['area']
        if new_area != device.area:
            log_device_history(db, mac_address, "area_change", device.area, new_area, user_name)
            device.area = new_area
            
    # 2. Actualizar Asignación de Personal
    if 'assigned_to_personnel_id' in updates:
        new_pid = updates['assigned_to_personnel_id']
        old_pid = device.assigned_to_personnel_id
        
        # Solo procesar si ocurrió cambio
        if new_pid != old_pid:
            # Resolver Nombre Anterior
            old_p_name = "Sin Asignar"
            if old_pid is not None:
                op = db.query(Personnel).filter(Personnel.id == old_pid).first()
                if op: old_p_name = op.full_name
            
            # Resolver Nombre Nuevo
            new_p_name = "Sin Asignar"
            if new_pid is not None:
                np = db.query(Personnel).filter(Personnel.id == new_pid).first()
                if np: new_p_name = np.full_name
            
            log_device_history(db, mac_address, "assignment_change", old_p_name, new_p_name, user_name)
            device.assigned_to_personnel_id = new_pid

    # 3. Actualizar Asignación Patrimonial
    if 'patrimonial_code' in updates:
        device.patrimonial_code = updates['patrimonial_code']

    # 4. Otros campos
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
    
    
    assigned_personnel = db.query(Personnel).filter(Personnel.assigned_device_mac == mac_address).all()
    for person in assigned_personnel:
        person.assigned_device_mac = None
    
    db.query(DeviceHistory).filter(DeviceHistory.device_mac_address == mac_address).delete()
    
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
    
    # Obtener nombre de personal anterior
    old_emp_name = "Sin Asignar"
    if device.assigned_to_personnel_id:
        old_emp = db.query(Personnel).filter(Personnel.id == device.assigned_to_personnel_id).first()
        if old_emp:
            old_emp_name = old_emp.full_name

    device.assigned_to_personnel_id = personnel_id
    personnel.assigned_device_mac = mac_address
    
    # Registrar Historial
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
    # Solo agregar a sesión. El llamador maneja el commit.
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
                     current_user: Optional[SystemUser] = Depends(get_current_user_optional),
                     db: Session = Depends(get_db)):
    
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

   
    if person.assigned_device_mac:
        device = db.query(Device).filter(Device.mac_address == person.assigned_device_mac).first()
        if device:
            #  Capturar Asignación Antigua para Historial
            current_owner_name = "Sin Asignar"
            if device.assigned_to_personnel_id:
                old_p = db.query(Personnel).filter(Personnel.id == device.assigned_to_personnel_id).first()
                if old_p: current_owner_name = old_p.full_name
            
            #  Actualizar Enlace de Dispositivo
            device.assigned_to_personnel_id = db_person.id
            
            #  Registrar Historial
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
        
        # Desvincular Personal
        assigned_personnel = db.query(Personnel).filter(Personnel.assigned_device_mac == mac).all()
        for person in assigned_personnel:
            person.assigned_device_mac = None
        
        # Eliminar Historial
        db.query(DeviceHistory).filter(DeviceHistory.device_mac_address == mac).delete()
        
        # Eliminar Dispositivo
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
          
        devices = db.query(Device).filter(Device.assigned_to_personnel_id == pid).all()
        for d in devices:
            d.assigned_to_personnel_id = None
            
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
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    if user_to_delete.id == current_user.id:
        raise HTTPException(status_code=400, detail="No puedes eliminarte a ti mismo")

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

# --- CONFIGURACIÓN DE API ---
DNI_API_URL = "https://api.consultasperu.com/api/v1/query"
DNI_API_TOKEN = "3a107bbac572e9f71bdce73bd69909c72d4fdff8e6e9beacebf5aaaea3706e17"

@app.get("/api/lookup-dni/{dni}")
def lookup_dni(dni: str, db: Session = Depends(get_db)):
    """Buscar DNI desde API externa (consultasperu.com)"""
    try:
        
        payload = {
            'token': DNI_API_TOKEN,
            'type_document': 'dni',
            'document_number': dni
        }
        
        response = requests.post(DNI_API_URL, data=payload, timeout=10)
        
        if response.status_code == 200:
            result = response.json()
            if result.get('success'):
                data = result.get('data', {})
                full_name = f"{data.get('name', '')} {data.get('first_last_name', '')} {data.get('second_last_name', '')}".strip()
                return {"full_name": full_name, "dni": dni}
            else:
                 raise HTTPException(status_code=404, detail=result.get('message', "DNI not found"))
        else:
            raise HTTPException(status_code=response.status_code, detail="API provider error")

    except requests.RequestException as e:
        raise HTTPException(status_code=500, detail=f"Error connecting to DNI API: {str(e)}")

# --- IMPORTACIONES EXPORTACIÓN EXCEL ---
import openpyxl
from openpyxl.styles import Font, PatternFill
from fastapi.responses import FileResponse
import tempfile
import os

@app.get("/api/reports/devices-excel")
def export_devices_excel(db: Session = Depends(get_db)):
    #  Obtener Datos
    devices = db.query(Device).all()
    
    # Crear Libro de Trabajo
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inventario de Equipos"
    
    # Definir Encabezados
    headers = [
        "Hostname", "IP Address", "MAC Address", "Área", 
        "Usuario Asignado", "Ult. Usuario Logueado", 
        "Sistema Operativo", "CPU", "RAM", "Disco", 
        "Cod. Patrimonial", "Ult. Check-in"
    ]
    
    ws.append(headers)
    
    # Estilar Encabezado
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
    
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill

    # Escribir Datos
    for d in devices:
        # Obtener Nombre de Persona Asignada
        assigned_name = ""
        if d.assigned_to_personnel_id:
            person = db.query(Personnel).filter(Personnel.id == d.assigned_to_personnel_id).first()
            if person:
                assigned_name = person.full_name
        
        row = [
            d.hostname, d.ip_address, d.mac_address, d.area,
            assigned_name, d.user_logged,
            d.os_info, d.cpu_info, d.ram_info, d.disk_info,
            d.patrimonial_code,
            d.last_seen.strftime("%Y-%m-%d %H:%M:%S") if d.last_seen else ""
        ]
        ws.append(row)
        
    # Ancho de Columnas
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter # Obtener la letra de la columna
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = (max_length + 2)
        ws.column_dimensions[column].width = adjusted_width

    # Guardar en Archivo Temporal
    fd, path = tempfile.mkstemp(suffix=".xlsx")
    with os.fdopen(fd, 'wb') as tmp:
        wb.save(tmp)
        
    # Retornar Archivo
    return FileResponse(path, filename="inventario_equipos.xlsx", media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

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
