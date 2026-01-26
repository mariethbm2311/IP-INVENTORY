from fastapi.testclient import TestClient
import sys
import os

# Agregar directorio raiz al path para importar main
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app, init_db
from database import Base, engine

# Limpiar la DB usando SQLAlchemy para evitar PermissionError en Windows
try:
    Base.metadata.drop_all(bind=engine)
except:
    pass
init_db()

client = TestClient(app)

def test_checkin_flow():
    # 1. Simular Check-in de Agente
    payload = {
        "mac_address": "00:11:22:33:44:55",
        "hostname": "RECEPCION-PC",
        "ip_address": "192.168.1.50",
        "cpu_info": "Intel Core i5",
        "ram_info": "8GB",
        "disk_info": "C: 200GB",
        "os_info": "Windows 10",
        "user_logged": "admin"
    }
    response = client.post("/api/checkin", json=payload)
    assert response.status_code == 200
    print("Check-in OK:", response.json())
    
    # 2. Verificar que aparece en la lista
    response = client.get("/api/devices")
    assert response.status_code == 200
    devices = response.json()
    assert len(devices) == 1
    assert devices[0]["hostname"] == "RECEPCION-PC"
    print("List Devices OK")

    # 3. Actualizar Área Manualmente
    update_payload = {"area": "Recepción Central"}
    response = client.put("/api/devices/00:11:22:33:44:55/area", json=update_payload)
    assert response.status_code == 200
    assert response.json()["new_area"] == "Recepción Central"
    print("Update Area OK")

    # 4. Verificar persistencia
    response = client.get("/api/devices")
    assert response.json()[0]["area"] == "Recepción Central"
    print("Persistence OK")

if __name__ == "__main__":
    try:
        test_checkin_flow()
        print("\n✅ TODAS LAS PRUEBAS PASARON EXITOSAMENTE")
    except Exception as e:
        print(f"\n❌ ERROR EN PRUEBAS: {e}")
        exit(1)
