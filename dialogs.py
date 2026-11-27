from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, 
                             QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, 
                             QHeaderView, QTabWidget, QWidget, QFileDialog, QComboBox, QCompleter)
from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QColor
import pandas as pd
from config import get_xsd_path

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Ustawienia JPK Audytor")
        self.setMinimumWidth(500)
        self.settings = QSettings("MojaFirma", "JPK_Audytor")
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Ścieżka do pliku schematu XSD:"))
        xsd_layout = QHBoxLayout()
        self.xsd_input = QLineEdit()
        self.xsd_input.setText(get_xsd_path(self.settings))
        self.btn_browse_xsd = QPushButton("Przeglądaj...")
        self.btn_browse_xsd.clicked.connect(self.browse_xsd)
        xsd_layout.addWidget(self.xsd_input)
        xsd_layout.addWidget(self.btn_browse_xsd)
        layout.addLayout(xsd_layout)

        layout.addWidget(QLabel("\nPełna nazwa firmy w pliku XML:\n(Zostaw puste, aby zachować oryginalną nazwę z pliku)"))
        self.company_input = QLineEdit()
        self.company_input.setPlaceholderText("np. Jan Kowalski Sp. z o.o.")
        self.company_input.setText(self.settings.value("custom_company_name", ""))
        layout.addWidget(self.company_input)

        layout.addWidget(QLabel("\nNiestandardowy adres e-mail w pliku XML:\n(Zostaw puste, aby zachować oryginalny adres z pliku)"))
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("np. ksiegowosc@mojafirma.pl")
        self.email_input.setText(self.settings.value("custom_email", ""))
        layout.addWidget(self.email_input)

        layout.addWidget(QLabel("\nWymuś Kod Urzędu Skarbowego (Zacznij wpisywać miasto lub kod):\n(Zostaw puste, aby zachować oryginalny kod)"))
        self.urzad_combo = QComboBox()
        self.urzad_combo.setEditable(True)
        
        # --- ZWERYFIKOWANA, POPRAWNA LISTA MAŁOPOLSKICH US ---
        US_LIST = [
            "1227 - Urząd Skarbowy w Zakopanem",
            "1218 - Urząd Skarbowy w Nowym Targu",
            "1271 - Małopolski Urząd Skarbowy w Krakowie",
            "1207 - Pierwszy Urząd Skarbowy w Krakowie",
            "1228 - Drugi Urząd Skarbowy w Krakowie",
            "1208 - Urząd Skarbowy Kraków-Krowodrza",
            "1209 - Urząd Skarbowy Kraków-Nowa Huta",
            "1210 - Urząd Skarbowy Kraków-Podgórze",
            "1211 - Urząd Skarbowy Kraków-Prądnik",
            "1212 - Urząd Skarbowy Kraków-Stare Miasto",
            "1213 - Urząd Skarbowy Kraków-Śródmieście",
            "1202 - Urząd Skarbowy w Bochni",
            "1203 - Urząd Skarbowy w Brzesku",
            "1204 - Urząd Skarbowy w Chrzanowie",
            "1205 - Urząd Skarbowy w Dąbrowie Tarnowskiej",
            "1206 - Urząd Skarbowy w Gorlicach",
            "1214 - Urząd Skarbowy w Limanowej",
            "1215 - Urząd Skarbowy w Miechowie",
            "1216 - Urząd Skarbowy w Myślenicach",
            "1217 - Urząd Skarbowy w Nowym Sączu",
            "1219 - Urząd Skarbowy w Olkuszu",
            "1220 - Urząd Skarbowy w Oświęcimiu",
            "1221 - Urząd Skarbowy w Proszowicach",
            "1222 - Urząd Skarbowy w Suchej Beskidzkiej",
            "1223 - Pierwszy Urząd Skarbowy w Tarnowie",
            "1224 - Drugi Urząd Skarbowy w Tarnowie",
            "1225 - Urząd Skarbowy w Wadowicach",
            "1226 - Urząd Skarbowy w Wieliczce",
            "1471 - Pierwszy Mazowiecki US w Warszawie",
            "0271 - Dolnośląski US we Wrocławiu",
            "2471 - Śląski US w Sosnowcu",
            "3071 - Wielkopolski US w Poznaniu"
        ]
        self.urzad_combo.addItems(US_LIST)
        
        self.urzad_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        completer = self.urzad_combo.completer()
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)

        saved_us = self.settings.value("custom_urzad", "")
        if saved_us:
            idx = self.urzad_combo.findText(saved_us, Qt.MatchFlag.MatchStartsWith)
            if idx >= 0:
                self.urzad_combo.setCurrentIndex(idx)
            else:
                self.urzad_combo.setCurrentText(saved_us)
        else:
            self.urzad_combo.setCurrentIndex(-1)
            self.urzad_combo.setEditText("")
            self.urzad_combo.setPlaceholderText("np. 1227 lub Zakopane")

        layout.addWidget(self.urzad_combo)

        btn_box = QHBoxLayout()
        btn_save = QPushButton("Zapisz ustawienia")
        btn_save.clicked.connect(self.accept)
        btn_box.addStretch()
        btn_box.addWidget(btn_save)
        layout.addLayout(btn_box)

    def browse_xsd(self):
        path, _ = QFileDialog.getOpenFileName(self, "Wybierz plik XSD", "", "Pliki XSD (*.xsd);;Wszystkie pliki (*)")
        if path:
            self.xsd_input.setText(path)

    def accept(self):
        self.settings.setValue("xsd_path", self.xsd_input.text().strip())
        self.settings.setValue("custom_company_name", self.company_input.text().strip())
        self.settings.setValue("custom_email", self.email_input.text().strip())
        
        urzad_text = self.urzad_combo.currentText().strip()
        urzad_kod = urzad_text.split(" ")[0] if urzad_text else ""
        self.settings.setValue("custom_urzad", urzad_kod)
        
        super().accept()


class ValidationErrorsDialog(QDialog):
    def __init__(self, errors, mode="load", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Błędy walidacji XSD")
        self.setMinimumSize(800, 400)
        layout = QVBoxLayout(self)
        
        lbl = QLabel(f"Wykryto błędy struktury XML podczas {'wczytywania' if mode == 'load' else 'zapisu'} pliku:")
        lbl.setStyleSheet("color: red; font-weight: bold;")
        layout.addWidget(lbl)
        
        table = QTableWidget(len(errors), 4)
        table.setHorizontalHeaderLabels(["Linia", "Kolumna", "Kontekst", "Komunikat błędu"])
        table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        
        for r, err in enumerate(errors):
            table.setItem(r, 0, QTableWidgetItem(str(err.get('line', ''))))
            table.setItem(r, 1, QTableWidgetItem(str(err.get('column', ''))))
            table.setItem(r, 2, QTableWidgetItem(str(err.get('context', ''))))
            table.setItem(r, 3, QTableWidgetItem(str(err.get('message', ''))))
            
        layout.addWidget(table)
        btn = QPushButton("Zamknij")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn)


class SemanticErrorsDialog(QDialog):
    def __init__(self, errors, req_rok, req_miesiac, mode="load", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Błędy logiczne w danych JPK")
        self.setMinimumSize(800, 400)
        layout = QVBoxLayout(self)
        
        lbl = QLabel(f"Wykryto niezgodności danych z deklarowanym okresem ({req_rok}-{req_miesiac}) lub błędy formatu (np. NIP):")
        lbl.setStyleSheet("color: darkorange; font-weight: bold;")
        layout.addWidget(lbl)
        
        table = QTableWidget(len(errors), 4)
        table.setHorizontalHeaderLabels(["Typ błędu", "Dokument", "Oczekiwano", "Znaleziono"])
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        
        for r, err in enumerate(errors):
            table.setItem(r, 0, QTableWidgetItem(str(err.get('type', ''))))
            table.setItem(r, 1, QTableWidgetItem(str(err.get('context', ''))))
            table.setItem(r, 2, QTableWidgetItem(str(err.get('expected', ''))))
            table.setItem(r, 3, QTableWidgetItem(str(err.get('found', ''))))
            
        layout.addWidget(table)
        
        btn_box = QHBoxLayout()
        if mode == "save":
            btn_ok = QPushButton("Ignoruj i zapisz mimo to")
            btn_ok.clicked.connect(self.accept)
            btn_cancel = QPushButton("Przerwij zapis")
            btn_cancel.clicked.connect(self.reject)
            btn_box.addWidget(btn_ok)
            btn_box.addWidget(btn_cancel)
        else:
            btn = QPushButton("Rozumiem, zamknij")
            btn.clicked.connect(self.accept)
            btn_box.addWidget(btn)
            
        layout.addLayout(btn_box)


class SummaryDialog(QDialog):
    def __init__(self, res_df, deklaracja_data, rates_sprz, rates_zakup, rates_fp, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Podsumowanie Audytu JPK")
        self.setMinimumSize(900, 600)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        
        tab_ogolne = QWidget()
        lo_ogolne = QVBoxLayout(tab_ogolne)
        if not res_df.empty:
            t1 = QTableWidget(len(res_df), len(res_df.columns))
            t1.setHorizontalHeaderLabels(res_df.columns)
            for r in range(len(res_df)):
                for c in range(len(res_df.columns)):
                    val = res_df.iloc[r, c]
                    if isinstance(val, float):
                        t1.setItem(r, c, QTableWidgetItem(f"{val:.2f}"))
                    else:
                        t1.setItem(r, c, QTableWidgetItem(str(val)))
            t1.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            lo_ogolne.addWidget(t1)
        tabs.addTab(tab_ogolne, "Ogólne Zestawienie")
        
        def create_rates_tab(rates_list, title):
            w = QWidget()
            l = QVBoxLayout(w)
            if rates_list:
                cols = ["Stawka", "Netto (Ewidencja)", "VAT (Ewidencja)"]
                if 'Netto_dekl' in rates_list[0]:
                    cols.extend(["Netto (Deklaracja)", "VAT (Deklaracja)"])
                    
                t = QTableWidget(len(rates_list), len(cols))
                t.setHorizontalHeaderLabels(cols)
                t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
                
                for r, row in enumerate(rates_list):
                    t.setItem(r, 0, QTableWidgetItem(str(row.get('Stawka', ''))))
                    t.setItem(r, 1, QTableWidgetItem(f"{row.get('Netto', 0):.2f}"))
                    t.setItem(r, 2, QTableWidgetItem(f"{row.get('VAT', 0):.2f}"))
                    
                    if 'Netto_dekl' in row:
                        i_nd = QTableWidgetItem(str(row.get('Netto_dekl', 0)))
                        if row.get('Netto_warn'): i_nd.setBackground(QColor("#ffcccc"))
                        t.setItem(r, 3, i_nd)
                        
                        i_vd = QTableWidgetItem(str(row.get('VAT_dekl', 0)))
                        if row.get('VAT_warn'): i_vd.setBackground(QColor("#ffcccc"))
                        t.setItem(r, 4, i_vd)
                l.addWidget(t)
            else:
                l.addWidget(QLabel("Brak danych dla tej sekcji."))
            return w
            
        tabs.addTab(create_rates_tab(rates_sprz, "Sprzedaż"), "Sprzedaż (Kalkulacja)")
        tabs.addTab(create_rates_tab(rates_zakup, "Zakup"), "Zakupy (Kalkulacja)")
        if rates_fp:
            tabs.addTab(create_rates_tab(rates_fp, "FP"), "Sprzedaż FP (Informacyjnie)")
            
        tab_dekl = QWidget()
        lo_dekl = QVBoxLayout(tab_dekl)
        if deklaracja_data:
            td = QTableWidget(len(deklaracja_data), 2)
            td.setHorizontalHeaderLabels(["Pole", "Wartość"])
            td.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            for r, (k, v) in enumerate(deklaracja_data.items()):
                td.setItem(r, 0, QTableWidgetItem(str(k)))
                td.setItem(r, 1, QTableWidgetItem(str(v)))
            lo_dekl.addWidget(td)
        else:
            lo_dekl.addWidget(QLabel("Brak danych sekcji nagłówka/deklaracji."))
        tabs.addTab(tab_dekl, "Dane Deklaracji")
        
        layout.addWidget(tabs)
        btn = QPushButton("Zamknij")
        btn.clicked.connect(self.accept)
        layout.addWidget(btn)