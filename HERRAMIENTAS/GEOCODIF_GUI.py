import os
import re
import time
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import pandas as pd
import geopy
from geopy.geocoders import Nominatim
from geopy.extra.rate_limiter import RateLimiter
from geopy.exc import GeocoderRateLimited

class GeoprocesoGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Geoproceso CDMX ")
        self.root.geometry("600x420")
        self.root.resizable(False, False)
        
        self.ruta_archivo = ""
        self.corriendo = False
        
        style = ttk.Style()
        style.theme_use('clam')
        
        main_frame = ttk.Frame(root, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        lbl_titulo = ttk.Label(main_frame, text="Geoproceso Inteligente 😎(Versión Corregida)", font=("Arial", 14, "bold"))
        lbl_titulo.pack(pady=10)
        
        file_frame = ttk.Frame(main_frame)
        file_frame.pack(fill=tk.X, pady=15)
        
        self.btn_seleccionar = ttk.Button(file_frame, text="Seleccionar CSV", command=self.seleccionar_archivo)
        self.btn_seleccionar.pack(side=tk.LEFT, padx=5)
        
        self.lbl_archivo = ttk.Label(file_frame, text="Ningún archivo seleccionado...", font=("Arial", 9, "italic"), width=50, anchor="w")
        self.lbl_archivo.pack(side=tk.LEFT, padx=5, fill=tk.X)
        
        self.txt_consola = tk.Text(main_frame, height=9, width=70, font=("Consolas", 9), bg="#f4f4f4", state=tk.DISABLED)
        self.txt_consola.pack(pady=10)
        self.log("✨ Sistema listo. Selecciona tu CSV para comenzar ✨")
        
        self.progress = ttk.Progressbar(main_frame, orient=tk.HORIZONTAL, length=540, mode='determinate')
        self.progress.pack(pady=10)
        
        self.btn_accion = ttk.Button(main_frame, text=" Iniciar Geoproceso", state=tk.DISABLED, command=self.alternar_proceso)
        self.btn_accion.pack(pady=10)

    def log(self, texto):
        self.txt_consola.config(state=tk.NORMAL)
        self.txt_consola.insert(tk.END, texto + "\n")
        self.txt_consola.see(tk.END)
        self.txt_consola.config(state=tk.DISABLED)

    def seleccionar_archivo(self):
        file_path = filedialog.askopenfilename(filetypes=[("Archivos CSV", "*.csv")])
        if file_path:
            self.ruta_archivo = file_path
            nombre_archivo = os.path.basename(file_path)
            self.lbl_archivo.config(text=nombre_archivo, font=("Arial", 9, "bold"))
            self.log(f"📁 Archivo cargado: {nombre_archivo}")
            self.btn_accion.config(state=tk.NORMAL)

    def alternar_proceso(self):
        if not self.corriendo:
            self.corriendo = True
            self.btn_accion.config(text="Detener Proceso")
            self.btn_seleccionar.config(state=tk.DISABLED)
            threading.Thread(target=self.ejecutar_geoproceso, daemon=True).start()
        else:
            self.corriendo = False
            self.log("⚠️ Solicitud de detención enviada. Guardando avance antes de parar...")

    def limpiar_direccion_para_mapa(self, texto):
        if pd.isna(texto):
            return ""
        
        # Pasamos a mayúsculas y quitamos acentos comunes para evitar fallas de codificación
        t = str(texto).upper()
        t = t.replace("&", "Ñ").replace("?", "Ñ")
        t = t.replace("Á", "A").replace("É", "E").replace("Í", "I").replace("Ó", "O").replace("Ú", "U")
        
        # Diccionario optimizado: Se agregó MA -> MARIA y NO eliminamos ESQ
        abreviaturas = {
            r'\bAV\b\.?': 'AVENIDA',
            r'\bCALZ\b\.?': 'CALZADA',
            r'\bC\b\.?': 'CALLE',
            r'\bCDA\b\.?': 'CERRADA',
            r'\bPRIV\b\.?': 'PRIVADA',
            r'\bBLVD\b\.?': 'BOULEVARD',
            r'\bGRLA\b\.?': 'GENERAL',
            r'\bSAN FCO\b\.?': 'SAN FRANCISCO',
            r'\bMA\b\.?': 'MARIA',
            r'\bSTA LUCIA\b\.?': 'SANTA LUCIA',
            r'\bCOLONIA\b': '',
            r'\bALCALDIA\b': ''
        }
        
        for abr, reemplazo in abreviaturas.items():
            t = re.sub(abr, reemplazo, t)
            
        # 🛠️ CORRECCIÓN DE COMAS: Elimina espacios dobles, comas fantasmas y comas repetidas (,,)
        t = re.sub(r',\s*,', ',', t)  # Transforma ", ," o ",," en una sola coma
        t = re.sub(r'\s+', ' ', t)    # Remueve espacios dobles masivos
        t = t.replace(" ,", ",").strip() # Limpia espacios feos antes de las comas
        
        return t

    def ejecutar_geoproceso(self):
        try:
            self.log("Leyendo base de datos...")
            df = pd.read_csv(self.ruta_archivo, dtype=str)
            
            if 'direccion_completa' not in df.columns:
                messagebox.showerror("Error", "Falta la columna 'direccion_completa'")
                self.resetear_interfaz()
                return
            
            if 'nueva_latitud' not in df.columns: df['nueva_latitud'] = ''
            if 'nueva_longitud' not in df.columns: df['nueva_longitud'] = ''
            
            df['nueva_latitud'] = df['nueva_latitud'].fillna('').astype(str).str.strip()
            df['nueva_longitud'] = df['nueva_longitud'].fillna('').astype(str).str.strip()
            
            # Cambiamos el agente para asegurar una sesión fresca en el servidor
            geolocator = Nominatim(user_agent="loba_fixed_reloaded_v18")
            geocode_limiter = RateLimiter(geolocator.geocode, min_delay_seconds=1.5, max_retries=3, error_wait_seconds=3.0)
            
            total_filas = len(df)
            self.progress["maximum"] = total_filas
            
            self.log("Buscando direcciones pendientes... ¡Arrancamos!")
            LOTE_GUARDADO = 10
            nuevos_hallazgos = 0
            
            for index, row in df.iterrows():
                if not self.corriendo:
                    break
                
                self.progress["value"] = index + 1
                self.root.update_idletasks()
                
                lat_actual = row['nueva_latitud']
                lon_actual = row['nueva_longitud']
                if lat_actual != '' and lon_actual != '' and lat_actual != 'nan' and lon_actual != 'nan':
                    continue
                
                direccion_original = row['direccion_completa']
                if not direccion_original or str(direccion_original).lower() == 'nan':
                    continue
                
                direccion_limpia = self.limpiar_direccion_para_mapa(direccion_original)
                
                lat, lon = '', ''
                try:
                    location = geocode_limiter(direccion_limpia)
                    if location:
                        lat, lon = str(location.latitude), str(location.longitude)
                        nuevos_hallazgos += 1
                        
                except GeocoderRateLimited:
                    self.log("⚠️ Límite excedido (429). Durmiendo 6 segundos...")
                    time.sleep(6)
                    continue
                    
                except Exception:
                    pass
                
                df.at[index, 'nueva_latitud'] = lat
                df.at[index, 'nueva_longitud'] = lon
                
                if index % LOTE_GUARDADO == 0 or index == total_filas - 1:
                    df.to_csv(self.ruta_archivo, index=False, encoding='utf-8')
                    self.log(f"💾 Avance guardado. Fila {index + 1}/{total_filas}. Encontradas: {nuevos_hallazgos}")
            
            if not self.corriendo:
                self.log(f"🛑 Proceso pausado. Avance guardado con {nuevos_hallazgos} nuevas coordenadas.")
            else:
                self.log(f"✨ ¡Geoproceso completado! Se agregaron {nuevos_hallazgos} coordenadas.")
                messagebox.showinfo("Éxito", f"¡Completado! Se encontraron {nuevos_hallazgos} coordenadas.")
                
        except Exception as e:
            self.log(f"❌ Error inesperado: {str(e)}")
            messagebox.showerror("Error", f"Ocurrió un error: {str(e)}")
        finally:
            self.resetear_interfaz()

    def resetear_interfaz(self):
        self.corriendo = False
        self.btn_accion.config(text=" Iniciar Geoproceso")
        self.btn_seleccionar.config(state=tk.NORMAL)

if __name__ == "__main__":
    root = tk.Tk()
    app = GeoprocesoGUI(root)
    root.mainloop()