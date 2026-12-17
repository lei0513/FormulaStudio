from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout,QComboBox,QLineEdit,QCheckBox,QSpinBox,QPushButton,QHBoxLayout,QLabel,QPlainTextEdit,QKeySequenceEdit
from app.ocr.service import cuda_ready

class SettingsCenter(QWidget):
    saveRequested=Signal();diagnosticsRequested=Signal();dataRequested=Signal();helpRequested=Signal();registerWordRequested=Signal()
    def __init__(self,values,parent=None):
        super().__init__(parent);layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        self.font=QComboBox();self.font.setEditable(True);self.font.addItems(['Cambria Math','Latin Modern Math','STIX Two Math']);self.font.setCurrentText(values['font']);form.addRow('Word / 结构化导出数学字体',self.font)
        form.addRow('默认识别模型',QLabel('Pix2Text-MFR-1.5（内置唯一模型）'))
        self.device=QComboBox();self.device.addItems(['cpu','cuda']);self.device.setCurrentText(values['device']);form.addRow('默认识别设备（离线包默认CPU）',self.device)
        self.device_hint=QLabel();self.device_hint.setWordWrap(True);form.addRow('CUDA 状态',self.device_hint)
        self.device.currentTextChanged.connect(self.refresh_device_hint);self.refresh_device_hint()
        self.auto_multiline=QCheckBox('默认自动分行');self.auto_multiline.setChecked(values['auto_multiline']);form.addRow('图片识别',self.auto_multiline)
        self.hotkey=QKeySequenceEdit(QKeySequence(values['hotkey']));self.hotkey.setMaximumSequenceLength(1)
        self.hotkey.setToolTip('点击后按下新的组合键；需包含 Ctrl/Alt/Shift/Win 之一，按键可为字母、数字或 F1–F24。')
        form.addRow('区域截图快捷键',self.hotkey)
        self.hotkey_force=QCheckBox('被其他程序占用时强制占用（拦截同名快捷键）');self.hotkey_force.setChecked(values['hotkey_force'])
        form.addRow('快捷键冲突处理',self.hotkey_force)
        self.hotkey_status=QLabel('启动时会检测快捷键是否被占用。');self.hotkey_status.setWordWrap(True);form.addRow('快捷键状态',self.hotkey_status)
        self.show_source=QCheckBox('默认展开LaTeX源码');self.show_source.setChecked(values['show_source']);form.addRow('公式编辑',self.show_source)
        self.restore_drafts=QCheckBox('启动时恢复编辑与识别代码草稿');self.restore_drafts.setChecked(values['restore_drafts']);form.addRow('内容恢复',self.restore_drafts)
        self.zoom=QSpinBox();self.zoom.setRange(75,400);self.zoom.setSuffix('%');self.zoom.setValue(values['editor_zoom']);form.addRow('编辑区显示缩放',self.zoom)
        self.model_dir=QLineEdit(values['model_dir']);form.addRow('本地模型根目录',self.model_dir)
        self.office_dir=QLineEdit(values['office_xsl_dir']);self.office_dir.setPlaceholderText('留空自动查找Office；填写包含MML2OMML.XSL的目录');form.addRow('Office转换文件目录',self.office_dir)
        self.status=QLabel('显示字体与Word字体可能不同；缺少Office不影响本地编辑和OCR。');self.status.setWordWrap(True);layout.addWidget(self.status)
        row=QHBoxLayout();layout.addLayout(row)
        for title,signal in [('保存设置',self.saveRequested),('环境诊断',self.diagnosticsRequested),('注册 Word 加载项',self.registerWordRequested),('打开用户数据目录',self.dataRequested),('离线使用说明书',self.helpRequested)]:
            button=QPushButton(title);button.clicked.connect(signal.emit);row.addWidget(button)
        self.diagnostic=QPlainTextEdit();self.diagnostic.setReadOnly(True);self.diagnostic.setPlaceholderText('点击“环境诊断”检查版本、路径、离线资源、模型和Office转换组件。');layout.addWidget(self.diagnostic,1)

    def refresh_device_hint(self):
        ready,detail=cuda_ready()
        if ready:self.device_hint.setText('CUDA 可用：'+detail+'。选择 cuda 后识别将使用 GPU。')
        else:self.device_hint.setText('CUDA 不可用：'+detail+'。选择 cuda 时识别会自动回退 CPU。')
    def set_hotkey_status(self,text,error=False):
        self.hotkey_status.setText(text)
        self.hotkey_status.setStyleSheet('color:#a40000;font-weight:600' if error else 'color:#125b94')
    def values(self):
        return dict(font=self.font.currentText().strip(),device=self.device.currentText(),auto_multiline=self.auto_multiline.isChecked(),show_source=self.show_source.isChecked(),restore_drafts=self.restore_drafts.isChecked(),editor_zoom=self.zoom.value(),model_dir=self.model_dir.text().strip(),office_xsl_dir=self.office_dir.text().strip(),hotkey=self.hotkey.keySequence().toString(),hotkey_force=self.hotkey_force.isChecked())
