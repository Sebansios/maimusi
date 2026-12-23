import os,sys
from PyQt5.QtWidgets import QApplication,QTextEdit
from PyQt5.QtCore import Qt
class Editor(QTextEdit):
 def __init__(self):
  super().__init__(); self.setWindowTitle('Maimusi Isolated Qt Test'); self.resize(600,220); self.textChanged.connect(self.write)
 def write(self):
  with open(os.environ['TEST_RESULT'],'w') as f: f.write(self.toPlainText())
 def keyPressEvent(self,event):
  if event.key()==Qt.Key_F12: self.grab().save(os.environ['TEST_SCREEN']); return
  super().keyPressEvent(event)
app=QApplication(sys.argv); editor=Editor(); editor.show(); editor.setFocus(); sys.exit(app.exec_())
