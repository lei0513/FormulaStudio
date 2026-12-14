"""Native dropdown grids with local MathJax formula thumbnails."""
import json
import uuid
from PySide6.QtCore import Qt,Signal,QTimer,QSize,QEvent
from PySide6.QtGui import QIcon,QPixmap,QPainter,QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QTabWidget,QScrollArea,QToolButton,QMenu,QWidgetAction,QLabel,QPushButton
from app.symbols import CATEGORIES,TEMPLATE_GROUPS,EXTRA_GROUPS

HEADINGS=['＋/÷','↑/↓','√x','a/b · d/dt','xᵃ/xₐ','∑/∏','lim/log','sin/cos','α/β','â/ä','∞/∠']
TEMPLATE_HEADINGS={'常用公式':'x+y=z','矩阵':'|a b|','初中':'a²+b²=c²','高中':'limₓ→ₐ','高等数学':'Av=λv'}

class HoverMenuButton(QToolButton):
    def __init__(self,parent=None):
        super().__init__(parent);self.setPopupMode(QToolButton.InstantPopup)
        self.hover_timer=QTimer(self);self.hover_timer.setSingleShot(True);self.hover_timer.setInterval(0)
        self.hover_timer.timeout.connect(self.open_menu)
    def enterEvent(self,event):
        super().enterEvent(event)
        if self.menu() is not None:self.hover_timer.start()
    def leaveEvent(self,event):
        self.hover_timer.stop();super().leaveEvent(event)
    def open_menu(self):
        menu=self.menu()
        if menu is None or menu.isVisible() or not self.isVisible() or not self.isEnabled():return
        popup=QApplication.activePopupWidget()
        if popup is not None and popup is not menu:popup.close()
        self.showMenu()

class SymbolPanel(QTabWidget):
    selected=Signal(str,str)
    def __init__(self,parent=None):
        super().__init__(parent);self.setMaximumHeight(132)
        self.renderer=None;self.symbol_buttons={};self.pending=set();self.category_buttons=[]
        for title,catalog in [('常用输入',CATEGORIES),('公式模板',TEMPLATE_GROUPS)]:
            scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QScrollArea.NoFrame)
            content=QWidget();row=QHBoxLayout(content);row.setContentsMargins(3,3,3,3);row.setSpacing(5)
            for i,(category,groups) in enumerate(catalog.items()):
                groups=list(groups);existing={symbol.latex for group,items in groups for symbol in items}
                for group,items in EXTRA_GROUPS.get(category,[]):
                    items=[symbol for symbol in items if symbol.latex not in existing]
                    if items:groups.append((group,items));existing.update(symbol.latex for symbol in items)
                heading=HEADINGS[i] if title=='常用输入' else TEMPLATE_HEADINGS[category]
                button=HoverMenuButton();button.setText(heading+'\n'+category)
                button.setMinimumSize(87,61)
                button.setStyleSheet('QToolButton{background:white;border:1px solid #d6deeb;border-radius:4px;padding:3px} QToolButton:hover{background:#e7efff;color:#164db5}')
                menu=self.create_menu(category,groups,button);button.setMenu(menu);row.addWidget(button);self.category_buttons.append(button)
            row.addStretch();scroll.setWidget(content);self.addTab(scroll,title)
        QApplication.instance().installEventFilter(self)
    def eventFilter(self,watched,event):
        if event.type()==QEvent.MouseMove:
            point=event.globalPosition().toPoint()
            for button in self.category_buttons:
                if button.isVisible() and button.isEnabled() and button.rect().contains(button.mapFromGlobal(point)):
                    button.hover_timer.start();break
        return super().eventFilter(watched,event)
    def create_menu(self,category,groups,parent):
        menu=QMenu(parent);action=QWidgetAction(menu);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QScrollArea.NoFrame)
        content=QWidget();layout=QVBoxLayout(content);layout.setContentsMargins(9,9,9,9)
        template=category in TEMPLATE_GROUPS
        wide=template or category in ('极限与对数','三角与双曲')
        cols=2 if wide else 4 if category=='根号' else 5 if category=='分数与导数' else 6
        width=140 if wide else 60
        cell_height=46
        if template:
            available=self.screen().availableGeometry().width()
            width=min(520,max(300,(available-70)//2))
            if category=='矩阵':width=180;cell_height=100
            else:cell_height=60
        buttons=[];symbols=[];height=16
        for title,items in groups:
            layout.addWidget(QLabel(title));grid=QGridLayout();grid.setSpacing(4);layout.addLayout(grid)
            for i,symbol in enumerate(items):
                button=QPushButton(symbol.label);button.setFixedSize(width,cell_height);button.setFont(QFont('Cambria Math',20));button.setToolTip(symbol.label+'\n'+symbol.latex)
                button.setProperty('latex',symbol.latex)
                button.setProperty('fallbackLabel',symbol.label)
                button.clicked.connect(lambda checked=False,s=symbol,m=menu:self.choose(m,s))
                grid.addWidget(button,i//cols,i%cols);buttons.append(button);symbols.append(symbol)
            height+=30+((len(items)+cols-1)//cols)*(cell_height+4)
        scroll.setWidget(content);scroll.setFixedSize(cols*(width+4)+22,min(height,620))
        action.setDefaultWidget(scroll);menu.addAction(action)
        self.symbol_buttons[category]=buttons
        menu.aboutToShow.connect(lambda:self.render_icons(category,buttons,symbols))
        return menu
    def choose(self,menu,symbol):
        menu.close();self.selected.emit(symbol.latex,symbol.placeholder)
    def set_renderer(self,view):self.renderer=view
    def render_icons(self,category,buttons,symbols):
        if self.renderer is None or category in self.pending or all(b.property('rendered') for b in buttons):return
        self.pending.add(category);key=uuid.uuid4().hex
        script='if(typeof renderSymbolPalette==="function")renderSymbolPalette('+json.dumps([s.latex for s in symbols])+','+json.dumps(key)+');'
        self.renderer.page().runJavaScript(script)
        self.poll_icons(category,key,buttons,0)
    def poll_icons(self,category,key,buttons,attempt):
        from shiboken6 import isValid
        if not isValid(self) or self.renderer is None or not isValid(self.renderer):return
        def result(value):
            if not isValid(self):return
            if not value:
                if attempt<60:QTimer.singleShot(100,lambda:self.poll_icons(category,key,buttons,attempt+1))
                else:self.pending.discard(category)
                return
            for button,item in zip(buttons,json.loads(value)):
                if not item.get('svg'):continue
                svg=QSvgRenderer(item['svg'].encode('utf-8'))
                if not svg.isValid():continue
                size=svg.defaultSize();size.scale(QSize(button.width()-12,button.height()-12),Qt.KeepAspectRatio)
                pix=QPixmap(size*2);pix.fill(Qt.transparent);painter=QPainter(pix);svg.render(painter);painter.end();pix.setDevicePixelRatio(2)
                button.setIcon(QIcon(pix));button.setIconSize(size);button.setText('');button.setProperty('rendered',True)
            self.pending.discard(category)
            self.renderer.page().runJavaScript('delete window.symbolPaletteJobs['+json.dumps(key)+']')
        self.renderer.page().runJavaScript('JSON.stringify(window.symbolPaletteJobs?.['+json.dumps(key)+'])',result)
