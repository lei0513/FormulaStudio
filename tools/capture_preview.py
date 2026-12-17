import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from app.ui.main import MainWindow
root=Path(__file__).resolve().parents[1]
app=QApplication([])
with tempfile.TemporaryDirectory() as d:
 window=MainWindow(Path(d));window.show()
 if '--render-error' in sys.argv:
  window.editor.setPlainText(r'\frac{-b\pm\sqrt{b^2-4ac}}{2a}'+'\n\n'+r'\{\Large lim_{x\to\infty}}'+'\n\nx=3')
 if '--ocr' in sys.argv:
  from PIL import Image
  window.set_image(Image.open(root/'assets/ocr-smoke.png'))
  window.ocr_result.setPlainText('x=2')
 if '--multiline' in sys.argv:
  from PIL import Image
  window.set_image(Image.open(root/'tests/fixtures/three_formulas.png'))
  results=json.loads((root/'docs/多行识别实测.json').read_text(encoding='utf-8'))['pix2text']
  window.show_ocr_result('\n\n'.join(r['latex'] for r in results))
 if '--editor-multiline' in sys.argv:
  results=json.loads((root/'docs/多行识别实测.json').read_text(encoding='utf-8'))['pix2text']
  window.editor.setPlainText('\n\n'.join(r['latex'] for r in results))
 def check():
  def result(value):
   if value:
    if '--sizes' in sys.argv:
     from PySide6.QtCore import QPoint
     menu=window.size_button.menu();menu.popup(window.size_button.mapToGlobal(QPoint(0,window.size_button.height())))
     def capture_sizes():
      menu.grab().save(str(root/'docs/字号菜单.png'));menu.close();window.grab().save(str(root/'docs/界面预览.png'));window.close();app.quit()
     QTimer.singleShot(100,capture_sizes);return
    if '--symbols' in sys.argv:
     from PySide6.QtWidgets import QToolButton
     from PySide6.QtCore import QPoint
     category=sys.argv[sys.argv.index('--symbols')+1]
     from app.symbols import TEMPLATE_GROUPS
     if category in TEMPLATE_GROUPS:window.symbol_panel.setCurrentIndex(1)
     button=next(b for b in window.symbol_panel.findChildren(QToolButton) if b.text().endswith(category))
     menu=button.menu();menu.popup(button.mapToGlobal(QPoint(0,button.height())))
     def capture_menu():
      if not all(b.property('rendered') for b in window.symbol_panel.symbol_buttons[category]):QTimer.singleShot(100,capture_menu);return
      menu.grab().save(str(root/'docs'/('符号面板-'+category+'.png')))
      menu.close();window.grab().save(str(root/'docs/界面预览.png'));window.close();app.quit()
     QTimer.singleShot(100,capture_menu);return
    name='识别页面Word导出.png' if '--ocr' in sys.argv else '界面预览.png'
    if '--multiline' in sys.argv:name='多行公式识别界面.png'
    if '--editor-multiline' in sys.argv:name='多行公式编辑预览.png'
    if '--render-error' in sys.argv:name='预览错误提示.png'
    window.grab().save(str(root/'docs'/name));window.close();app.quit()
   else:QTimer.singleShot(200,check)
  probe="typeof exportSvg==='function' && exportSvg().length>100"
  if '--render-error' in sys.argv:probe="!!document.querySelector('#formula svg') && document.getElementById('error').textContent.includes('右花括号')"
  window.web.page().runJavaScript(probe,result)
 QTimer.singleShot(1000,check);QTimer.singleShot(15000,app.quit);app.exec()
