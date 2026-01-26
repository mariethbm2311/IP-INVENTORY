const API_URL = '/api';
let allDevices = [];
let allPersonnel = [];
let allSystemUsers = [];
let currentUser = null;

// --- Inicio ---
document.addEventListener('DOMContentLoaded', async () => {
    // Verificación de Tema
    if (localStorage.theme === 'dark' || (!('theme' in localStorage) && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
        document.documentElement.classList.add('dark');
    }

    // VERIFICAR AUTENTICACIÓN
    const token = localStorage.getItem('token');
    if (!token) {
        window.location.href = '/login';
        return;
    }

    // Verificar Token y Obtener Info Usuario
    try {
        const res = await fetch('/users/me', {
            headers: { 'Authorization': `Bearer ${token}` }
        });
        if (!res.ok) throw new Error("Unauthorized");
        currentUser = await res.json();

        // Actualizar UI basado en Rol
        setupRoleUI(currentUser.role);

        if (currentUser.role === 'admin') {
            fetchSystemUsers();
        }

    } catch (e) {
        console.error("Auth Error", e);
        localStorage.removeItem('token');
        window.location.href = '/login';
        return;
    }

    fetchAreas();
    fetchSettings(); // Inicializar Configuraciones
    await fetchPersonnel(); // Esperar personal para que funcionen las búsquedas
    fetchDevices();
    setInterval(fetchDevices, 30000); // Sondeo (Polling)
});

function setupRoleUI(role) {
    const userDisplay = document.getElementById('user-display-name');
    if (userDisplay) userDisplay.innerText = currentUser.username;

    if (role === 'viewer') {
        const addBtn = document.getElementById('add-personnel-card');
        if (addBtn) addBtn.style.display = 'none';
        document.body.classList.add('role-viewer');
    } else if (role === 'admin') {
        const adminBtn = document.getElementById('btn-admin-users');
        const settingsBtn = document.getElementById('btn-admin-settings');
        const printerBtn = document.getElementById('btn-add-printer');
        const tabUsers = document.getElementById('tab-users');
        if (adminBtn) adminBtn.classList.remove('hidden');
        if (settingsBtn) settingsBtn.classList.remove('hidden');
        if (printerBtn) printerBtn.classList.remove('hidden');
        if (tabUsers) tabUsers.classList.remove('hidden');
    }
}

// --- Lógica de Configuraciones ---
let globalSettings = {};

async function fetchSettings() {
    try {
        const res = await fetch(`${API_URL}/settings`); // Public/Protected mixed endpoint
        const settings = await res.json();

        // Convertir a mapa para acceso fácil
        settings.forEach(s => globalSettings[s.key_name] = s.value);

        applySettings();
    } catch (e) { console.error("Error fetching settings", e); }
}

function applySettings() {
    // 1. Módulo de Personal
    const isPersonnelEnabled = globalSettings['enable_personnel'] !== 'false'; // Por defecto true si falta

    // Dashboard: Ocultar/Mostrar Pestaña y Tarjeta de Personal
    const tabPersonnel = document.getElementById('tab-personnel');
    const cardPersonnel = document.getElementById('total-personnel')?.closest('.group');

    if (!isPersonnelEnabled) {
        if (tabPersonnel) tabPersonnel.style.display = 'none';
        if (cardPersonnel) cardPersonnel.parentElement.style.display = 'grid'; // Mantener grid pero ocultar uno? O clase hidden?
        if (cardPersonnel) cardPersonnel.style.display = 'none';

        // Si la pestaña actual es personal, cambiar a dispositivos
        if (document.getElementById('section-personnel') && !document.getElementById('section-personnel').classList.contains('hidden')) {
            switchTab('devices');
        }
    } else {
        if (tabPersonnel) tabPersonnel.style.display = '';
        if (cardPersonnel) cardPersonnel.style.display = '';
    }
}

function openSettingsModal() {
    const personnelCheck = document.getElementById('setting-personnel');
    const ipInput = document.getElementById('setting-server-ip');

    if (personnelCheck) personnelCheck.checked = globalSettings['enable_personnel'] !== 'false';
    const patrimonialCheck = document.getElementById('setting-patrimonial');
    if (patrimonialCheck) patrimonialCheck.checked = globalSettings['enable_patrimonial'] !== 'false';
    if (ipInput) ipInput.value = globalSettings['server_ip'] || '127.0.0.1';

    document.getElementById('settings-modal').classList.remove('hidden');
}

async function saveSettings() {
    const personnelEnabled = document.getElementById('setting-personnel').checked;
    const serverIp = document.getElementById('setting-server-ip').value;

    try {
        // Guardar Habilitar Personal
        await fetch(`${API_URL}/settings/enable_personnel`, {
            method: 'PUT',
            headers: getAuthHeaders(),
            body: JSON.stringify({ value: personnelEnabled ? "true" : "false" })
        });

        const patrimonialEnabled = document.getElementById('setting-patrimonial').checked;
        await fetch(`${API_URL}/settings/enable_patrimonial`, {
            method: 'PUT',
            headers: getAuthHeaders(),
            body: JSON.stringify({ value: patrimonialEnabled ? "true" : "false" })
        });

        // Guardar IP
        await fetch(`${API_URL}/settings/server_ip`, {
            method: 'PUT',
            headers: getAuthHeaders(),
            body: JSON.stringify({ value: serverIp })
        });

        await Swal.fire({
            icon: 'success',
            title: 'Configuración Guardada',
            timer: 1500,
            showConfirmButton: false
        });

        document.getElementById('settings-modal').classList.add('hidden');
        fetchSettings(); // Refrescar estado local

    } catch (e) {
        console.error(e);
        Swal.fire({ icon: 'error', title: 'Error', text: 'No se pudo guardar la configuración.' });
    }
}

// --- Registro de Impresora ---
function openPrinterModal() {
    document.getElementById('printer-modal').classList.remove('hidden');
    // Llenar Áreas si está vacío
    const areaSelect = document.getElementById('p-area');
    if (areaSelect.options.length <= 1) populateSelects(areaSelect.options); // Espera, populateSelects toma array?
    // Pero fetchAreas corre al cargar. Solo limpiaré inputs.
    document.getElementById('p-hostname').value = '';
    document.getElementById('p-ip').value = '';
    document.getElementById('p-area').value = '';

}

async function registerPrinter() {
    const hostname = document.getElementById('p-hostname').value;
    const ip = document.getElementById('p-ip').value;
    const area = document.getElementById('p-area').value;
    let mac = "";

    if (!hostname || !ip || !area) {
        Swal.fire({
            icon: 'warning',
            title: 'Campos faltantes',
            text: 'Modelo, IP y Área son obligatorios.'
        });
        return;
    }

    // Generar pseudo MAC
    const r = () => Math.floor(Math.random() * 256).toString(16).padStart(2, '0');
    mac = `fe:fe:${r()}:${r()}:${r()}:${r()}`;

    try {
        // 1. Crear Dispositivo
        const checkinRes = await fetch(`${API_URL}/checkin`, {
            method: 'POST',
            // Pero puedo enviar headers de todos modos.
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                mac_address: mac,
                hostname: hostname,
                ip_address: ip,
                device_type: 'Printer',
                manual_status: 'manual'
            })
        });

        if (!checkinRes.ok) throw new Error("Error al registrar dispositivo");

        // 2. Establecer Área
        const areaRes = await fetch(`${API_URL}/devices/${mac}/area`, {
            method: 'PUT',
            headers: getAuthHeaders(),
            body: JSON.stringify({ area: area })
        });

        if (!areaRes.ok) throw new Error("Error al asignar área");

        await Swal.fire({
            icon: 'success',
            title: 'Impresora Registrada',
            timer: 2000,
            showConfirmButton: false
        });

        document.getElementById('printer-modal').classList.add('hidden');
        fetchDevices();

    } catch (e) {
        console.error(e);
        Swal.fire({ icon: 'error', title: 'Error', text: e.message || 'No se pudo registrar.' });
    }
}

function togglePersonnelSetting() {
    // Opcional: Lógica de vista previa si es necesario
}

function logout() {
    localStorage.removeItem('token');
    window.location.href = '/login';
}

function toggleDarkMode() {
    if (document.documentElement.classList.contains('dark')) {
        document.documentElement.classList.remove('dark');
        localStorage.theme = 'light';
    } else {
        document.documentElement.classList.add('dark');
        localStorage.theme = 'dark';
    }
}

// --- Pestañas ---
function switchTab(tab) {
    document.getElementById('section-devices').classList.add('hidden');
    document.getElementById('section-personnel').classList.add('hidden');
    document.getElementById('section-users').classList.add('hidden');
    document.getElementById('section-history').classList.add('hidden');

    document.getElementById(`tab-devices`).classList.remove('active', 'bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-blue-600', 'dark:text-blue-400');
    document.getElementById(`tab-personnel`).classList.remove('active', 'bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-blue-600', 'dark:text-blue-400');
    document.getElementById(`tab-users`).classList.remove('active', 'bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-blue-600', 'dark:text-blue-400');
    document.getElementById(`tab-history`).classList.remove('active', 'bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-blue-600', 'dark:text-blue-400');

    document.getElementById(`section-${tab}`).classList.remove('hidden');
    document.getElementById(`tab-${tab}`).classList.add('active', 'bg-white', 'dark:bg-slate-700', 'shadow-sm', 'text-blue-600', 'dark:text-blue-400');

    if (tab === 'history') fetchHistory();
}

// --- Obtener Datos ---
function getAuthHeaders() {
    return {
        'Authorization': `Bearer ${localStorage.getItem('token')}`,
        'Content-Type': 'application/json'
    };
}

async function fetchAreas() {
    try {
        const res = await fetch(`${API_URL}/areas`);
        if (res.ok) {
            const areas = await res.json();
            if (Array.isArray(areas)) populateSelects(areas);
        }
    } catch (e) { console.error(e); }
}

async function fetchDevices() {
    try {
        const res = await fetch(`${API_URL}/devices`);
        allDevices = await res.json();
        renderDevicesFlat(allDevices);
        updateStats();
    } catch (e) { console.error(e); }
}

async function fetchPersonnel() {
    try {
        const res = await fetch(`${API_URL}/personnel`);
        allPersonnel = await res.json();
        renderPersonnelTable(allPersonnel);
        updateStats();
    } catch (e) { console.error(e); }
}

async function fetchSystemUsers() {
    try {
        const res = await fetch(`${API_URL}/users`, { headers: getAuthHeaders() });
        if (res.ok) {
            allSystemUsers = await res.json();
            renderSystemUsers(allSystemUsers);
        }
    } catch (e) { console.error(e); }
}

// --- Lógica de Renderizado (Tabla Plana) ---

// Estados de Paginación
let currentDevicePage = 1;
let currentUserPage = 1;

function renderDevicesFlat(devices) {
    const tbody = document.getElementById('device-list-body');
    const searchVal = document.getElementById('search').value.toLowerCase();
    const areaFilter = document.getElementById('filter-area').value;

    tbody.innerHTML = '';

    const filtered = devices.filter(d => {
        // Resolver Nombre de Personal para Búsqueda
        let personnelName = "";
        if (d.assigned_to_personnel_id) {
            const p = allPersonnel.find(x => x.id === d.assigned_to_personnel_id);
            if (p) personnelName = p.full_name.toLowerCase();
        }

        const matchesSearch =
            (d.hostname && d.hostname.toLowerCase().includes(searchVal)) ||
            (d.area && d.area.toLowerCase().includes(searchVal)) ||
            (d.ip_address && d.ip_address.includes(searchVal)) ||
            (d.user_logged && d.user_logged.toLowerCase().includes(searchVal)) ||
            (personnelName && personnelName.includes(searchVal));

        const matchesArea = areaFilter === 'all' || d.area === areaFilter;
        return matchesSearch && matchesArea;
    });

    if (filtered.length === 0) {
        document.getElementById('no-results').classList.remove('hidden');
        document.getElementById('device-pagination').classList.add('hidden'); 
        return;
    } else {
        document.getElementById('no-results').classList.add('hidden');
        document.getElementById('device-pagination').classList.remove('hidden');
    }

    // Lógica de Paginación
    const total = filtered.length;
    const totalPages = Math.ceil(total / itemsPerPage) || 1;
    if (currentDevicePage > totalPages) currentDevicePage = totalPages;
    if (currentDevicePage < 1) currentDevicePage = 1;

    const start = (currentDevicePage - 1) * itemsPerPage;
    const end = start + itemsPerPage;
    const pageItems = filtered.slice(start, end);

    // Actualizar UI
    document.getElementById('d-start-index').innerText = total === 0 ? 0 : start + 1;
    document.getElementById('d-end-index').innerText = Math.min(end, total);
    document.getElementById('d-total-count').innerText = total;

    document.getElementById('btn-prev-d').disabled = currentDevicePage === 1;
    document.getElementById('btn-next-d').disabled = currentDevicePage === totalPages || total === 0;


    pageItems.sort((a, b) => {
        const areaA = a.area || 'ZZZ';
        const areaB = b.area || 'ZZZ';
        if (areaA !== areaB) return areaA.localeCompare(areaB);
        return (a.hostname || '').localeCompare(b.hostname || '');
    });

    pageItems.forEach(device => {
        const tr = document.createElement('tr');
        tr.className = "hover:bg-blue-50/50 dark:hover:bg-slate-700/20 transition-colors group";
        // generateFlatRow retorna contenido InnerHTML pero lo modificamos para retornar partes. 
        // Espera, generateFlatRow actualmente retorna partes de string o string grande?
        // Vamos a revisar el contexto de ejecución. Concatena partes. Necesito asegurar que actualizo el retorno para incluir el checkbox.
        // Ah, en el chunk previo antepuse `checkbox` al string pero `generateFlatRow` construye la salida diferente.
        // Revisemos el uso de `generateFlatRow` abajo.

        tr.innerHTML = generateFlatRow(device);
        tbody.appendChild(tr);
    });
}

function changeDevicePage(delta) {
    currentDevicePage += delta;
    renderDevicesFlat(allDevices); // Re-renderizar con datos existentes
}

function generateFlatRow(device) {
    // Info Dispositivo

    const checkbox = `
        <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-middle w-10">
            <input type="checkbox" class="row-checkbox form-checkbox h-4 w-4 text-blue-600 rounded border-slate-300 focus:ring-blue-500 transition duration-150 ease-in-out cursor-pointer" value="${device.mac_address}">
        </td>
    `;

    const isPrinter = device.device_type === 'Printer';
    const iconClass = isPrinter ? 'fa-print' : 'fa-laptop';
    const iconBg = isPrinter ? 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-500 dark:text-emerald-400' : 'bg-blue-50 dark:bg-blue-900/20 text-blue-500 dark:text-blue-400';

    const deviceCol = `
        <div class="flex items-center gap-3">
            <div class="w-9 h-9 rounded-xl ${iconBg} flex items-center justify-center">
                <i class="fas ${iconClass} text-sm"></i>
            </div>
            <div>
                <div class="font-bold text-sm text-slate-700 dark:text-slate-200 group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors">${device.hostname || 'Desconocido'}</div>
                <div class="flex items-center gap-2">
                    <span class="text-[11px] font-mono text-slate-400 dark:text-slate-500">${device.ip_address}</span>
                    ${device.patrimonial_code ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-100 text-amber-700 border border-amber-200">${device.patrimonial_code}</span>` : ''}
                </div>
            </div>
        </div>
    `;

    // Columna Área
    const areaCol = device.area
        ? `<span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 dark:bg-slate-700 text-slate-600 dark:text-slate-300">${device.area}</span>`
        : `<span class="text-xs text-slate-400 italic">Sin asignar</span>`;

    // Columna Personal
    let personnelCol = `<span class="text-xs text-slate-400 italic">Disponible</span>`;
    if (device.assigned_to_personnel_id) {
        const person = allPersonnel.find(p => p.id == device.assigned_to_personnel_id);
        if (person) {
            personnelCol = `
                <div class="flex items-center gap-2">
                    <div class="w-6 h-6 rounded-full bg-slate-800 dark:bg-slate-600 text-white flex items-center justify-center text-[10px] font-bold">
                        ${getInitials(person.full_name)}
                    </div>
                    <span class="text-xs font-medium text-slate-700 dark:text-slate-300 truncate max-w-[150px]">${person.full_name}</span>
                </div>
            `;
        }
    } else if (device.user_logged) {
        personnelCol = `
             <div class="flex items-center gap-2 opacity-70">
                <i class="fas fa-user-clock text-slate-400 text-xs"></i>
                <span class="text-xs text-slate-500 dark:text-slate-400 truncate max-w-[150px]">${device.user_logged}</span>
            </div>
        `;
    }

    // Hardware
    const cpu = device.cpu_info ? `<span class="inline-flex items-center gap-1.5 px-2 py-1 rounded bg-slate-50 dark:bg-slate-700/50 text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-tight w-fit"><i class="fas fa-microchip text-[9px]"></i> ${cleanCPU(device.cpu_info)}</span>` : '';
    const ram = device.ram_info ? `<span class="inline-flex items-center gap-1.5 px-2 py-1 rounded bg-slate-50 dark:bg-slate-700/50 text-[10px] font-bold text-slate-500 dark:text-slate-400 uppercase tracking-tight w-fit"><i class="fas fa-memory text-[9px]"></i> ${device.ram_info}</span>` : '';

    const hardwareCol = `
        <div class="flex flex-col gap-1.5">
            ${cpu}
            ${ram}
        </div>
    `;

    // Acciones (Ocultar si es visor)
    const isViewer = currentUser && currentUser.role === 'viewer';
    const actionsCol = isViewer ? `
        <div class="text-right">
            <span class="text-xs text-slate-300 dark:text-slate-600"><i class="fas fa-eye"></i></span>
        </div>
    ` : `
        <div class="flex items-center justify-end gap-2">
            <button onclick="openModal('${device.mac_address}')" class="p-2 rounded-lg text-slate-400 hover:text-blue-600 dark:hover:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/20 transition-all">
                <i class="fas fa-sliders-h text-sm"></i>
            </button>
            <button onclick="deleteDevice('${device.mac_address}')" class="p-2 rounded-lg text-slate-400 hover:text-red-600 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-all">
                <i class="fas fa-trash-alt text-sm"></i>
            </button>
        </div>
    `;



    return checkbox + `
        <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">${deviceCol}</td>
        <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">${areaCol}</td>
        <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">${personnelCol}</td>
        <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">${hardwareCol}</td>
        <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">${actionsCol}</td>
    `;
}

function toggleAll(source, className) {
    const checkboxes = document.querySelectorAll(`.${className}`);
    checkboxes.forEach(cb => cb.checked = source.checked);
}

let currentPersonnelPage = 1;
const itemsPerPage = 10;

function renderPersonnelTable(personnel) {
    const tbody = document.getElementById('personnel-list-body');
    const isViewer = currentUser && currentUser.role === 'viewer';

    // Lógica de Paginación
    const total = personnel.length;
    const totalPages = Math.ceil(total / itemsPerPage) || 1;
    if (currentPersonnelPage > totalPages) currentPersonnelPage = totalPages;
    if (currentPersonnelPage < 1) currentPersonnelPage = 1;

    const start = (currentPersonnelPage - 1) * itemsPerPage;
    const end = start + itemsPerPage;
    const pageItems = personnel.slice(start, end);

    // Actualizar UI Paginación
    document.getElementById('p-start-index').innerText = total === 0 ? 0 : start + 1;
    document.getElementById('p-end-index').innerText = Math.min(end, total);
    document.getElementById('p-total-count').innerText = total;

    document.getElementById('btn-prev-p').disabled = currentPersonnelPage === 1;
    document.getElementById('btn-next-p').disabled = currentPersonnelPage === totalPages || total === 0;

    tbody.innerHTML = '';

    if (total === 0) {
        tbody.innerHTML = `<tr><td colspan="4" class="px-6 py-8 text-center text-slate-400 italic">No hay personal registrado</td></tr>`;
        return;
    }

    pageItems.forEach(p => {
        const deleteBtn = isViewer ? '' : `
             <button onclick="deletePersonnel(${p.id})" class="p-2 rounded-lg text-slate-400 hover:text-red-600 dark:hover:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 transition-all">
                <i class="fas fa-trash-alt text-sm"></i>
            </button>
        `;

        const tr = document.createElement('tr');
        tr.className = "hover:bg-blue-50/50 dark:hover:bg-slate-700/20 transition-colors group";

        tr.innerHTML = `
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top w-10">
                <input type="checkbox" class="row-checkbox-personnel form-checkbox h-4 w-4 text-blue-600 rounded border-slate-300 focus:ring-blue-500 transition duration-150 ease-in-out cursor-pointer" value="${p.id}">
            </td>
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">
                 <div class="flex items-center gap-3">
                     <div class="w-9 h-9 rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 text-white flex items-center justify-center font-bold text-xs shadow-md shadow-indigo-500/20">
                        ${getInitials(p.full_name)}
                     </div>
                     <span class="font-bold text-sm text-slate-700 dark:text-slate-200">${p.full_name}</span>
                 </div>
            </td>
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">
                 <span class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-indigo-50 dark:bg-indigo-900/30 text-indigo-600 dark:text-indigo-400">${p.area}</span>
            </td>
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top">
                <span class="text-xs text-slate-500 dark:text-slate-400">${p.role || 'Personal'}</span>
            </td>
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 align-top text-right">
                ${deleteBtn}
            </td>
        `;
        tbody.appendChild(tr);
    });
}

function changePersonnelPage(delta) {
    currentPersonnelPage += delta;
    renderPersonnelTable(allPersonnel);
}

function renderSystemUsers(users) {
    const tbody = document.getElementById('users-list-body');
    tbody.innerHTML = '';

    // Lógica de Paginación
    const total = users.length;
    const totalPages = Math.ceil(total / itemsPerPage) || 1;
    if (currentUserPage > totalPages) currentUserPage = totalPages;
    if (currentUserPage < 1) currentUserPage = 1;

    const start = (currentUserPage - 1) * itemsPerPage;
    const end = start + itemsPerPage;
    const pageItems = users.slice(start, end);


    document.getElementById('u-start-index').innerText = total === 0 ? 0 : start + 1;
    document.getElementById('u-end-index').innerText = Math.min(end, total);
    document.getElementById('u-total-count').innerText = total;

    document.getElementById('btn-prev-u').disabled = currentUserPage === 1;
    document.getElementById('btn-next-u').disabled = currentUserPage === totalPages || total === 0;

    if (total === 0) {
        tbody.innerHTML = `<tr><td colspan="4" class="px-6 py-8 text-center text-slate-400 italic">No hay usuarios</td></tr>`;
        return;
    }

    pageItems.forEach(u => {
        const isSelf = u.username === currentUser.username;
        const deleteBtn = isSelf ?
            `<span class="text-xs text-slate-300 italic">Actual</span>` :
            `<button onclick="deleteSystemUser(${u.id})" class="text-slate-400 hover:text-red-500 transition-colors p-2"><i class="fas fa-trash-alt"></i></button>`;

        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 text-sm font-bold text-slate-700 dark:text-slate-200">${u.username}</td>
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 text-sm text-slate-600 dark:text-slate-400">${u.full_name}</td>
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50">
                <span class="px-2 py-1 text-xs rounded-full ${u.role === 'admin' ? 'bg-purple-100 text-purple-600' : 'bg-slate-100 text-slate-600'}">${u.role}</span>
            </td>
            <td class="px-6 py-4 border-b border-slate-50 dark:border-slate-800/50 text-right">${deleteBtn}</td>
        `;
        tbody.appendChild(tr);
    });
}

function changeUserPage(delta) {
    currentUserPage += delta;
    renderSystemUsers(allSystemUsers);
}

function updateStats() {
    document.getElementById('total-devices').innerText = allDevices.length;
    document.getElementById('total-personnel').innerText = allPersonnel.length;
}

// --- Acciones (Eliminar y Crear) ---

async function deleteDevice(mac) {
    const result = await Swal.fire({
        title: '¿Eliminar dispositivo?',
        text: "No podrás revertir esto.",
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#3085d6',
        cancelButtonColor: '#d33',
        confirmButtonText: 'Sí, eliminar',
        cancelButtonText: 'Cancelar'
    });

    if (!result.isConfirmed) return;

    try {
        await fetch(`${API_URL}/devices/${mac}`, {
            method: 'DELETE',
            headers: getAuthHeaders()
        });
        await Swal.fire(
            '¡Eliminado!',
            'El dispositivo ha sido eliminado.',
            'success'
        );
        fetchDevices();
    } catch (e) { console.error(e); }
}

async function deletePersonnel(id) {
    const result = await Swal.fire({
        title: '¿Eliminar personal?',
        text: "Se desvinculará de cualquier equipo asignado.",
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#3085d6',
        cancelButtonColor: '#d33',
        confirmButtonText: 'Sí, eliminar',
        cancelButtonText: 'Cancelar'
    });

    if (!result.isConfirmed) return;

    try {
        await fetch(`${API_URL}/personnel/${id}`, {
            method: 'DELETE',
            headers: getAuthHeaders()
        });
        await Swal.fire(
            '¡Eliminado!',
            'El registro de personal ha sido eliminado.',
            'success'
        );
        fetchPersonnel();
    } catch (e) { console.error(e); }
}

async function createSystemUser() {
    const un = document.getElementById('sys-u-username').value;
    const pw = document.getElementById('sys-u-password').value;
    const fn = document.getElementById('sys-u-fullname').value;
    const role = document.getElementById('sys-u-role').value;

    if (!un || !pw || !fn) {
        Swal.fire({
            icon: 'warning',
            title: 'Campos faltantes',
            text: 'Por favor complete todos los campos.',
        });
        return;
    }

    try {
        const res = await fetch(`${API_URL}/users`, {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({ username: un, password: pw, full_name: fn, role: role })
        });
        if (res.ok) {
            document.getElementById('sys-u-username').value = '';
            document.getElementById('sys-u-password').value = '';
            document.getElementById('sys-u-fullname').value = '';
            document.getElementById('sys-user-modal').classList.add('hidden'); // Close Modal

            Swal.fire({
                icon: 'success',
                title: 'Usuario Creado',
                text: 'El usuario del sistema ha sido creado con éxito.',
                timer: 2000,
                showConfirmButton: false
            });

            fetchSystemUsers();
        } else {
            const err = await res.json();
            Swal.fire({
                icon: 'error',
                title: 'Error',
                text: err.detail || "Error al crear usuario",
            });
        }
    } catch (e) { console.error(e); }
}

async function deleteSystemUser(id) {
    const result = await Swal.fire({
        title: '¿Eliminar usuario?',
        text: "Esta acción no se puede deshacer.",
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#3085d6',
        cancelButtonColor: '#d33',
        confirmButtonText: 'Sí, eliminar'
    });

    if (!result.isConfirmed) return;

    try {
        await fetch(`${API_URL}/users/${id}`, {
            method: 'DELETE',
            headers: getAuthHeaders()
        });
        Swal.fire('Eliminado', 'El usuario ha sido eliminado.', 'success');
        fetchSystemUsers();
    } catch (e) { console.error(e); }
}

// --- HISTORIAL ---
async function fetchHistory() {
    try {
        const res = await fetch(`${API_URL}/history`, { headers: getAuthHeaders() });
        const history = await res.json();
        renderHistory(history);
    } catch (e) { console.error(e); }
}

function renderHistory(history) {
    const tbody = document.getElementById('history-list-body');
    tbody.innerHTML = '';

    if (history.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-8 text-center text-sm text-slate-400">Sin movimientos registrados</td></tr>';
        return;
    }

    // FILTRO: Ocultar eventos de asignación si Módulo Personal está deshabilitado
    const isPersonnelEnabled = globalSettings['enable_personnel'] !== 'false';
    const filteredHistory = history.filter(h => {
        if (!isPersonnelEnabled && h.action === 'assignment_change') return false;
        return true;
    });

    if (filteredHistory.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-8 text-center text-sm text-slate-400">Sin movimientos registrados</td></tr>';
        return;
    }

    filteredHistory.forEach(h => {
        const date = new Date(h.timestamp).toLocaleString();


        let actionBadge = '';
        if (h.action === 'area_change') actionBadge = '<span class="inline-flex items-center px-2 py-1 rounded-md bg-blue-50 dark:bg-blue-900/30 text-xs font-bold text-blue-600 dark:text-blue-400"><i class="fas fa-map-marker-alt mr-1"></i>Cambio Área</span>';
        else if (h.action === 'assignment_change') actionBadge = '<span class="inline-flex items-center px-2 py-1 rounded-md bg-purple-50 dark:bg-purple-900/30 text-xs font-bold text-purple-600 dark:text-purple-400"><i class="fas fa-user-tag mr-1"></i>Asignación</span>';
        else actionBadge = `<span class="inline-flex items-center px-2 py-1 rounded-md text-xs font-bold bg-slate-100 text-slate-600">${h.action}</span>`;

        const device = allDevices.find(d => d.mac_address === h.device_mac_address);
        const devDisplay = device ? (device.ip_address || device.hostname || h.device_mac_address) : h.device_mac_address;

        const tr = document.createElement('tr');
        tr.className = "hover:bg-slate-50/50 dark:hover:bg-slate-700/30 transition-colors";
        tr.innerHTML = `
            <td class="px-6 py-4 whitespace-nowrap text-xs text-slate-500 dark:text-slate-400">${date}</td>
            <td class="px-6 py-4 whitespace-nowrap text-sm font-medium text-slate-700 dark:text-slate-200">
                ${devDisplay}
            </td>
             <td class="px-6 py-4 whitespace-nowrap">
                ${actionBadge}
            </td>
            <td class="px-6 py-4 text-xs text-slate-600 dark:text-slate-300">
                <div class="flex items-center gap-2">
                    <span class="line-through text-red-400 opacity-70">${h.old_value || '-'}</span>
                    <i class="fas fa-arrow-right text-slate-300 text-[10px]"></i>
                    <span class="font-bold text-emerald-600 dark:text-emerald-400">${h.new_value || '-'}</span>
                </div>
            </td>
            <td class="px-6 py-4 whitespace-nowrap text-xs font-bold text-slate-400 tracking-wider uppercase">
                ${h.changed_by || 'Sistema'}
            </td>
        `;
        tbody.appendChild(tr);
    });
}


function populateSelects(areas) {
    const update = (id) => {
        const s = document.getElementById(id);
        if (!s) return;
        const current = s.value;
        let initialOpt = '';
        if (id === 'new-p-area') initialOpt = '<option value="">Seleccionar Área</option>';
        else if (id === 'adv-area') initialOpt = '<option value="">Sin Área Asignada</option>';
        else if (id === 'filter-area') initialOpt = '<option value="all">Todas las Áreas</option>';
        else if (id === 'p-area') initialOpt = '<option value="">Seleccionar Área</option>';

        s.innerHTML = initialOpt;
        areas.forEach(a => {
            const opt = document.createElement('option');
            opt.value = a;
            opt.innerText = a;
            s.appendChild(opt);
        });
        if (current && current !== '') s.value = current;
    };
    update('new-p-area');
    update('adv-area');
    update('filter-area');
    update('p-area');


    ['new-p-area', 'filter-area', 'p-area'].forEach(id => {
        const el = document.getElementById(id);
        if (el) {
            if (el.tomselect) el.tomselect.sync();
            else new TomSelect(`#${id}`, {
                create: false,
                sortField: { field: "text", direction: "asc" },
                placeholder: "Buscar...",
                plugins: ['dropdown_input'],
            });
        }
    });
}

function getInitials(name) {
    return name.split(' ').map(n => n[0]).slice(0, 2).join('');
}

function cleanCPU(cpu) {
    if (!cpu) return '';
    return cpu.replace(/Intel\(R\)\s*Core\(TM\)\s*/i, '').split('CPU')[0].trim();
}

function filterDevices() {
    renderDevicesFlat(allDevices);
}

// --- Lógica Modal ---
function openModal(mac) {
    if (currentUser && currentUser.role !== 'admin') {
        Swal.fire({
            icon: 'error',
            title: 'Acceso Denegado',
            text: 'No tienes permisos de edición',
        });
        return;
    }

    const dev = allDevices.find(d => d.mac_address === mac);
    if (!dev) return;

    document.getElementById('adv-hostname').innerText = dev.hostname || 'Desconocido';
    document.getElementById('adv-ip').innerText = dev.ip_address || '-';
    document.getElementById('adv-cpu').innerText = cleanCPU(dev.cpu_info) || '-';
    document.getElementById('adv-ram').innerText = dev.ram_info || '-';

    // Cargar Código Patrimonial
    const patInput = document.getElementById('adv-patrimonial');
    if (patInput) patInput.value = dev.patrimonial_code || '';

    // Mejor Visualización de Disco
    let diskDisplay = dev.disk_info || '-';
    if (dev.ssd_storage || dev.hdd_storage) {
        let parts = [];
        if (dev.ssd_storage && dev.ssd_storage !== '0GB') parts.push(`SSD: ${dev.ssd_storage}`);
        if (dev.hdd_storage && dev.hdd_storage !== '0GB') parts.push(`HDD: ${dev.hdd_storage}`);
        if (parts.length > 0) diskDisplay = parts.join(' + ');
    }
    document.getElementById('adv-disk').innerText = diskDisplay;

    let tsArea = document.getElementById('adv-area').tomselect;
    if (!tsArea) {
        tsArea = new TomSelect("#adv-area", {
            create: false,
            sortField: { field: "text", direction: "asc" },
            placeholder: "Buscar Área...",
            plugins: ['dropdown_input'],
        });
    } else {
        tsArea.sync();
    }
    tsArea.setValue(dev.area || "");

    document.getElementById('adv-mac-hidden').value = mac;

    const pSelect = document.getElementById('adv-personnel');
    if (pSelect.tomselect) pSelect.tomselect.destroy();

    pSelect.innerHTML = '<option value="">- Sin Asignar -</option>';
    allPersonnel.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.id;
        opt.innerText = p.full_name;
        if (dev.assigned_to_personnel_id == p.id) opt.selected = true;
        pSelect.appendChild(opt);
    });

    new TomSelect("#adv-personnel", {
        create: false,
        sortField: { field: "text", direction: "asc" },
        placeholder: "Buscar Responsable...",
        plugins: ['dropdown_input'],
    });

    const personnelContainer = pSelect.closest('div').parentElement;

    if (personnelContainer) {
        if (globalSettings['enable_personnel'] === 'false') {
            personnelContainer.classList.add('hidden');
        } else {
            personnelContainer.classList.remove('hidden');
        }
    }

    document.getElementById('advanced-modal').classList.remove('hidden');
}

function closeAdvancedModal() {
    document.getElementById('advanced-modal').classList.add('hidden');
}

async function saveAdvanced() {
    if (currentUser && currentUser.role !== 'admin') return;

    const mac = document.getElementById('adv-mac-hidden').value;
    const area = document.getElementById('adv-area').value;
    const pid = document.getElementById('adv-personnel').value;
    const patrimonialCode = document.getElementById('adv-patrimonial').value;

    try {
        const payload = {
            area: area,
            assigned_to_personnel_id: pid ? parseInt(pid) : null,
            patrimonial_code: patrimonialCode
        };

        await fetch(`${API_URL}/devices/${mac}`, {
            method: 'PUT',
            headers: getAuthHeaders(),
            body: JSON.stringify(payload)
        });

        closeAdvancedModal();
        Swal.fire({
            icon: 'success',
            title: 'Guardado',
            text: 'La configuración del dispositivo ha sido actualizada.',
            timer: 2000,
            showConfirmButton: false
        });
        fetchDevices();
    } catch (e) {
        console.error(e);
        Swal.fire({
            icon: 'error',
            title: 'Error',
            text: 'Error al guardar cambios. Verifica tus permisos.',
        });
    }
}


function toggleAll(source, className) {
    const checkboxes = document.querySelectorAll('.' + className);
    checkboxes.forEach(cb => cb.checked = source.checked);
    updateBulkActionUI();
}

function updateBulkActionUI() {
    const selected = document.querySelectorAll('.row-checkbox:checked').length;
    const btn = document.getElementById('btn-bulk-delete');
    if (btn) {
        if (selected > 0) {
            btn.classList.remove('hidden');
            btn.querySelector('span').innerText = `Eliminar (${selected})`;
        } else {
            btn.classList.add('hidden');
        }
    }
}

document.addEventListener('change', function (e) {
    if (e.target.classList.contains('row-checkbox')) {
        updateBulkActionUI();
    }
});

async function deleteSelectedDevices() {
    if (currentUser && currentUser.role !== 'admin') return;

    const checkboxes = document.querySelectorAll('.row-checkbox:checked');
    const macs = Array.from(checkboxes).map(cb => cb.value);

    if (macs.length === 0) return;

    const result = await Swal.fire({
        title: '¿Eliminar seleccionados?',
        text: `Se eliminarán ${macs.length} dispositivos y su historial.`,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#ef4444',
        cancelButtonColor: '#94a3b8',
        confirmButtonText: 'Sí, eliminar',
        cancelButtonText: 'Cancelar'
    });

    if (result.isConfirmed) {
        try {
            const res = await fetch(`${API_URL}/devices/bulk-delete`, {
                method: 'POST',
                headers: getAuthHeaders(),
                body: JSON.stringify({ mac_addresses: macs })
            });

            if (res.ok) {
                Swal.fire('Eliminados', 'Los dispositivos han sido eliminados.', 'success');
                fetchDevices();
                const selectAll = document.querySelector('thead input[type="checkbox"]');
                if (selectAll) selectAll.checked = false;
                updateBulkActionUI();
            } else {
                throw new Error('Error al eliminar');
            }
        } catch (error) {
            console.error(error);
            Swal.fire('Error', 'No se pudieron eliminar algunos dispositivos.', 'error');
        }
    }
}

async function addPersonnel() {
    if (currentUser && currentUser.role !== 'admin') return;

    const name = document.getElementById('new-p-name').value;
    const area = document.getElementById('new-p-area').value;
    const role = document.getElementById('new-p-role').value;

    if (!name || !area) {
        Swal.fire({
            icon: 'warning',
            title: 'Campos Incompletos',
            text: 'El nombre y el área son obligatorios.',
        });
        return;
    }

    try {
        await fetch(`${API_URL}/personnel`, {
            method: 'POST',
            headers: getAuthHeaders(),
            body: JSON.stringify({ full_name: name, area, role })
        });
        document.getElementById('new-p-name').value = '';
        document.getElementById('new-p-role').value = '';
        document.getElementById('personnel-modal').classList.add('hidden'); // Close Modal

        Swal.fire({
            icon: 'success',
            title: '¡Registrado!',
            text: 'El personal ha sido agregado correctamente.',
            timer: 2000,
            showConfirmButton: false
        });

        fetchPersonnel();
    } catch (e) { console.error(e); }
}
// --- EXPORTAR EXCEL ---
function downloadExcel() {
    window.location.href = API_URL + '/reports/devices-excel';
}
