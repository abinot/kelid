import sys
import os
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, 
    QTextEdit, QLabel, QDialog, QLineEdit, QFileDialog,
    QHBoxLayout, QMessageBox
)
from PyQt5.QtCore import Qt
from core import RSAOperations, CryptoHandler

class KeyGeneratorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Generate Keys")
        self.setFixedSize(400, 200)
        layout = QVBoxLayout()
        self.save_dir = QLineEdit()
        self.save_dir.setPlaceholderText("Select save directory...")
        btn_choose_dir = QPushButton("Choose Save Directory")
        btn_generate = QPushButton("Generate Keys")
        btn_choose_dir.clicked.connect(self.choose_directory)
        btn_generate.clicked.connect(self.accept)
        layout.addWidget(QLabel("Save Location:"))
        layout.addWidget(self.save_dir)
        layout.addWidget(btn_choose_dir)
        layout.addWidget(btn_generate)
        self.setLayout(layout)
    
    def choose_directory(self):
        directory = QFileDialog.getExistingDirectory(self, "Select Save Directory")
        if directory:
            self.save_dir.setText(directory)

class EncryptDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Encrypt Message")
        self.setFixedSize(500, 300)
        layout = QVBoxLayout()
        self.public_key_input = QTextEdit()
        self.message_input = QTextEdit()
        btn_load_key = QPushButton("Load Public Key File")
        btn_load_key.clicked.connect(self.load_public_key)
        layout.addWidget(QLabel("Friend's Public Key:"))
        layout.addWidget(self.public_key_input)
        layout.addWidget(btn_load_key)
        layout.addWidget(QLabel("Message to Encrypt:"))
        layout.addWidget(self.message_input)
        self.btn_submit = QPushButton("Encrypt")
        self.btn_submit.clicked.connect(self.accept)
        layout.addWidget(self.btn_submit)
        self.setLayout(layout)
    
    def load_public_key(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Public Key", "", "PEM Files (*.pem)")
        if path:
            with open(path, "r") as f:
                self.public_key_input.setPlainText(f.read())

class DecryptDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Decrypt Message")
        self.setFixedSize(500, 300)
        layout = QVBoxLayout()
        self.private_key_input = QTextEdit()
        self.cipher_input = QTextEdit()
        btn_load_key = QPushButton("Load Private Key File")
        btn_load_key.clicked.connect(self.load_private_key)
        layout.addWidget(QLabel("Your Private Key:"))
        layout.addWidget(self.private_key_input)
        layout.addWidget(btn_load_key)
        layout.addWidget(QLabel("Encrypted Message:"))
        layout.addWidget(self.cipher_input)
        self.btn_submit = QPushButton("Decrypt")
        self.btn_submit.clicked.connect(self.accept)
        layout.addWidget(self.btn_submit)
        self.setLayout(layout)
    
    def load_private_key(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Private Key", "", "PEM Files (*.pem)")
        if path:
            with open(path, "r") as f:
                self.private_key_input.setPlainText(f.read())

class RSAChat(QWidget):
    def __init__(self):
        super().__init__()
        self.initUI()
    
    def initUI(self):
        self.setWindowTitle('RSA Secure Chat')
        self.setGeometry(300, 300, 600, 400)
        layout = QVBoxLayout()
        btn_generate = QPushButton('Generate New Keys')
        btn_generate.clicked.connect(self.generate_keys)
        btn_layout = QHBoxLayout()
        self.btn_encrypt = QPushButton('Encrypt Message')
        self.btn_decrypt = QPushButton('Decrypt Message')
        btn_layout.addWidget(self.btn_encrypt)
        btn_layout.addWidget(self.btn_decrypt)
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(btn_generate)
        layout.addLayout(btn_layout)
        layout.addWidget(QLabel("Result:"))
        layout.addWidget(self.output)
        self.btn_encrypt.clicked.connect(self.show_encrypt_dialog)
        self.btn_decrypt.clicked.connect(self.show_decrypt_dialog)
        self.setLayout(layout)
    
    def generate_keys(self):
        dialog = KeyGeneratorDialog(self)
        if dialog.exec_():
            try:
                save_dir = dialog.save_dir.text()
                if not save_dir:
                    raise ValueError("No directory selected")
                
                private_key, public_key = RSAOperations.generate_keys()
                priv_path = os.path.join(save_dir, "private_key.pem")
                RSAOperations.save_key(private_key, priv_path, True)
                pub_path = os.path.join(save_dir, "public_key.pem")
                RSAOperations.save_key(public_key, pub_path, False)
                
                QMessageBox.information(self, "Success", 
                    f"Keys generated and saved to:\n{priv_path}\n{pub_path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Key generation failed: {str(e)}")
    
    def show_encrypt_dialog(self):
        dialog = EncryptDialog(self)
        if dialog.exec_():
            try:
                encrypted = CryptoHandler.full_encrypt(
                    dialog.public_key_input.toPlainText(),
                    dialog.message_input.toPlainText()
                )
                self.output.setPlainText(encrypted)
                QMessageBox.information(self, "Success", "Message encrypted successfully!")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Encryption failed: {str(e)}")
    
    def show_decrypt_dialog(self):
        dialog = DecryptDialog(self)
        if dialog.exec_():
            try:
                decrypted = CryptoHandler.full_decrypt(
                    dialog.private_key_input.toPlainText(),
                    dialog.cipher_input.toPlainText()
                )
                self.output.setPlainText(decrypted)
                QMessageBox.information(self, "Success", "Message decrypted successfully!")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Decryption failed: {str(e)}")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = RSAChat()
    window.show()
    sys.exit(app.exec_())
