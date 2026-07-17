import os
import shutil
from fastapi import FastAPI, Request, Form, File, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.models import crear_tablas_iniciales
from app.database import get_db_connection

# Importar el cliente de Supabase
from supabase import create_client, Client

app = FastAPI(title="LMS Joss Cosmica")

# Inicializar cliente de Supabase para Storage usando las variables del .env
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
supabase_client: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

# Configurar la carpeta de plantillas (templates)
templates = Jinja2Templates(directory="app/templates")

# Crear tablas al iniciar la aplicación en Supabase


@app.on_event("startup")
def startup_event():
    crear_tablas_iniciales()

# Ruta de inicio rápido


@app.get("/")
def home():
    return {"status": "¡La plataforma de Joss está viva y corriendo en Python!"}


# --- RUTAS DE REGISTRO Y REPORTE DE PAGOS ---

# Mostrar formulario de reporte de pago
@app.get("/reportar-pago", response_class=HTMLResponse)
def formulario_pago(request: Request):
    return templates.TemplateResponse(request=request, name="reportar_pago.html")


# Procesar el envío del formulario (POST)
@app.post("/reportar-pago")
async def procesar_pago(
    request: Request,
    correo_usuario: str = Form(...),
    metodo_pago: str = Form(...),
    monto: float = Form(...),
    referencia: str = Form(...),
    comprobante: UploadFile = File(...)
):
    try:
        # 1. Leer el archivo cargado en memoria
        contenido_archivo = await comprobante.read()
        nombre_archivo = f"{referencia}_{comprobante.filename}"

        # 2. Subir el archivo de manera directa al Bucket 'comprobantes'
        supabase_client.storage.from_("comprobantes").upload(
            path=nombre_archivo,
            file=contenido_archivo,
            file_options={"content-type": comprobante.content_type}
        )

        # 3. Obtener la URL pública del archivo subido en Supabase Storage
        ruta_db_imagen = supabase_client.storage.from_(
            "comprobantes").get_public_url(nombre_archivo)

        # 4. Conectar e insertar el registro en Supabase usando psycopg2
        conn = get_db_connection()
        with conn.cursor() as cur:
            # Registrar al usuario si no existía previamente
            cur.execute(
                """
                INSERT INTO usuarios (nombre, correo, contrasena_hash, tiene_acceso)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (correo) DO NOTHING;
                """,
                (correo_usuario.split("@")
                 [0], correo_usuario, "sin_password_temporal", False)
            )

            # Insertar el reporte de pago con la URL pública de la imagen de Supabase Storage
            cur.execute(
                """
                INSERT INTO pagos (correo_usuario, metodo_pago, monto, referencia, estado, comprobante_img)
                VALUES (%s, %s, %s, %s, %s, %s);
                """,
                (correo_usuario, metodo_pago, monto,
                 referencia, "pendiente", str(ruta_db_imagen))
            )
            conn.commit()
        conn.close()

        # Pantalla de éxito al usuario
        return HTMLResponse(content="""
            <div style="font-family: sans-serif; text-align: center; margin-top: 100px; background-color: #111827; color: #F3F4F6; padding: 40px; border-radius: 10px; max-width: 500px; margin-left: auto; margin-right: auto; border: 1px solid #374151;">
                <h2 style="color: #34D399;">¡Reporte Enviado Exitosamente!</h2>
                <p>Tu pago está siendo verificado por el equipo de administración. Recibirás un correo cuando tu acceso sea activado.</p>
                <a href="/reportar-pago" style="display: inline-block; margin-top: 20px; padding: 10px 20px; background-color: #4F46E5; color: white; text-decoration: none; border-radius: 5px;">Volver</a>
            </div>
        """, status_code=200)

    except Exception as e:
        return HTMLResponse(content=f"""
            <div style="font-family: sans-serif; text-align: center; margin-top: 100px; background-color: #111827; color: #F3F4F6; padding: 40px; border-radius: 10px; max-width: 500px; margin-left: auto; margin-right: auto; border: 1px solid #EF4444;">
                <h2 style="color: #EF4444;">Ocurrió un error al procesar el pago</h2>
                <p>{str(e)}</p>
                <a href="/reportar-pago" style="display: inline-block; margin-top: 20px; padding: 10px 20px; background-color: #4F46E5; color: white; text-decoration: none; border-radius: 5px;">Reintentar</a>
            </div>
        """, status_code=500)


# --- RUTAS DE ACCESO (LOGIN / LOGOUT / CONTENIDO) ---

# Mostrar formulario de inicio de sesión
@app.get("/login", response_class=HTMLResponse)
def ver_login(request: Request, error: str = None):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": error}
    )


# Procesar el formulario de inicio de sesión (POST)
@app.post("/login")
def procesar_login(correo: str = Form(...)):
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT correo, tiene_acceso FROM usuarios WHERE correo = %s;", (correo,))
            usuario = cur.fetchone()
        conn.close()

        if not usuario:
            return RedirectResponse(
                url="/login?error=El+correo+no+está+registrado.+Reporta+tu+pago+primero.",
                status_code=303
            )

        if not usuario["tiene_acceso"]:
            return RedirectResponse(
                url="/login?error=Tu+pago+está+en+espera+de+aprobación.+Vuelve+a+intentar+más+tarde.",
                status_code=303
            )

        response = RedirectResponse(url="/contenido", status_code=303)
        response.set_cookie(key="sesion_usuario",
                            value=correo, max_age=86400, httponly=True)
        return response

    except Exception as e:
        return RedirectResponse(url=f"/login?error=Error+en+el+servidor:+{str(e)}", status_code=303)


# Ver contenido exclusivo (Área Protegida)
@app.get("/contenido", response_class=HTMLResponse)
def ver_contenido(request: Request):
    correo_sesion = request.cookies.get("sesion_usuario")
    if not correo_sesion:
        return RedirectResponse(url="/login?error=Debes+iniciar+sesión+para+entrar.", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="contenido.html",
        context={"usuario": correo_sesion}
    )


# Cerrar sesión (Borrar cookie)
@app.get("/logout")
def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("sesion_usuario")
    return response


# --- RUTAS DE ADMINISTRACIÓN ---

# Ver panel de administración
@app.get("/admin", response_class=HTMLResponse)
def ver_admin(request: Request):
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, correo_usuario, metodo_pago, monto, referencia, comprobante_img FROM pagos WHERE estado = 'pendiente' ORDER BY creado_en DESC;"
            )
            pagos_pendientes = cur.fetchall()
        conn.close()

        return templates.TemplateResponse(
            request=request,
            name="admin.html",
            context={"pagos": pagos_pendientes}
        )
    except Exception as e:
        return HTMLResponse(content=f"Error cargando el panel: {str(e)}", status_code=500)


# Procesar aprobación de un pago
@app.post("/admin/aprobar-pago/{pago_id}")
def aprobar_pago(pago_id: int):
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT correo_usuario FROM pagos WHERE id = %s;", (pago_id,))
            resultado = cur.fetchone()

            if resultado:
                correo = resultado["correo_usuario"]
                cur.execute(
                    "UPDATE pagos SET estado = 'aprobado' WHERE id = %s;", (pago_id,))
                cur.execute(
                    "UPDATE usuarios SET tiene_acceso = TRUE WHERE correo = %s;", (correo,))
                conn.commit()

        conn.close()
        return RedirectResponse(url="/admin", status_code=303)

    except Exception as e:
        return HTMLResponse(content=f"Error al aprobar el pago: {str(e)}", status_code=500)
