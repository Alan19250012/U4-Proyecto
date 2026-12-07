# main.py
# Aplicacion web SSR del sistema de inventario.
# Todas las vistas se renderizan en el servidor con Jinja2, nada de
# renderizar con JavaScript en el cliente.

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Depends, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from database import get_connection, inicializar_base
import seguridad


@asynccontextmanager
async def lifespan(app):
    # Al arrancar se crean las tablas y los datos de prueba si faltan.
    inicializar_base()
    yield


app = FastAPI(title="Sistema de inventario", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# Excepciones propias para proteger las rutas. El manejador devuelve
# una redireccion en lugar de una pagina de error.
class RequiereLogin(Exception):
    pass


class RequiereAdmin(Exception):
    pass


@app.exception_handler(RequiereLogin)
def manejar_requiere_login(request, exc):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(RequiereAdmin)
def manejar_requiere_admin(request, exc):
    return RedirectResponse("/", status_code=303)


# ------------------------------------------------------------------
# Autenticacion y sesion
# ------------------------------------------------------------------

def usuario_actual(request: Request):
    """Lee la cookie de sesion y devuelve el usuario logueado o None."""
    cookie = request.cookies.get("sesion")
    user_id = seguridad.verificar_cookie_sesion(cookie)
    if user_id is None:
        return None
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nombre_usuario, nombre_completo, rol "
                "FROM usuarios WHERE id = %s AND activo = TRUE",
                (user_id,),
            )
            fila = cur.fetchone()
    if fila is None:
        return None
    columnas = ["id", "nombre_usuario", "nombre_completo", "rol"]
    return dict(zip(columnas, fila))


def requerir_login(request: Request, usuario=Depends(usuario_actual)):
    """Exige sesion iniciada. Si no hay, lanza una excepcion que redirige."""
    if usuario is None:
        raise RequiereLogin()
    return usuario


def requerir_admin(request: Request, usuario=Depends(usuario_actual)):
    """Exige rol administrador. Si no, lanza una excepcion que redirige."""
    if usuario is None:
        raise RequiereLogin()
    if usuario["rol"] != "administrador":
        raise RequiereAdmin()
    return usuario


def _listar_categorias():
    """Regresa todas las categorias ordenadas por nombre."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nombre FROM categorias ORDER BY nombre")
            return cur.fetchall()


def _listar_productos_activos():
    """Regresa id y nombre de los productos activos."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nombre FROM productos WHERE activo = TRUE ORDER BY nombre"
            )
            return cur.fetchall()


# ------------------------------------------------------------------
# Login y logout
# ------------------------------------------------------------------

@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    if usuario_actual(request) is not None:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"request": request, "usuario": None})


@app.post("/login")
def login(request: Request, nombre_usuario: str = Form(...), password: str = Form(...)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, password_hash FROM usuarios "
                "WHERE nombre_usuario = %s AND activo = TRUE",
                (nombre_usuario,),
            )
            fila = cur.fetchone()

    if fila is None or not seguridad.verificar_password(password, fila[1]):
        return templates.TemplateResponse(request, 
            "login.html",
            {"request": request, "usuario": None, "error": "Usuario o contrasena incorrectos"},
            status_code=401,
        )

    respuesta = RedirectResponse("/", status_code=303)
    respuesta.set_cookie("sesion", seguridad.crear_cookie_sesion(fila[0]), httponly=True, samesite="lax")
    return respuesta


@app.get("/logout")
def logout():
    respuesta = RedirectResponse("/login", status_code=303)
    respuesta.delete_cookie("sesion")
    return respuesta


# ------------------------------------------------------------------
# Dashboard
# ------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, usuario=Depends(requerir_login)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM productos WHERE activo = TRUE")
            total_productos = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM categorias")
            total_categorias = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM movimientos")
            total_movimientos = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM productos WHERE activo = TRUE AND stock <= 5")
            stock_bajo = cur.fetchone()[0]

    return templates.TemplateResponse(request, 
        "dashboard.html",
        {
            "request": request,
            "usuario": usuario,
            "total_productos": total_productos,
            "total_categorias": total_categorias,
            "total_movimientos": total_movimientos,
            "stock_bajo": stock_bajo,
        },
    )


# ------------------------------------------------------------------
# Productos (CRUD completo)
# ------------------------------------------------------------------

@app.get("/productos", response_class=HTMLResponse)
def lista_productos(request: Request, usuario=Depends(requerir_login), q: str = ""):
    with get_connection() as conn:
        with conn.cursor() as cur:
            if q:
                cur.execute(
                    "SELECT p.id, p.nombre, p.descripcion, p.precio, p.stock, "
                    "c.nombre AS categoria, p.activo "
                    "FROM productos p JOIN categorias c ON p.categoria_id = c.id "
                    "WHERE p.nombre ILIKE %s ORDER BY p.nombre",
                    (f"%{q}%",),
                )
            else:
                cur.execute(
                    "SELECT p.id, p.nombre, p.descripcion, p.precio, p.stock, "
                    "c.nombre AS categoria, p.activo "
                    "FROM productos p JOIN categorias c ON p.categoria_id = c.id "
                    "ORDER BY p.nombre"
                )
            columnas = [d.name for d in cur.description]
            productos = [dict(zip(columnas, f)) for f in cur.fetchall()]

    return templates.TemplateResponse(request, 
        "productos/lista.html",
        {"request": request, "usuario": usuario, "productos": productos, "q": q},
    )


@app.get("/productos/nuevo", response_class=HTMLResponse)
def form_nuevo_producto(request: Request, usuario=Depends(requerir_login)):
    return templates.TemplateResponse(request, 
        "productos/formulario.html",
        {"request": request, "usuario": usuario, "categorias": _listar_categorias(), "producto": None},
    )


@app.post("/productos/nuevo")
def crear_producto(
    request: Request,
    usuario=Depends(requerir_login),
    nombre: str = Form(...),
    descripcion: str = Form(""),
    precio: float = Form(...),
    stock: int = Form(...),
    categoria_id: int = Form(...),
):
    if not nombre.strip():
        return _form_producto_error(request, usuario, "El nombre no puede quedar vacio", nombre, descripcion, precio, stock, categoria_id)
    if precio < 0 or stock < 0:
        return _form_producto_error(request, usuario, "El precio y el stock no pueden ser negativos", nombre, descripcion, precio, stock, categoria_id)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO productos (nombre, descripcion, precio, stock, categoria_id) "
                "VALUES (%s, %s, %s, %s, %s)",
                (nombre.strip(), descripcion, precio, stock, categoria_id),
            )

    return RedirectResponse("/productos?msg=Producto+creado", status_code=303)


@app.get("/productos/{producto_id}/editar", response_class=HTMLResponse)
def form_editar_producto(request: Request, producto_id: int, usuario=Depends(requerir_login)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nombre, descripcion, precio, stock, categoria_id "
                "FROM productos WHERE id = %s",
                (producto_id,),
            )
            fila = cur.fetchone()
    if fila is None:
        return RedirectResponse("/productos?msg=Producto+no+encontrado&tipo=error", status_code=303)
    columnas = ["id", "nombre", "descripcion", "precio", "stock", "categoria_id"]
    producto = dict(zip(columnas, fila))

    return templates.TemplateResponse(request, 
        "productos/formulario.html",
        {"request": request, "usuario": usuario, "categorias": _listar_categorias(), "producto": producto},
    )


@app.post("/productos/{producto_id}/editar")
def editar_producto(
    request: Request,
    producto_id: int,
    usuario=Depends(requerir_login),
    nombre: str = Form(...),
    descripcion: str = Form(""),
    precio: float = Form(...),
    stock: int = Form(...),
    categoria_id: int = Form(...),
):
    if not nombre.strip():
        return _form_producto_error(request, usuario, "El nombre no puede quedar vacio", nombre, descripcion, precio, stock, categoria_id, producto_id)
    if precio < 0 or stock < 0:
        return _form_producto_error(request, usuario, "El precio y el stock no pueden ser negativos", nombre, descripcion, precio, stock, categoria_id, producto_id)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE productos SET nombre = %s, descripcion = %s, precio = %s, "
                "stock = %s, categoria_id = %s WHERE id = %s",
                (nombre.strip(), descripcion, precio, stock, categoria_id, producto_id),
            )

    return RedirectResponse("/productos?msg=Producto+actualizado", status_code=303)


@app.get("/productos/{producto_id}/eliminar", response_class=HTMLResponse)
def confirmar_eliminar_producto(request: Request, producto_id: int, usuario=Depends(requerir_login)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nombre FROM productos WHERE id = %s", (producto_id,))
            fila = cur.fetchone()
    if fila is None:
        return RedirectResponse("/productos?msg=Producto+no+encontrado&tipo=error", status_code=303)

    return templates.TemplateResponse(request, 
        "productos/eliminar.html",
        {"request": request, "usuario": usuario, "producto": {"id": fila[0], "nombre": fila[1]}},
    )


@app.post("/productos/{producto_id}/eliminar")
def eliminar_producto(request: Request, producto_id: int, usuario=Depends(requerir_login)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM productos WHERE id = %s", (producto_id,))
    return RedirectResponse("/productos?msg=Producto+eliminado", status_code=303)


def _form_producto_error(request, usuario, error, nombre, descripcion, precio, stock, categoria_id, producto_id=None):
    return templates.TemplateResponse(request, 
        "productos/formulario.html",
        {
            "request": request,
            "usuario": usuario,
            "categorias": _listar_categorias(),
            "producto": {"id": producto_id, "nombre": nombre, "descripcion": descripcion, "precio": precio, "stock": stock, "categoria_id": categoria_id},
            "error": error,
        },
    )


# ------------------------------------------------------------------
# Categorias (solo administrador)
# ------------------------------------------------------------------

@app.get("/categorias", response_class=HTMLResponse)
def lista_categorias(request: Request, usuario=Depends(requerir_admin)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT c.id, c.nombre, c.descripcion, COUNT(p.id) AS total "
                "FROM categorias c LEFT JOIN productos p ON p.categoria_id = c.id "
                "GROUP BY c.id ORDER BY c.nombre"
            )
            columnas = [d.name for d in cur.description]
            categorias = [dict(zip(columnas, f)) for f in cur.fetchall()]

    return templates.TemplateResponse(request, 
        "categorias/lista.html",
        {"request": request, "usuario": usuario, "categorias": categorias},
    )


@app.get("/categorias/nuevo", response_class=HTMLResponse)
def form_nueva_categoria(request: Request, usuario=Depends(requerir_admin)):
    return templates.TemplateResponse(request, 
        "categorias/formulario.html",
        {"request": request, "usuario": usuario, "categoria": None},
    )


@app.post("/categorias/nuevo")
def crear_categoria(request: Request, usuario=Depends(requerir_admin), nombre: str = Form(...), descripcion: str = Form("")):
    if not nombre.strip():
        return templates.TemplateResponse(request, 
            "categorias/formulario.html",
            {"request": request, "usuario": usuario, "categoria": {"nombre": nombre, "descripcion": descripcion}, "error": "El nombre no puede quedar vacio"},
        )
    with get_connection() as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    "INSERT INTO categorias (nombre, descripcion) VALUES (%s, %s)",
                    (nombre.strip(), descripcion),
                )
            except Exception:
                return templates.TemplateResponse(request, 
                    "categorias/formulario.html",
                    {"request": request, "usuario": usuario, "categoria": {"nombre": nombre, "descripcion": descripcion}, "error": "Ya existe una categoria con ese nombre"},
                )
    return RedirectResponse("/categorias?msg=Categoria+creada", status_code=303)


@app.get("/categorias/{categoria_id}/editar", response_class=HTMLResponse)
def form_editar_categoria(request: Request, categoria_id: int, usuario=Depends(requerir_admin)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nombre, descripcion FROM categorias WHERE id = %s", (categoria_id,))
            fila = cur.fetchone()
    if fila is None:
        return RedirectResponse("/categorias?msg=Categoria+no+encontrada&tipo=error", status_code=303)
    categoria = {"id": fila[0], "nombre": fila[1], "descripcion": fila[2]}
    return templates.TemplateResponse(request, 
        "categorias/formulario.html",
        {"request": request, "usuario": usuario, "categoria": categoria},
    )


@app.post("/categorias/{categoria_id}/editar")
def editar_categoria(request: Request, categoria_id: int, usuario=Depends(requerir_admin), nombre: str = Form(...), descripcion: str = Form("")):
    if not nombre.strip():
        return templates.TemplateResponse(request, 
            "categorias/formulario.html",
            {"request": request, "usuario": usuario, "categoria": {"id": categoria_id, "nombre": nombre, "descripcion": descripcion}, "error": "El nombre no puede quedar vacio"},
        )
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE categorias SET nombre = %s, descripcion = %s WHERE id = %s",
                (nombre.strip(), descripcion, categoria_id),
            )
    return RedirectResponse("/categorias?msg=Categoria+actualizada", status_code=303)


@app.get("/categorias/{categoria_id}/eliminar", response_class=HTMLResponse)
def confirmar_eliminar_categoria(request: Request, categoria_id: int, usuario=Depends(requerir_admin)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nombre FROM categorias WHERE id = %s", (categoria_id,))
            fila = cur.fetchone()
    if fila is None:
        return RedirectResponse("/categorias?msg=Categoria+no+encontrada&tipo=error", status_code=303)
    return templates.TemplateResponse(request, 
        "categorias/eliminar.html",
        {"request": request, "usuario": usuario, "categoria": {"id": fila[0], "nombre": fila[1]}},
    )


@app.post("/categorias/{categoria_id}/eliminar")
def eliminar_categoria(request: Request, categoria_id: int, usuario=Depends(requerir_admin)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM productos WHERE categoria_id = %s", (categoria_id,)
            )
            if cur.fetchone()[0] > 0:
                return RedirectResponse(
                    "/categorias?msg=No+se+puede+eliminar,+hay+productos+en+esa+categoria&tipo=error",
                    status_code=303,
                )
            cur.execute("DELETE FROM categorias WHERE id = %s", (categoria_id,))
    return RedirectResponse("/categorias?msg=Categoria+eliminada", status_code=303)


# ------------------------------------------------------------------
# Usuarios (solo administrador)
# ------------------------------------------------------------------

@app.get("/usuarios", response_class="HTMLResponse")
def lista_usuarios(request: Request, usuario=Depends(requerir_admin)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nombre_usuario, nombre_completo, rol, activo "
                "FROM usuarios ORDER BY nombre_usuario"
            )
            columnas = [d.name for d in cur.description]
            usuarios = [dict(zip(columnas, f)) for f in cur.fetchall()]

    return templates.TemplateResponse(request, 
        "usuarios/lista.html",
        {"request": request, "usuario": usuario, "usuarios": usuarios},
    )


@app.get("/usuarios/nuevo", response_class="HTMLResponse")
def form_nuevo_usuario(request: Request, usuario=Depends(requerir_admin)):
    return templates.TemplateResponse(request, 
        "usuarios/formulario.html",
        {"request": request, "usuario": usuario, "usuario_editar": None},
    )


@app.post("/usuarios/nuevo")
def crear_usuario(
    request: Request,
    usuario=Depends(requerir_admin),
    nombre_usuario: str = Form(...),
    nombre_completo: str = Form(...),
    rol: str = Form(...),
    password: str = Form(...),
):
    if not nombre_usuario.strip() or not password:
        return _form_usuario_error(request, usuario, "El usuario y la contrasena no pueden quedar vacios", nombre_usuario, nombre_completo, rol, None)
    if rol not in ("administrador", "operador"):
        return _form_usuario_error(request, usuario, "El rol no es valido", nombre_usuario, nombre_completo, rol, None)

    hash_ = seguridad.hashear_password(password)
    with get_connection() as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    "INSERT INTO usuarios (nombre_usuario, password_hash, nombre_completo, rol) "
                    "VALUES (%s, %s, %s, %s)",
                    (nombre_usuario.strip(), hash_, nombre_completo, rol),
                )
            except Exception:
                return _form_usuario_error(request, usuario, "Ese nombre de usuario ya existe", nombre_usuario, nombre_completo, rol, None)
    return RedirectResponse("/usuarios?msg=Usuario+creado", status_code=303)


@app.get("/usuarios/{usuario_id}/editar", response_class="HTMLResponse")
def form_editar_usuario(request: Request, usuario_id: int, usuario=Depends(requerir_admin)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, nombre_usuario, nombre_completo, rol, activo "
                "FROM usuarios WHERE id = %s",
                (usuario_id,),
            )
            fila = cur.fetchone()
    if fila is None:
        return RedirectResponse("/usuarios?msg=Usuario+no+encontrado&tipo=error", status_code=303)
    columnas = ["id", "nombre_usuario", "nombre_completo", "rol", "activo"]
    usuario_editar = dict(zip(columnas, fila))

    return templates.TemplateResponse(request, 
        "usuarios/formulario.html",
        {"request": request, "usuario": usuario, "usuario_editar": usuario_editar},
    )


@app.post("/usuarios/{usuario_id}/editar")
def editar_usuario(
    request: Request,
    usuario_id: int,
    usuario=Depends(requerir_admin),
    nombre_usuario: str = Form(...),
    nombre_completo: str = Form(...),
    rol: str = Form(...),
    activo: str = Form("off"),
    password: str = Form(""),
):
    if not nombre_usuario.strip():
        return _form_usuario_error(request, usuario, "El usuario no puede quedar vacio", nombre_usuario, nombre_completo, rol, usuario_id)
    if rol not in ("administrador", "operador"):
        return _form_usuario_error(request, usuario, "El rol no es valido", nombre_usuario, nombre_completo, rol, usuario_id)

    activo_bool = activo == "on"
    with get_connection() as conn:
        with conn.cursor() as cur:
            if password:
                cur.execute(
                    "UPDATE usuarios SET nombre_usuario = %s, nombre_completo = %s, rol = %s, "
                    "activo = %s, password_hash = %s WHERE id = %s",
                    (nombre_usuario.strip(), nombre_completo, rol, activo_bool, seguridad.hashear_password(password), usuario_id),
                )
            else:
                cur.execute(
                    "UPDATE usuarios SET nombre_usuario = %s, nombre_completo = %s, rol = %s, "
                    "activo = %s WHERE id = %s",
                    (nombre_usuario.strip(), nombre_completo, rol, activo_bool, usuario_id),
                )
    return RedirectResponse("/usuarios?msg=Usuario+actualizado", status_code=303)


@app.get("/usuarios/{usuario_id}/eliminar", response_class="HTMLResponse")
def confirmar_eliminar_usuario(request: Request, usuario_id: int, usuario=Depends(requerir_admin)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, nombre_usuario FROM usuarios WHERE id = %s", (usuario_id,))
            fila = cur.fetchone()
    if fila is None:
        return RedirectResponse("/usuarios?msg=Usuario+no+encontrado&tipo=error", status_code=303)
    return templates.TemplateResponse(request, 
        "usuarios/eliminar.html",
        {"request": request, "usuario": usuario, "usuario_eliminar": {"id": fila[0], "nombre_usuario": fila[1]}},
    )


@app.post("/usuarios/{usuario_id}/eliminar")
def eliminar_usuario(request: Request, usuario_id: int, usuario=Depends(requerir_admin)):
    # No se puede eliminar el usuario que esta usando la sesion
    if usuario_id == usuario["id"]:
        return RedirectResponse("/usuarios?msg=No+te+puedes+eliminar+a+ti+mismo&tipo=error", status_code=303)
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM usuarios WHERE id = %s", (usuario_id,))
    return RedirectResponse("/usuarios?msg=Usuario+eliminado", status_code=303)


def _form_usuario_error(request, usuario, error, nombre_usuario, nombre_completo, rol, usuario_id):
    return templates.TemplateResponse(request, 
        "usuarios/formulario.html",
        {
            "request": request,
            "usuario": usuario,
            "usuario_editar": {"id": usuario_id, "nombre_usuario": nombre_usuario, "nombre_completo": nombre_completo, "rol": rol},
            "error": error,
        },
    )


# ------------------------------------------------------------------
# Movimientos (entradas y salidas)
# ------------------------------------------------------------------

@app.get("/movimientos", response_class="HTMLResponse")
def lista_movimientos(request: Request, usuario=Depends(requerir_login)):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT m.id, p.nombre AS producto, m.tipo, m.cantidad, m.fecha, "
                "u.nombre_usuario AS usuario, m.nota "
                "FROM movimientos m "
                "JOIN productos p ON m.producto_id = p.id "
                "JOIN usuarios u ON m.usuario_id = u.id "
                "ORDER BY m.fecha DESC, m.id DESC"
            )
            columnas = [d.name for d in cur.description]
            movimientos = [dict(zip(columnas, f)) for f in cur.fetchall()]

    return templates.TemplateResponse(request, 
        "movimientos/lista.html",
        {"request": request, "usuario": usuario, "movimientos": movimientos},
    )


@app.get("/movimientos/nuevo", response_class="HTMLResponse")
def form_nuevo_movimiento(request: Request, usuario=Depends(requerir_login)):
    return templates.TemplateResponse(request, 
        "movimientos/nuevo.html",
        {"request": request, "usuario": usuario, "productos": _listar_productos_activos()},
    )


@app.post("/movimientos/nuevo")
def crear_movimiento(
    request: Request,
    usuario=Depends(requerir_login),
    producto_id: int = Form(...),
    tipo: str = Form(...),
    cantidad: int = Form(...),
    nota: str = Form(""),
):
    if tipo not in ("entrada", "salida"):
        return _form_movimiento_error(request, usuario, "El tipo no es valido", producto_id, tipo, cantidad, nota)
    if cantidad <= 0:
        return _form_movimiento_error(request, usuario, "La cantidad debe ser mayor a cero", producto_id, tipo, cantidad, nota)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT stock FROM productos WHERE id = %s AND activo = TRUE", (producto_id,))
            fila = cur.fetchone()
            if fila is None:
                return _form_movimiento_error(request, usuario, "El producto no existe", producto_id, tipo, cantidad, nota)

            stock = fila[0]
            if tipo == "salida" and cantidad > stock:
                return _form_movimiento_error(request, usuario, f"No hay suficiente stock (quedan {stock})", producto_id, tipo, cantidad, nota)

            nuevo_stock = stock + cantidad if tipo == "entrada" else stock - cantidad
            cur.execute("UPDATE productos SET stock = %s WHERE id = %s", (nuevo_stock, producto_id))
            cur.execute(
                "INSERT INTO movimientos (producto_id, tipo, cantidad, usuario_id, nota) "
                "VALUES (%s, %s, %s, %s, %s)",
                (producto_id, tipo, cantidad, usuario["id"], nota),
            )

    return RedirectResponse("/movimientos?msg=Movimiento+registrado", status_code=303)


def _form_movimiento_error(request, usuario, error, producto_id, tipo, cantidad, nota):
    return templates.TemplateResponse(request, 
        "movimientos/nuevo.html",
        {
            "request": request,
            "usuario": usuario,
            "productos": _listar_productos_activos(),
            "error": error,
            "valores": {"producto_id": producto_id, "tipo": tipo, "cantidad": cantidad, "nota": nota},
        },
    )


# ------------------------------------------------------------------
# Reportes con filtros
# ------------------------------------------------------------------

@app.get("/reportes", response_class="HTMLResponse")
def reportes(
    request: Request,
    usuario=Depends(requerir_login),
    desde: str = "",
    hasta: str = "",
    tipo: str = "",
    producto_id: str = "",
):
    condiciones = []
    parametros = []

    if desde:
        condiciones.append("m.fecha >= %s")
        parametros.append(desde)
    if hasta:
        condiciones.append("m.fecha <= %s")
        parametros.append(hasta + " 23:59:59")
    if tipo in ("entrada", "salida"):
        condiciones.append("m.tipo = %s")
        parametros.append(tipo)
    if producto_id.isdigit():
        condiciones.append("m.producto_id = %s")
        parametros.append(int(producto_id))

    where = (" WHERE " + " AND ".join(condiciones)) if condiciones else ""

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT m.id, p.nombre AS producto, m.tipo, m.cantidad, m.fecha, "
                "u.nombre_usuario AS usuario, m.nota "
                "FROM movimientos m "
                "JOIN productos p ON m.producto_id = p.id "
                "JOIN usuarios u ON m.usuario_id = u.id" + where +
                " ORDER BY m.fecha DESC, m.id DESC",
                parametros,
            )
            columnas = [d.name for d in cur.description]
            movimientos = [dict(zip(columnas, f)) for f in cur.fetchall()]

            total_entradas = sum(m["cantidad"] for m in movimientos if m["tipo"] == "entrada")
            total_salidas = sum(m["cantidad"] for m in movimientos if m["tipo"] == "salida")

    return templates.TemplateResponse(request, 
        "reportes/reporte.html",
        {
            "request": request,
            "usuario": usuario,
            "movimientos": movimientos,
            "desde": desde,
            "hasta": hasta,
            "tipo": tipo,
            "producto_id": producto_id,
            "productos": _listar_productos_activos(),
            "total_entradas": total_entradas,
            "total_salidas": total_salidas,
        },
    )
