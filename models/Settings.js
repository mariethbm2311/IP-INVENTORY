const { DataTypes } = require('sequelize');
const sequelize = require('../database');

const Settings = sequelize.define('Settings', {
    key_name: {
        type: DataTypes.STRING(50),
        primaryKey: true
    },
    value: {
        type: DataTypes.STRING(500)
    },
    description: {
        type: DataTypes.STRING(200)
    }
}, {
    tableName: 'settings',
    timestamps: false
});

module.exports = Settings;
