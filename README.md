# Unidad 4 - Sistema de inventario (SSR)

Aplicacion web dinamica con renderizado del lado del servidor. Gestiona productos, categorias, usuarios y movimientos de inventario, con reportes filtrables.

## Stack

- Python 3 + FastAPI + Uvicorn
- Motor de plantillas Jinja2 (renderizado en el servidor)
- PostgreSQL (psycopg3)
- Autenticacion con contrasenas hasheadas (pbkdf2) y cookie de sesion firmada

## Estructura

```
Unidad4 Proyecto/
├── inventario.sql     # crea la base y ejecuta el esquema (local)
├── schema.sql         # tablas, indices y datos de prueba
├── backend/
│   ├── main.py        # rutas de la aplicacion
│   ├── database.py    # conexion a PostgreSQL
│   ├── seguridad.py   # hash de contrasenas y cookie de sesion
│   ├── templates/     # vistas Jinja2
│   └── static/css/    # estilos
├── render.yaml        # despliegue en Render
└── README.md
```

## Como ejecutarlo localmente

1. Crear la base de datos:

```powershell
psql -U postgres -h localhost -f inventario.sql
```

2. Preparar el entorno e instalar dependencias:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

3. Levantar el servidor:

```powershell
python -m uvicorn main:app --reload
```

4. Abrir http://127.0.0.1:8000

## Credenciales de prueba

| Usuario  | Contrasena   | Rol          |
|----------|--------------|--------------|
| admin    | admin123     | administrador |
| operador | operador123  | operador      |

El administrador puede gestionar categorias y usuarios. El operador maneja productos, movimientos y reportes.

## Despliegue en Render

El archivo `render.yaml` define el servicio web y la base PostgreSQL. Para desplegar:

1. Sube el repositorio a GitHub.
2. En Render, elige "New" y "Blueprint", y selecciona el repositorio.
3. Render crea el servicio y la base automaticamente con la variable `DATABASE_URL`.
4. Despues de que el servicio arranque, aplica el esquema a la base de Render (la base nueva esta vacia):

```powershell
psql "URL_EXTERNA_DE_LA_BASE" -f schema.sql
```

La URL externa se obtiene en la base de datos dentro del panel de Render.
