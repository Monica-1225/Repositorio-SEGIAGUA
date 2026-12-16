#para converitir csv a qgpk
import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

# 1 ruta del archivo CSV
csv_file = "C:\\Users\\monica.ramos\\Desktop\\Tomas Generals\\tom_gral.csv"
output_gpkg = "C:\\Users\\monica.ramos\\Desktop\\Tomas Generals\\tom_gral.gpkg"
layer_name = "tom_gral_corr"

print("Leyendo el archivo csv por bloques...")

# Leer el archivo CSV en bloques o chunks
chunk_size = 10000  # Tamaño del bloque
chunks = []

for chunk in pd.read_csv(csv_file, chunksize=chunk_size):
    #USAR los nombres exactos de las columnas de coordenadas y reemplazar longitud y latitud, segun el csv
    geometry = [Point(xy) for xy in zip(chunk["LONGITUD"], chunk["LATITUD"])]

    #CONVERTIR A GeoDataFrame con el SRC wgs84 (EPSG:4326)
    gdf_chunk = gpd.GeoDataFrame(chunk, geometry=geometry, crs="EPSG:4326")
    chunks.append(gdf_chunk)

#Unir todos los bloques
gdf = pd.concat(chunks, ignore_index=True)

print(f"Total de puntos procesados: {len(gdf)}, Guardando en GeoPackage")

#2. Exportar directamente a GeoPackage
gdf.to_file(output_gpkg, layer=layer_name, driver="GPKG")

print(
    "Listo!! Archivo GeoPackage generado con éxito"
)
