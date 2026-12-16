import pandas as pd

def comparar_excel(archivo_principal, archivo_referencia, col_principal, col_referencia):
    # 1. Cargar los archivos de Excel
    # skiprows o sheet_name se pueden ajustar si los datos empiezan en una fila específica (ej. G9 -> skiprows=8)
    df2 = pd.read_excel(r"C:\Users\monica.ramos\Desktop\DOC MONI TEMPORAL\Cuentas con líneas de captura.xlsx")
    df1 = pd.read_excel(r"C:\Users\monica.ramos\Desktop\DOC MONI TEMPORAL\Cuentas_lineas_captura_copia.xlsx")
    
    # 2. Extraer las series de datos de las columnas a comparar
    # limpiar espacios en blanco para evitar falsos negativos por espacios extra
    lineas_1 = df1[col_principal].astype(str).str.strip()
    lineas_2 = set(df2[col_referencia].astype(str).str.strip()) # Usar un 'set' hace la búsqueda ultra rápida
    
    # 3. Comprobar si cada línea del archivo principal está en el archivo de referencia
    df1['Existe_en_otro'] = lineas_1.isin(lineas_2)
    
    # 4. Mostrar un resumen en consola
    total_encontradas = df1['Existe_en_otro'].sum()
    total_no_encontradas = (~df1['Existe_en_otro']).sum()
    
    print(f"--- RESULTADO DE LA COMPARACIÓN ---")
    print(f"Líneas que SÍ están en el otro Excel: {total_encontradas}")
    print(f"Líneas que NO están en el otro Excel: {total_no_encontradas}")
    
    # 5. Opcional: Guardar el resultado en un nuevo archivo Excel con una columna extra de estatus
    df1.to_excel("resultado_comparacion.xlsx", index=False)
    print("\nSe ha guardado el detalle en 'resultado_comparacion.xlsx'")

    return df1

# --- Ejemplo de uso ---
# Cambia los nombres de los archivos y de las columnas según corresponda:
# comparar_excel("archivo1.xlsx", "archivo2.xlsx", "Columna_G", "Columna_A")import pandas as pd

def comparar_cuentas_captura():
    # Rutas de los archivos
    archivo_referencia = r"C:\Users\monica.ramos\Desktop\DOC MONI TEMPORAL\Cuentas con líneas de captura.xlsx"
    archivo_principal = r"C:\Users\monica.ramos\Desktop\DOC MONI TEMPORAL\Cuentas_lineas_captura_copia.xlsx"
    
    # 1. Cargar los archivos de Excel
    # skiprows=8 salta las primeras 8 filas para que la fila 8 actúe como los encabezados ("header=0")
    df_principal = pd.read_excel(archivo_principal, skiprows=8, header=0)
    df_referencia = pd.read_excel(archivo_referencia, skiprows=8, header=0)
    
    # 2. Definir los nombres de las columnas a comparar
    col_principal = "LÍNEA DE CAPTURA"    # Nombre tal cual aparece en tu primer archivo
    col_referencia = "Línea de captura"    # Nombre tal cual aparece en tu segundo archivo
    
    # 3. Limpiar y extraer las líneas de captura (convertir a texto y quitar espacios extra)
    lineas_princ = df_principal[col_principal].astype(str).str.strip()
    lineas_ref = set(df_referencia[col_referencia].astype(str).str.strip()) # Usar set para búsqueda rápida
    
    # 4. Validar si cada línea del principal está en el de referencia
    df_principal['Existe_en_referencia'] = lineas_princ.isin(lineas_ref)
    
    # 5. Obtener los totales
    total_encontradas = df_principal['Existe_en_referencia'].sum()
    total_no_encontradas = (~df_principal['Existe_en_referencia']).sum()
    
    print("--- RESULTADO DE LA COMPARACIÓN ---")
    print(f"Líneas que SÍ están en el segundo archivo: {total_encontradas}")
    print(f"Líneas que NO están en el segundo archivo: {total_no_encontradas}")
    
    # 6. Guardar el resultado con una nueva columna de estatus en la misma carpeta
    ruta_salida = r"C:\Users\monica.ramos\Desktop\DOC MONI TEMPORAL\resultado_comparacion.xlsx"
    df_principal.to_excel(ruta_salida, index=False)
    print(f"\nArchivo guardado exitosamente en: {ruta_salida}")

# Ejecutar la función
comparar_cuentas_captura()
