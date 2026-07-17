from app.database import get_db_connection


def crear_tablas_iniciales():
    sql_usuarios = """
    CREATE TABLE IF NOT EXISTS usuarios (
        id SERIAL PRIMARY KEY,
        nombre VARCHAR(100),
        correo VARCHAR(150) UNIQUE NOT NULL,
        contrasena_hash VARCHAR(255) NOT NULL,
        tiene_acceso BOOLEAN DEFAULT FALSE,
        creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """

    sql_pagos = """
    CREATE TABLE IF NOT EXISTS pagos (
        id SERIAL PRIMARY KEY,
        correo_usuario VARCHAR(150) NOT NULL,
        metodo_pago VARCHAR(50), 
        monto DECIMAL(10, 2),
        referencia VARCHAR(100) UNIQUE,
        estado VARCHAR(50) DEFAULT 'pendiente', 
        comprobante_img VARCHAR(255), 
        creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """

    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql_usuarios)
            cur.execute(sql_pagos)
            conn.commit()
            print("¡Tablas creadas exitosamente en Supabase!")
    except Exception as e:
        print(f"Error creando las tablas: {e}")
    finally:
        conn.close()
