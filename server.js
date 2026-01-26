const express = require('express');
const cors = require('cors');
const bcrypt = require('bcryptjs');
const jwt = require('jsonwebtoken');
const { Op } = require('sequelize');
const sequelize = require('./database');

const path = require('path');

// Models
const Device = require('./models/Device');

const Personnel = require('./models/Personnel');
const DeviceHistory = require('./models/DeviceHistory');
const SystemUser = require('./models/SystemUser');
const Settings = require('./models/Settings');

// Relationships
Device.belongsTo(Personnel, { foreignKey: 'assigned_to_personnel_id', as: 'personnel' });
Personnel.hasMany(Device, { foreignKey: 'assigned_to_personnel_id', as: 'assigned_devices' });
DeviceHistory.belongsTo(Device, { foreignKey: 'device_mac_address', targetKey: 'mac_address' });

const app = express();
const PORT = 8001;
const SECRET_KEY = "tu_clave_secreta_super_segura";

const AREAS_LIST = [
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
    "SUB GERENCIA DE INVERSION DE OBRAS PÚBLICAS", "AUDITORIO", "MESA DE PARTES",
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
];

// Middleware
app.use(cors());
app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use('/static', express.static('static'));

app.get('/', (req, res) => {
    res.redirect('/static/login.html');
});

app.get('/dashboard', (req, res) => {
    res.sendFile(path.join(__dirname, 'static', 'dashboard.html'));
});

app.get('/setup', (req, res) => {
    res.sendFile(path.join(__dirname, 'static', 'setup.html'));
});

// --- HELPERS ---

const pending_registrations = {};

function getPasswordHash(password) {
    return bcrypt.hashSync(password, 10);
}

function verifyPassword(password, hash) {
    return bcrypt.compareSync(password, hash);
}

function generateToken(user) {
    return jwt.sign({ sub: user.username, role: user.role }, SECRET_KEY, { expiresIn: '600m' });
}

// Auth Middleware
const authenticateToken = async (req, res, next) => {
    const authHeader = req.headers['authorization'];
    const token = authHeader && authHeader.split(' ')[1];

    if (!token) return res.status(401).json({ detail: "Could not validate credentials" });

    jwt.verify(token, SECRET_KEY, async (err, payload) => {
        if (err) return res.status(401).json({ detail: "Could not validate credentials" });

        const user = await SystemUser.findOne({ where: { username: payload.sub } });
        if (!user) return res.status(401).json({ detail: "Could not validate credentials" });

        req.user = user;
        next();
    });
};

const isAdmin = (req, res, next) => {
    if (req.user.role !== 'admin') {
        return res.status(403).json({ detail: "Not authorized" });
    }
    next();
};

async function logDeviceHistory(mac, action, oldVal, newVal, user) {
    await DeviceHistory.create({
        device_mac_address: mac,
        action: action,
        old_value: String(oldVal || "N/A"),
        new_value: String(newVal || "N/A"),
        changed_by: user,
        timestamp: new Date()
    });
}

// --- ENDPOINTS ---

// Auth
app.post('/token', async (req, res) => {
    const { username, password } = req.body; // Normally form-data in FastAPI, here JSON is easier but we can support both if needed
    // Adapted to expect JSON for simplicity, or handle x-www-form-urlencoded

    // If client sends x-www-form-urlencoded (FastAPI default):
    // const username = req.body.username; 
    // const password = req.body.password;

    if (!username || !password) {
        return res.status(400).json({ detail: "Username and password are required" });
    }

    const user = await SystemUser.findOne({ where: { username } });
    if (!user || !verifyPassword(password, user.hashed_password)) {
        return res.status(401).json({ detail: "Incorrect username or password" });
    }

    const access_token = generateToken(user);
    res.json({ access_token, token_type: "bearer", role: user.role });
});

app.get('/users/me', authenticateToken, (req, res) => {
    res.json({ username: req.user.username, role: req.user.role, full_name: req.user.full_name });
});

// Device Checkin
app.post('/api/checkin', async (req, res) => {
    const data = req.body;
    // req.ip might need adjustment behind proxies
    let clientIp = req.ip;
    if (clientIp.startsWith('::ffff:')) clientIp = clientIp.substr(7);
    if (clientIp === '::1') clientIp = '127.0.0.1';

    let pendingData = pending_registrations[clientIp];
    delete pending_registrations[clientIp];

    // Fallback logic from Python
    if (!pendingData && clientIp !== "127.0.0.1") {
        pendingData = pending_registrations["127.0.0.1"];
        delete pending_registrations["127.0.0.1"];
        if (!pendingData) {
            pendingData = pending_registrations["::1"];
            delete pending_registrations["::1"];
        }
    }

    let device = await Device.findOne({ where: { mac_address: data.mac_address } });

    if (!device) {
        device = await Device.create({
            mac_address: data.mac_address,
            hostname: data.hostname,
            ip_address: data.ip_address,
            cpu_info: data.cpu_info,
            ram_info: data.ram_info,
            disk_info: data.disk_info,
            os_info: data.os_info,
            user_logged: data.user_logged,
            last_seen: new Date(),
            device_type: data.device_type || "Desktop",
            manual_status: data.manual_status || "auto",
            ssd_storage: data.ssd_storage,
            hdd_storage: data.hdd_storage,
            antivirus_status: data.antivirus_status,
            connection_speed: data.connection_speed
        });
    } else {
        await device.update({
            hostname: data.hostname,
            ip_address: data.ip_address,
            cpu_info: data.cpu_info,
            ram_info: data.ram_info,
            disk_info: data.disk_info,
            os_info: data.os_info,
            user_logged: data.user_logged,
            last_seen: new Date(),
            // Only update if provided
            ...(data.device_type && { device_type: data.device_type }),
            ...(data.manual_status && { manual_status: data.manual_status }),
            ...(data.ssd_storage && { ssd_storage: data.ssd_storage }),
            ...(data.hdd_storage && { hdd_storage: data.hdd_storage }),
            ...(data.antivirus_status && { antivirus_status: data.antivirus_status }),
            ...(data.connection_speed && { connection_speed: data.connection_speed }),
        });
    }

    if (pendingData) {
        const oldArea = device.area;
        let currentOwnerName = "Sin Asignar";

        if (device.assigned_to_personnel_id) {
            const oldP = await Personnel.findByPk(device.assigned_to_personnel_id);
            if (oldP) currentOwnerName = oldP.full_name;
        }

        device.area = pendingData.area;
        device.last_registration_date = new Date();

        if (pendingData.patrimonial_code && !device.patrimonial_code) {
            device.patrimonial_code = pendingData.patrimonial_code;
        }

        const personSetting = await Settings.findByPk('enable_personnel');
        const isPersonnelActive = personSetting ? personSetting.value === 'true' : true;

        let newPersonName = "";

        if (isPersonnelActive) {
            const newPerson = await Personnel.create({
                full_name: pendingData.full_name,
                dni: pendingData.dni,
                area: pendingData.area,
                role: "Usuario General",
                assigned_device_mac: device.mac_address
            });
            device.assigned_to_personnel_id = newPerson.id;
            newPersonName = newPerson.full_name;
        } else {
            newPersonName = "N/A (Módulo Deshabilitado)";
        }

        const userName = "Setup/Auto";

        if (oldArea !== device.area) {
            await logDeviceHistory(device.mac_address, "area_change", oldArea, device.area, userName);
        }

        if (isPersonnelActive) {
            await logDeviceHistory(device.mac_address, "assignment_change", currentOwnerName, newPersonName, userName);
        }

        await device.save();
    }

    let requiresSetup = false;
    if (pendingData) {
        requiresSetup = false;
    } else {
        const now = new Date();
        if (!device.last_registration_date) {
            requiresSetup = true;
        } else {
            const diffTime = Math.abs(now - device.last_registration_date);
            const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
            if (diffDays > 90) requiresSetup = true;
        }
        if (device.area === "Sin Asignar") requiresSetup = true;
    }

    res.json({ status: "ok", area: device.area, requires_setup: requiresSetup });
});

app.post('/api/pending-setup', (req, res) => {
    const data = req.body;
    let clientIp = req.ip;
    if (clientIp.startsWith('::ffff:')) clientIp = clientIp.substr(7);
    if (clientIp === '::1') clientIp = '127.0.0.1';

    pending_registrations[clientIp] = {
        full_name: data.full_name,
        dni: data.dni,
        area: data.area,
        patrimonial_code: data.patrimonial_code,
        timestamp: new Date()
    };
    res.json({ status: "pending", ip: clientIp, message: "Waiting for agent checkin" });
});

app.get('/api/device-check-status', async (req, res) => {
    let clientIp = req.ip;
    if (clientIp.startsWith('::ffff:')) clientIp = clientIp.substr(7);
    if (clientIp === '::1') clientIp = '127.0.0.1';

    const device = await Device.findOne({ where: { ip_address: clientIp } });
    const hasPatrimonial = !!(device && device.patrimonial_code);
    res.json({ has_patrimonial: hasPatrimonial });
});

app.get('/api/devices', async (req, res) => {
    const devices = await Device.findAll();
    res.json(devices);
});

app.put('/api/devices/:mac_address/area', async (req, res) => {
    const { mac_address } = req.params;
    const { area } = req.body;

    // Simplification: We rely on middleware or check here for user role if strictly following Python logic
    // But since `get_current_user_optional` was used, we might need token.
    // Let's assume frontend sends token.

    let user = null;
    const authHeader = req.headers['authorization'];
    if (authHeader) {
        const token = authHeader.split(' ')[1];
        try {
            const payload = jwt.verify(token, SECRET_KEY);
            user = await SystemUser.findOne({ where: { username: payload.sub } });
        } catch (e) { }
    }

    const device = await Device.findOne({ where: { mac_address } });
    if (!device) return res.status(404).json({ detail: "Device not found" });

    const isAdmin = user && user.role === 'admin';

    if (!isAdmin) {
        if (device.area !== "Sin Asignar" && device.last_registration_date) {
            const now = new Date();
            const diffTime = Math.abs(now - device.last_registration_date);
            const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
            if (diffDays < 90) {
                return res.status(403).json({ detail: `Este equipo ya se encuentra registrado. Próxima verificación en ${90 - diffDays} días.` });
            }
        }
    }

    const oldArea = device.area;
    device.area = area;
    device.last_registration_date = new Date();

    const userName = user ? user.username : "Setup/System";

    if (oldArea !== device.area) {
        logDeviceHistory(device.mac_address, "area_change", oldArea, device.area, userName);
    }

    await device.save();
    res.json({ status: "updated", new_area: device.area });
});

app.put('/api/devices/:mac_address', authenticateToken, isAdmin, async (req, res) => {
    const { mac_address } = req.params;
    const updates = req.body;
    const device = await Device.findOne({ where: { mac_address } });

    if (!device) return res.status(404).json({ detail: "Device not found" });

    if (updates.area && updates.area !== device.area) {
        logDeviceHistory(mac_address, "area_change", device.area, updates.area, req.user.username);
    }

    if (updates.assigned_to_personnel_id !== undefined) {
        const newPid = updates.assigned_to_personnel_id;
        const oldPid = device.assigned_to_personnel_id;

        if (newPid != oldPid) {
            let oldPName = "Sin Asignar";
            if (oldPid) {
                const op = await Personnel.findByPk(oldPid);
                if (op) oldPName = op.full_name;
            }
            let newPName = "Sin Asignar";
            if (newPid) {
                const np = await Personnel.findByPk(newPid);
                if (np) newPName = np.full_name;
            }
            logDeviceHistory(mac_address, "assignment_change", oldPName, newPName, req.user.username);
        }
    }

    await device.update(updates);
    res.json({ status: "updated" });
});

app.delete('/api/devices/:mac_address', authenticateToken, isAdmin, async (req, res) => {
    const { mac_address } = req.params;
    const device = await Device.findOne({ where: { mac_address } });
    if (!device) return res.status(404).json({ detail: "Device not found" });

    // Unlink personnel
    await Personnel.update({ assigned_device_mac: null }, { where: { assigned_device_mac: mac_address } });
    // Delete history
    await DeviceHistory.destroy({ where: { device_mac_address: mac_address } });
    // Delete device
    await device.destroy();

    res.json({ status: "deleted" });
});

app.post('/api/devices/:mac_address/assign', authenticateToken, isAdmin, async (req, res) => {
    const { mac_address } = req.params;
    const { personnel_id } = req.body;

    const device = await Device.findOne({ where: { mac_address } });
    if (!device) return res.status(404).json({ detail: "Device not found" });

    const personnel = await Personnel.findByPk(personnel_id);
    if (!personnel) return res.status(404).json({ detail: "Personnel not found" });

    let oldEmpName = "Sin Asignar";
    if (device.assigned_to_personnel_id) {
        const oldEmp = await Personnel.findByPk(device.assigned_to_personnel_id);
        if (oldEmp) oldEmpName = oldEmp.full_name;
    }

    device.assigned_to_personnel_id = personnel_id;
    personnel.assigned_device_mac = mac_address;

    logDeviceHistory(mac_address, "assignment_change", oldEmpName, personnel.full_name, req.user.username);

    await device.save();
    await personnel.save();

    res.json({ status: "assigned", personnel: personnel.full_name });
});

app.get('/api/history', async (req, res) => {
    const { mac } = req.query;
    const whereClause = mac ? { device_mac_address: mac } : {};
    const history = await DeviceHistory.findAll({
        where: whereClause,
        order: [['timestamp', 'DESC']]
    });
    res.json(history);
});

// Personnel
app.post('/api/personnel', async (req, res) => {
    const personData = req.body;
    // Check auth optional/admin
    let user = null;
    const authHeader = req.headers['authorization'];
    if (authHeader) {
        const token = authHeader.split(' ')[1];
        try {
            const payload = jwt.verify(token, SECRET_KEY);
            user = await SystemUser.findOne({ where: { username: payload.sub } });
        } catch (e) { }
    }

    if (user && user.role !== 'admin') return res.status(403).json({ detail: "Not authorized" });

    const newPerson = await Personnel.create(personData);

    if (personData.assigned_device_mac) {
        const device = await Device.findOne({ where: { mac_address: personData.assigned_device_mac } });
        if (device) {
            let currentOwnerName = "Sin Asignar";
            if (device.assigned_to_personnel_id) {
                const oldP = await Personnel.findByPk(device.assigned_to_personnel_id);
                if (oldP) currentOwnerName = oldP.full_name;
            }

            device.assigned_to_personnel_id = newPerson.id;
            const userName = user ? user.username : "Setup/System";
            logDeviceHistory(device.mac_address, "assignment_change", currentOwnerName, newPerson.full_name, userName);
            await device.save();
        }
    }
    res.json(newPerson);
});

app.post('/api/devices/bulk-delete', authenticateToken, isAdmin, async (req, res) => {
    const { mac_addresses } = req.body;
    let deletedCount = 0;
    let errors = [];

    for (const mac of mac_addresses) {
        const device = await Device.findOne({ where: { mac_address: mac } });
        if (!device) {
            errors.push(`Device ${mac} not found`);
            continue;
        }
        await Personnel.update({ assigned_device_mac: null }, { where: { assigned_device_mac: mac } });
        await DeviceHistory.destroy({ where: { device_mac_address: mac } });
        await device.destroy();
        deletedCount++;
    }
    res.json({ status: "completed", deleted_count: deletedCount, errors });
});

app.get('/api/personnel', async (req, res) => {
    const personnel = await Personnel.findAll();
    res.json(personnel);
});

app.delete('/api/personnel/:id', authenticateToken, isAdmin, async (req, res) => {
    const { id } = req.params;
    const person = await Personnel.findByPk(id);
    if (!person) return res.status(404).json({ detail: "Personnel not found" });

    await Device.update({ assigned_to_personnel_id: null }, { where: { assigned_to_personnel_id: id } });
    await person.destroy();
    res.json({ status: "deleted" });
});

app.post('/api/personnel/bulk-delete', authenticateToken, isAdmin, async (req, res) => {
    const { personnel_ids } = req.body;
    let deletedCount = 0;
    let errors = [];

    for (const pid of personnel_ids) {
        const person = await Personnel.findByPk(pid);
        if (!person) {
            errors.push(`Personnel ID ${pid} not found`);
            continue;
        }
        await Device.update({ assigned_to_personnel_id: null }, { where: { assigned_to_personnel_id: pid } });
        await person.destroy();
        deletedCount++;
    }
    res.json({ status: "completed", deleted_count: deletedCount, errors });
});

// System Users
app.post('/api/users', authenticateToken, isAdmin, async (req, res) => {
    const { username, password, full_name, role } = req.body;

    const existing = await SystemUser.findOne({ where: { username } });
    if (existing) return res.status(400).json({ detail: "Username already exists" });

    const newUser = await SystemUser.create({
        username,
        hashed_password: getPasswordHash(password),
        full_name,
        role
    });
    res.json(newUser);
});

app.get('/api/users', authenticateToken, isAdmin, async (req, res) => {
    const users = await SystemUser.findAll();
    res.json(users);
});

app.delete('/api/users/:id', authenticateToken, isAdmin, async (req, res) => {
    const { id } = req.params;
    const user = await SystemUser.findByPk(id);
    if (!user) return res.status(404).json({ detail: "Usuario no encontrado" });
    if (user.id === req.user.id) return res.status(400).json({ detail: "No puedes eliminarte a ti mismo" });

    await user.destroy();
    res.json({ status: "deleted" });
});

// Settings
app.get('/api/settings', async (req, res) => {
    const settings = await Settings.findAll();
    res.json(settings);
});

app.put('/api/settings/:key', authenticateToken, isAdmin, async (req, res) => {
    const { key } = req.params;
    const { value } = req.body;

    let setting = await Settings.findByPk(key);
    if (!setting) {
        setting = await Settings.create({ key_name: key, value: value });
    } else {
        setting.value = value;
        await setting.save();
    }
    res.json(setting);
});


// --- CONFIG ---

app.get('/api/lookup-dni/:dni', async (req, res) => {
    const { dni } = req.params;
    try {
        const tokenSetting = await Settings.findByPk('dni_api_token');
        // Use user provided token as fallback
        const token = (tokenSetting && tokenSetting.value) ? tokenSetting.value : '3a107bbac572e9f71bdce73bd69909c72d4fdff8e6e9beacebf5aaaea3706e17';

        if (!token) {
            return res.status(500).json({ detail: "API Token no configurado" });
        }

        const apiRes = await fetch(`https://api.consultasperu.com/api/v1/query`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({
                token: token,
                type_document: 'dni',
                document_number: dni
            })
        });

        if (!apiRes.ok) {
            const errText = await apiRes.text();
            console.error("API Error:", apiRes.status, errText);
            return res.status(apiRes.status).json({ detail: "Error en servicio externo" });
        }

        const data = await apiRes.json();

        if (data.success === false) {
            return res.status(404).json({ detail: "DNI no encontrado" });
        }

        console.log("DNI API Data:", JSON.stringify(data, null, 2));

        const person = data.data;

        // Map keys from verified API response (name, first_last_name, second_last_name)
        const names = person.name || person.nombres || "";
        const apePat = person.first_last_name || person.apellido_paterno || "";
        const apeMat = person.second_last_name || person.apellido_materno || "";

        // Construct full name: "Name FirstLast SecondLast"
        let fullName = `${names} ${apePat} ${apeMat}`.trim();

        // Fallback to raw full_name if construction failed
        if (!fullName && person.full_name) {
            fullName = person.full_name;
        }

        res.json({ full_name: fullName });

    } catch (error) {
        console.error("Lookup Error:", error);
        res.status(500).json({ detail: "Error interno del servidor" });
    }
});

app.get('/api/areas', async (req, res) => {
    try {
        const dbAreas = await Device.findAll({
            attributes: [[sequelize.fn('DISTINCT', sequelize.col('area')), 'area']],
        });
        const dbAreaList = dbAreas.map(a => a.area).filter(a => a && a !== 'Sin Asignar');

        // Merge with static list and deduplicate
        const combined = Array.from(new Set([...AREAS_LIST, ...dbAreaList])).sort();

        res.json(combined);
    } catch (error) {
        console.error(error);
        res.status(500).json({ detail: "Error fetching areas" });
    }
});

app.get('/api/reports/devices-excel', async (req, res) => {
    try {
        const ExcelJS = require('exceljs'); // Lazy load
        const devices = await Device.findAll();

        const workbook = new ExcelJS.Workbook();
        const worksheet = workbook.addWorksheet('Dispositivos');

        worksheet.columns = [
            { header: 'MAC Address', key: 'mac_address', width: 20 },
            { header: 'Hostname', key: 'hostname', width: 25 },
            { header: 'IP Address', key: 'ip_address', width: 15 },
            { header: 'Area', key: 'area', width: 25 },
            { header: 'Tipo', key: 'device_type', width: 15 },
            { header: 'Responsable', key: 'user_logged', width: 20 },
            { header: 'CPU', key: 'cpu_info', width: 30 },
            { header: 'RAM', key: 'ram_info', width: 15 },
            { header: 'Disco', key: 'disk_info', width: 30 },
            { header: 'OS', key: 'os_info', width: 25 },
            { header: 'Cod. Patrimonial', key: 'patrimonial_code', width: 20 }
        ];

        // Add Data
        devices.forEach(d => {
            worksheet.addRow(d);
        });

        // Style Header
        worksheet.getRow(1).font = { bold: true };

        res.setHeader('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
        res.setHeader('Content-Disposition', 'attachment; filename=reporte_dispositivos.xlsx');

        await workbook.xlsx.write(res);
        res.end();

    } catch (error) {
        console.error("Excel Gen Error:", error);
        res.status(500).json({ detail: "Error generating excel report" });
    }
});

// Initialization and Start 
async function startServer() {
    try {
        await sequelize.sync({ alter: true }); // Sync and alter tables if needed 

        // Default Data
        const admin = await SystemUser.findOne({ where: { username: "admin" } });
        if (!admin) {
            await SystemUser.create({
                username: "admin",
                hashed_password: getPasswordHash("admin123"),
                role: "admin",
                full_name: "Administrador Sistema"
            });
        }
        const viewer = await SystemUser.findOne({ where: { username: "visor" } });
        if (!viewer) {
            await SystemUser.create({
                username: "visor",
                hashed_password: getPasswordHash("visor123"),
                role: "viewer",
                full_name: "Usuario Visualizador"
            });
        }

        const settings = [
            { key: "enable_personnel", val: "true", desc: "Habilitar módulo de Personal" },
            { key: "enable_patrimonial", val: "true", desc: "Habilitar código patrimonial" },
            { key: "server_ip", val: "127.0.0.1", desc: "Dirección IP del Servidor" },
            { key: "dni_api_token", val: "", desc: "Token API DNI (apis.net.pe)" }
        ];

        for (const s of settings) {
            if (!(await Settings.findByPk(s.key))) {
                await Settings.create({ key_name: s.key, value: s.val, description: s.desc });
            }
        }

        app.listen(PORT, () => {
            console.log(`Server running on http://localhost:${PORT}`);
        });

    } catch (error) {
        console.error("Unable to connect to the database:", error);
    }
}

startServer();
