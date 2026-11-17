from qgis.core import (
    QgsApplication, QgsCoordinateTransform,
    QgsProject, QgsVectorLayer, QgsPrintLayout, QgsLayoutItemMap,
    QgsLayoutItemLabel, QgsLayoutItemScaleBar, QgsLayoutItemPicture,
    QgsLayoutPoint, QgsLayoutSize, QgsUnitTypes,
    QgsSingleSymbolRenderer, QgsFillSymbol, QgsRuleBasedRenderer,
    QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsTextFormat,
    QgsTextBufferSettings, QgsGeometry, QgsFeature, QgsLayoutExporter,
    QgsLayoutItemShape, QgsLayoutItemMapGrid, QgsCoordinateReferenceSystem,
    QgsLayoutMeasurement, QgsReferencedRectangle, QgsLayoutItemPolyline,
    QgsLineSymbol
)
from PyQt5.QtGui import QColor, QFont, QPolygonF
from PyQt5.QtCore import Qt, QRectF, QPointF
import json
import os

qgs_app = None
if QgsApplication.instance() is None:
    qgs_app = QgsApplication([], False)
    qgs_app.initQgis()

base_dir = os.path.dirname(os.path.abspath(__file__))
data_dir = os.path.join(base_dir, "dados_extraidos")
project_path = os.path.join(base_dir, "BDE - Enquadramento Monchique.qgz")
output_image = os.path.join(base_dir, "mapa_enquadramento.png")

svg_dirs = QgsApplication.svgPaths()
north_arrow_svg = os.path.join(svg_dirs[0], "arrows", "NorthArrow_02.svg") if svg_dirs else ""

proj = QgsProject()
crs_pt = QgsCoordinateReferenceSystem("EPSG:3763")
crs_wgs = QgsCoordinateReferenceSystem("EPSG:4326")
proj.setCrs(crs_pt)


def extent_in_crs(layer: QgsVectorLayer, target_crs: QgsCoordinateReferenceSystem, project: QgsProject):
    """Devolve a extensão da camada reprojetada para o CRS de destino (ex.: EPSG:3763)."""
    if layer.crs() == target_crs:
        return layer.extent()
    xform = QgsCoordinateTransform(layer.crs(), target_crs, project)
    return xform.transformBoundingBox(layer.extent())


# 1. Carregar Camadas Vetoriais Oficiais (extraídas por 01_extrair_caop_freguesias.py)
vl_pt = QgsVectorLayer(os.path.join(data_dir, "caop_portugal_distritos.geojson"), "Portugal Continental", "ogr")
vl_alg = QgsVectorLayer(os.path.join(data_dir, "caop_algarve_municipios.geojson"), "Distrito de Faro", "ogr")
vl_mon = QgsVectorLayer(os.path.join(data_dir, "caop_monchique_freguesias.geojson"), "Concelho de Monchique", "ogr")

# Ficheiros permanentes para as caixas de destaque (em EPSG:3763)
box_alg_path = os.path.join(data_dir, "destaque_algarve.geojson")
box_mon_path = os.path.join(data_dir, "destaque_monchique.geojson")

alg_box = extent_in_crs(vl_alg, crs_pt, proj)
alg_box.grow(6000)
with open(box_alg_path, "w", encoding="utf-8") as f:
    json.dump({
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::3763"}},
        "features": [{"type": "Feature", "properties": {"nome": "Algarve"}, "geometry": json.loads(QgsGeometry.fromRect(alg_box).asJson())}]
    }, f, indent=2)

mon_box = extent_in_crs(vl_mon, crs_pt, proj)
mon_box.grow(2500)
with open(box_mon_path, "w", encoding="utf-8") as f:
    json.dump({
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::3763"}},
        "features": [{"type": "Feature", "properties": {"nome": "Monchique"}, "geometry": json.loads(QgsGeometry.fromRect(mon_box).asJson())}]
    }, f, indent=2)

vl_box = QgsVectorLayer(box_alg_path, "Destaque Algarve", "ogr")
vl_box_mon = QgsVectorLayer(box_mon_path, "Destaque Monchique", "ogr")

proj.addMapLayers([vl_mon, vl_box_mon, vl_alg, vl_box, vl_pt])

# 2. Estilização Cartográfica

# 2.1 Portugal Continental (azul suave pastel com limites cinza)
sym_pt = QgsFillSymbol.createSimple({'color': '#e3eff9', 'stroke_color': '#7f8c8d', 'stroke_width': '0.25'})
vl_pt.setRenderer(QgsSingleSymbolRenderer(sym_pt))
vl_pt.triggerRepaint()

# Caixa vermelha Algarve
sym_box = QgsFillSymbol.createSimple({'color': 'transparent', 'stroke_color': '#e74c3c', 'stroke_width': '1.1'})
vl_box.setRenderer(QgsSingleSymbolRenderer(sym_box))
vl_box.triggerRepaint()

# 2.2 Algarve Municípios
root_alg = QgsRuleBasedRenderer.Rule(None)
sym_mon_dest = QgsFillSymbol.createSimple({'color': '#ffd32a', 'stroke_color': '#e67e22', 'stroke_width': '0.6'})
rule_mon_alg = QgsRuleBasedRenderer.Rule(sym_mon_dest, 0, 0, "\"municipio\" = 'Monchique'", "Monchique")
root_alg.appendChild(rule_mon_alg)

sym_outros = QgsFillSymbol.createSimple({'color': '#ffffff', 'stroke_color': '#95a5a6', 'stroke_width': '0.3'})
rule_outros_alg = QgsRuleBasedRenderer.Rule(sym_outros, 0, 0, "\"municipio\" != 'Monchique'", "Outros Municípios")
root_alg.appendChild(rule_outros_alg)
vl_alg.setRenderer(QgsRuleBasedRenderer(root_alg))

# Rótulos dos municípios do Algarve
lbl_alg = QgsPalLayerSettings()
lbl_alg.fieldName = "municipio"
tf_alg = QgsTextFormat()
tf_alg.setFont(QFont("Arial", 6, QFont.Bold))
tf_alg.setColor(QColor("#2d3436"))
buf_alg = QgsTextBufferSettings()
buf_alg.setEnabled(True)
buf_alg.setSize(0.5)
buf_alg.setColor(QColor(255, 255, 255, 220))
tf_alg.setBuffer(buf_alg)
lbl_alg.setFormat(tf_alg)
vl_alg.setLabeling(QgsVectorLayerSimpleLabeling(lbl_alg))
vl_alg.setLabelsEnabled(True)
vl_alg.triggerRepaint()

# Caixa vermelha em Monchique
sym_box_mon = QgsFillSymbol.createSimple({'color': 'transparent', 'stroke_color': '#d63031', 'stroke_width': '0.8'})
vl_box_mon.setRenderer(QgsSingleSymbolRenderer(sym_box_mon))
vl_box_mon.triggerRepaint()

# 2.3 Concelho de Monchique (Freguesias)
sym_freg = QgsFillSymbol.createSimple({'color': '#ffd32a', 'stroke_color': '#2c3e50', 'stroke_width': '0.7'})
vl_mon.setRenderer(QgsSingleSymbolRenderer(sym_freg))

# Rótulos das Freguesias
lbl_mon = QgsPalLayerSettings()
lbl_mon.fieldName = "freguesia" if vl_mon.fields().indexOf("freguesia") >= 0 else "nome_freguesia"
tf_mon = QgsTextFormat()
tf_mon.setFont(QFont("Arial", 11, QFont.Bold))
tf_mon.setColor(QColor("#1e272e"))
buf_mon = QgsTextBufferSettings()
buf_mon.setEnabled(True)
buf_mon.setSize(1.2)
buf_mon.setColor(QColor(255, 255, 255, 240))
tf_mon.setBuffer(buf_mon)
lbl_mon.setFormat(tf_mon)
vl_mon.setLabeling(QgsVectorLayerSimpleLabeling(lbl_mon))
vl_mon.setLabelsEnabled(True)
vl_mon.triggerRepaint()

# 3. Construir o Compositor de Impressão (Print Layout)
layout = QgsPrintLayout(proj)
layout.initializeDefaults()
layout.setName("Mapa_Enquadramento_Monchique")

page = layout.pageCollection().pages()[0]
page.setPageSize(QgsLayoutSize(297, 210, QgsUnitTypes.LayoutMillimeters))

# Moldura exterior geral
outer_frame = QgsLayoutItemShape(layout)
outer_frame.setShapeType(QgsLayoutItemShape.Rectangle)
outer_frame.attemptResize(QgsLayoutSize(287, 200, QgsUnitTypes.LayoutMillimeters))
outer_frame.attemptMove(QgsLayoutPoint(5, 5, QgsUnitTypes.LayoutMillimeters))
outer_frame.setSymbol(QgsFillSymbol.createSimple({'color': 'transparent', 'stroke_color': '#2c3e50', 'stroke_width': '0.6'}))
layout.addLayoutItem(outer_frame)

# ----------------------------------------------------
# MAPA 1: Portugal Continental (Topo Esquerdo)
# ----------------------------------------------------
m1 = QgsLayoutItemMap(layout)
m1.attemptResize(QgsLayoutSize(85, 110, QgsUnitTypes.LayoutMillimeters))
m1.attemptMove(QgsLayoutPoint(8, 8, QgsUnitTypes.LayoutMillimeters))
m1.setLayers([vl_pt, vl_box])
pt_ext = extent_in_crs(vl_pt, crs_pt, proj)
pt_ext.setYMinimum(pt_ext.yMinimum() - 35000)
pt_ext.grow(15000)
m1.zoomToExtent(pt_ext)
m1.setFrameEnabled(True)
m1.setFrameStrokeWidth(QgsLayoutMeasurement(0.4, QgsUnitTypes.LayoutMillimeters))
m1.setFrameStrokeColor(QColor("#2c3e50"))

# Grelha de coordenadas em graus WGS84
g1 = QgsLayoutItemMapGrid("grid1", m1)
g1.setCrs(crs_wgs)
g1.setIntervalX(2.0)
g1.setIntervalY(2.0)
g1.setStyle(QgsLayoutItemMapGrid.Cross)
g1.setCrossLength(1.5)
g1.setAnnotationEnabled(True)
g1.setAnnotationFormat(QgsLayoutItemMapGrid.DegreeMinute)
g1.setAnnotationFont(QFont("Arial", 6))
g1.setAnnotationPrecision(0)
g1.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Left)
g1.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Right)
m1.grids().addGrid(g1)
layout.addLayoutItem(m1)

# Título Mapa 1
lbl1 = QgsLayoutItemLabel(layout)
lbl1.setText("Portugal Continental")
lbl1.setFont(QFont("Arial", 9, QFont.Bold))
lbl1.setFontColor(QColor("#2c3e50"))
lbl1.attemptResize(QgsLayoutSize(45, 6, QgsUnitTypes.LayoutMillimeters))
lbl1.attemptMove(QgsLayoutPoint(11, 14, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(lbl1)

# Rosa dos ventos Mapa 1
n1 = QgsLayoutItemPicture(layout)
n1.setPicturePath(north_arrow_svg)
n1.attemptResize(QgsLayoutSize(10, 13, QgsUnitTypes.LayoutMillimeters))
n1.attemptMove(QgsLayoutPoint(12, 85, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(n1)

# Escala Mapa 1
sb1 = QgsLayoutItemScaleBar(layout)
sb1.setLinkedMap(m1)
sb1.setStyle('Single Box')
sb1.setUnits(QgsUnitTypes.DistanceKilometers)
sb1.setNumberOfSegments(2)
sb1.setUnitsPerSegment(100)
sb1.setUnitLabel(" km")
sb1.setFont(QFont("Arial", 6))
sb1.attemptResize(QgsLayoutSize(38, 7, QgsUnitTypes.LayoutMillimeters))
sb1.attemptMove(QgsLayoutPoint(12, 107, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(sb1)

# ----------------------------------------------------
# MAPA 2: Distrito de Faro / Algarve (Fundo Esquerdo)
# ----------------------------------------------------
m2 = QgsLayoutItemMap(layout)
m2.attemptResize(QgsLayoutSize(85, 78, QgsUnitTypes.LayoutMillimeters))
m2.attemptMove(QgsLayoutPoint(8, 122, QgsUnitTypes.LayoutMillimeters))
m2.setLayers([vl_alg, vl_box_mon])
alg_ext = extent_in_crs(vl_alg, crs_pt, proj)
alg_ext.grow(5000)
m2.zoomToExtent(alg_ext)
m2.setFrameEnabled(True)
m2.setFrameStrokeWidth(QgsLayoutMeasurement(0.4, QgsUnitTypes.LayoutMillimeters))
m2.setFrameStrokeColor(QColor("#2c3e50"))

# Grelha de coordenadas Mapa 2
g2 = QgsLayoutItemMapGrid("grid2", m2)
g2.setCrs(crs_wgs)
g2.setIntervalX(0.5)
g2.setIntervalY(0.2)
g2.setStyle(QgsLayoutItemMapGrid.Cross)
g2.setCrossLength(1.5)
g2.setAnnotationEnabled(True)
g2.setAnnotationFormat(QgsLayoutItemMapGrid.DegreeMinute)
g2.setAnnotationFont(QFont("Arial", 6))
g2.setAnnotationPrecision(0)
g2.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Left)
g2.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Right)
m2.grids().addGrid(g2)
layout.addLayoutItem(m2)

# Título Mapa 2
lbl2 = QgsLayoutItemLabel(layout)
lbl2.setText("Distrito de Faro (Algarve)")
lbl2.setFont(QFont("Arial", 9, QFont.Bold))
lbl2.setFontColor(QColor("#2c3e50"))
lbl2.attemptResize(QgsLayoutSize(50, 6, QgsUnitTypes.LayoutMillimeters))
lbl2.attemptMove(QgsLayoutPoint(11, 125, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(lbl2)

# Escala Mapa 2
sb2 = QgsLayoutItemScaleBar(layout)
sb2.setLinkedMap(m2)
sb2.setStyle('Single Box')
sb2.setUnits(QgsUnitTypes.DistanceKilometers)
sb2.setNumberOfSegments(3)
sb2.setUnitsPerSegment(15)
sb2.setUnitLabel(" km")
sb2.setFont(QFont("Arial", 6))
sb2.attemptResize(QgsLayoutSize(42, 7, QgsUnitTypes.LayoutMillimeters))
sb2.attemptMove(QgsLayoutPoint(11, 189, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(sb2)

# ----------------------------------------------------
# MAPA 3: Concelho de Monchique (Direita - Principal)
# ----------------------------------------------------
m3 = QgsLayoutItemMap(layout)
m3.attemptResize(QgsLayoutSize(189, 192, QgsUnitTypes.LayoutMillimeters))
m3.attemptMove(QgsLayoutPoint(98, 8, QgsUnitTypes.LayoutMillimeters))
m3.setLayers([vl_mon])
mon_ext = extent_in_crs(vl_mon, crs_pt, proj)
mon_ext.grow(3000)
m3.zoomToExtent(mon_ext)
m3.setFrameEnabled(True)
m3.setFrameStrokeWidth(QgsLayoutMeasurement(0.4, QgsUnitTypes.LayoutMillimeters))
m3.setFrameStrokeColor(QColor("#2c3e50"))

# Grelha de coordenadas Mapa 3
g3 = QgsLayoutItemMapGrid("grid3", m3)
g3.setCrs(crs_wgs)
g3.setIntervalX(0.08) # ~5 minutos
g3.setIntervalY(0.06)
g3.setStyle(QgsLayoutItemMapGrid.Cross)
g3.setCrossLength(2.0)
g3.setAnnotationEnabled(True)
g3.setAnnotationFormat(QgsLayoutItemMapGrid.DegreeMinute)
g3.setAnnotationFont(QFont("Arial", 7))
g3.setAnnotationPrecision(0)
g3.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Left)
g3.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Right)
m3.grids().addGrid(g3)
layout.addLayoutItem(m3)

# Título Principal Mapa 3 (Topo direito)
lbl3 = QgsLayoutItemLabel(layout)
lbl3.setText("Concelho de Monchique\n(Área de Estudo)")
lbl3.setFont(QFont("Arial", 16, QFont.Bold))
lbl3.setFontColor(QColor("#1e272e"))
lbl3.setHAlign(Qt.AlignRight)
lbl3.attemptResize(QgsLayoutSize(85, 16, QgsUnitTypes.LayoutMillimeters))
lbl3.attemptMove(QgsLayoutPoint(200, 13, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(lbl3)

# Subtítulo com CRS oficial e Fonte
lbl_meta = QgsLayoutItemLabel(layout)
lbl_meta.setText("Referencial Cartográfico: ETRS89 / PT-TM06 (EPSG:3763)\nFonte: DGT — Carta Administrativa Oficial de Portugal (CAOP)")
lbl_meta.setFont(QFont("Arial", 7))
lbl_meta.setFontColor(QColor("#576574"))
lbl_meta.setHAlign(Qt.AlignRight)
lbl_meta.attemptResize(QgsLayoutSize(100, 9, QgsUnitTypes.LayoutMillimeters))
lbl_meta.attemptMove(QgsLayoutPoint(185, 28, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(lbl_meta)

# Rosa dos Ventos grande no Mapa 3 (Canto inferior esquerdo de M3)
n3 = QgsLayoutItemPicture(layout)
n3.setPicturePath(north_arrow_svg)
n3.attemptResize(QgsLayoutSize(18, 26, QgsUnitTypes.LayoutMillimeters))
n3.attemptMove(QgsLayoutPoint(103, 148, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(n3)

# Escala Gráfica no Mapa 3
sb3 = QgsLayoutItemScaleBar(layout)
sb3.setLinkedMap(m3)
sb3.setStyle('Single Box')
sb3.setUnits(QgsUnitTypes.DistanceKilometers)
sb3.setNumberOfSegments(4)
sb3.setUnitsPerSegment(2.5)
sb3.setUnitLabel(" km")
sb3.setFont(QFont("Arial", 8))
sb3.attemptResize(QgsLayoutSize(55, 9, QgsUnitTypes.LayoutMillimeters))
sb3.attemptMove(QgsLayoutPoint(103, 184, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(sb3)

# Caixa de Legenda manual personalizada (Estilo idêntico ao modelo de referência)
# Localizada no topo esquerdo do Mapa 3 (espaço vazio sem cobrir nenhuma freguesia)
leg_bg = QgsLayoutItemShape(layout)
leg_bg.setShapeType(QgsLayoutItemShape.Rectangle)
leg_bg.attemptResize(QgsLayoutSize(58, 44, QgsUnitTypes.LayoutMillimeters))
leg_bg.attemptMove(QgsLayoutPoint(101, 13, QgsUnitTypes.LayoutMillimeters))
leg_bg.setSymbol(QgsFillSymbol.createSimple({'color': '#ffffff', 'stroke_color': '#b2bec3', 'stroke_width': '0.3'}))
layout.addLayoutItem(leg_bg)

leg_title = QgsLayoutItemLabel(layout)
leg_title.setText("Legenda")
leg_title.setFont(QFont("Arial", 10, QFont.Bold))
leg_title.setFontColor(QColor("#2d3436"))
leg_title.attemptResize(QgsLayoutSize(45, 6, QgsUnitTypes.LayoutMillimeters))
leg_title.attemptMove(QgsLayoutPoint(104, 15, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(leg_title)

# Item 1: Portugal / Limite Distrital
sh1 = QgsLayoutItemShape(layout)
sh1.setShapeType(QgsLayoutItemShape.Rectangle)
sh1.attemptResize(QgsLayoutSize(7, 4.5, QgsUnitTypes.LayoutMillimeters))
sh1.attemptMove(QgsLayoutPoint(104, 23, QgsUnitTypes.LayoutMillimeters))
sh1.setSymbol(QgsFillSymbol.createSimple({'color': '#e3eff9', 'stroke_color': '#7f8c8d', 'stroke_width': '0.3'}))
layout.addLayoutItem(sh1)

tx1 = QgsLayoutItemLabel(layout)
tx1.setText("Distritos (Portugal)")
tx1.setFont(QFont("Arial", 7))
tx1.attemptResize(QgsLayoutSize(45, 5, QgsUnitTypes.LayoutMillimeters))
tx1.attemptMove(QgsLayoutPoint(113, 23, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(tx1)

# Item 2: Municípios do Algarve
sh2 = QgsLayoutItemShape(layout)
sh2.setShapeType(QgsLayoutItemShape.Rectangle)
sh2.attemptResize(QgsLayoutSize(7, 4.5, QgsUnitTypes.LayoutMillimeters))
sh2.attemptMove(QgsLayoutPoint(104, 30, QgsUnitTypes.LayoutMillimeters))
sh2.setSymbol(QgsFillSymbol.createSimple({'color': '#ffffff', 'stroke_color': '#95a5a6', 'stroke_width': '0.3'}))
layout.addLayoutItem(sh2)

tx2 = QgsLayoutItemLabel(layout)
tx2.setText("Municípios do Algarve")
tx2.setFont(QFont("Arial", 7))
tx2.attemptResize(QgsLayoutSize(45, 5, QgsUnitTypes.LayoutMillimeters))
tx2.attemptMove(QgsLayoutPoint(113, 30, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(tx2)

# Item 3: Concelho de Monchique
sh3 = QgsLayoutItemShape(layout)
sh3.setShapeType(QgsLayoutItemShape.Rectangle)
sh3.attemptResize(QgsLayoutSize(7, 4.5, QgsUnitTypes.LayoutMillimeters))
sh3.attemptMove(QgsLayoutPoint(104, 37, QgsUnitTypes.LayoutMillimeters))
sh3.setSymbol(QgsFillSymbol.createSimple({'color': '#ffd32a', 'stroke_color': '#2c3e50', 'stroke_width': '0.5'}))
layout.addLayoutItem(sh3)

tx3 = QgsLayoutItemLabel(layout)
tx3.setText("Freguesias de Monchique")
tx3.setFont(QFont("Arial", 7))
tx3.attemptResize(QgsLayoutSize(45, 5, QgsUnitTypes.LayoutMillimeters))
tx3.attemptMove(QgsLayoutPoint(113, 37, QgsUnitTypes.LayoutMillimeters))
layout.addLayoutItem(tx3)

# ----------------------------------------------------
# LINHAS DE CHAMADA / DESTAQUE ENTRE ESCALAS (LEADER LINES)
# ----------------------------------------------------
# 1. Seta vertical de Portugal Continental para o Distrito de Faro (Algarve)
p1_start = QPointF(45.9, 107.0)
p1_end = QPointF(45.9, 122.0)
arrow_pt_alg = QgsLayoutItemPolyline(QPolygonF([p1_start, p1_end]), layout)
arrow_pt_alg.setEndMarker(QgsLayoutItemPolyline.ArrowHead)
arrow_pt_alg.setArrowHeadFillColor(QColor("#d63031"))
arrow_pt_alg.setArrowHeadStrokeColor(QColor("#d63031"))
arrow_pt_alg.setArrowHeadWidth(2.6)
arrow_pt_alg.setArrowHeadStrokeWidth(0.5)
arrow_pt_alg.setSymbol(QgsLineSymbol.createSimple({'color': '#d63031', 'width': '0.7'}))
layout.addLayoutItem(arrow_pt_alg)

# 2. Linhas de chamada de Monchique no Algarve para o mapa principal de Monchique
# Utiliza estilo tracejado fino elegante para projetar a escala sem poluir os concelhos vizinhos
line_top = QgsLayoutItemPolyline(QPolygonF([QPointF(29.0, 147.0), QPointF(98.0, 8.0)]), layout)
line_top.setSymbol(QgsLineSymbol.createSimple({'color': '#e74c3c', 'width': '0.5', 'line_style': 'dash'}))
layout.addLayoutItem(line_top)

line_bot = QgsLayoutItemPolyline(QPolygonF([QPointF(29.0, 168.0), QPointF(98.0, 200.0)]), layout)
line_bot.setSymbol(QgsLineSymbol.createSimple({'color': '#e74c3c', 'width': '0.5', 'line_style': 'dash'}))
layout.addLayoutItem(line_bot)

# Ajustar a vista do Canvas principal para focar imediatamente em Monchique e Algarve ao abrir o QGIS
canvas_ext = extent_in_crs(vl_mon, crs_pt, proj)
canvas_ext.grow(12000)
proj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(canvas_ext, crs_pt))

# Salvar no projeto dedicado
proj.layoutManager().addLayout(layout)
proj.write(project_path)
print("Project successfully saved:", project_path)

# Exportar para PNG 300 DPI
exporter = QgsLayoutExporter(layout)
settings = QgsLayoutExporter.ImageExportSettings()
settings.dpi = 300
result = exporter.exportToImage(output_image, settings)
print("Export result (0=success):", result)
if os.path.exists(output_image):
    print("SUCCESS: Image generated at:", output_image, "Size:", os.path.getsize(output_image), "bytes")
else:
    print("FAILED: Image was not created.")

if qgs_app:
    qgs_app.exitQgis()
