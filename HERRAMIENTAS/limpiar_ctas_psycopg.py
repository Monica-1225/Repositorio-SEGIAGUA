import psycopg

conn_params = "dbname=c### user=### password=### host=### port=###"

sql_update = """
    UPDATE geovisor.base_maestra
    SET cuenta = LPAD(cuenta, 16, '0')
    WHERE LENGTH(TRIM(cuenta)) = 15;
"""

try:
    with psycopg.connect(conn_params) as conn:
        with conn.cursor() as cur:
            cur.execute(sql_update)
            print(f"Registros actualizados: {cur.rowcount}")
        conn.commit()
except Exception as e:
    print(f"Error al actualizar: {e}")
