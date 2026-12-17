"""Full-screen region capture overlay shared by the desktop UI and the engine."""
import io
from PIL import Image
from PySide6.QtCore import QByteArray,Qt,QBuffer,QIODevice,QRect,Signal
from PySide6.QtGui import QCursor,QColor,QPainter
from PySide6.QtWidgets import QApplication,QRubberBand,QWidget

class Capture(QWidget):
    captured=Signal(object)
    def __init__(self):
        super().__init__(); self.setWindowFlags(Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|Qt.Tool)
        screen=QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        self.shot=screen.grabWindow(0); self.setGeometry(screen.geometry())
        self.rubber=QRubberBand(QRubberBand.Rectangle,self); self.origin=None
        self.setCursor(Qt.CrossCursor)
    def paintEvent(self,event):
        p=QPainter(self); p.drawPixmap(self.rect(),self.shot); p.fillRect(self.rect(),QColor(0,0,0,70))
    def mousePressEvent(self,event):
        self.origin=event.position().toPoint(); self.rubber.setGeometry(QRect(self.origin,self.origin)); self.rubber.show()
    def mouseMoveEvent(self,event):
        if self.origin is not None: self.rubber.setGeometry(QRect(self.origin,event.position().toPoint()).normalized())
    def mouseReleaseEvent(self,event):
        rect=self.rubber.geometry(); ratio=self.shot.devicePixelRatio()
        if rect.width()>3 and rect.height()>3:
            out=QByteArray(); buf=QBuffer(out); buf.open(QIODevice.WriteOnly)
            self.shot.copy(int(rect.x()*ratio),int(rect.y()*ratio),int(rect.width()*ratio),int(rect.height()*ratio)).save(buf,'PNG')
            self.captured.emit(Image.open(io.BytesIO(bytes(out))).copy())
        self.close()
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape: self.close()
