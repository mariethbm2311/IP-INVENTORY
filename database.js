// --- CONFIGURACIÓN DE BASE DE DATOS ---
const { Sequelize } = require('sequelize');

const sequelize = new Sequelize('muni_inventory', 'root', '', {
    host: 'localhost',
    dialect: 'mysql',
    logging: false,
    define: {
        timestamps: false
    }
});

module.exports = sequelize;
