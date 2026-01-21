from sqlalchemy import create_engine, Column, Integer, String, DateTime, ForeignKey, Text, Float, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import pymysql

# URL de conexión para SQLite (Archivo local)
DATABASE_URL = "sqlite:///./muni_inventory.db"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class SystemUser(Base):
    __tablename__ = "system_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True)
    hashed_password = Column(String(200)) # Store hashed password
    role = Column(String(20), default="viewer") # "admin", "viewer"
    full_name = Column(String(100))
    created_at = Column(DateTime, default=datetime.now)

class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    mac_address = Column(String(50), unique=True, index=True)
    hostname = Column(String(100), index=True)
    ip_address = Column(String(50))
    area = Column(String(100), default="Sin Asignar")
    cpu_info = Column(String(255))
    ram_info = Column(String(50))
    disk_info = Column(String(100))
    os_info = Column(String(100))
    user_logged = Column(String(100))
    last_seen = Column(DateTime, default=datetime.now)
    
    # New fields for advanced management
    manual_status = Column(String(20), default="auto")  # "auto", "online", "offline"
    notes = Column(Text, nullable=True)
    tags = Column(String(500), nullable=True)  # JSON array of tags
    device_type = Column(String(50), default="Desktop")  # Desktop, Laptop, Server
    location = Column(String(200), nullable=True)  # Physical location
    antivirus_status = Column(String(50), nullable=True)
    ssd_storage = Column(String(50), nullable=True)  # SSD size
    hdd_storage = Column(String(50), nullable=True)  # HDD size
    connection_speed = Column(Float, nullable=True)  # ping in ms
    last_registration_date = Column(DateTime, nullable=True) # Check logic for periodic re-verification
    patrimonial_code = Column(String(100), nullable=True)
    
    # Assignment
    assigned_to_personnel_id = Column(Integer, ForeignKey("personnel.id"), nullable=True)
    
    # Relationship
    assigned_personnel = relationship("Personnel", foreign_keys=[assigned_to_personnel_id], back_populates="assigned_device")

class Personnel(Base):
    __tablename__ = "personnel"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), index=True)
    dni = Column(String(20), nullable=True, index=True)
    area = Column(String(100))
    role = Column(String(100), nullable=True)
    email = Column(String(150), nullable=True)
    phone = Column(String(50), nullable=True)
    assigned_device_mac = Column(String(50), ForeignKey("devices.mac_address"), nullable=True)

    device = relationship("Device", foreign_keys=[assigned_device_mac])
    assigned_device = relationship("Device", foreign_keys="Device.assigned_to_personnel_id", back_populates="assigned_personnel")

# New table for device history
class DeviceHistory(Base):
    __tablename__ = "device_history"

    id = Column(Integer, primary_key=True, index=True)
    device_mac_address = Column(String(50), ForeignKey("devices.mac_address"), nullable=False)
    action = Column(String(100))  # "status_change", "area_change", "assignment_change"
    old_value = Column(String(500))
    new_value = Column(String(500))
    changed_by = Column(String(150))  # admin who made the change
    timestamp = Column(DateTime, default=datetime.now)
    
    device = relationship("Device")


class Settings(Base):
    __tablename__ = "settings"

    key_name = Column(String(50), primary_key=True)
    value = Column(String(500))
    description = Column(String(200), nullable=True)

def init_db():
    Base.metadata.create_all(bind=engine)
