const { DataTypes } = require('sequelize');
const sequelize = require('../database');

const Personnel = sequelize.define('Personnel', {
    id: {
        type: DataTypes.INTEGER,
        primaryKey: true,
        autoIncrement: true
    },
    full_name: {
        type: DataTypes.STRING(150)
    },
    dni: {
        type: DataTypes.STRING(20)
    },
    area: {
        type: DataTypes.STRING(100)
    },
    role: {
        type: DataTypes.STRING(100)
    },
    email: {
        type: DataTypes.STRING(150)
    },
    phone: {
        type: DataTypes.STRING(50)
    },
    assigned_device_mac: {
        type: DataTypes.STRING(50),
        allowNull: true
    }
}, {
    tableName: 'personnel',
    timestamps: false
});

module.exports = Personnel;
