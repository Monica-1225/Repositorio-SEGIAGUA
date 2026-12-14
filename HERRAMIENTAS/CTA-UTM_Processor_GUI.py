import csv
import math
import multiprocessing
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# --- Paleta de Colores de Estilo Oscuro Premium ---
BG_COLOR = "#0F172A"       # Slate 900
CARD_BG = "#1E293B"        # Slate 800
BORDER_COLOR = "#334155"   # Slate 700
TEXT_PRIMARY = "#F8FAFC"   # Slate 50
TEXT_SECONDARY = "#94A3B8" # Slate 400
ACCENT_COLOR = "#6366F1"   # Indigo 500
ACCENT_HOVER = "#4F46E5"   # Indigo 600
SUCCESS_COLOR = "#10B981"  # Emerald 500
ERROR_COLOR = "#EF4444"    # Red 500

# --- Conversor Geodésico ---
class GeodesicConverter:
    def __init__(self):
        # --- Parámetros WGS84 ---
        self.a = 6378137.0
        self.e_sq = 0.00669438002
        self.ep_sq = self.e_sq / (1 - self.e_sq)
        
        # --- Configuración de Origen (Zona 14N) ---
        self.origin_x = 462457.5
        self.origin_y = 2104553.91
        self.central_meridian = -99.0
        self.k0 = 0.9996
        self.false_easting = 500000.0

    def utm_to_latlon(self, easting, northing):
        x = easting - self.false_easting
        y = northing
        e1 = (1 - math.sqrt(1 - self.e_sq)) / (1 + math.sqrt(1 - self.e_sq))
        M = y / self.k0
        mu = M / (self.a * (1 - self.e_sq / 4 - 3 * self.e_sq**2 / 64 - 5 * self.e_sq**3 / 256))
        phi1 = mu + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu) + \
               (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu) + \
               (151 * e1**3 / 96) * math.sin(6 * mu)
        C1 = self.ep_sq * math.cos(phi1)**2
        T1 = math.tan(phi1)**2
        N1 = self.a / math.sqrt(1 - self.e_sq * math.sin(phi1)**2)
        R1 = self.a * (1 - self.e_sq) / math.pow(1 - self.e_sq * math.sin(phi1)**2, 1.5)
        D = x / (N1 * self.k0)
        lat = phi1 - (N1 * math.tan(phi1) / R1) * (D**2 / 2 - (5 + 3 * T1 + 10 * C1 - 4 * C1**2 - 9 * self.e_sq) * D**4 / 24 + (61 + 90 * T1 + 298 * C1 + 45 * T1**2 - 252 * self.e_sq - 3 * C1**2) * D**6 / 720)
        lon = (D - (1 + 2 * T1 + C1) * D**3 / 6 + (5 - 2 * C1 + 28 * T1 - 3 * C1**2 + 8 * self.e_sq + 24 * T1**2) * D**5 / 120) / math.cos(phi1)
        return math.degrees(lat), self.central_meridian + math.degrees(lon)

    def latlon_to_utm(self, lat_deg, lon_deg):
        lat = math.radians(lat_deg)
        lon = math.radians(lon_deg)
        lon0 = math.radians(self.central_meridian)
        N = self.a / math.sqrt(1 - self.e_sq * math.sin(lat)**2)
        T = math.tan(lat)**2
        C = self.ep_sq * math.cos(lat)**2
        A = (lon - lon0) * math.cos(lat)
        M = self.a * ((1 - self.e_sq/4 - 3*self.e_sq**2/64 - 5*self.e_sq**3/256)*lat - 
                      (3*self.e_sq/8 + 3*self.e_sq**2/32 + 45*self.e_sq**3/1024)*math.sin(2*lat) + 
                      (15*self.e_sq**2/256 + 45*self.e_sq**3/1024)*math.sin(4*lat) - 
                      (35*self.e_sq**3/3072)*math.sin(6*lat))
        x = self.k0 * N * (A + (1 - T + C) * A**3 / 6 + (5 - 18 * T + T**2 + 72 * C - 58 * self.ep_sq) * A**5 / 120) + self.false_easting
        y = self.k0 * (M + N * math.tan(lat) * (A**2 / 2 + (5 - T + 9 * C + 4 * C**2) * A**4 / 24 + (61 - 58 * T + T**2 + 600 * C - 330 * self.ep_sq) * A**6 / 720))
        return x, y


# --- Función Worker para Multiprocessing ---
def process_chunk(chunk_data):
    """
    Procesa un bloque (chunk) de filas y devuelve las conversiones y cálculo de distancia.
    Evita dependencias externas utilizando matemáticas puras y la clase GeodesicConverter.
    """
    converter = GeodesicConverter()
    processed_rows = []
    
    a = 6378137.0
    rad_to_deg = 180.0 / math.pi
    
    dist_sum = 0.0
    dist_count = 0
    
    for count_str, x_3857_str, y_3857_str in chunk_data:
        lon_3857 = ""
        lat_3857 = ""
        E1, N1 = None, None
        
        # 1. Convertir EPSG:3857 a EPSG:4326
        try:
            x_3857_val = float(x_3857_str.strip())
            y_3857_val = float(y_3857_str.strip())
            
            lon_3857 = (x_3857_val / a) * rad_to_deg
            
            # Limitar exponente para prevenir error de desbordamiento en math.exp
            y_ratio = y_3857_val / a
            if y_ratio > 20:
                y_ratio = 20
            elif y_ratio < -20:
                y_ratio = -20
                
            lat_3857 = (2.0 * math.atan(math.exp(y_ratio)) - math.pi / 2.0) * rad_to_deg
            
            # Obtener UTM Zona 14N para cálculo de distancia euclidiana en metros
            E1, N1 = converter.latlon_to_utm(lat_3857, lon_3857)
        except Exception:
            pass
            
        # 2. Decodificar UTM y Convertir a EPSG:4326 desde el Número de Cuenta
        lon_cuenta = ""
        lat_cuenta = ""
        E2, N2 = None, None
        
        clean_count = count_str.strip()
        if len(clean_count) >= 10 and clean_count[:10].isdigit():
            try:
                x_km = int(clean_count[0:2])
                y_km = int(clean_count[2:4])
                x_m = int(clean_count[4:7])
                y_m = int(clean_count[7:10])
                
                E2 = converter.origin_x + (x_km * 1000.0) + x_m
                N2 = converter.origin_y + (y_km * 1000.0) + y_m
                
                lat_c, lon_c = converter.utm_to_latlon(E2, N2)
                lat_cuenta = lat_c
                lon_cuenta = lon_c
            except Exception:
                pass
                
        # 3. Calcular Diferencia en Metros (Distancia euclidiana en UTM 14N)
        distance = ""
        if E1 is not None and E2 is not None:
            try:
                distance = math.sqrt((E1 - E2)**2 + (N1 - N2)**2)
                dist_sum += distance
                dist_count += 1
            except Exception:
                pass
                
        # Formatear salidas de precisión
        lon_3857_s = f"{lon_3857:.14f}" if lon_3857 != "" else ""
        lat_3857_s = f"{lat_3857:.14f}" if lat_3857 != "" else ""
        lon_cuenta_s = f"{lon_cuenta:.14f}" if lon_cuenta != "" else ""
        lat_cuenta_s = f"{lat_cuenta:.14f}" if lat_cuenta != "" else ""
        distance_s = f"{distance:.4f}" if distance != "" else ""
        
        processed_rows.append([
            count_str,
            x_3857_str,
            y_3857_str,
            lon_3857_s,
            lat_3857_s,
            lon_cuenta_s,
            lat_cuenta_s,
            distance_s
        ])
        
    return {
        "rows": processed_rows,
        "dist_sum": dist_sum,
        "dist_count": dist_count
    }


# --- Generador de Bloques de CSV ---
def chunk_reader(file_path, chunk_size):
    """
    Lee un archivo CSV por bloques de forma eficiente en memoria.
    Detecta si existe cabecera y normaliza el número de columnas para evitar fallos.
    """
    with open(file_path, 'r', newline='', encoding='utf-8') as f:
        reader = csv.reader(f)
        first_row = next(reader, None)
        if first_row is None:
            return
            
        is_header = False
        if first_row:
            try:
                # Si el segundo o tercer valor son numéricos, no es cabecera
                float(first_row[1])
                float(first_row[2])
                is_header = False
            except (ValueError, IndexError):
                is_header = True
                
        chunk = []
        if not is_header and first_row:
            # Rellenar con vacíos si faltan columnas
            row_data = list(first_row) + ["", ""]
            chunk.append((row_data[0], row_data[1], row_data[2]))
            
        for row in reader:
            row_data = list(row) + ["", ""]
            chunk.append((row_data[0], row_data[1], row_data[2]))
            if len(chunk) == chunk_size:
                yield chunk
                chunk = []
        if chunk:
            yield chunk


# --- Hilo del Procesamiento Principal (Background Thread) ---
class ProcessingThread(threading.Thread):
    def __init__(self, input_file, output_file, num_cores, chunk_size, progress_queue):
        super().__init__()
        self.input_file = input_file
        self.output_file = output_file
        self.num_cores = num_cores
        self.chunk_size = chunk_size
        self.progress_queue = progress_queue
        self._is_cancelled = threading.Event()
        self.pool = None

    def cancel(self):
        self._is_cancelled.set()
        if self.pool:
            self.pool.terminate()

    def run(self):
        start_time = time.time()
        self.progress_queue.put({"type": "status", "message": "Iniciando procesamiento masivo..."})
        
        # 1. Contar líneas totales para la barra de progreso de forma veloz
        self.progress_queue.put({"type": "status", "message": "Calculando tamaño del archivo..."})
        try:
            total_lines = 0
            with open(self.input_file, 'rb') as f:
                while True:
                    buf = f.read(1024 * 1024 * 10) # Bloques binarios de 10MB
                    if not buf:
                        break
                    total_lines += buf.count(b'\n')
            
            # Detectar cabecera para ajustar conteo
            has_header = False
            with open(self.input_file, 'r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f)
                first_row = next(reader, None)
                if first_row:
                    try:
                        float(first_row[1])
                        float(first_row[2])
                    except (ValueError, IndexError):
                        has_header = True
            
            if has_header and total_lines > 0:
                total_lines -= 1
                
            self.progress_queue.put({"type": "info", "total_lines": total_lines})
            self.progress_queue.put({"type": "status", "message": f"Total de líneas a procesar: {total_lines:,}"})
        except Exception as e:
            self.progress_queue.put({"type": "error", "message": f"Error al leer el archivo de entrada: {str(e)}"})
            return

        # 2. Configurar archivo de salida
        try:
            out_dir = os.path.dirname(self.output_file)
            if out_dir and not os.path.exists(out_dir):
                os.makedirs(out_dir)
                
            f_out = open(self.output_file, 'w', newline='', encoding='utf-8')
            writer = csv.writer(f_out)
            # Escribir la cabecera solicitada de 8 columnas
            writer.writerow([
                "Num_CTA", 
                "X-Mercator", 
                "Y-Mercator", 
                "Longitud (Mercator  X)", 
                "Latitud (Mercator  Y)", 
                "Longitud NCta", 
                "Latitud NCta", 
                "Diferencia m"
            ])
        except Exception as e:
            self.progress_queue.put({"type": "error", "message": f"Error al crear archivo de salida: {str(e)}"})
            return

        # 3. Iniciar Pool de Multiprocessing para procesar usando todos los núcleos
        try:
            self.progress_queue.put({"type": "status", "message": f"Lanzando {self.num_cores} núcleos de procesamiento..."})
            self.pool = multiprocessing.Pool(processes=self.num_cores)
            
            chunks = chunk_reader(self.input_file, self.chunk_size)
            
            processed_lines = 0
            total_dist_sum = 0.0
            total_dist_count = 0
            
            last_gui_update = time.time()
            
            # Usamos imap para procesar de forma perezosa (lazy) y mantener la RAM al mínimo
            for result in self.pool.imap(process_chunk, chunks):
                if self._is_cancelled.is_set():
                    break
                    
                rows = result["rows"]
                writer.writerows(rows)
                
                processed_lines += len(rows)
                total_dist_sum += result["dist_sum"]
                total_dist_count += result["dist_count"]
                
                # Mitigar actualizaciones del GUI para evitar sobrecarga visual
                current_time = time.time()
                if current_time - last_gui_update > 0.15 or processed_lines >= total_lines:
                    elapsed = current_time - start_time
                    speed = processed_lines / elapsed if elapsed > 0 else 0
                    avg_dist = total_dist_sum / total_dist_count if total_dist_count > 0 else 0.0
                    
                    self.progress_queue.put({
                        "type": "progress",
                        "processed": processed_lines,
                        "elapsed": elapsed,
                        "speed": speed,
                        "avg_dist": avg_dist
                    })
                    last_gui_update = current_time
            
            if self._is_cancelled.is_set():
                self.progress_queue.put({"type": "status", "message": "Proceso abortado por el usuario."})
                self.progress_queue.put({"type": "cancelled"})
            else:
                elapsed = time.time() - start_time
                speed = processed_lines / elapsed if elapsed > 0 else 0
                avg_dist = total_dist_sum / total_dist_count if total_dist_count > 0 else 0.0
                
                self.progress_queue.put({
                    "type": "progress",
                    "processed": processed_lines,
                    "elapsed": elapsed,
                    "speed": speed,
                    "avg_dist": avg_dist
                })
                self.progress_queue.put({"type": "status", "message": f"Proceso finalizado. Total procesado: {processed_lines:,} registros."})
                self.progress_queue.put({"type": "finished"})
                
        except Exception as e:
            self.progress_queue.put({"type": "error", "message": f"Error durante la computación: {str(e)}"})
        finally:
            if self.pool:
                self.pool.close()
                self.pool.join()
            f_out.close()


# --- Widgets y Elementos de GUI Personalizados ---
def make_button(parent, text, command, bg=ACCENT_COLOR, hover_bg=ACCENT_HOVER, fg="white", font=("Segoe UI", 10, "bold")):
    """Crea un botón Tkinter plano y moderno con transiciones de color al pasar el cursor (hover)."""
    btn = tk.Button(
        parent, text=text, command=command, bg=bg, fg=fg,
        activebackground=hover_bg, activeforeground=fg,
        relief="flat", borderwidth=0, highlightthickness=0,
        font=font, cursor="hand2", padx=15, pady=8
    )
    btn.default_bg = bg
    btn.hover_bg = hover_bg
    
    def on_enter(e):
        if btn['state'] == 'normal':
            btn.config(bg=btn.hover_bg)
            
    def on_leave(e):
        if btn['state'] == 'normal':
            btn.config(bg=btn.default_bg)
            
    btn.bind("<Enter>", on_enter)
    btn.bind("<Leave>", on_leave)
    return btn


def make_entry(parent, width=50):
    """Crea una caja de entrada Tkinter con borde plano y moderno para un estilo premium."""
    frame = tk.Frame(parent, bg=BORDER_COLOR, bd=1)
    entry = tk.Entry(
        frame, width=width, bg="#1E293B", fg=TEXT_PRIMARY,
        insertbackground="white", relief="flat", bd=4,
        font=("Segoe UI", 10)
    )
    entry.pack(fill="both", expand=True, padx=1, pady=1)
    return frame, entry


def create_stat_card(parent, title, value, row, col):
    """Crea una tarjeta de estadísticas estilo dashboard en el grid especificado."""
    card = tk.Frame(parent, bg=CARD_BG, highlightbackground=BORDER_COLOR, highlightthickness=1)
    card.grid(row=row, column=col, padx=8, pady=8, sticky="nsew")
    
    lbl_title = tk.Label(card, text=title, bg=CARD_BG, fg=TEXT_SECONDARY, font=("Segoe UI", 8, "bold"))
    lbl_title.pack(anchor="w", padx=12, pady=(10, 2))
    
    lbl_value = tk.Label(card, text=value, bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 14, "bold"))
    lbl_value.pack(anchor="w", padx=12, pady=(2, 10))
    
    return card, lbl_value


class ModernProgressBar(tk.Canvas):
    """Barra de progreso moderna basada en Canvas de Tkinter para máxima flexibilidad estética."""
    def __init__(self, parent, bg="#1E293B", bar_color=ACCENT_COLOR, height=12, **kwargs):
        super().__init__(parent, bg=bg, height=height, highlightthickness=0, bd=0, **kwargs)
        self.bar_color = bar_color
        self.bg_color = bg
        self.progress = 0.0
        self.bind("<Configure>", self._draw)
        
    def set_progress(self, val):
        self.progress = max(0.0, min(1.0, val))
        self._draw()
        
    def _draw(self, event=None):
        self.delete("all")
        w = self.winfo_width()
        h = self.winfo_height()
        
        # Fondo
        self.create_rectangle(0, 0, w, h, fill=self.bg_color, width=0)
        # Barra activa
        bar_w = int(w * self.progress)
        if bar_w > 0:
            self.create_rectangle(0, 0, bar_w, h, fill=self.bar_color, width=0)


class ModernLogBox(tk.Frame):
    """Caja de consola o terminal estilizada con fuente monospace y scroll automático."""
    def __init__(self, parent, bg="#0F172A", fg=TEXT_SECONDARY, **kwargs):
        super().__init__(parent, bg=BORDER_COLOR, bd=1, **kwargs)
        self.text = tk.Text(
            self, bg=bg, fg=fg, insertbackground="white",
            relief="flat", bd=6, font=("Consolas", 9),
            state="disabled", wrap="word"
        )
        self.text.pack(fill="both", expand=True, padx=1, pady=1)
        
    def log(self, message):
        self.text.config(state="normal")
        self.text.insert("end", f"[{time.strftime('%H:%M:%S')}] {message}\n")
        self.text.see("end")
        self.text.config(state="disabled")
        
    def clear(self):
        self.text.config(state="normal")
        self.text.delete("1.0", "end")
        self.text.config(state="disabled")


# --- Aplicación de Interfaz de Usuario Principal (Tkinter) ---
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Conversor Geográfico e Historial de Cuentas")
        self.geometry("780x730")
        self.configure(bg=BG_COLOR)
        
        self.progress_queue = queue.Queue()
        self.proc_thread = None
        self.total_lines = 0
        
        self.init_styles()
        self.create_widgets()
        self.create_menu()
        
        # Capturar evento de cerrar ventana para evitar cierres corruptos de procesos
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Lanzar la lectura periódica de la cola de progreso
        self.after(100, self.poll_queue)

    def init_styles(self):
        self.style = ttk.Style(self)
        self.style.theme_use("clam")
        
        # Configuración estética global de ttk
        self.style.configure(".", background=BG_COLOR, foreground=TEXT_PRIMARY)
        self.style.configure("TCombobox", fieldbackground="#1E293B", background="#334155", foreground=TEXT_PRIMARY, bordercolor=BORDER_COLOR)
        self.style.map("TCombobox", fieldbackground=[("readonly", "#1E293B")], foreground=[("readonly", TEXT_PRIMARY)])

    def create_widgets(self):
        # Contenedor Principal
        container = tk.Frame(self, bg=BG_COLOR)
        container.pack(fill="both", expand=True, padx=22, pady=22)
        
        # 1. Cabecera (Header)
        title_frame = tk.Frame(container, bg=BG_COLOR)
        title_frame.pack(fill="x", pady=(0, 15))
        
        lbl_title = tk.Label(title_frame, text="GEO-CONVERTER & VALIDADOR", bg=BG_COLOR, fg=ACCENT_COLOR, font=("Segoe UI", 16, "bold"))
        lbl_title.pack(anchor="w")
        
        lbl_subtitle = tk.Label(title_frame, text="EPSG:3857 a EPSG:4326 y verificación con cuentas de agua layout in NCta18 sin - medio, x_Mercator, y_Mercator ", bg=BG_COLOR, fg=TEXT_SECONDARY, font=("Segoe UI", 9))
        lbl_subtitle.pack(anchor="w")
        
        # 2. Sección de Archivos (Ficheros Entrada/Salida)
        file_card = tk.Frame(container, bg=CARD_BG, highlightbackground=BORDER_COLOR, highlightthickness=1)
        file_card.pack(fill="x", pady=8, ipady=8)
        
        # Entrada
        lbl_input = tk.Label(file_card, text="Archivo CSV de Entrada (16 Pos. y EPSG:3857):", bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 9, "bold"))
        lbl_input.grid(row=0, column=0, padx=15, pady=(12, 3), sticky="w")
        
        self.entry_input_frame, self.entry_input = make_entry(file_card, width=54)
        self.entry_input_frame.grid(row=1, column=0, padx=(15, 10), pady=3, sticky="we")
        
        self.btn_browse_in = make_button(file_card, text="Buscar...", command=self.browse_input, bg=BORDER_COLOR, hover_bg="#475569")
        self.btn_browse_in.grid(row=1, column=1, padx=(0, 15), pady=3)
        
        # Salida
        lbl_output = tk.Label(file_card, text="Archivo CSV de Salida (Procesado):", bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 9, "bold"))
        lbl_output.grid(row=2, column=0, padx=15, pady=(8, 3), sticky="w")
        
        self.entry_output_frame, self.entry_output = make_entry(file_card, width=54)
        self.entry_output_frame.grid(row=3, column=0, padx=(15, 10), pady=3, sticky="we")
        
        self.btn_browse_out = make_button(file_card, text="Guardar en...", command=self.browse_output, bg=BORDER_COLOR, hover_bg="#475569")
        self.btn_browse_out.grid(row=3, column=1, padx=(0, 15), pady=3)
        
        file_card.columnconfigure(0, weight=1)
        
        # 3. Sección de Ajustes (Cores / Blocks)
        config_card = tk.Frame(container, bg=CARD_BG, highlightbackground=BORDER_COLOR, highlightthickness=1)
        config_card.pack(fill="x", pady=8, ipady=6)
        
        lbl_cores = tk.Label(config_card, text="Núcleos de CPU a utilizar:", bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 9, "bold"))
        lbl_cores.grid(row=0, column=0, padx=15, pady=8, sticky="w")
        
        self.cores_var = tk.StringVar()
        self.cb_cores = ttk.Combobox(config_card, textvariable=self.cores_var, state="readonly", width=8)
        self.cb_cores["values"] = [str(i) for i in range(1, multiprocessing.cpu_count() + 1)]
        self.cb_cores.set(str(multiprocessing.cpu_count()))
        self.cb_cores.grid(row=0, column=1, padx=10, pady=8, sticky="w")
        
        lbl_chunk = tk.Label(config_card, text="Tamaño de Bloque (líneas):", bg=CARD_BG, fg=TEXT_PRIMARY, font=("Segoe UI", 9, "bold"))
        lbl_chunk.grid(row=0, column=2, padx=(30, 10), pady=8, sticky="w")
        
        self.chunk_var = tk.StringVar(value="20000")
        self.cb_chunk = ttk.Combobox(config_card, textvariable=self.chunk_var, state="readonly", width=12)
        self.cb_chunk["values"] = ["5000", "10000", "20000", "50000", "100000"]
        self.cb_chunk.grid(row=0, column=3, padx=10, pady=8, sticky="w")
        
        # 4. Dashboard de Estadísticas (2x2 grid)
        stats_frame = tk.Frame(container, bg=BG_COLOR)
        stats_frame.pack(fill="x", pady=8)
        stats_frame.columnconfigure(0, weight=1)
        stats_frame.columnconfigure(1, weight=1)
        
        self.stat_prog, self.lbl_val_prog = create_stat_card(stats_frame, "PROGRESO DE FILAS", "0 / 0 (0%)", 0, 0)
        self.stat_speed, self.lbl_val_speed = create_stat_card(stats_frame, "VELOCIDAD DE PROCESO", "0 filas/seg", 0, 1)
        self.stat_time, self.lbl_val_time = create_stat_card(stats_frame, "TIEMPO (ELAPSED / ETA)", "00:00 / 00:00", 1, 0)
        self.stat_dist, self.lbl_val_dist = create_stat_card(stats_frame, "DIFERENCIA PROMEDIO", "N/D", 1, 1)
        
        # 5. Barra de Progreso y Control de Acción
        control_frame = tk.Frame(container, bg=BG_COLOR)
        control_frame.pack(fill="x", pady=8)
        
        self.progress_bar = ModernProgressBar(control_frame, bg="#1E293B", bar_color=ACCENT_COLOR, height=12)
        self.progress_bar.pack(fill="x", pady=(0, 12))
        
        btn_row = tk.Frame(control_frame, bg=BG_COLOR)
        btn_row.pack(fill="x")
        
        self.btn_start = make_button(btn_row, text="Iniciar Procesamiento", command=self.start_processing, bg=SUCCESS_COLOR, hover_bg="#0D9488")
        self.btn_start.pack(side="left")
        
        self.btn_cancel = make_button(btn_row, text="Cancelar", command=self.cancel_processing, bg=ERROR_COLOR, hover_bg="#DC2626")
        self.btn_cancel.pack(side="left", padx=10)
        self.btn_cancel.config(state="disabled", bg="#475569")
        
        # 6. Consola de Registro (Console Log)
        self.log_box = ModernLogBox(container, height=8)
        self.log_box.pack(fill="both", expand=True, pady=8)
        self.log_box.log("Sistema listo. Seleccione un CSV de entrada para comenzar.")

    def create_menu(self):
        menubar = tk.Menu(self)
        self.config(menu=menubar)
        
        util_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Utilidades", menu=util_menu)
        util_menu.add_command(label="Generar CSV de prueba...", command=self.generate_mock_csv)
        util_menu.add_separator()
        util_menu.add_command(label="Acerca de", command=self.show_about)

    def browse_input(self):
        file_path = filedialog.askopenfilename(
            title="Seleccionar archivo CSV de entrada",
            filetypes=[("Archivos CSV", "*.csv"), ("Todos los archivos", "*.*")]
        )
        if file_path:
            self.entry_input.delete(0, tk.END)
            self.entry_input.insert(0, file_path)
            
            # Autocompletar sugerencia del archivo de salida
            dir_name = os.path.dirname(file_path)
            base_name = os.path.basename(file_path)
            name, ext = os.path.splitext(base_name)
            suggested_out = os.path.join(dir_name, f"{name}_procesado{ext}")
            
            self.entry_output.delete(0, tk.END)
            self.entry_output.insert(0, suggested_out)
            self.log_box.log(f"Archivo de entrada cargado: {base_name}")

    def browse_output(self):
        file_path = filedialog.asksaveasfilename(
            title="Guardar archivo CSV procesado",
            filetypes=[("Archivos CSV", "*.csv"), ("Todos los archivos", "*.*")],
            defaultextension=".csv"
        )
        if file_path:
            self.entry_output.delete(0, tk.END)
            self.entry_output.insert(0, file_path)
            self.log_box.log(f"Ruta de salida guardada: {os.path.basename(file_path)}")

    def set_widgets_state(self, state):
        self.entry_input.config(state=state)
        self.entry_output.config(state=state)
        self.cb_cores.config(state="readonly" if state == "normal" else "disabled")
        self.cb_chunk.config(state="readonly" if state == "normal" else "disabled")

    def start_processing(self):
        input_file = self.entry_input.get().strip()
        output_file = self.entry_output.get().strip()
        
        if not input_file:
            messagebox.showerror("Error", "Debe seleccionar un archivo CSV de entrada.")
            return
        if not os.path.exists(input_file):
            messagebox.showerror("Error", f"El archivo de entrada no existe:\n{input_file}")
            return
        if not output_file:
            messagebox.showerror("Error", "Debe indicar una ruta para el archivo CSV de salida.")
            return
        if os.path.abspath(input_file) == os.path.abspath(output_file):
            messagebox.showerror("Error", "El archivo de salida no puede ser el mismo que el de entrada.")
            return
            
        try:
            num_cores = int(self.cores_var.get())
            chunk_size = int(self.chunk_var.get())
        except ValueError:
            messagebox.showerror("Error", "La configuración de núcleos o tamaño de bloque es inválida.")
            return
            
        # Resetear dashboard y consola
        self.total_lines = 0
        self.lbl_val_prog.config(text="Calculando...")
        self.lbl_val_speed.config(text="0 filas/seg")
        self.lbl_val_time.config(text="00:00 / 00:00")
        self.lbl_val_dist.config(text="N/D")
        self.progress_bar.set_progress(0.0)
        self.log_box.clear()
        
        # Deshabilitar controles interactivos durante el proceso
        self.btn_start.config(state="disabled", bg="#475569")
        self.btn_cancel.config(state="normal", bg=ERROR_COLOR)
        self.set_widgets_state("disabled")
        self.btn_browse_in.config(state="disabled", bg="#334155")
        self.btn_browse_out.config(state="disabled", bg="#334155")
        
        # Levantar hilo de segundo plano
        self.proc_thread = ProcessingThread(
            input_file, output_file, num_cores, chunk_size, self.progress_queue
        )
        self.proc_thread.start()

    def cancel_processing(self):
        if self.proc_thread and self.proc_thread.is_alive():
            if messagebox.askyesno("Confirmar", "¿Está seguro de que desea cancelar el procesamiento?"):
                self.log_box.log("Solicitando cancelación del proceso...")
                self.proc_thread.cancel()
                self.btn_cancel.config(state="disabled", bg="#475569")

    def reset_ui_after_processing(self):
        self.btn_start.config(state="normal", bg=SUCCESS_COLOR)
        self.btn_cancel.config(state="disabled", bg="#475569")
        self.set_widgets_state("normal")
        self.btn_browse_in.config(state="normal", bg=BORDER_COLOR)
        self.btn_browse_out.config(state="normal", bg=BORDER_COLOR)
        self.proc_thread = None

    def format_time(self, seconds):
        if seconds is None or seconds < 0:
            return "00:00"
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = int(seconds % 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        else:
            return f"{m:02d}:{s:02d}"

    def poll_queue(self):
        try:
            while True:
                msg = self.progress_queue.get_nowait()
                msg_type = msg.get("type")
                
                if msg_type == "status":
                    self.log_box.log(msg["message"])
                elif msg_type == "error":
                    self.log_box.log(f"ERROR: {msg['message']}")
                    messagebox.showerror("Error en ejecución", msg["message"])
                    self.reset_ui_after_processing()
                elif msg_type == "info":
                    self.total_lines = msg.get("total_lines", 0)
                elif msg_type == "progress":
                    processed = msg["processed"]
                    elapsed = msg["elapsed"]
                    speed = msg["speed"]
                    avg_dist = msg["avg_dist"]
                    
                    # Actualizar progreso
                    pct = 0.0
                    if self.total_lines > 0:
                        pct = min(1.0, processed / self.total_lines)
                        prog_text = f"{processed:,} / {self.total_lines:,} ({pct*100:.1f}%)"
                    else:
                        prog_text = f"{processed:,} / ?"
                        
                    self.lbl_val_prog.config(text=prog_text)
                    self.progress_bar.set_progress(pct)
                    
                    # Actualizar velocidad
                    self.lbl_val_speed.config(text=f"{int(speed):,} filas/s")
                    
                    # Actualizar tiempo transcurrido / restante
                    elapsed_str = self.format_time(elapsed)
                    if speed > 0 and self.total_lines > 0:
                        remaining_rows = max(0, self.total_lines - processed)
                        eta = remaining_rows / speed
                        eta_str = self.format_time(eta)
                    else:
                        eta_str = "--:--"
                    self.lbl_val_time.config(text=f"{elapsed_str} / {eta_str}")
                    
                    # Actualizar diferencia promedio en metros
                    if avg_dist > 0:
                        self.lbl_val_dist.config(text=f"{avg_dist:.2f} m")
                    else:
                        self.lbl_val_dist.config(text="N/D")
                        
                elif msg_type == "finished":
                    messagebox.showinfo("Completado", "¡Procesamiento masivo finalizado exitosamente!")
                    self.reset_ui_after_processing()
                elif msg_type == "cancelled":
                    self.reset_ui_after_processing()
                
                self.progress_queue.task_done()
        except queue.Empty:
            pass
        
        # Programar la próxima lectura de cola en 100ms
        self.after(100, self.poll_queue)

    def generate_mock_csv(self):
        file_path = filedialog.asksaveasfilename(
            title="Guardar CSV de prueba generado",
            filetypes=[("Archivos CSV", "*.csv")],
            defaultextension=".csv"
        )
        if not file_path:
            return
            
        self.log_box.log("Generando archivo CSV de prueba...")
        
        try:
            import random
            converter = GeodesicConverter()
            a = 6378137.0
            
            # Generar datos en un hilo rápido para no congelar la UI
            def run_gen():
                try:
                    with open(file_path, 'w', newline='', encoding='utf-8') as f:
                        writer = csv.writer(f)
                        writer.writerow(["cuenta", "x_3857", "y_3857"])
                        
                        # Generamos 5,000 registros de prueba coherentes para Ciudad de México (UTM Zona 14N)
                        for i in range(5000):
                            # Valores aleatorios de coordenadas relativas al origen
                            x_km = random.randint(10, 50)
                            y_km = random.randint(10, 50)
                            x_m = random.randint(0, 999)
                            y_m = random.randint(0, 999)
                            
                            # Cuenta agua de 16 posiciones
                            account = f"{x_km:02d}{y_km:02d}{x_m:03d}{y_m:03d}000000"
                            
                            # UTM original de la cuenta
                            utm_x = converter.origin_x + (x_km * 1000) + x_m
                            utm_y = converter.origin_y + (y_km * 1000) + y_m
                            
                            # Convertir a geográfica WGS84
                            lat, lon = converter.utm_to_latlon(utm_x, utm_y)
                            
                            # Simular desplazamiento físico aleatorio (ruido de 1 a 35 metros)
                            dx = random.uniform(-35, 35)
                            dy = random.uniform(-35, 35)
                            
                            # Convertir coordenadas geográficas + desplazamiento a EPSG:3857
                            x_3857 = math.radians(lon) * a + dx
                            y_3857 = math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0)) * a + dy
                            
                            writer.writerow([account, f"{x_3857:.4f}", f"{y_3857:.4f}"])
                            
                    self.progress_queue.put({"type": "status", "message": f"CSV de prueba generado: {os.path.basename(file_path)} (5,000 filas)."})
                    
                    # Auto-rellenar campos en la UI en el hilo principal
                    self.after(0, lambda: self.auto_fill_generated(file_path))
                except Exception as e:
                    self.progress_queue.put({"type": "status", "message": f"Error al generar archivo de prueba: {str(e)}"})
                    
            threading.Thread(target=run_gen).start()
            
        except Exception as e:
            self.log_box.log(f"Error al iniciar generación de prueba: {str(e)}")
            messagebox.showerror("Error", f"No se pudo iniciar la generación del archivo:\n{str(e)}")

    def auto_fill_generated(self, file_path):
        self.entry_input.delete(0, tk.END)
        self.entry_input.insert(0, file_path)
        
        dir_name = os.path.dirname(file_path)
        base_name = os.path.basename(file_path)
        name, ext = os.path.splitext(base_name)
        suggested_out = os.path.join(dir_name, f"{name}_procesado{ext}")
        
        self.entry_output.delete(0, tk.END)
        self.entry_output.insert(0, suggested_out)
        messagebox.showinfo("Éxito", f"Archivo de prueba generado con 5,000 filas y cargado automáticamente:\n{file_path}")

    def show_about(self):
        messagebox.showinfo(
            "Acerca de",
            "Validador y Conversor Geográfico Masivo\n\n"
            "Desarrollado para procesar archivos CSV de hasta 2.5 millones de filas.\n"
            "Diseñado con control estricto de memoria RAM (límite de 16GB) y soporte completo para multiprocesamiento paralelo.\n\n"
            "Tecnología: Python estándar (Tkinter + Multiprocessing)"
        )

    def on_closing(self):
        if self.proc_thread and self.proc_thread.is_alive():
            if messagebox.askyesno("Salir", "Existe una conversión activa en segundo plano.\n¿Está seguro de que desea cancelar el procesamiento y cerrar la aplicación?"):
                self.proc_thread.cancel()
                self.proc_thread.join(timeout=1.5)
                self.destroy()
        else:
            self.destroy()


# --- Punto de Entrada ---
if __name__ == '__main__':
    # freeze_support es necesario para congelar binarios en Windows con multiprocessing
    multiprocessing.freeze_support()
    app = App()
    app.mainloop()
