from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QPainter,QColor,QFont
from PySide6.QtCore import Qt
app=QApplication([]);image=QImage(256,256,QImage.Format_ARGB32);image.fill(Qt.transparent)
p=QPainter(image);p.setRenderHint(QPainter.Antialiasing);p.setBrush(QColor('#14547a'));p.setPen(Qt.NoPen);p.drawRoundedRect(4,4,248,248,36,36)
p.setPen(QColor('white'));p.setFont(QFont('Cambria Math',156));p.drawText(image.rect(),Qt.AlignCenter,'Σ');p.end()
root=Path(__file__).resolve().parents[1]
image.save(str(root/'assets/FormulaStudio.png'))
from PIL import Image
with Image.open(root/'assets/FormulaStudio.png') as icon:icon.save(root/'assets/FormulaStudio.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
