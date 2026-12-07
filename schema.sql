-- =============================================================
-- Unidad 4 - Sistema de inventario: esquema y datos de prueba
-- Este archivo solo crea tablas, indices y datos. Sirve para
-- ejecutarlo contra una base ya creada (local o en Render).
--   local : psql -U postgres -h localhost -d inventario_db -f schema.sql
--   render: psql "$DATABASE_URL" -f schema.sql
-- =============================================================

-- Se eliminan primero las tablas hijas, luego las padres
DROP TABLE IF EXISTS movimientos CASCADE;
DROP TABLE IF EXISTS productos CASCADE;
DROP TABLE IF EXISTS categorias CASCADE;
DROP TABLE IF EXISTS usuarios CASCADE;

-- =============================================================
-- Tablas
-- =============================================================

-- Usuarios del sistema. El password se guarda hasheado (salt:hash)
-- y el rol limita lo que cada quien puede hacer.
CREATE TABLE usuarios (
    id SERIAL PRIMARY KEY,
    nombre_usuario VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(200) NOT NULL,
    nombre_completo VARCHAR(100) NOT NULL,
    rol VARCHAR(20) NOT NULL CHECK (rol IN ('administrador', 'operador')),
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

-- Categorias para agrupar los productos.
CREATE TABLE categorias (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(80) UNIQUE NOT NULL,
    descripcion TEXT
);

-- Productos del inventario. categoria_id relaciona con categorias.
CREATE TABLE productos (
    id SERIAL PRIMARY KEY,
    nombre VARCHAR(120) NOT NULL,
    descripcion TEXT,
    precio NUMERIC(10,2) NOT NULL CHECK (precio >= 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    categoria_id INTEGER NOT NULL REFERENCES categorias(id),
    activo BOOLEAN NOT NULL DEFAULT TRUE
);

-- Movimientos de inventario: entradas y salidas de cada producto.
-- Sirve de historial y es lo que alimenta el modulo de reportes.
CREATE TABLE movimientos (
    id SERIAL PRIMARY KEY,
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    tipo VARCHAR(10) NOT NULL CHECK (tipo IN ('entrada', 'salida')),
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    fecha TIMESTAMP NOT NULL DEFAULT now(),
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    nota VARCHAR(255)
);

-- =============================================================
-- Indices para que busquedas y reportes no recorran todo
-- =============================================================
CREATE INDEX idx_productos_nombre ON productos (nombre);
CREATE INDEX idx_productos_categoria ON productos (categoria_id);
CREATE INDEX idx_movimientos_fecha ON movimientos (fecha);
CREATE INDEX idx_movimientos_producto ON movimientos (producto_id);

-- =============================================================
-- Datos de prueba
-- =============================================================

-- Usuarios. Las claves en texto plano son admin123 y operador123,
-- aqui solo va el hash (salt_hex:hash_hex con pbkdf2-sha256).
INSERT INTO usuarios (nombre_usuario, password_hash, nombre_completo, rol) VALUES
('admin',    '9babe8bbd7c9f6f065e0086ffa75cfbe:39e8e28dc87cf304e03a9486106315f62024749cb5da85d2f061c0ebccfa5d18', 'Luis Alan Alvarez', 'administrador'),
('operador', 'f47dff18edbf71bbb9c5eaa48ea6669a:c9a05bd2be5697b0b5e3e3f42902997a8e3bbe85f0036bfbff9db80c024ac386', 'Maria Garcia',      'operador');

INSERT INTO categorias (nombre, descripcion) VALUES
('Electronica', 'Equipos y accesorios electronicos'),
('Papeleria',   'Articulos de oficina y escuela'),
('Limpieza',    'Productos de limpieza'),
('Herramientas','Herramientas manuales');

-- El stock ya toma en cuenta los movimientos de abajo
-- (entradas menos salidas de cada producto).
INSERT INTO productos (nombre, descripcion, precio, stock, categoria_id) VALUES
('Laptop HP 15',            'Laptop de 15 pulgadas con 8 GB de RAM', 14500.00, 8,   1),
('Mouse inalambrico',       'Mouse optico con receptor USB',           350.00, 50,  1),
('Teclado USB',             'Teclado de membrana en espanol',          420.00, 30,  1),
('Cuaderno profesional',    'Cuaderno de 100 hojas rayadas',            45.50, 185, 2),
('Boligrafo azul caja x12', 'Caja con 12 boligrafos tinta azul',        60.00, 80,  2),
('Cloro 1L',                'Cloro liquido para limpieza general',      28.00, 110, 3),
('Jabon liquido 500ml',     'Jabon liquido para manos',                 55.00, 90,  3),
('Desarmador plano',        'Desarmador de punta plana 1/4 pulgada',    75.00, 40,  4),
('Cinta metrica 5m',        'Cinta metrica de 5 metros',                95.00, 25,  4);

-- Historial de movimientos de ejemplo.
INSERT INTO movimientos (producto_id, tipo, cantidad, usuario_id, nota) VALUES
(1, 'entrada', 10,   1, 'Compra inicial'),
(2, 'entrada', 50,   1, 'Compra inicial'),
(3, 'entrada', 30,   1, 'Compra inicial'),
(4, 'entrada', 200,  1, 'Compra inicial'),
(5, 'entrada', 80,   1, 'Compra inicial'),
(6, 'entrada', 120,  1, 'Compra inicial'),
(7, 'entrada', 90,   1, 'Compra inicial'),
(8, 'entrada', 40,   1, 'Compra inicial'),
(9, 'entrada', 25,   1, 'Compra inicial'),
(1, 'salida',  2,    2, 'Venta a cliente'),
(4, 'salida',  15,   2, 'Venta a cliente'),
(6, 'salida',  10,   2, 'Venta a cliente');
