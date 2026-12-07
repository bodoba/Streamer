# *********************************************************************************** #
#                                                                                     #
#  Copyright (c) 2026 by Bodo Bauer <bb@bb-zone.com>                                  #
#                                                                                     #
#  This program is free software: you can redistribute it and/or modify               #
#  it under the terms of the GNU General Public License as published by               #
#  the Free Software Foundation, either version 3 of the License, or                  #
#  (at your option) any later version.                                                #
#                                                                                     #
#  This program is distributed in the hope that it will be useful,                    #
#  but WITHOUT ANY WARRANTY; without even the implied warranty of                     #
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the                      #
#  GNU General Public License for more details.                                       #
#                                                                                     #
#  You should have received a copy of the GNU General Public License                  #
#  along with this program.  If not, see <http://www.gnu.org/licenses/>.              #
# *********************************************************************************** #

"""Application icon, drawn with Qt so no binary asset is required."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

#: Sizes rendered into the multi-resolution application icon.
ICON_SIZES = (16, 32, 64, 128, 256, 512)


def render_icon(size: int) -> QImage:
    """Draw the icon at *size* x *size* pixels."""
    scale = float(size)
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Rounded background plate with a diagonal gradient.
    inset = scale * 0.085
    plate = QRectF(inset, inset, scale - 2 * inset, scale - 2 * inset)
    gradient = QLinearGradient(plate.topLeft(), plate.bottomRight())
    gradient.setColorAt(0.0, QColor("#4f9dff"))
    gradient.setColorAt(1.0, QColor("#12386e"))
    path = QPainterPath()
    path.addRoundedRect(plate, scale * 0.225, scale * 0.225)
    painter.fillPath(path, gradient)

    # Radio waves radiating from a source dot in the lower-left area.
    origin = QPointF(scale * 0.30, scale * 0.70)
    painter.setPen(
        QPen(
            QColor(255, 255, 255),
            scale * 0.055,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
    )
    for radius in (0.16, 0.27, 0.38):
        r = scale * radius
        painter.drawArc(
            QRectF(origin.x() - r, origin.y() - r, 2 * r, 2 * r),
            0,
            90 * 16,
        )

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255))
    painter.drawEllipse(origin, scale * 0.055, scale * 0.055)
    painter.end()
    return image


def app_icon() -> QIcon:
    """Return the multi-resolution application icon."""
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(QPixmap.fromImage(render_icon(size)))
    return icon
