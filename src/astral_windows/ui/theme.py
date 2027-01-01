"""Цвета и стили интерфейса Астрала."""

BG = "#0a0e19"
BG2 = "#101626"
CARD = "#131a2b"
BORDER = "#242f46"
TEXT = "#f3f6ff"
MUTED = "#a0adc7"
ACCENT = "#5283ff"
CYAN = "#8cc9ff"
GREEN = "#60dfbd"
RED = "#ff91a4"
AMBER = "#ffc27e"

QSS = f"""
* {{ font-family: "Segoe UI"; font-size: 14px; color: {TEXT}; }}
QMainWindow, QDialog, QWidget#page {{ background: {BG}; }}
QWidget#rail {{ background: #0e1422; border-right: 1px solid #20293d; }}
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 17px; }}
QFrame#divider {{ background: {BORDER}; border: none; max-height: 1px; min-height: 1px; }}
QLabel {{ background: transparent; border: none; }}
QLabel#brand {{ font-size: 24px; font-weight: 600; }}
QLabel#h1 {{ font-size: 27px; font-weight: 600; }}
QLabel#h2 {{ font-size: 17px; font-weight: 600; }}
QLabel#muted, QLabel#small {{ color: {MUTED}; font-size: 13px; }}
QLabel#statusTitle {{ font-weight: 600; font-size: 34px; color: #ffffff; }}
QLabel#sub {{ color: #c1cfe9; font-size: 15px; }}
QLabel#timer {{ color: #bccef2; font-family: "Consolas"; font-size: 14px; }}
QLabel#pill {{ color: #a7c7ff; background: #213356; border-radius: 10px; padding: 3px 10px; font-size: 12px; }}
QLabel#endpoint {{ font-size: 19px; font-family: "Consolas"; color: #edf3ff; font-weight: 600; }}
QLabel#scope {{ font-size: 13px; color: {MUTED}; }}
QLabel#section {{ color: #8392ae; font-size: 11px; letter-spacing: 1.4px; font-weight: 600; }}
QPushButton, QToolButton {{
    background: #1c263d; border: 1px solid #303d58; border-radius: 10px;
    padding: 9px 15px; color: #dfebff; font-weight: 600;
}}
QPushButton:hover, QToolButton:hover {{ background: #25334e; border-color: #44597d; }}
QPushButton:pressed, QToolButton:pressed {{ background: #171f33; }}
QPushButton:disabled {{ color: #8290ad; background: #161f31; border-color:#263249; }}
QPushButton#primary, QPushButton#connect {{ background: #416ff2; color: white; border-color: #628aff; }}
QPushButton#primary:hover, QPushButton#connect:hover {{ background: #547ffa; }}
QPushButton#primary:pressed, QPushButton#connect:pressed {{ background: #345ed9; }}
QPushButton#connect {{
    background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #588bff,stop:1 #435bea);
    border-radius: 13px; padding: 12px 23px; font-size: 15px;
}}
QPushButton#connect[online="true"] {{ background: #15383f; border-color: #347474; color: #acffeb; }}
QPushButton#connect[online="true"]:hover {{ background: #215057; }}
QPushButton#primary:disabled, QPushButton#connect:disabled {{ background: #223764; color: #acbedc; border-color:#385287; }}
QPushButton#danger {{ color: {RED}; background: transparent; border-color: #553144; }}
QPushButton#danger:hover {{ background: #392132; }}
QPushButton#nav, QPushButton#version {{
    text-align:left; background:transparent; color: {MUTED}; border:1px solid transparent;
    border-radius:11px; padding: 11px 14px; font-size: 15px; font-weight: 400;
}}
QPushButton#nav:hover, QPushButton#version:hover {{ background: #182135; color: {TEXT}; }}
QPushButton#nav:checked {{ background: #1b2c52; color: #b4cfff; border-color: #273f70; font-weight: 600; }}
QPushButton#version {{ font-size: 13px; padding: 7px 13px; }}
QPushButton#mode {{ font-size: 13px; background: transparent; border: none; color: #bdcbe5; padding: 8px; }}
QPushButton#transport {{ min-width: 63px; padding: 7px 12px; font-size: 14px; }}
QPushButton#transport:checked {{ background: #234487; color: #edf4ff; border-color: #537ede; }}
QPushButton#mode:hover {{ background: #192439; }}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
    background: #0d1424; border: 1px solid #2a3751; border-radius: 10px;
    padding: 9px 12px; selection-background-color: #385dd4;
}}
QComboBox {{ padding-right: 25px; }}
QComboBox:disabled, QLineEdit:disabled {{ color: #8c9ab4; background: #101728; }}
QComboBox::drop-down {{ border: none; width: 0px; }}
QComboBox QAbstractItemView {{
    padding: 5px; background: #172035; border: 1px solid #364666; outline: none;
    selection-background-color: #28467d;
}}
QComboBox QAbstractItemView::item {{ min-height: 32px; padding: 2px 6px; }}
QCheckBox {{ spacing: 10px; padding: 4px 0; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 7px; margin: 3px 0; }}
QScrollBar:horizontal {{ background: transparent; height: 7px; }}
QScrollBar::handle {{ background: #33425e; border-radius: 3px; min-height: 30px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QMenu {{ background: #182238; border: 1px solid #344260; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 9px 20px; border-radius: 6px; }}
QMenu::item:selected {{ background: #294378; }}
QToolTip {{ background: #202c44; color: {TEXT}; border: 1px solid #354969; padding: 5px; }}
QMessageBox {{ background: {CARD}; }}
QPushButton:focus, QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus,
QPushButton#nav:focus, QPushButton#version:focus, QPushButton#mode:focus {{ border: 1px solid #729bfd; }}
QPlainTextEdit#log {{ font-family: "Consolas"; padding: 16px; font-size: 13px; color: #cedeef; }}
"""
