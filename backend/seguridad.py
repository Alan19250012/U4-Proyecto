# seguridad.py
# Tiene lo necesario para las contrasenas y la cookie de sesion.
# Se usa solo la libreria estandar, sin dependencias extra.

import hashlib
import hmac
import os
import secrets

# Cantidad de iteraciones del hash. 100000 alcanza para una practica.
ITERACIONES = 100000


def hashear_password(password):
    """Regresa la contrasena hasheada como sal_hex:hash_hex (pbkdf2)."""
    sal = secrets.token_bytes(16)
    hash_ = hashlib.pbkdf2_hmac("sha256", password.encode(), sal, ITERACIONES)
    return sal.hex() + ":" + hash_.hex()


def verificar_password(password, guardado):
    """Compara la contrasena contra un hash guardado. Regresa True o False."""
    try:
        sal_hex, hash_hex = guardado.split(":")
    except ValueError:
        return False
    sal = bytes.fromhex(sal_hex)
    hash_ = hashlib.pbkdf2_hmac("sha256", password.encode(), sal, ITERACIONES)
    return hmac.compare_digest(hash_.hex(), hash_hex)


def _clave():
    """Clave para firmar las cookies. Se lee de SECRET_KEY."""
    return os.getenv("SECRET_KEY", "clave_de_desarrollo_cambiar_esto").encode()


def crear_cookie_sesion(user_id):
    """Firma el id del usuario para guardarlo en la cookie."""
    texto = str(user_id)
    firma = hmac.new(_clave(), texto.encode(), hashlib.sha256).hexdigest()
    return texto + "." + firma


def verificar_cookie_sesion(cookie):
    """Devuelve el id del usuario si la firma es valida, o None."""
    if not cookie or "." not in cookie:
        return None
    texto, firma = cookie.split(".", 1)
    esperada = hmac.new(_clave(), texto.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(firma, esperada):
        return None
    return int(texto)
