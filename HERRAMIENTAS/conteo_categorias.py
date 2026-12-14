import csv
from collections import Counter

archivo_csv = r"D:"
nombre_columna = 'Precision_google'

categorias_maps = ['ROOFTOP', 'RANGE_INTERPOLATED', 'GEOMETRIC_CENTER', 'APPROXIMATE']

with open(archivo_csv, mode='r', encoding='utf-8') as file:
    lector = csv.DictReader(file)
    categorias = [fila[nombre_columna].strip() for fila in lector if fila.get(nombre_columna)]

conteo = Counter(categorias)

# Calculamos la sumatoria sumando el valor de las 4 categorías
sumatoria_total = sum(conteo.get(cat, 0) for cat in categorias_maps)

print(f"=========================================")
print(f"SUMATORIA TOTAL DE DIRECCIONES ENCONTRADAS: {sumatoria_total}")
print(f"=========================================\n")

print("--- Desglose de la suma ---")
for cat in categorias_maps:
    print(f"{cat}: {conteo.get(cat, 0)}")

# Calculamos cuántas fallaron para tener el contexto completo
otros_resultados = {cat: count for cat, count in conteo.items() if cat not in categorias_maps}
if otros_resultados:
    total_errores = sum(otros_resultados.values())
    print("\n--- Direcciones no procesadas ---")
    print(f"Total de fallos: {total_errores}")
    for cat, count in otros_resultados.items():
        print(f" - {cat}: {count}")

    