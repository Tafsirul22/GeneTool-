"""Interactive 2D Graphical Phylogenetic Tree Viewer for PySide6."""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)
from genetool.core.phylogenetics import PhyloNode


class TreeGraphicsView(QGraphicsView):
    """Zoomable, pannable graphics view for phylogenetic tree visualization."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

    def wheelEvent(self, event) -> None:
        factor = 1.15 if event.angleDelta().y() > 0 else 0.85
        self.scale(factor, factor)


class TreeViewerWidget(QWidget):
    """Full tree inspection workstation with Phylogram/Cladogram layout, zoom, and export."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.root_node: Optional[PhyloNode] = None
        self.is_phylogram = True
        self.show_branch_lengths = True
        self.show_bootstrap = True

        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # Control Bar
        ctrl_bar = QHBoxLayout()

        ctrl_bar.addWidget(QLabel("Layout:"))
        self.combo_layout = QComboBox()
        self.combo_layout.addItem("Phylogram (Branch lengths)", True)
        self.combo_layout.addItem("Cladogram (Equal spacing)", False)
        self.combo_layout.currentIndexChanged.connect(self._on_layout_changed)
        ctrl_bar.addWidget(self.combo_layout)

        self.chk_bl = QCheckBox("Show Branch Lengths")
        self.chk_bl.setChecked(True)
        self.chk_bl.toggled.connect(self._on_toggle_bl)
        ctrl_bar.addWidget(self.chk_bl)

        self.chk_boot = QCheckBox("Show Bootstrap (%)")
        self.chk_boot.setChecked(True)
        self.chk_boot.toggled.connect(self._on_toggle_boot)
        ctrl_bar.addWidget(self.chk_boot)

        btn_zoom_in = QPushButton("Zoom In (+)")
        btn_zoom_in.setObjectName("secondaryBtn")
        btn_zoom_in.clicked.connect(lambda: self.view.scale(1.2, 1.2))
        ctrl_bar.addWidget(btn_zoom_in)

        btn_zoom_out = QPushButton("Zoom Out (-)")
        btn_zoom_out.setObjectName("secondaryBtn")
        btn_zoom_out.clicked.connect(lambda: self.view.scale(0.8, 0.8))
        ctrl_bar.addWidget(btn_zoom_out)

        btn_fit = QPushButton("Fit to Window")
        btn_fit.setObjectName("secondaryBtn")
        btn_fit.clicked.connect(self._fit_view)
        ctrl_bar.addWidget(btn_fit)

        btn_export_png = QPushButton("Export PNG Image...")
        btn_export_png.clicked.connect(self._on_export_png)
        ctrl_bar.addWidget(btn_export_png)

        btn_export_nwk = QPushButton("Export Newick...")
        btn_export_nwk.setObjectName("secondaryBtn")
        btn_export_nwk.clicked.connect(self._on_export_nwk)
        ctrl_bar.addWidget(btn_export_nwk)

        ctrl_bar.addStretch()
        layout.addLayout(ctrl_bar)

        # Tree Graphics View
        self.view = TreeGraphicsView(self)
        layout.addWidget(self.view)

    def set_tree(self, tree: PhyloNode) -> None:
        self.root_node = tree
        self.render_tree()

    def _on_layout_changed(self) -> None:
        self.is_phylogram = self.combo_layout.currentData()
        self.render_tree()

    def _on_toggle_bl(self, checked: bool) -> None:
        self.show_branch_lengths = checked
        self.render_tree()

    def _on_toggle_boot(self, checked: bool) -> None:
        self.show_bootstrap = checked
        self.render_tree()

    def _fit_view(self) -> None:
        if self.view.scene.items():
            self.view.fitInView(self.view.scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def render_tree(self) -> None:
        self.view.scene.clear()
        if not self.root_node:
            return

        leaves = self.root_node.get_leaves()
        if not leaves:
            return

        # Assign vertical Y coordinates to leaves
        y_step = 40.0
        leaf_y: Dict[PhyloNode, float] = {}
        for idx, leaf in enumerate(leaves):
            leaf_y[leaf] = idx * y_step

        # Calculate horizontal X distances from root
        node_x: Dict[PhyloNode, float] = {}
        max_dist = 0.0

        if self.is_phylogram:
            # Distance from root
            def calc_x_phylo(node: PhyloNode, current_x: float) -> None:
                nonlocal max_dist
                node_x[node] = current_x
                if current_x > max_dist:
                    max_dist = current_x
                for ch in node.children:
                    calc_x_phylo(ch, current_x + (ch.branch_length or 0.001))

            calc_x_phylo(self.root_node, 0.0)
            x_scale = 500.0 / max(0.001, max_dist)
            # Scale X
            for n in node_x:
                node_x[n] = node_x[n] * x_scale + 50.0
        else:
            # Cladogram: depth levels
            def calc_depth(node: PhyloNode, depth: int) -> None:
                node_x[node] = depth
                for ch in node.children:
                    calc_depth(ch, depth + 1)

            calc_depth(self.root_node, 0)
            max_depth = max(node_x.values())
            x_scale = 500.0 / max(1, max_depth)
            for n in node_x:
                node_x[n] = node_x[n] * x_scale + 50.0

        # Calculate internal node Y coordinates (mean of children)
        node_y: Dict[PhyloNode, float] = dict(leaf_y)

        def calc_y_internal(node: PhyloNode) -> float:
            if node in node_y:
                return node_y[node]
            c_y_list = [calc_y_internal(ch) for ch in node.children]
            avg_y = sum(c_y_list) / len(c_y_list)
            node_y[node] = avg_y
            return avg_y

        calc_y_internal(self.root_node)

        # Draw tree branches and labels (Botanical Palette: Forest Green branches, Violet Taxon nodes)
        pen_branch = QPen(QColor("#073B35"), 2.2)
        pen_branch.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen_branch.setJoinStyle(Qt.PenJoinStyle.RoundJoin)

        font_leaf = QFont("Segoe UI", 11, QFont.Weight.Bold)
        font_meta = QFont("Segoe UI", 9)
        brush_leaf_dot = QBrush(QColor("#7854C7"))      # Violet leaf marker (Phylo accent)
        brush_internal_dot = QBrush(QColor("#0E8F72"))  # Emerald internal node marker
        pen_dot = QPen(QColor("#FFFFFF"), 1.5)

        def draw_node(node: PhyloNode) -> None:
            x_parent = node_x[node]
            y_parent = node_y[node]

            # Draw small dot at internal bifurcation node
            if not node.is_leaf and node.parent is not None:
                self.view.scene.addEllipse(x_parent - 3, y_parent - 3, 6, 6, pen_dot, brush_internal_dot)

            for ch in node.children:
                x_ch = node_x[ch]
                y_ch = node_y[ch]

                # Draw horizontal line from parent X to child X
                # and vertical line at parent X connecting children
                self.view.scene.addLine(x_parent, y_parent, x_parent, y_ch, pen_branch)
                self.view.scene.addLine(x_parent, y_ch, x_ch, y_ch, pen_branch)

                # Branch length label
                if self.show_branch_lengths and ch.branch_length:
                    bl_text = f"{ch.branch_length:.4f}"
                    txt_item = self.view.scene.addSimpleText(bl_text, font_meta)
                    txt_item.setBrush(QBrush(QColor("#64748B")))
                    txt_item.setPos((x_parent + x_ch) / 2.0 - 15, y_ch - 14)

                # Bootstrap support label
                if self.show_bootstrap and not ch.is_leaf and ch.bootstrap is not None:
                    boot_str = f"{ch.bootstrap:.0f}%"
                    b_item = self.view.scene.addSimpleText(boot_str, font_meta)
                    b_item.setBrush(QBrush(QColor("#059669")))
                    b_item.setPos(x_ch - 24, y_ch - 16)

                draw_node(ch)

            if node.is_leaf:
                # Leaf taxon marker dot
                self.view.scene.addEllipse(x_parent - 4, y_parent - 4, 8, 8, pen_dot, brush_leaf_dot)
                name_str = f"  {node.name}"
                txt_leaf = self.view.scene.addSimpleText(name_str, font_leaf)
                txt_leaf.setBrush(QBrush(QColor("#0F172A")))
                txt_leaf.setPos(x_parent + 6, y_parent - 8)

        draw_node(self.root_node)
        self._fit_view()

    def _on_export_png(self) -> None:
        if not self.root_node:
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Tree Image", "phylogenetic_tree.png", "PNG Image (*.png)")
        if file_path:
            rect = self.view.scene.itemsBoundingRect().adjusted(-20, -20, 20, 20)
            from PySide6.QtGui import QImage
            image = QImage(int(rect.width()), int(rect.height()), QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.white)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.view.scene.render(painter, QRectF(image.rect()), rect)
            painter.end()
            image.save(file_path)
            QMessageBox.information(self, "Exported", f"Tree image saved to {file_path}")

    def _on_export_nwk(self) -> None:
        if not self.root_node:
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Newick Tree", "tree.nwk", "Newick Tree (*.nwk *.tree)")
        if file_path:
            nwk = self.root_node.to_newick(include_branch_lengths=True, include_bootstrap=True) + ";\n"
            from pathlib import Path
            Path(file_path).write_text(nwk, encoding="utf-8")
            QMessageBox.information(self, "Exported", f"Newick tree saved to {file_path}")
