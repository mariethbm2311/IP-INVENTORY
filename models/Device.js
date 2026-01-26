const { DataTypes } = require('sequelize');
const sequelize = require('../database');

const Device = sequelize.define('Device', {
    id: {
        type: DataTypes.INTEGER,
        primaryKey: true,
        autoIncrement: true
    },
    mac_address: {
        type: DataTypes.STRING(50),
        unique: true,
        allowNull: false
    },
    hostname: {
        type: DataTypes.STRING(100)
    },
    ip_address: { 
        type: DataTypes.STRING(50)
    },
    area: {
        type: DataTypes.STRING(100),
        defaultValue: "Sin Asignar"
    },
    cpu_info: {
        type: DataTypes.STRING(255)
    },
    ram_info: {
        type: DataTypes.STRING(50)
    },
    disk_info: {
        type: DataTypes.STRING(100)
    },
    os_info: {
        type: DataTypes.STRING(100)
    },
    user_logged: {
        type: DataTypes.STRING(100)
    },
    last_seen: {
        type: DataTypes.DATE,
        defaultValue: DataTypes.NOW
    },
    manual_status: {
        type: DataTypes.STRING(20),
        defaultValue: "auto"
    },
    notes: {
        type: DataTypes.TEXT
    },
    tags: {
        type: DataTypes.STRING(500)
    },
    device_type: {
        type: DataTypes.STRING(50),
        defaultValue: "Desktop"
    },
    location: {
        type: DataTypes.STRING(200)
    },
    antivirus_status: {
        type: DataTypes.STRING(50)
    },
    ssd_storage: {
        type: DataTypes.STRING(50)
    },
    hdd_storage: {
        type: DataTypes.STRING(50)
    },
    connection_speed: {
        type: DataTypes.FLOAT
    },
    last_registration_date: {
        type: DataTypes.DATE
    },
    patrimonial_code: {
        type: DataTypes.STRING(100)
    },
    assigned_to_personnel_id: {
        type: DataTypes.INTEGER,
        allowNull: true
    }
}, {
    tableName: 'devices',
    timestamps: false
});

module.exports = Device;
