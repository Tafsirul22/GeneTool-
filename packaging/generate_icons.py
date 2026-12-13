"""Generates the official GeneTool application icon (DNA double helix intertwined with a leaf).
Produces multi-resolution .ico and high-resolution .png assets for Windows and UI integration.
"""

from __future__ import annotations
import sys
from pathlib import Path
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)


def draw_genetool_icon(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    scale = size / 512.0
    painter.scale(scale, scale)

    # 1. Base Rounded Squircle Background
    bg_rect = QRectF(24, 24, 464, 464)
    radius = 104.0  # Modern iOS/macOS/Windows squircle curve

    # Radial ambient glow
    ambient = QRadialGradient(QPointF(200, 180), 320)
    ambient.setColorAt(0.0, QColor(16, 185, 129, 90))   # #10B981 emerald glow
    ambient.setColorAt(0.7, QColor(15, 118, 110, 40))  # #0F766E
    ambient.setColorAt(1.0, QColor(11, 93, 75, 0))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(ambient))
    painter.drawRoundedRect(bg_rect, radius, radius)

    # Base background gradient
    bg_grad = QLinearGradient(QPointF(30, 30), QPointF(480, 480))
    bg_grad.setColorAt(0.0, QColor("#0D6351"))  # Rich forest green
    bg_grad.setColorAt(0.4, QColor("#0B5D4B"))  # Primary Forest Green
    bg_grad.setColorAt(1.0, QColor("#063329"))  # Deep shadow teal

    painter.setBrush(QBrush(bg_grad))
    border_pen = QPen(QColor(132, 204, 150, 70), 3.0)  # Subtle sage border highlight
    painter.setPen(border_pen)
    painter.drawRoundedRect(bg_rect, radius, radius)

    # Inner subtle rim ring
    inner_ring_pen = QPen(QColor(220, 244, 234, 40), 1.5)
    painter.setPen(inner_ring_pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(QRectF(32, 32, 448, 448), radius - 6, radius - 6)

    # 2. Concentric Ambient Orbit Rings (Decorative Biotechnology Aesthetic)
    orbit_pen = QPen(QColor(16, 185, 129, 45), 2.5)
    painter.setPen(orbit_pen)
    painter.drawArc(QRectF(90, 80, 310, 340), 40 * 16, 170 * 16)
    painter.drawArc(QRectF(110, 100, 270, 300), 220 * 16, 160 * 16)

    # Small bio spores/droplets near right side
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor("#84CC96")))
    painter.drawEllipse(QPointF(390, 215), 14, 14)
    painter.setBrush(QBrush(QColor("#DCF4EA")))
    painter.drawEllipse(QPointF(395, 270), 9, 9)

    # 3. Horizontal DNA Base-Pair Rungs
    # Top Loop Rungs (3 rungs)
    top_rungs = [
        (160, 155, 250, 155, 10),
        (148, 188, 258, 188, 11),
        (158, 222, 245, 222, 10),
    ]
    # Bottom Loop Rungs (4 rungs)
    bot_rungs = [
        (152, 312, 260, 312, 11),
        (142, 345, 272, 345, 12),
        (148, 378, 266, 378, 12),
        (162, 410, 248, 410, 10),
    ]

    rung_grad = QLinearGradient(QPointF(140, 0), QPointF(280, 0))
    rung_grad.setColorAt(0.0, QColor("#DCF4EA"))  # Mint highlight
    rung_grad.setColorAt(0.5, QColor("#10B981"))  # Emerald
    rung_grad.setColorAt(1.0, QColor("#84CC96"))  # Sage

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(rung_grad))

    for x1, y1, x2, y2, h in top_rungs + bot_rungs:
        rw = x2 - x1
        r_rect = QRectF(x1, y1 - h / 2.0, rw, h)
        painter.drawRoundedRect(r_rect, h / 2.0, h / 2.0)

    # 4. Stylized Double Helix Strands (Smooth Figure-8 S-Curves)
    # Strand 1: Left to Center to Right (Bright Mint / Emerald Glow)
    strand1 = QPainterPath()
    strand1.moveTo(215, 110)
    strand1.cubicTo(120, 130, 115, 240, 205, 270)
    strand1.cubicTo(295, 300, 310, 420, 200, 445)
    strand1.cubicTo(140, 455, 105, 430, 95, 410)

    # Strand 2: Right to Center to Left
    strand2 = QPainterPath()
    strand2.moveTo(195, 112)
    strand2.cubicTo(285, 130, 290, 240, 205, 270)
    strand2.cubicTo(120, 300, 105, 420, 215, 445)
    strand2.cubicTo(275, 455, 305, 430, 315, 410)

    # Glow under-path
    glow_pen = QPen(QColor(16, 185, 129, 90), 22.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(glow_pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(strand2)
    painter.drawPath(strand1)

    # Main strand 2 (Back strand)
    s2_grad = QLinearGradient(QPointF(110, 110), QPointF(310, 440))
    s2_grad.setColorAt(0.0, QColor("#6EE7B7"))
    s2_grad.setColorAt(0.5, QColor("#10B981"))
    s2_grad.setColorAt(1.0, QColor("#059669"))
    s2_pen = QPen(QBrush(s2_grad), 14.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(s2_pen)
    painter.drawPath(strand2)

    # Main strand 1 (Front strand)
    s1_grad = QLinearGradient(QPointF(100, 100), QPointF(300, 440))
    s1_grad.setColorAt(0.0, QColor("#F0FDF4"))
    s1_grad.setColorAt(0.3, QColor("#DCF4EA"))
    s1_grad.setColorAt(0.7, QColor("#34D399"))
    s1_grad.setColorAt(1.0, QColor("#10B981"))
    s1_pen = QPen(QBrush(s1_grad), 15.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(s1_pen)
    painter.drawPath(strand1)

    # 5. Integrated Biotechnology Leaf (Flowing from helix waist upward right)
    leaf_path = QPainterPath()
    # Leaf stem base at waist of helix: (240, 275)
    leaf_path.moveTo(235, 280)
    # Right outer curve to leaf tip at (385, 125)
    leaf_path.cubicTo(275, 305, 395, 270, 390, 130)
    # Top curve back to inner base
    leaf_path.cubicTo(325, 140, 245, 190, 235, 280)
    leaf_path.closeSubpath()

    # Leaf fill with lush botanical gradient
    leaf_grad = QLinearGradient(QPointF(240, 280), QPointF(390, 130))
    leaf_grad.setColorAt(0.0, QColor("#0B5D4B"))  # Forest base
    leaf_grad.setColorAt(0.3, QColor("#10B981"))  # Vivid Emerald
    leaf_grad.setColorAt(0.7, QColor("#84CC96"))  # Soft Sage
    leaf_grad.setColorAt(1.0, QColor("#DCF4EA"))  # Mint tip highlight

    painter.setPen(QPen(QColor(220, 244, 234, 180), 2.0))
    painter.setBrush(QBrush(leaf_grad))
    painter.drawPath(leaf_path)

    # Leaf central vein and subtle side veins
    vein_pen = QPen(QColor("#084437"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(vein_pen)
    vein_path = QPainterPath()
    vein_path.moveTo(242, 275)
    vein_path.cubicTo(285, 235, 335, 185, 385, 135)
    painter.drawPath(vein_path)

    side_vein_pen = QPen(QColor("#0B5D4B"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(side_vein_pen)
    painter.drawLine(QPointF(280, 240), QPointF(265, 225))
    painter.drawLine(QPointF(315, 205), QPointF(340, 215))
    painter.drawLine(QPointF(345, 175), QPointF(332, 160))

    painter.end()
    return pixmap


def generate_all_icon_assets(output_dir: Path) -> Tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    app = QGuiApplication.instance() or QGuiApplication(sys.argv)

    # Master high-res 512x512 pixmap
    master_pixmap = draw_genetool_icon(512)
    master_png = output_dir / "icon_512.png"
    master_pixmap.save(str(master_png), "PNG")

    # 256x256 primary icon PNG
    icon_256_pixmap = draw_genetool_icon(256)
    icon_256_png = output_dir / "icon.png"
    icon_256_pixmap.save(str(icon_256_png), "PNG")

    # Multi-resolution PNGs for ICO building
    sizes = [256, 128, 64, 48, 32, 24, 16]
    pil_images = []

    for sz in sizes:
        p = draw_genetool_icon(sz)
        p_path = output_dir / f"icon_{sz}.png"
        p.save(str(p_path), "PNG")
        im = Image.open(p_path)
        pil_images.append(im)

    # Generate multi-resolution Windows ICO
    ico_path = output_dir / "icon.ico"
    pil_images[0].save(
        ico_path,
        format="ICO",
        sizes=[(sz, sz) for sz in sizes],
        append_images=pil_images[1:]
    )

    print(f"GeneTool application icon generated successfully:")
    print(f"  • PNG: {icon_256_png} ({icon_256_png.stat().st_size} bytes)")
    print(f"  • ICO: {ico_path} ({ico_path.stat().st_size} bytes)")
    return icon_256_png, ico_path


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "genetool" / "gui" / "assets"
    generate_all_icon_assets(out)
