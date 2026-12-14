import pandas as pd
import re

# Rutas de archivos
archivo_asignacion = r"G:\00. Asignación de oficios 05 de enero al 03 de septiembre 2026 completo.xlsx"
archivo_control = r"G:\SS\Control de oficios 2026-OG.xlsx"

# 1. Cargar Asignación usando índices numéricos para evitar conflictos:
# Columna B (índice 1) y Columnas H a Q (índices 7 al 16)
columnas_a_leer = [1] + list(range(7, 17))
df_asignacion = pd.read_excel(
    archivo_asignacion, 
    sheet_name='Hoja1', 
    skiprows=7, 
    usecols=columnas_a_leer, 
    header=None
)

# 2. Cargar Control: Columna C (índice 2) y Columna J (índice 9)
df_control = pd.read_excel(
    archivo_control, 
    sheet_name='AGOSTO', # ***CAMBIAR por el nombre de la pestaña de Control***
    skiprows=5, 
    usecols=[2, 9], 
    header=None
)

# Limpiar valores nulos basados en la primera columna de cada DataFrame resultante
df_asignacion = df_asignacion.dropna(subset=[df_asignacion.columns[0]])
df_control = df_control.dropna(subset=[df_control.columns[0]])

# Búsqueda y cruce de coincidencias
resultados = []
letras_cols = ['H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q']

for idx_asig, row_asig in df_asignacion.iterrows():
    num_oficio = str(row_asig.iloc[0]).strip() # Columna B (primer elemento del subset)
    if not num_oficio or num_oficio.lower() == 'nan':
        continue
    
    # Pre-compilar la expresión regular mejora el rendimiento en bucles
    pattern = re.compile(r'\b' + re.escape(num_oficio) + r'\b')
    
    for idx_ctrl, row_ctrl in df_control.iterrows():
        texto_control = str(row_ctrl.iloc[0]).strip() # Columna C de Control
        analista_valor = row_ctrl.iloc[1] if len(row_ctrl) > 1 else None # Columna J de Control
        
        # Buscar el número de oficio exacto dentro del texto de Control
        if pattern.search(texto_control):
            
            # Extraer de forma dinámica los valores de las columnas H a Q
            columnas_hq_valores = {
                f'Asignacion_Col_{col}': row_asig.iloc[i] 
                for i, col in enumerate(letras_cols, start=1)
            }
            
            resultados.append({
                'Numero_Buscado': num_oficio,
                'Fila_Asignacion': idx_asig + 8,  # Fila real en Excel
                'Columna_Asignacion': 'B',
                **columnas_hq_valores,            # Inserta todas las columnas de la H a la Q
                'Texto_Encontrado_Control': texto_control,
                'Columna_Control': 'C',
                'Fila_Control': idx_ctrl + 6,    # Fila real en Excel
                'Analista_Columna_J': analista_valor # Columna J de Control
            })

# Resultados
df_resultados = pd.DataFrame(resultados)
print(df_resultados)

# Guardar resultados en un archivo Excel
ruta_salida = r"G:\Resultado_Coincidencias_SEPTIEMBRE_ACT_p1.xlsx"
df_resultados.to_excel(ruta_salida, index=False)
print(f"Resultados guardados en: {ruta_salida}")
