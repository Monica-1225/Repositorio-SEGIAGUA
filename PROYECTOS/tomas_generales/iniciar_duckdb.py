import os
import duckdb
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QCursor
from qgis.PyQt.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QLabel, QListWidget,
    QTableWidget, QTableWidgetItem, QSplitter, QPushButton,
    QHBoxLayout, QLineEdit
)
from qgis.gui import QgsMapTool
from qgis.core import (
    QgsProject, QgsVectorLayer, QgsRectangle, QgsFeatureRequest,
    QgsCoordinateTransform
)
from qgis.utils import iface

try:
    VERTICAL_ORIENTATION = Qt.Orientation.Vertical
    RIGHT_DOCK_AREA = Qt.DockWidgetArea.RightDockWidgetArea
except AttributeError:
    VERTICAL_ORIENTATION = Qt.Vertical
    RIGHT_DOCK_AREA = Qt.RightDockWidgetArea


class ConsultadorDuckDBWidget(QDockWidget):
    def __init__(self, canvas, parent=None):
        super().__init__("Consulta de Boletas DuckDB", parent)
        self.canvas = canvas
        self.dataset_path = r"E:\Tomas Generales Corregido\Tom_Gral.gpkg"
        self.cuenta_capturada = ""
        self.prefix_10_digitos = ""
        self.init_ui()
        
    def init_ui(self):
        main_widget = QWidget()
        layout = QVBoxLayout(main_widget)
        
        file_layout = QHBoxLayout()
        self.lbl_file = QLineEdit(self.dataset_path)
        btn_browse = QPushButton("Explorar...")
        btn_browse.clicked.connect(self.browse_file)
        file_layout.addWidget(QLabel("Parquet:"))
        file_layout.addWidget(self.lbl_file)
        file_layout.addWidget(btn_browse)
        layout.addLayout(file_layout)
        
        # Botón para REACTIVAR la herramienta de clic
        btn_reactivar = QPushButton("🎯 Modo de consulta a base de datos")
        btn_reactivar.setStyleSheet("background-color: #007acc; color: white; font-weight: bold; padding: 10px; font-size: 10pt;")
        btn_reactivar.clicked.connect(self.reactivar_herramienta)
        layout.addWidget(btn_reactivar)

        self.lbl_info = QLabel("<b>MODO CONSULTA ACTIVO:</b> Haz clic en una toma. <i>(Truco: Mantén presionado el Botón Central / Rueda del mouse para mover el mapa en cualquier momento).</i>")
        self.lbl_info.setStyleSheet("color: #008800; font-size: 9pt;")
        self.lbl_info.setWordWrap(True)
        layout.addWidget(self.lbl_info)
        
        splitter = QSplitter(VERTICAL_ORIENTATION)
        
        # Cuentas Coincidentes
        widget_cuentas = QWidget()
        layout_cuentas = QVBoxLayout(widget_cuentas)
        layout_cuentas.setContentsMargins(0, 0, 0, 0)
        layout_cuentas.addWidget(QLabel("<b>1. Cuentas en Parquet (primeros 10 dígitos):</b>"))
        self.list_cuentas = QListWidget()
        self.list_cuentas.itemClicked.connect(self.on_cuenta_selected)
        layout_cuentas.addWidget(self.list_cuentas)
        
        # Tabla de Boletas
        widget_boletas = QWidget()
        layout_boletas = QVBoxLayout(widget_boletas)
        layout_boletas.setContentsMargins(0, 0, 0, 0)
        self.lbl_boletas = QLabel("<b>2. Boletas de la cuenta seleccionada:</b>")
        layout_boletas.addWidget(self.lbl_boletas)
        self.table_boletas = QTableWidget()
        layout_boletas.addWidget(self.table_boletas)
        
        splitter.addWidget(widget_cuentas)
        splitter.addWidget(widget_boletas)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        
        layout.addWidget(splitter)
        self.setWidget(main_widget)
        
    def reactivar_herramienta(self):
        tool = ToolClicExclusivo(self.canvas, self)
        self.canvas.setMapTool(tool)
        self.lbl_info.setText("🎯 <b>MODO DE CONSULTA A BASE DE DATOS ACTIVO:</b> La flecha está lista para hacer clic sobre las tomas.")
        self.lbl_info.setStyleSheet("color: #008800; font-size: 9pt;")

    def browse_file(self):
        from qgis.PyQt.QtWidgets import QFileDialog
        file_path, _ = QFileDialog.getOpenFileName(self, "Seleccionar Parquet", "", "Parquet (*.parquet)")
        if file_path:
            self.dataset_path = file_path
            self.lbl_file.setText(file_path)

    def procesar_cuenta_clic(self, cuenta_gpkg):
        cuenta_str = str(cuenta_gpkg).strip()
        cuenta_clean = cuenta_str.replace('-', '')
        prefix_10 = cuenta_clean[:10] if len(cuenta_clean) >= 10 else cuenta_clean
        
        self.cuenta_capturada = cuenta_str
        self.prefix_10_digitos = prefix_10
        self.ejecutar_busqueda_duckdb()

    def ejecutar_busqueda_duckdb(self):
        self.list_cuentas.clear()
        self.table_boletas.clear()
        self.table_boletas.setRowCount(0)
        self.table_boletas.setColumnCount(0)
        
        path = self.lbl_file.text()
        if not os.path.exists(path):
            return
            
        self.lbl_info.setText(f"⏳ <b>Buscando prefijo: '{self.prefix_10_digitos}' en Parquet con DuckDB...</b>")
        self.lbl_info.setStyleSheet("color: #cc6600; font-size: 9.5pt;")
        iface.mainWindow().repaint()
        
        try:
            conn = duckdb.connect()
            query = f"""
                SELECT DISTINCT NUMERO_DE_CUENTA_PRINCIPAL
                FROM read_parquet('{path}')
                WHERE replace(cast(NUMERO_DE_CUENTA_PRINCIPAL as VARCHAR), '-', '') LIKE '{self.prefix_10_digitos}%'
                ORDER BY NUMERO_DE_CUENTA_PRINCIPAL
            """
            results = conn.execute(query).fetchall()
            conn.close()
            
            cuentas = [str(r[0]) for r in results if r[0] is not None]
            
            if not cuentas:
                self.lbl_info.setText(f"📍 Toma clicada: <b>{self.cuenta_capturada}</b><br><b style='color:red;'>Sin coincidencia en Parquet para '{self.prefix_10_digitos}'.</b>")
                self.lbl_info.setStyleSheet("color: red; font-size: 9.5pt;")
                return
                
            for c in cuentas:
                self.list_cuentas.addItem(c)
                
            self.lbl_info.setText(f"📍 Toma clicada: <b>{self.cuenta_capturada}</b> (Prefijo 10d: <b>{self.prefix_10_digitos}</b>)<br>✅ <b>{len(cuentas)}</b> cuenta(s) en Parquet.")
            self.lbl_info.setStyleSheet("color: #008800; font-size: 9.5pt;")
            
            if self.list_cuentas.count() > 0:
                self.list_cuentas.setCurrentRow(0)
                self.on_cuenta_selected(self.list_cuentas.item(0))
            
        except Exception as e:
            self.lbl_info.setText(f"Error DuckDB: {str(e)}")

    def on_cuenta_selected(self, item):
        if not item:
            return
        cuenta = item.text()
        path = self.lbl_file.text()
        
        self.lbl_boletas.setText(f"⏳ <b>Cargando boletas para {cuenta}...</b>")
        iface.mainWindow().repaint()
        
        try:
            conn = duckdb.connect()
            query = f"""
                SELECT *
                FROM read_parquet('{path}')
                WHERE cast(NUMERO_DE_CUENTA_PRINCIPAL as VARCHAR) = '{cuenta}'
            """
            df = conn.execute(query).fetchdf()
            conn.close()
            
            if df is None or len(df) == 0:
                self.lbl_boletas.setText(f"Sin registros para {cuenta}")
                return
                
            self.lbl_boletas.setText(f"✅ <b>{len(df)} boleta(s) para la cuenta {cuenta}:</b>")
            
            self.table_boletas.setRowCount(len(df))
            self.table_boletas.setColumnCount(len(df.columns))
            self.table_boletas.setHorizontalHeaderLabels([str(c) for c in df.columns])
            
            for i, row in df.iterrows():
                for j, val in enumerate(row):
                    val_str = "" if str(val) == "nan" or val is None else str(val)
                    self.table_boletas.setItem(i, j, QTableWidgetItem(val_str))
                    
            self.table_boletas.resizeColumnsToContents()
            
        except Exception as e:
            pass


class ToolClicExclusivo(QgsMapTool):
    def __init__(self, canvas, dock_widget):
        super().__init__(canvas)
        self.canvas = canvas
        self.dock_widget = dock_widget
        try:
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        except AttributeError:
            self.setCursor(QCursor(Qt.ArrowCursor))

    def canvasPressEvent(self, event):
        layer = None
        for l in QgsProject.instance().mapLayers().values():
            if isinstance(l, QgsVectorLayer) and 'tomas' in l.name().lower():
                layer = l
                break

        if not layer:
            return

        point_canvas = self.toMapCoordinates(event.pos())
        canvas_crs = self.canvas.mapSettings().destinationCrs()
        layer_crs = layer.crs()
        
        if canvas_crs != layer_crs:
            transform = QgsCoordinateTransform(canvas_crs, layer_crs, QgsProject.instance())
            point_layer = transform.transform(point_canvas)
        else:
            point_layer = point_canvas

        search_radius = 0.0008 if layer_crs.isGeographic() else 50.0

        rect = QgsRectangle(
            point_layer.x() - search_radius, point_layer.y() - search_radius,
            point_layer.x() + search_radius, point_layer.y() + search_radius
        )
        
        features = list(layer.getFeatures(QgsFeatureRequest().setFilterRect(rect)))
        
        if features:
            feat = features[0]
            val = str(feat.attribute('CUENTA')).strip()
            if val and val != 'None':
                self.dock_widget.procesar_cuenta_clic(val)


def aplicar_visibilidad_por_escala():
    for layer in QgsProject.instance().mapLayers().values():
        if isinstance(layer, QgsVectorLayer) and 'tomas' in layer.name().lower():
            layer.setScaleBasedVisibility(True)
            layer.setMinimumScale(25000)
            layer.setMaximumScale(100)
            layer.triggerRepaint()

def iniciar_consulta_duckdb_clic():
    aplicar_visibilidad_por_escala()
    canvas = iface.mapCanvas()
    for d in iface.mainWindow().findChildren(QDockWidget):
        if "Consulta de Boletas DuckDB" in d.windowTitle():
            iface.removeDockWidget(d)
            d.deleteLater()
            
    dock = ConsultadorDuckDBWidget(canvas, iface.mainWindow())
    iface.addDockWidget(RIGHT_DOCK_AREA, dock)
    dock.show()

    tool = ToolClicExclusivo(canvas, dock)
    canvas.setMapTool(tool)
    print(">>> DUCKDB ACTIVADO CON BOTÓN MODO DE CONSULTA A BASE DE DATOS <<<")

iniciar_consulta_duckdb_clic()


#función para cambiar el cursor cuando se pasa al Modo de consulta LINEA 199
#función para cambiar el icono del punto o los puntos que se quiera hacer su query
#visualización por cambio de color en el botón de Modo de consulta, cuando 
#esté  activado, como los botones de QGis

#toca esperar a q el cilete vea si lo mostrado en boletas.parquet, le sirve para sus procesos
#asumo q habrá q preguntarle a Dianita, o mostrar opciones de mejora,
#intentando ponerme en el lugar del usuario del programa



#se hace búsqueda por punto, no sirve mejor q sea búsqueda masiva? 
#cómo cmabiaría eso la interfaz?
#ese cambio tendría sentido paragenerar un nuevo programa relacionado a lo que alguna vez me comentaron para concursar al premio