import psycopg2

# 1. Datos de conexión a PGAdmin
DB_CONFIG = {
    "host": ,
    "port": ,  # Puerto por defecto de PostgreSQL
    "dbname": ,
    "user": ,  
    "password": , #dejamos con coma para no comprer el bloque 
}

ruta_csv = (
    r"C: "
)
esquema = "geovisor"
tabla = "base_maestra"

# 2. Definir las columnas exactamente en el orden que tiene tu CSV
columnas = [
  "id",
  "geom",
  "tipo_servi",
  "cuenta",
  "x_utm",
  "y_utm",
  "nombre",
  "calle",
  "num_int",
  "num_ext",
  "colonia", 
  "region",
  "manzana",
  "cod_postal",
  "alcaldia",
  "id_desarol",
  "uso",
  "tipo_usuar",
  "giro_comer",
  "regimen",
  "num_vivien",
  "num_locale",
  "diametro_t",
  "serie_medi",
  "con_medido",
  "diametro_m",
  "estatus"
]

try:
  print("Conectando a PostgreSQL...")
  conn = psycopg2.connect(**DB_CONFIG)
  cur = conn.cursor()

  # 3. Crear la tabla automáticamente con todos los campos como TEXT
  definicion_cols = ",\n    ".join([f'"{col}" TEXT' for col in columnas])
  sql_crear_tabla = f"""
    DROP TABLE IF EXISTS "{esquema}"."{tabla}";
    CREATE TABLE "{esquema}"."{tabla}" (
        {definicion_cols}
    );
    """
  print(f"Creando tabla '{esquema}.{tabla}'...")
  cur.execute(sql_crear_tabla)

  # 4. Subir el archivo masivamente usando COPY (ultra rápido)
  print("Subiendo registros desde el CSV (esto tomará unos segundos)...")
  cols_sql = ", ".join([f'"{col}"' for col in columnas])
  sql_copy = f"""
    COPY "{esquema}"."{tabla}" ({cols_sql})
    FROM STDIN WITH (FORMAT CSV, HEADER TRUE, DELIMITER ',', ENCODING 'UTF8');
    """

  # Nota: Usamos 'utf-8-sig' en Python al abrir para limpiar el BOM de Excel/Windows antes de enviarlo
  with open(ruta_csv, "r", encoding="utf-8-sig") as f:
    cur.copy_expert(sql_copy, f)

  # 5. Verificar cuántos registros entraron en la tabla
  cur.execute(f'SELECT COUNT(*) FROM "{esquema}"."{tabla}";')
  total_subidos = cur.fetchone()[0]

  conn.commit()
  print("¡Carga completada con éxito!")
  print(f"Total de registros insertados en PostgreSQL: {total_subidos:,}")

except Exception as e:
  if "conn" in locals():
    conn.rollback()
  print(f"\n❌ Ocurrió un error durante la carga:\n{e}")

finally:
  if "cur" in locals():
    cur.close()
  if "conn" in locals():
    conn.close()
