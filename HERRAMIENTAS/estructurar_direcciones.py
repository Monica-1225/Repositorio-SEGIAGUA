import pandas as pd

# 1. Cargar la base principal con la información completa de las direcciones
ruta_base_principal = r"D:\SS\CUENTAS_BD_UNIDAS\CHECAR\CuentasdeAgua_DIRECCIONES_RESTO.csv"
df_principal = pd.read_csv(ruta_base_principal, dtype={'cuenta': str})

# 2. Cargar archivo actual de cuentas (asegurando que 'cuenta' sea texto para evitar notación científica)
df_pendientes = pd.read_csv("D:\SS\PRES\cuentas_R3_VF_NOCONFIABLE.csv", dtype={'cuenta': str})

# 3. Hacer el merge usando la columna 'cuenta' como llave
df_unido = pd.merge(df_pendientes, df_principal, on='cuenta', how='left', suffixes=('', '_principal'))

# 4. Función para armar y ordenar la dirección limpia con todos los campos de la base principal
def armar_direccion_base_principal(row):
    calle = str(row.get('calle', '')).strip() if pd.notna(row.get('calle')) and str(row.get('calle')).strip().lower() != "nan" else ""
    num_ext = str(row.get('num_ext', '')).strip() if pd.notna(row.get('num_ext')) and str(row.get('num_ext')).strip().lower() != "nan" else ""
    num_int = str(row.get('num_int', '')).strip() if pd.notna(row.get('num_int')) and str(row.get('num_int')).strip().lower() != "nan" else ""
    region = str(row.get('region', '')).strip() if pd.notna(row.get('region')) and str(row.get('region')).strip().lower() != "nan" else ""
    manzana = str(row.get('manzana', '')).strip() if pd.notna(row.get('manzana')) and str(row.get('manzana')).strip().lower() != "nan" else ""
    colonia = str(row.get('colonia', '')).strip() if pd.notna(row.get('colonia')) and str(row.get('colonia')).strip().lower() != "nan" else ""
    alcaldia = str(row.get('alcaldia', '')).strip() if pd.notna(row.get('alcaldia')) and str(row.get('alcaldia')).strip().lower() != "nan" else ""
    cod_postal = str(row.get('cod_postal', '')).strip() if pd.notna(row.get('cod_postal')) and str(row.get('cod_postal')).strip().lower() != "nan" else ""

    # Orden estricto y limpio para las APIs de Google
    partes = []
    if calle:
        partes.append(calle)
    if num_ext:
        partes.append(num_ext)
    if num_int:
        partes.append(f"Int. {num_int}")
    if region:
        partes.append(f"Región {region}")
    if manzana:
        partes.append(f"Manzana {manzana}")
    if colonia:
        partes.append(colonia)
    if alcaldia:
        partes.append(alcaldia)
    if cod_postal:
        partes.append(cod_postal)
    
    partes.extend(["Ciudad de México", "México"])
    return ", ".join([p for p in partes if p])

# 5. Aplicar la construcción de la dirección limpia
df_unido['direccion_limpia'] = df_unido.apply(armar_direccion_base_principal, axis=1)

# 6. Seleccionar las columnas finales solicitadas
columnas_finales = [
    'cuenta', 
    'direccion_limpia', 
    'Latitud_NCta', 
    'Longitud_NCta', 
    'Latitud_google', 
    'Longitud_google', 
    'Precision_google'
]

df_final = df_unido[columnas_finales]

# 7. Guardar el resultado en un nuevo CSV
df_final.to_csv("D:\SS\PRES\cuentas_R3_VF_NOCONFIABLE_DIR_ARMADA.csv", index=False)
print("¡Merge y armado de direcciones completado con éxito!")