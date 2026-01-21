import platform
import socket
import psutil
import requests
import json
import tkinter as tk
from tkinter import simpledialog, messagebox
import uuid
import sys
import os
import time
from datetime import datetime

# WMI module removed for simplicity - can be added later
HAS_WMI = False

# Configuration defaults
DEFAULT_SERVER_PORT = 8001
# Attempt to detect if we are in dev environment or production to set default IP
# But for the agent executable, we usually default to a known IP or "localhost" if testing locally
# Ideally, this should be the IP of the server machine. 
SERVER_URL = f"http://192.168.137.242:{DEFAULT_SERVER_PORT}/api/checkin" 
CONFIG_FILE = "agent_config.json"

def load_config():
    global SERVER_URL
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r') as f:
                config = json.load(f)
                if "server_url" in config:
                    SERVER_URL = config["server_url"]
                    print(f"Loaded server URL from config: {SERVER_URL}")
        except Exception as e:
            print(f"Error loading config: {e}")

def get_size(bytes, suffix="B"):
    """Scale bytes to its proper format"""
    factor = 1024
    for unit in ["", "K", "M", "G", "T", "P"]:
        if bytes < factor:
            return f"{bytes:.2f}{unit}{suffix}"
        bytes /= factor

def get_mac_address():
    mac = uuid.getnode()
    return ':'.join(('%012X' % mac)[i:i+2] for i in range(0, 12, 2))

def get_system_info():
    uname = platform.uname()
    try:
        cpufreq = psutil.cpu_freq()
    except:
        cpufreq = None
        
    svmem = psutil.virtual_memory()
    
    # Disk Info (C: and other drives)
    disk_info = []
    disk_total = "Unknown"
    ssd_storage = None
    hdd_storage = None
    
    try:
        partitions = psutil.disk_partitions()
        total_ssd = 0
        total_hdd = 0
        
        for partition in partitions:
            # Check filesystem type (case insensitive)
            fstype = partition.fstype.lower()
            if 'ntfs' in fstype or 'fat' in fstype or 'exfat' in fstype:
                try:
                    usage = psutil.disk_usage(partition.mountpoint)
                    size_gb = usage.total / (1024**3)
                    
                    # Heuristic for SSD/HDD (Assume C: or small drive index is SSD)
                    # This is imperfect but works for most simple setups without WMI
                    if 'C:' in partition.mountpoint or len(partition.device) <= 3:
                        total_ssd += size_gb
                    else:
                        total_hdd += size_gb
                    
                    disk_info.append(f"{partition.device} {get_size(usage.total)}")
                except Exception as e:
                    print(f"Error reading partition {partition.device}: {e}")

        if total_ssd > 0:
            ssd_storage = f"{total_ssd:.1f}GB"
        if total_hdd > 0:
            hdd_storage = f"{total_hdd:.1f}GB"
            
        disk_total = ", ".join(disk_info) if disk_info else "Unknown"
    except Exception as e:
        print(f"Error getting disk info: {e}")
        disk_total = "Unknown"

# Network info
    try:
        hostname = socket.gethostname()
        ip_address = socket.gethostbyname(hostname)
        connection_speed = None
    except:
        hostname = "Unknown"
        ip_address = "Unknown"
        connection_speed = None

    # Antivirus status (Windows Security Center)
    antivirus_status = "Unknown"
    # Simplified for now - could be expanded with proper WMI implementation
    try:
        # Basic check for Windows Defender service
        services = psutil.win_service_iter()
        for service in services:
            if 'defender' in service.name().lower():
                antivirus_status = "Windows Defender"
                break
    except:
        antivirus_status = "Unknown"

    info = {
        "hostname": hostname,
        "os_info": f"{uname.system} {uname.release} {uname.version.split('.')[0]}",
        "cpu_info": f"{uname.processor} ({psutil.cpu_count(logical=False)} cores, {psutil.cpu_count(logical=True)} threads)",
        "ram_info": get_size(svmem.total),
        "disk_info": disk_total,
        "ssd_storage": ssd_storage,
        "hdd_storage": hdd_storage,
        "ip_address": ip_address,
        "mac_address": get_mac_address(),
        "user_logged": os.getlogin(),
        "antivirus_status": antivirus_status,
        "connection_speed": None,
        "cpu_usage": f"{psutil.cpu_percent(interval=1):.1f}%",
        "ram_usage": f"{svmem.percent:.1f}%",
        "boot_time": datetime.fromtimestamp(psutil.boot_time()).strftime('%Y-%m-%d %H:%M:%S')
    }
    return info

def try_connect(url):
    """Prueba conexión básica a una URL."""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        host = parsed.hostname
        port = parsed.port or 80
        sock = socket.create_connection((host, port), timeout=2)
        sock.close()
        return True
    except:
        return False

def send_data():
    load_config()
    data = get_system_info()
    
    # --- LOGICA DE FALLBACK Y CONEXION ---
    print(f"--- Agente de Inventario ---")
    
    candidate_urls = [SERVER_URL]
    # Agregar localhost como fallback si no está ya
    if "localhost" not in SERVER_URL and "127.0.0.1" not in SERVER_URL:
        candidate_urls.append(f"http://127.0.0.1:{DEFAULT_SERVER_PORT}/api/checkin") # IPv4 Localhost
        candidate_urls.append(f"http://[::1]:{DEFAULT_SERVER_PORT}/api/checkin") # IPv6 Localhost helper

    active_url = None
    print(f"Buscando servidor...")
    
    for url in candidate_urls:
         print(f"Intentando conectar a: {url} ...")
         if try_connect(url):
             print(f"✅ ¡Servidor encontrado en {url}!")
             active_url = url
             break
         else:
             print(f"❌ Falló conexión a {url}")
    
    if not active_url:
        print("❌ CRÍTICO: No se pudo encontrar ningún servidor disponible.")
        print("Asegúrese de que el servidor 'main.py' esté ejecutándose.")
        time.sleep(5)
        return

    try:
        print(f"Enviando datos al servidor...")
        response = requests.post(active_url, json=data, timeout=10)
        response.raise_for_status()
        
        resp_json = response.json()
        print("✅ Datos enviados correctamente.")
        print("Respuesta del servidor:", resp_json)
        
        if resp_json.get("requires_setup") is True:
            # Open browser for setup if needed
            try:
                import webbrowser
                from urllib.parse import urlparse
                parsed = urlparse(active_url)
                # Use the successful host for the setup URL
                setup_host = parsed.hostname
                setup_port = parsed.port or 80
                
                setup_url = f"http://{setup_host}:{setup_port}/?mac={data['mac_address']}"
                print(f"Abriendo configuración en: {setup_url}")
                webbrowser.open(setup_url)
            except Exception as e:
                print(f"No se pudo abrir el navegador automáticamente: {e}")

    except Exception as e:
        print(f"❌ Error al enviar datos: {e}")

if __name__ == "__main__":
    send_data()
    print("\nPRUEBA FINALIZADA. Cerrando en 10 segundos...")
    time.sleep(10)
