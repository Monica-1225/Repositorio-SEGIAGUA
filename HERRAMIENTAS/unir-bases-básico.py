import pandas as pd

def unir_archivos_excel(archivo_1, archivo_2, archivo_salida):
    # 1. Cargar los dos archivos Excel
    df_1 = pd.read_excel(archivo_1)
    df_2 = pd.read_excel(archivo_2)

    # 2. Unir los dataframes verticalmente (df_1 arriba, df_2 abajo)
    # ignore_index=True reinicia el índice de manera consecutiva manteniendo el orden de las filas
    df_combinado = pd.concat([df_1, df_2], ignore_index=True)

    # 3. Guardar el resultado en un nuevo archivo Excel
    df_combinado.to_excel(archivo_salida, index=False)

    print("¡Unión completada con éxito!")

#-----ejecución del script ayayay----
if __name__ == "__main__":
    # Definir los nombres de los archivos de entrada y salida
    archivo_1 = r"G:\SS\ENTREGABLE\lin_cap_df1.xlsx"
    archivo_2 = r"G:\SS\ENTREGABLE\lin_cap_df2.xlsx"
    archivo_salida = r"G:\SS\ENTREGABLE\Cuentas_lineas_captura_copia.xlsx"

    # Llamar a la función para unir los archivos Excel
    unir_archivos_excel(archivo_1, archivo_2, archivo_salida) 

