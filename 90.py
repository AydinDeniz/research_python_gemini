import sys
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QGraphicsScene, QGraphicsView, 
    QGraphicsRectItem, QGraphicsEllipseItem, QToolBar, QFileDialog, QVBoxLayout, QWidget
)
from PyQt6.QtGui import QAction, QColor, QPainter, QTransform
from PyQt6.QtSvg import QSvgGenerator
from PyQt6.QtCore import Qt, QSize

class ShapeCanvas(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.scene = QGraphicsScene(0, 0, 600, 400)
        self.setScene(self.scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)

    def add_rectangle(self):
        rect = QGraphicsRectItem(0, 0, 100, 60)
        rect.setBrush(QColor("skyblue"))
        rect.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable)
        rect.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable)
        rect.setPos(100, 100)
        self.scene.addItem(rect)

    def add_circle(self):
        ellipse = QGraphicsEllipseItem(0, 0, 80, 80)
        ellipse.setBrush(QColor("salmon"))
        ellipse.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIsMovable)
        ellipse.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIsSelectable)
        ellipse.setPos(200, 150)
        self.scene.addItem(ellipse)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Siemens Vector Designer")
        self.canvas = ShapeCanvas()
        self.setCentralWidget(self.canvas)

        # Create Toolbar
        toolbar = QToolBar("Main Toolbar")
        self.addToolBar(toolbar)

        # Actions: Shapes
        rect_act = QAction("Add Rect", self)
        rect_act.triggered.connect(self.canvas.add_rectangle)
        toolbar.addAction(rect_act)

        circ_act = QAction("Add Circle", self)
        circ_act.triggered.connect(self.canvas.add_circle)
        toolbar.addAction(circ_act)

        toolbar.addSeparator()

        # Actions: Transformations
        rotate_act = QAction("Rotate 15°", self)
        rotate_act.triggered.connect(self.rotate_selected)
        toolbar.addAction(rotate_act)

        scale_up_act = QAction("Scale Up", self)
        scale_up_act.triggered.connect(lambda: self.scale_selected(1.1))
        toolbar.addAction(scale_up_act)

        scale_down_act = QAction("Scale Down", self)
        scale_down_act.triggered.connect(lambda: self.scale_selected(0.9))
        toolbar.addAction(scale_down_act)

        toolbar.addSeparator()

        # Action: Export
        export_act = QAction("Export SVG", self)
        export_act.triggered.connect(self.export_svg)
        toolbar.addAction(export_act)

    def rotate_selected(self):
        for item in self.canvas.scene.selectedItems():
            # Rotate around the center of the item
            item.setTransformOriginPoint(item.boundingRect().center())
            item.setRotation(item.rotation() + 15)

    def scale_selected(self, factor):
        for item in self.canvas.scene.selectedItems():
            item.setTransformOriginPoint(item.boundingRect().center())
            item.setScale(item.scale() * factor)

    def export_svg(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save SVG", "", "SVG Files (*.svg)")
        if path:
            generator = QSvgGenerator()
            generator.setFileName(path)
            generator.setSize(QSize(600, 400))
            generator.setViewBox(self.canvas.scene.sceneRect().toRect())
            generator.setTitle("Vector Composition")
            
            painter = QPainter(generator)
            self.canvas.scene.render(painter)
            painter.end()
            print(f"Exported to {path}")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.resize(800, 600)
    window.show()
    sys.exit(app.exec())