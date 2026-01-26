const { DataTypes } = require('sequelize');
const sequelize = require('../database');

const SystemUser = sequelize.define('SystemUser', {
    id: {
        type: DataTypes.INTEGER,
        primaryKey: true,
        autoIncrement: true
    },
    username: {
        type: DataTypes.STRING(50),
        unique: true
    },
    hashed_password: {
        type: DataTypes.STRING(200)
    },
    role: {
        type: DataTypes.STRING(20),
        defaultValue: "viewer"
    },
    full_name: {
        type: DataTypes.STRING(100)
    },
    created_at: {
        type: DataTypes.DATE,
        defaultValue: DataTypes.NOW
    }
}, {
    tableName: 'system_users',
    timestamps: false
});

module.exports = SystemUser;
