import pandas as pd

df = pd.read_csv(r"D:\SS\CUENTAS_BD_UNIDAS\cuentas_mayor_100m_V1.csv")

# 2. Función limpia para estructurar la dirección
def construir_direccion(row):
    componentes = []
    
    # Procesar Calle
    if pd.notna(row['calle']):
        calle_num = str(row['calle']).strip().upper()
        # Corregir el error de codificación de la Ñ
        calle_num = calle_num.replace('&', 'Ñ')
        
        if pd.notna(row['num_ext']):
            # Evita que números como '15' se conviertan en '15.0'
            num_ext_limpio = str(int(row['num_ext']) if isinstance(row['num_ext'], float) and row['num_ext'].is_integer() else row['num_ext']).strip()
            
            # Unimos la calle y el número asegurando EXACTAMENTE un espacio entre ellos
            calle_num = f"{calle_num} {num_ext_limpio}"
            
        componentes.append(calle_num)
        
    # Procesar Colonia
    if pd.notna(row['colonia']):
        colonia_str = str(row['colonia']).strip().upper()
        # Corregir el error de codificación de la Ñ
        colonia_str = colonia_str.replace('&', 'Ñ')
        componentes.append(f"Colonia {colonia_str}")
        
    # Procesar Alcaldía
    if pd.notna(row['alcaldia']):
        componentes.append(f"Alcaldía {str(row['alcaldia']).strip().upper()}")
        
    # Procesar Código Postal (Agrega cero a la izquierda si tiene 4 dígitos)
    if pd.notna(row['cod_postal']):
        cp_str = str(int(row['cod_postal'])).strip()
        cp_formateado = cp_str.zfill(5) # Rellena con ceros a la izquierda hasta tener 5 caracteres
        componentes.append(cp_formateado)
        
    componentes.append("Ciudad de México, México")
    return ", ".join(componentes)

print(f"2. Creando la columna de texto única con correcciones (Ñ y CP)...")
df['direccion_completa'] = df.apply(construir_direccion, axis=1)

# 3. Filtrar columnas deseadas y agregar nueva con dirección completa
columnas_deseadas = [
    'cuenta', 'x_utm', 'y_utm', 'Longitud_Coord', 'Latitud_Coord',
    'Longitud_NCta', 'Latitud_NCta', 'Diferencia_m',  'direccion_completa'
]

# Recortamos el dataframe solo con lo que necesitas
df_recortado = df[columnas_deseadas]

# 4. Guardar comprimido
output_filename = "D:\\SS\\CUENTAS_BD_UNIDAS\\cuentas_+100m_dir_completas.csv.gz"
print(f"3. Guardando archivo ultra-ligero comprimido en '{output_filename}'...")
df_recortado.to_csv(output_filename, index=False, compression='gzip')

print("¡Listo! Las 'Ñ' regresaron a la vida, los códigos postales ya tienen sus 5 dígitos y el archivo está recién horneado.")