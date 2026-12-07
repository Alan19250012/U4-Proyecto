-- =============================================================
-- Unidad 4 - Sistema de inventario: script local completo
-- Crea la base y ejecuta el esquema (schema.sql).
-- Se ejecuta con: psql -U postgres -h localhost -f inventario.sql
-- =============================================================

DROP DATABASE IF EXISTS inventario_db WITH (FORCE);
CREATE DATABASE inventario_db;

\c inventario_db

\ir schema.sql
