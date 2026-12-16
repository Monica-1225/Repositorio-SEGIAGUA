import glob
import os
import pandas as pd 

#ruta de kas carpta donde se encuentran los archivos
carpeta_excel = r"F:\SS\MESES"

#2 . patrón para buscar los archivos USANDO LA EXTENSIÓN xlsx
patron_busqueda = os.path.join(carpeta_excel, "*.xlsx")
archivos = glob.glob(patron_busqueda)

if not archivos:
    print("no se encontraron archivos Excel en la carpeta especificada.")
else:
    print(f"se encontraron {len(archivos)} archivos, trabajandooo....")
    lista_dataframes = []

#3 leer cada archivo y agregarlo a la lista
    for archivo in archivos:
        #omitir el archivo final consolidado si ya existe en la carpeta para no duplicar:
        if "excel_consolidado.xlsx" in archivo:
            continue

        try:
            df = pd.read_excel(archivo)
            lista_dataframes.append(df)

            #extraer solo el nombre del archivo
            nombre_archivo = os.path.basename(archivo)
            
            #crear una nueva columna con el nombre del archivo
            df["Origen"] = nombre_archivo

            #AGREGAR A LA LISTA
            lista_dataframes.append(df)
            print(f"archivo {nombre_archivo} leido correctamente")
            
        except Exception as e:
            print(f"error al leer {archivo}: {e}")

    if lista_dataframes:
        #4 unir los dataframes en uno solo
        #ignore_index = True hace q el indice final sea continuo
        df_consolidado = pd.concat(lista_dataframes, ignore_index=True)

        #5 guardar el dataframe consolidado en un nuevo archivo Excel
        archivo_salida = "excel_consolidado_3.xlsx" #donde esta???
        df_consolidado.to_excel(archivo_salida, index=False)

        print(f"archivo guardado como: {os.path.abspath(archivo_salida)}")
        print(f"total de filas combinadas: {len(df_consolidado)}")

