const { DataTypes } = require('sequelize');
const sequelize = require('../database');

const DeviceHistory = sequelize.define('DeviceHistory', {
    id: {
        type: DataTypes.INTEGER,
        primaryKey: true,
        autoIncrement: true
    },
    device_mac_address: {
        type: DataTypes.STRING(50),
        allowNull: false
    },
    action: {
        type: DataTypes.STRING(100)
    },
    old_value: {
        type: DataTypes.STRING(500)
    },
    new_value: {
        type: DataTypes.STRING(500)
    },
    changed_by: {
        type: DataTypes.STRING(150)
    },
    timestamp: {
        type: DataTypes.DATE,
        defaultValue: DataTypes.NOW
    }
}, {
    tableName: 'device_history',
    timestamps: false
});

module.exports = DeviceHistory;
