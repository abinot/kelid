# gui.py
import sys
import os
import typing
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton,
    QTextEdit, QLabel, QDialog, QLineEdit, QFileDialog,
    QHBoxLayout, QMessageBox, QComboBox
)
from PyQt5.QtCore import Qt, QMimeData
from PyQt5.QtGui import QClipboard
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
        self.setFixedSize(600, 450)
        layout = QVBoxLayout()

        # Public key
        self.public_key_input = QTextEdit()
        btn_load_key = QPushButton("Load Public Key File")
        btn_load_key.clicked.connect(self.load_public_key)

        # Message
        self.message_input = QTextEdit()
        self.message_input.setPlaceholderText("Type message or load a file...")

        # Encoding choice
        self.encode_combo = QComboBox()
        self.encode_combo.addItems(["base64 (default)", "none (binary)", "base58", "base62", "base85"])
        layout.addWidget(QLabel("Friend's Public Key:"))
        layout.addWidget(self.public_key_input)
        layout.addWidget(btn_load_key)
        layout.addWidget(QLabel("Message to Encrypt:"))
        layout.addWidget(self.message_input)
        layout.addWidget(QLabel("Choose encoding for body:"))
        layout.addWidget(self.encode_combo)

        # Buttons
        btn_box = QHBoxLayout()
        self.btn_submit = QPushButton("Encrypt")
        self.btn_submit.clicked.connect(self.accept)
        btn_box.addWidget(self.btn_submit)

        layout.addLayout(btn_box)
        self.setLayout(layout)

    def load_public_key(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Public Key", "", "PEM Files (*.pem)")
        if path:
            with open(path, "r") as f:
                self.public_key_input.setPlainText(f.read())

    def selected_encoding(self) -> str:
        txt = self.encode_combo.currentText()
        if txt.startswith("base64"):
            return "base64"
        if txt.startswith("none"):
            return "none"
        if txt.startswith("base58"):
            return "base58"
        if txt.startswith("base62"):
            return "base62"
        if txt.startswith("base85"):
            return "base85"
        return "base64"


class DecryptDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Decrypt Message")
        self.setFixedSize(600, 450)
        layout = QVBoxLayout()

        self.private_key_input = QTextEdit()
        self.cipher_input = QTextEdit()
        self.cipher_input.setPlaceholderText("Paste encrypted payload or load file...")

        btn_load_key = QPushButton("Load Private Key File")
        btn_load_key.clicked.connect(self.load_private_key)
        btn_load_file = QPushButton("Load Encrypted File")
        btn_load_file.clicked.connect(self.load_file)
        btn_paste = QPushButton("Paste from Clipboard")
        btn_paste.clicked.connect(self.paste_from_clipboard)

        layout.addWidget(QLabel("Your Private Key:"))
        layout.addWidget(self.private_key_input)
        layout.addWidget(btn_load_key)
        layout.addWidget(QLabel("Encrypted Message (paste or load file):"))
        layout.addWidget(self.cipher_input)
        row = QHBoxLayout()
        row.addWidget(btn_load_file)
        row.addWidget(btn_paste)
        layout.addLayout(row)

        self.btn_submit = QPushButton("Decrypt")
        self.btn_submit.clicked.connect(self.accept)
        layout.addWidget(self.btn_submit)
        self.setLayout(layout)

    def load_private_key(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Private Key", "", "PEM Files (*.pem)")
        if path:
            with open(path, "r") as f:
                self.private_key_input.setPlainText(f.read())

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Encrypted Payload", "", "All Files (*)")
        if not path:
            return
        # try to read binary
        with open(path, "rb") as f:
            content = f.read()
        # if looks like text then decode, else place a placeholder marker and store bytes in temp attribute
        try:
            # try utf-8 decode
            s = content.decode("utf-8")
            self.cipher_input.setPlainText(s)
            self._loaded_binary = None
        except UnicodeDecodeError:
            # store binary in attribute and show base85 preview
            from core import encode_base85
            self._loaded_binary = content
            preview = encode_base85(content)
            self.cipher_input.setPlainText(preview)

    def paste_from_clipboard(self):
        cb: QClipboard = QApplication.clipboard()
        txt = cb.text()
        if txt:
            self.cipher_input.setPlainText(txt)


class RSAChat(QWidget):
    def __init__(self):
        super().__init__()
        self.initUI()

    def initUI(self):
        self.setWindowTitle("RSA Secure Chat")
        self.setGeometry(300, 300, 800, 600)
        layout = QVBoxLayout()
        btn_generate = QPushButton("Generate New Keys")
        btn_generate.clicked.connect(self.generate_keys)

        btn_layout = QHBoxLayout()
        self.btn_encrypt = QPushButton("Encrypt Message")
        self.btn_decrypt = QPushButton("Decrypt Message")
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

                QMessageBox.information(
                    self,
                    "Success",
                    f"Keys generated and saved to:\n{priv_path}\n{pub_path}",
                )
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Key generation failed: {str(e)}")

    def show_encrypt_dialog(self):
        dialog = EncryptDialog(self)
        if dialog.exec_():
            try:
                pub = dialog.public_key_input.toPlainText().strip()
                msg = dialog.message_input.toPlainText()
                encode = dialog.selected_encoding()
                payload = CryptoHandler.full_encrypt(pub, msg, encode=encode)

                # preview text
                preview = CryptoHandler.preview_text(payload)
                self.output.setPlainText(preview)

                # show Copy + Save buttons
                copy_btn = QPushButton("Copy Preview")
                save_btn = QPushButton("Save Payload")
                copy_btn.clicked.connect(lambda: self._copy_to_clipboard(preview))
                save_btn.clicked.connect(lambda: self._save_payload_dialog(payload))
                # put them below output in a small dialog
                dlg = QDialog(self)
                dlg.setWindowTitle("Result Actions")
                v = QVBoxLayout()
                v.addWidget(QLabel("Preview shown. You can copy or save the payload file."))
                v.addWidget(copy_btn)
                v.addWidget(save_btn)
                dlg.setLayout(v)
                dlg.exec_()

                QMessageBox.information(self, "Success", "Message encrypted successfully!")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Encryption failed: {str(e)}")

    def _copy_to_clipboard(self, text: str):
        cb: QClipboard = QApplication.clipboard()
        cb.setText(text)

    def _save_payload_dialog(self, payload: bytes):
        path, _ = QFileDialog.getSaveFileName(self, "Save Encrypted Payload", "payload.bin", "All Files (*)")
        if not path:
            return
        # payload is bytes
        with open(path, "wb") as f:
            f.write(payload)
        QMessageBox.information(self, "Saved", f"Payload saved to: {path}")

    def show_decrypt_dialog(self):
        dialog = DecryptDialog(self)
        if dialog.exec_():
            try:
                priv = dialog.private_key_input.toPlainText().strip()
                # determine whether loaded binary exists on dialog
                payload_input = dialog.cipher_input.toPlainText()
                # if user loaded a binary file, we stored it in attribute _loaded_binary
                raw_payload = getattr(dialog, "_loaded_binary", None)
                if raw_payload is not None:
                    payload = raw_payload  # bytes
                else:
                    # treat as text: user pasted or typed preview (meta + '\n\n' + encoded body)
                    # if they pasted base85 preview of binary, it's still ASCII and will be parsed.
                    payload = payload_input.encode("utf-8")

                decrypted = CryptoHandler.full_decrypt(priv, payload)
                self.output.setPlainText(decrypted)

                # copy button
                copy_btn = QPushButton("Copy Decrypted")
                copy_btn.clicked.connect(lambda: self._copy_to_clipboard(decrypted))
                dlg = QDialog(self)
                dlg.setWindowTitle("Decrypted")
                v = QVBoxLayout()
                v.addWidget(QLabel("Decrypted text shown. You can copy it."))
                v.addWidget(copy_btn)
                dlg.setLayout(v)
                dlg.exec_()

                QMessageBox.information(self, "Success", "Message decrypted successfully!")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Decryption failed: {str(e)}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = RSAChat()
    window.show()
    sys.exit(app.exec_())
