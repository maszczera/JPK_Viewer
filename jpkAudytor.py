import sys
import os
import io
import math
import hashlib
import xml.etree.ElementTree as ET
import pandas as pd
import logging
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLineEdit, QTableView, QPushButton, QFileDialog, QMessageBox, 
                             QLabel, QComboBox, QListWidget, QInputDialog, QDialog, 
                             QCheckBox, QDialogButtonBox, QFrame)
from PyQt6.QtCore import Qt, QTimer, QSettings

from config import resource_path, JPK_DESCRIPTIONS, NETTO_TAGS, VAT_TAGS, MF_ORDER
from models import PandasModel, CustomProxyModel
from dialogs import SettingsDialog, ValidationErrorsDialog, SemanticErrorsDialog, SummaryDialog

try:
    from lxml import etree as lxml_etree
    class LocalXSDResolver(lxml_etree.Resolver):
        def __init__(self, base_dir): self.base_dir = base_dir
        def resolve(self, url, pubid, context):
            if url and url.startswith("http"):
                filename = url.split('/')[-1]
                local_path = os.path.join(self.base_dir, filename)
                if os.path.exists(local_path): return self.resolve_filename(local_path, context)
            return None
except ImportError: lxml_etree = None

logging.basicConfig(filename='jpk_debug.log', level=logging.INFO, format='%(asctime)s - %(message)s')

# --- ZWERYFIKOWANA BAZA URZĘDÓW DO WIZYTÓWKI ---
US_DICT = {
    "1202": "Urząd Skarbowy w Bochni",
    "1203": "Urząd Skarbowy w Brzesku",
    "1204": "Urząd Skarbowy w Chrzanowie",
    "1205": "Urząd Skarbowy w Dąbrowie Tarnowskiej",
    "1206": "Urząd Skarbowy w Gorlicach",
    "1207": "Pierwszy Urząd Skarbowy w Krakowie",
    "1208": "Urząd Skarbowy Kraków-Krowodrza",
    "1209": "Urząd Skarbowy Kraków-Nowa Huta",
    "1210": "Urząd Skarbowy Kraków-Podgórze",
    "1211": "Urząd Skarbowy Kraków-Prądnik",
    "1212": "Urząd Skarbowy Kraków-Stare Miasto",
    "1213": "Urząd Skarbowy Kraków-Śródmieście",
    "1214": "Urząd Skarbowy w Limanowej",
    "1215": "Urząd Skarbowy w Miechowie",
    "1216": "Urząd Skarbowy w Myślenicach",
    "1217": "Urząd Skarbowy w Nowym Sączu",
    "1218": "Urząd Skarbowy w Nowym Targu",
    "1219": "Urząd Skarbowy w Olkuszu",
    "1220": "Urząd Skarbowy w Oświęcimiu",
    "1221": "Urząd Skarbowy w Proszowicach",
    "1222": "Urząd Skarbowy w Suchej Beskidzkiej",
    "1223": "Pierwszy Urząd Skarbowy w Tarnowie",
    "1224": "Drugi Urząd Skarbowy w Tarnowie",
    "1225": "Urząd Skarbowy w Wadowicach",
    "1226": "Urząd Skarbowy w Wieliczce",
    "1227": "Urząd Skarbowy w Zakopanem",
    "1228": "Drugi Urząd Skarbowy w Krakowie",
    "1271": "Małopolski Urząd Skarbowy w Krakowie",
    "1471": "Pierwszy Mazowiecki US w Warszawie",
    "0271": "Dolnośląski US we Wrocławiu",
    "2471": "Śląski US w Sosnowcu",
    "3071": "Wielkopolski US w Poznaniu",
    "106": "⚠️ BŁĘDNY KOD SIGMA (Użyj Ustawień!)"
}

class ExportFilterDialog(QDialog):
    def __init__(self, document_types, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Wybierz typy dokumentów do eksportu")
        self.setModal(True)
        self.setMinimumWidth(450)
        
        layout = QVBoxLayout(self)
        lbl = QLabel("Znaleziono następujące typy dokumentów w tabeli.\nZaznacz te, które chcesz wyeksportować do pliku XML:")
        lbl.setWordWrap(True)
        layout.addWidget(lbl)
        
        self.checkboxes = {}
        for dtype in sorted(document_types):
            display_text = dtype
            if dtype == "": display_text = "[Pusty typ / Domyślnie FAKTURA]"
            elif dtype == "FAKTURA": display_text = "FAKTURA (Zwykłe B2B/B2C)"
            elif dtype == "FP": display_text = "FP (Faktury do paragonu)"
            elif dtype == "RO": display_text = "RO (Raporty fiskalne/kasa)"
            elif dtype == "WEW": display_text = "WEW (Dokumenty wewnętrzne)"
            elif dtype == "DI": display_text = "DI (Dokument inny / np. raport)"
                
            cb = QCheckBox(f"Typ: {display_text}")
            cb.setChecked(dtype.upper() in ['', 'FAKTURA', 'FP'])
            self.checkboxes[dtype] = cb
            layout.addWidget(cb)
            
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        layout.addWidget(line)
        
        self.cb_skip_receipts = QCheckBox("🧹 Pomiń paragony z NIP (Typ FP, NIP wpisany, nazwa zawiera 'BRAK')")
        self.cb_skip_receipts.setChecked(True)
        self.cb_skip_receipts.setStyleSheet("color: #d32f2f; font-weight: bold;")
        layout.addWidget(self.cb_skip_receipts)
            
        btn_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)
        
    def get_selected(self):
        return [dtype for dtype, cb in self.checkboxes.items() if cb.isChecked()]

class JPKApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JPK Audytor (Modularny - Perfekcyjny US V71)")
        self.resize(1400, 900); self.settings = QSettings("MojaFirma", "JPK_Audytor")
        self.original_tree = None; self.ns = ""; self.deklaracja_data = {}; self.loaded_files = set() 
        self.deklarowany_rok = None; self.deklarowany_miesiac = None
        self.nazwa_firmy = ""; self.kod_urzedu = ""
        
        central = QWidget(); self.setCentralWidget(central); layout = QVBoxLayout(central)
        top_container = QWidget(); top_layout = QHBoxLayout(top_container); top_layout.setContentsMargins(0, 0, 0, 5)
        left_panel = QVBoxLayout()
        
        row1 = QHBoxLayout()
        self.btn_open = QPushButton("📂 1. Wczytaj JPK"); self.btn_open.clicked.connect(self.load_file)
        self.btn_append = QPushButton("➕ 2. Dołącz JPK"); self.btn_append.setEnabled(False); self.btn_append.clicked.connect(self.append_file)
        self.btn_sum = QPushButton("📊 3. Audyt i Sumy"); self.btn_sum.setEnabled(False); self.btn_sum.clicked.connect(self.show_summary)
        self.btn_save = QPushButton("💾 4. Eksport XML"); self.btn_save.setEnabled(False); self.btn_save.setStyleSheet("background-color: #d4fcd4; font-weight: bold;"); self.btn_save.clicked.connect(self.confirm_save)
        self.btn_settings = QPushButton("⚙️ Ustawienia"); self.btn_settings.clicked.connect(self.open_settings)
        self.btn_reset = QPushButton("🔄 Reset"); self.btn_reset.clicked.connect(self.reset_app)
        for b in [self.btn_open, self.btn_append, self.btn_sum, self.btn_save, self.btn_settings, self.btn_reset]: b.setMinimumHeight(40); row1.addWidget(b)
        
        row2 = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ Włącz Edycję"); self.btn_edit.setCheckable(True); self.btn_edit.setEnabled(False); self.btn_edit.toggled.connect(self.toggle_edit_mode)
        self.btn_add = QPushButton("➕ Dodaj Wiersz"); self.btn_add.setEnabled(False); self.btn_add.clicked.connect(self.add_row)
        self.btn_del = QPushButton("❌ Usuń Wiersz"); self.btn_del.setEnabled(False); self.btn_del.clicked.connect(self.delete_row)
        
        self.btn_only_errors = QPushButton("⚠️ Pokaż tylko błędy"); self.btn_only_errors.setCheckable(True)
        self.btn_only_errors.setEnabled(False); self.btn_only_errors.toggled.connect(self.apply_filter)
        self.btn_only_errors.setStyleSheet("QPushButton:checked { background-color: #ff4444; color: white; font-weight: bold; }")
        
        row2.addWidget(self.btn_edit); row2.addWidget(self.btn_add); row2.addWidget(self.btn_del); row2.addStretch(); row2.addWidget(self.btn_only_errors)

        row3 = QHBoxLayout()
        self.combo_filter = QComboBox(); self.combo_filter.addItems(["Pokaż Wszystko", "Tylko SPRZEDAŻ", "Tylko ZAKUP", "⚠️ Braki NIP"])
        self.combo_typ = QComboBox(); self.combo_typ.addItem("Wszystkie Typy")
        self.combo_kontrahent = QComboBox(); self.combo_kontrahent.addItem("Wszyscy Kontrahenci")
        self.combo_vat = QComboBox(); self.combo_vat.addItems(["Wszystkie Stawki", "Stawka 23%", "Stawka 8%", "Stawka 5%", "Stawka 0%", "Zwolnione (ZW)"])
        for cb in [self.combo_filter, self.combo_typ, self.combo_kontrahent, self.combo_vat]:
            cb.setEnabled(False); cb.currentTextChanged.connect(self.apply_filter)
        row3.addWidget(QLabel("Dział:")); row3.addWidget(self.combo_filter); row3.addWidget(QLabel("Typ:")); row3.addWidget(self.combo_typ)
        row3.addWidget(QLabel("VAT:")); row3.addWidget(self.combo_vat); row3.addWidget(QLabel("Kontrahent:")); row3.addWidget(self.combo_kontrahent, stretch=1)

        left_panel.addLayout(row1); left_panel.addLayout(row2); left_panel.addLayout(row3)
        right_panel = QVBoxLayout(); right_panel.addWidget(QLabel("<b>Pliki:</b>"))
        self.list_files = QListWidget(); self.list_files.setFixedHeight(110); right_panel.addWidget(self.list_files)
        top_layout.addLayout(left_panel, stretch=7); top_layout.addLayout(right_panel, stretch=3); layout.addWidget(top_container)

        self.info_label = QLabel("Wczytaj główny plik JPK_V7, aby zobaczyć informacje o firmie...")
        self.info_label.setStyleSheet("""
            QLabel {
                background-color: #e3f2fd;
                border: 1px solid #90caf9;
                border-radius: 5px;
                padding: 10px;
                font-size: 14px;
                color: #0d47a1;
            }
        """)
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)

        self.search_bar = QLineEdit(); self.search_bar.setPlaceholderText("🔍 Szukaj..."); layout.addWidget(self.search_bar)
        self.table = QTableView(); self.table.setAlternatingRowColors(True); self.table.setSortingEnabled(True); layout.addWidget(self.table, stretch=1) 
        
        self.proxy = CustomProxyModel(); self.search_timer = QTimer(); self.search_timer.setSingleShot(True)
        self.search_timer.timeout.connect(self.apply_filter); self.search_bar.textChanged.connect(self.search_timer.start)
        self.status = QLabel("Gotowy."); layout.addWidget(self.status); self.init_empty_model()

    def open_settings(self): SettingsDialog(self).exec()

    def toggle_edit_mode(self, checked):
        if hasattr(self, 'model'): self.model.is_editable = checked; self.table.viewport().update()           
        self.btn_add.setEnabled(checked); self.btn_del.setEnabled(checked)

    def reset_app(self):
        self.original_tree = None; self.ns = ""; self.deklaracja_data.clear(); self.loaded_files.clear()
        self.nazwa_firmy = ""; self.kod_urzedu = ""
        self.info_label.setText("Wczytaj główny plik JPK_V7, aby zobaczyć informacje o firmie...")
        self.init_empty_model(); self.btn_only_errors.setChecked(False)
        for w in [self.btn_append, self.btn_sum, self.btn_save, self.btn_only_errors, self.combo_filter, self.combo_typ, self.combo_kontrahent, self.combo_vat]: w.setEnabled(False)

    def init_empty_model(self):
        df = pd.DataFrame(columns=['Lp_JPK', 'Kierunek', 'NrKontrahenta', 'NazwaKontrahenta', 'DowodSprzedazy', 'DataWystawienia', 'TypDokumentu', 'INTERNAL_ERROR_FLAG', 'SEARCH_INDEX'])
        self.model = PandasModel(df, self.deklarowany_rok, self.deklarowany_miesiac)
        self.proxy.setSourceModel(self.model); self.table.setModel(self.proxy)

    def apply_filter(self): 
        self.proxy.set_filters(self.search_bar.text().strip(), self.combo_filter.currentText(), self.combo_typ.currentText(), self.combo_kontrahent.currentText(), self.combo_vat.currentText(), self.btn_only_errors.isChecked())
        self.update_error_button_text()

    def update_error_button_text(self):
        if not hasattr(self, 'model') or self.model._data is None or self.model._data.empty: 
            return
            
        df = self.model._data
        col_err_idx = next((i for i, c in enumerate(df.columns) if c == "INTERNAL_ERROR_FLAG"), -1)
        if col_err_idx == -1: return

        total_errors = df['INTERNAL_ERROR_FLAG'].sum()
        errors_in_view = 0
        
        if self.btn_only_errors.isChecked():
            errors_in_view = self.proxy.rowCount()
        else:
            for r in range(self.proxy.rowCount()):
                source_row = self.proxy.mapToSource(self.proxy.index(r, 0)).row()
                if df.iloc[source_row, col_err_idx]:
                    errors_in_view += 1

        if errors_in_view > 0:
            self.btn_only_errors.setEnabled(True)
            self.btn_only_errors.setText(f"⚠️ Pokaż błędy ({errors_in_view})")
        elif self.btn_only_errors.isChecked():
            self.btn_only_errors.setText("⚠️ Pokaż błędy (0)")
        else:
            if total_errors > 0:
                self.btn_only_errors.setEnabled(True)
                self.btn_only_errors.setText("⚠️ Pokaż tylko błędy")
            else:
                self.btn_only_errors.setEnabled(False)
                self.btn_only_errors.setChecked(False)
                self.btn_only_errors.setText("⚠️ Pokaż tylko błędy")

    def is_valid_nip(self, nip_str, kod_kraju=""):
        nip = str(nip_str).upper().strip().replace('-', '').replace(' ', '')
        if not nip or nip.lower() in ['brak', 'none', 'nan', 'null', '<na>']: 
            return True 
            
        if nip.startswith('PL'): nip = nip[2:]
        kod = str(kod_kraju).upper().strip()
        
        if kod == 'PL' or not kod or nip.isdigit():
            if not nip.isdigit():
                if kod == 'PL': return False
                return True 
            if len(nip) != 10: return False
            
            weights = [6, 5, 7, 2, 3, 4, 5, 6, 7]
            try:
                chk = sum(int(nip[i]) * weights[i] for i in range(9)) % 11
                if chk == 10 or chk != int(nip[9]): return False
                return True
            except:
                return False
        return True

    def run_data_audit(self, *args):
        df = self.model._data
        if df.empty: return
        df['INTERNAL_ERROR_FLAG'] = False
        req_rok = str(self.deklarowany_rok)
        req_msc = str(self.deklarowany_miesiac).zfill(2)

        col_kier = next((c for c in df.columns if "Kierunek" in c), None)
        col_kraj = next((c for c in df.columns if "KodKrajuNadaniaTIN" in c), None)
        col_dowod_sprz = next((c for c in df.columns if "DowodSprzedazy" in c), None)
        col_dowod_zak = next((c for c in df.columns if "DowodZakupu" in c), None)
        nip_cols = [c for c in df.columns if "NrKontrahenta" in c or "NrDostawcy" in c]

        for idx, row in df.iterrows():
            is_bad = False
            
            for col in df.columns:
                if "K_" in col and isinstance(row[col], str) and row[col].strip() != "":
                    is_bad = True; break
            
            if not is_bad and col_kier and row[col_kier] == 'SPRZEDAŻ':
                for c_date in [c for c in df.columns if "DataWystawienia" in c or "DataSprzedazy" in c]:
                    d_val = str(row.get(c_date, ''))
                    if d_val and "-" in d_val:
                        p = d_val.split('-')
                        if len(p) >= 2 and (p[0] != req_rok or p[1] != req_msc):
                            is_bad = True; break
            
            if not is_bad and col_kier and row[col_kier] == 'ZAKUP':
                for c_date in [c for c in df.columns if "DataZakupu" in c or "DataWplywu" in c or "DataWystawienia" in c]:
                    d_val = str(row.get(c_date, ''))
                    if d_val and "-" in d_val:
                        p = d_val.split('-')
                        if len(p) >= 1 and p[0].isdigit() and abs(int(p[0]) - int(req_rok)) > 1:
                            is_bad = True; break
                            
            if not is_bad:
                kraj_val = str(row.get(col_kraj, '')) if col_kraj else ""
                for nc in nip_cols:
                    nip_val = row.get(nc, '')
                    if not self.is_valid_nip(nip_val, kraj_val):
                        is_bad = True
                        break
                        
            if not is_bad and col_kier:
                if row[col_kier] == 'SPRZEDAŻ' and col_dowod_sprz:
                    if str(row.get(col_dowod_sprz, '')).strip() == "":
                        is_bad = True
                elif row[col_kier] == 'ZAKUP' and col_dowod_zak:
                    if str(row.get(col_dowod_zak, '')).strip() == "":
                        is_bad = True
            
            df.at[idx, 'INTERNAL_ERROR_FLAG'] = is_bad
            
        self.proxy.invalidateFilter() 
        self.update_error_button_text()

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Wybierz XML", "", "XML (*.xml)")
        if not path: return
        
        xsd_path = resource_path(self.settings.value("xsd_path", "schema_v7m.xsd"))
        if lxml_etree and os.path.exists(xsd_path):
            try:
                parser = lxml_etree.XMLParser(); parser.resolvers.add(LocalXSDResolver(os.path.dirname(xsd_path)))
                xmlschema = lxml_etree.XMLSchema(lxml_etree.parse(xsd_path, parser=parser))
                if not xmlschema.validate(lxml_etree.parse(path)):
                    errs = [{'line': e.line, 'column': e.column, 'message': e.message, 'context': "Wczytywanie..."} for e in xmlschema.error_log]
                    ValidationErrorsDialog(errs, mode="load", parent=self).exec()
            except Exception as e: logging.error(f"XSD Load Error: {e}")

        try:
            self.original_tree = ET.parse(path); root = self.original_tree.getroot()
            self.ns = root.tag.split('}')[0].strip('{'); ET.register_namespace('', self.ns); ns_url = f"{{{self.ns}}}"
            
            nag = root.find(f'.//{ns_url}Naglowek')
            if nag is not None:
                r_el = nag.find(f'.//{ns_url}Rok'); m_el = nag.find(f'.//{ns_url}Miesiac')
                k_el = nag.find(f'.//{ns_url}KodUrzedu')
                self.deklarowany_rok = r_el.text if r_el is not None else ""
                self.deklarowany_miesiac = m_el.text if m_el is not None else ""
                self.kod_urzedu = k_el.text if k_el is not None else ""
            
            podmiot = root.find(f'.//{ns_url}Podmiot1')
            self.nazwa_firmy = "Brak nazwy podmiotu"
            if podmiot is not None:
                p_nazwa = podmiot.find(f'.//{ns_url}PelnaNazwa')
                if p_nazwa is not None and p_nazwa.text:
                    self.nazwa_firmy = p_nazwa.text
                else:
                    imie = podmiot.find(f'.//{ns_url}ImiePierwsze')
                    nazw = podmiot.find(f'.//{ns_url}Nazwisko')
                    if imie is not None and nazw is not None:
                        self.nazwa_firmy = f"{imie.text} {nazw.text}"
            
            us_name = US_DICT.get(self.kod_urzedu, "Nieznany Urząd Skarbowy")
            msc = str(self.deklarowany_miesiac).zfill(2)
            wizytowka_tekst = f"🏢 <b>Firma:</b> {self.nazwa_firmy}   |   📅 <b>Okres:</b> {self.deklarowany_rok}-{msc}   |   🏛️ <b>Urząd Skarbowy:</b> {self.kod_urzedu} ({us_name})"
            self.info_label.setText(wizytowka_tekst)

            ps = root.find(f'.//{ns_url}PozycjeSzczegolowe')
            if ps is not None:
                for el in ps: self.deklaracja_data[el.tag.split('}')[-1]] = el.text
            
            rows = self.parse_xml_to_dict_list(root, ns_url)
            df = pd.DataFrame(rows) if rows else pd.DataFrame(columns=['Lp_JPK', 'Kierunek', 'NrKontrahenta', 'NazwaKontrahenta', 'DowodSprzedazy', 'DataWystawienia', 'TypDokumentu'])
            
            semantic_errors = []
            if self.deklarowany_rok and self.deklarowany_miesiac and not df.empty:
                req_rok = str(self.deklarowany_rok).strip()
                req_miesiac = str(self.deklarowany_miesiac).strip().zfill(2)
                col_kraj = next((c for c in df.columns if "KodKrajuNadaniaTIN" in c), None)
                
                df_sprzedaz = df[df['Kierunek'] == 'SPRZEDAŻ']
                for _, row in df_sprzedaz.iterrows():
                    f_nr = str(row.get('DowodSprzedazy', '?'))
                    f_kontr = str(row.get('NazwaKontrahenta', '?'))
                    
                    for c_date in ['DataWystawienia', 'DataSprzedazy']:
                        d_val = str(row.get(c_date, ''))
                        if d_val and "-" in d_val:
                            p = d_val.split('-')
                            if len(p) >= 2 and (p[0] != req_rok or p[1] != req_miesiac):
                                semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': f"{req_rok}-{req_miesiac}", 'found': f"{c_date}: {d_val}", 'type': "Zła data (Sprzedaż)"})
                    
                    nip = str(row.get('NrKontrahenta', ''))
                    kraj = str(row.get(col_kraj, '')) if col_kraj else ""
                    if not self.is_valid_nip(nip, kraj):
                        semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': "Prawidłowy NIP (10 cyfr)", 'found': f"NIP: {nip}", 'type': "Zły format NIP"})
                
                df_zakup = df[df['Kierunek'] == 'ZAKUP']
                for _, row in df_zakup.iterrows():
                    f_nr = str(row.get('DowodZakupu', '?'))
                    f_kontr = str(row.get('NazwaDostawcy', '?'))
                    
                    for c_date in ['DataZakupu', 'DataWplywu', 'DataWystawienia']:
                        d_val = str(row.get(c_date, ''))
                        if d_val and "-" in d_val:
                            p = d_val.split('-')
                            if len(p) >= 1 and p[0].isdigit() and abs(int(p[0]) - int(req_rok)) > 1:
                                semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': f"Rok ~{req_rok}", 'found': f"{c_date}: {d_val}", 'type': "Gruba literówka roku (Zakup)"})

                    nip = str(row.get('NrDostawcy', ''))
                    kraj = str(row.get(col_kraj, '')) if col_kraj else ""
                    if not self.is_valid_nip(nip, kraj):
                        semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': "Prawidłowy NIP (10 cyfr)", 'found': f"NIP: {nip}", 'type': "Zły format NIP"})

                if semantic_errors:
                    SemanticErrorsDialog(semantic_errors, req_rok, req_miesiac, mode="load", parent=self).exec()

            def safe_num(x):
                if pd.isna(x) or str(x).strip() == "": return 0.0
                try: return float(str(x).replace(',', '.'))
                except: return str(x).strip()
                
            for col in df.columns:
                if col.startswith('K_') or "Lp" in col: df[col] = df[col].apply(safe_num)
                else: df[col] = df[col].fillna("") 

            df['INTERNAL_ERROR_FLAG'] = False
            df['SEARCH_INDEX'] = df.astype(str).agg(' '.join, axis=1)

            base_cols = ['Lp_JPK', 'Kierunek', 'NrKontrahenta', 'NrDostawcy', 'NazwaKontrahenta', 'NazwaDostawcy', 'DowodSprzedazy', 'DowodZakupu', 'DataWystawienia', 'DataZakupu', 'TypDokumentu']
            existing_base = [c for c in base_cols if c in df.columns]
            k_cols = sorted([c for c in df.columns if c.startswith('K_')], key=lambda x: int(x.split('_')[1]) if '_' in x and x.split('_')[1].isdigit() else 999)
            other_cols = [c for c in df.columns if c not in existing_base and c not in k_cols and c not in ['INTERNAL_ERROR_FLAG', 'SEARCH_INDEX']]
            
            df = df[existing_base + other_cols + k_cols + ['INTERNAL_ERROR_FLAG', 'SEARCH_INDEX']]
            new_hdrs = {col: f"{col} ({JPK_DESCRIPTIONS[col]})" if col in JPK_DESCRIPTIONS else col for col in df.columns}
            
            self.model = PandasModel(df.rename(columns=new_hdrs), self.deklarowany_rok, self.deklarowany_miesiac)
            self.model.dataChanged.connect(self.run_data_audit)

            self.proxy.setSourceModel(self.model); self.table.setModel(self.proxy)
            
            idx_search = next((i for i, c in enumerate(self.model._data.columns) if c == "SEARCH_INDEX"), -1)
            idx_err = next((i for i, c in enumerate(self.model._data.columns) if c == "INTERNAL_ERROR_FLAG"), -1)
            if idx_search >= 0: self.table.setColumnHidden(idx_search, True)
            if idx_err >= 0: self.table.setColumnHidden(idx_err, True)
            
            self.table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter); self.table.resizeColumnsToContents()
            
            self.run_data_audit()
            self.refresh_filters()
            self.list_files.clear(); self.list_files.addItem(f"⭐ {os.path.basename(path)}")
            self.loaded_files = {self.file_hash(path)}
            for w in [self.btn_save, self.btn_sum, self.combo_filter, self.combo_typ, self.combo_kontrahent, self.combo_vat, self.btn_append, self.btn_edit]: w.setEnabled(True)
            self.status.setText(f"Główny plik załadowany. Baza: {len(df)} rekordów.")
        except Exception as e: QMessageBox.critical(self, "Błąd", str(e))

    def parse_xml_to_dict_list(self, root, ns_url, start_lp_sprz=1, start_lp_zak=1):
        rows = []; lp_sprz, lp_zak = start_lp_sprz, start_lp_zak
        for s in ['SprzedazWiersz', 'ZakupWiersz']:
            for w in root.findall(f'.//{ns_url}{s}'):
                d = {"Kierunek": "SPRZEDAŻ" if "Sprzedaz" in s else "ZAKUP"}
                for child in w: 
                    tag = child.tag.split('}')[-1]; val = child.text if child.text else ""
                    d[tag] = val
                    
                if "Sprzedaz" in s:
                    if d.get('TypDokumentu'): pass 
                    elif str(d.get('RO', '')).strip() == '1': d['TypDokumentu'] = 'RO'
                    elif str(d.get('WEW', '')).strip() == '1': d['TypDokumentu'] = 'WEW'
                    elif str(d.get('FP', '')).strip() == '1': d['TypDokumentu'] = 'FP'
                    elif str(d.get('DI', '')).strip() == '1': d['TypDokumentu'] = 'DI'
                    else: d['TypDokumentu'] = 'FAKTURA'
                else:
                    if not d.get('TypDokumentu'):
                        d['TypDokumentu'] = d.get('DokumentZakupu', 'FAKTURA')

                d.pop('LpSprzedazy', d.pop('LpZakupu', d.pop('LpWiersza', None)))
                d['Lp_JPK'] = lp_sprz if "Sprzedaz" in s else lp_zak
                if "Sprzedaz" in s: lp_sprz += 1 
                else: lp_zak += 1
                rows.append(d)
        return rows

    def refresh_filters(self):
        df = self.model._data
        self.combo_typ.blockSignals(True); self.combo_kontrahent.blockSignals(True)
        self.combo_typ.clear(); self.combo_typ.addItem("Wszystkie Typy")
        
        typ_col = next((c for c in df.columns if "TypDokumentu" in c), None)
        if typ_col: self.combo_typ.addItems(sorted([str(x) for x in df[typ_col].unique() if str(x).strip()]))
        
        self.combo_kontrahent.clear(); self.combo_kontrahent.addItem("Wszyscy Kontrahenci")
        kon_cols = [c for c in df.columns if "Nazwa" in c]
        if kon_cols:
            k_set = set()
            for c in kon_cols: k_set.update([str(x).strip() for x in df[c].unique() if str(x).strip()])
            self.combo_kontrahent.addItems(sorted(list(k_set)))
        self.combo_typ.blockSignals(False); self.combo_kontrahent.blockSignals(False)

    def append_file(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Dołącz XML (Ctrl/Shift - wiele plików)", "", "XML (*.xml)")
        if not paths: return
        
        added = 0; problems = []
        for path in paths:
            name = os.path.basename(path)
            try:
                f_hash = self.file_hash(path)
                if f_hash in self.loaded_files:
                    problems.append(f"{name}: ten plik jest już wczytany (identyczna zawartość)")
                    continue
                result = self.append_single_file(path)
                if result is None:
                    problems.append(f"{name}: brak zgodnych wierszy (lub to nie jest plik JPK)")
                    continue
                rows_added, rows_skipped = result
                if rows_skipped: problems.append(f"{name}: pominięto wierszy: {rows_skipped} (wykryto duplikaty)")
                if rows_added:
                    self.list_files.addItem(f"➕ {name}")
                    self.loaded_files.add(f_hash)
                    added += 1
            except Exception as e:
                logging.error(f"Błąd append_file ({name}): {str(e)}")
                problems.append(f"{name}: {str(e)}")
        
        if added:
            self.run_data_audit(); self.refresh_filters()
            self.status.setText(f"Dołączono plików: {added}. Razem: {len(self.model._data)} wierszy.")
        if problems:
            QMessageBox.warning(self, "Dołączanie plików", f"Dołączono plików: {added} z {len(paths)}.\n\nUwagi:\n" + "\n".join(problems))

    def file_hash(self, path):
        with open(path, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()

    def document_key(self, row):
        # Każdy sklep ma własną numerację, więc sam numer i NIP nie wystarczą - porównujemy cały dokument
        def norm(val):
            val = "".join(str(val).upper().split())
            return '' if val in ['NAN', 'NONE', 'BRAK', 'NULL', '<NA>'] else val
        
        is_sprz = row.get('Kierunek') == 'SPRZEDAŻ'
        dowod = norm(row.get('DowodSprzedazy' if is_sprz else 'DowodZakupu', ''))
        if not dowod: return None
        nip = norm(row.get('NrKontrahenta' if is_sprz else 'NrDostawcy', '')).replace('-', '')
        if nip.startswith('PL'): nip = nip[2:]
        nazwa = norm(row.get('NazwaKontrahenta' if is_sprz else 'NazwaDostawcy', ''))
        data = norm(row.get('DataWystawienia' if is_sprz else 'DataZakupu', ''))
        
        kwoty = []
        for col, val in row.items():
            if not col.startswith('K_'): continue
            try: val = round(float(str(val).replace(',', '.')), 2)
            except ValueError: val = norm(val)
            if val not in [0, '']: kwoty.append((col.split(' ')[0], val))
        return (row.get('Kierunek'), dowod, nip, nazwa, data, tuple(sorted(kwoty, key=lambda k: k[0])))

    def ask_duplicates(self, name, dups):
        lines = [f"{d['Kierunek']}: {d.get('DowodSprzedazy') or d.get('DowodZakupu')} ({d.get('NazwaKontrahenta') or d.get('NazwaDostawcy') or '?'})" for d in dups[:15]]
        if len(dups) > 15: lines.append(f"... i {len(dups) - 15} więcej")
        
        msg = QMessageBox(self); msg.setWindowTitle("⚠️ Wykryto duplikaty"); msg.setIcon(QMessageBox.Icon.Warning)
        msg.setText(f"Plik {name} zawiera dokumenty już obecne w tabeli: {len(dups)}.\nZgadza się numer, NIP, nazwa, data i kwoty:\n\n" + "\n".join(lines))
        b_dups = msg.addButton("Pomiń duplikaty", QMessageBox.ButtonRole.YesRole)
        b_all = msg.addButton("Dołącz wszystko", QMessageBox.ButtonRole.NoRole)
        b_file = msg.addButton("Pomiń cały plik", QMessageBox.ButtonRole.RejectRole)
        msg.setDefaultButton(b_dups); msg.setEscapeButton(b_file); msg.exec()
        
        if msg.clickedButton() == b_all: return 'all'
        return 'dups' if msg.clickedButton() == b_dups else 'file'

    def append_single_file(self, path):
        root = ET.parse(path).getroot()
        new_ns = root.tag.split('}')[0].strip('{')
        new_ns_url = f"{{{new_ns}}}"
        
        df_curr = self.model._data
        
        c_kier = next((c for c in df_curr.columns if "Kierunek" in c), None)
        c_lp = next((c for c in df_curr.columns if "Lp_JPK" in c), None)
        max_sprz, max_zakp = 0, 0
        
        if c_kier and c_lp:
            ms = pd.to_numeric(df_curr[df_curr[c_kier] == 'SPRZEDAŻ'][c_lp], errors='coerce').max()
            mz = pd.to_numeric(df_curr[df_curr[c_kier] == 'ZAKUP'][c_lp], errors='coerce').max()
            max_sprz = ms if pd.notna(ms) else 0
            max_zakp = mz if pd.notna(mz) else 0
        
        new_rows = self.parse_xml_to_dict_list(root, new_ns_url, int(max_sprz + 1), int(max_zakp + 1))
        if not new_rows:
            return None
        
        known = {self.document_key(r) for r in df_curr.to_dict('records')}
        known.discard(None)
        dups = [r for r in new_rows if self.document_key(r) in known]
        rows_skipped = 0
        if dups:
            choice = self.ask_duplicates(os.path.basename(path), dups)
            if choice == 'file': return 0, len(new_rows)
            if choice == 'dups':
                rows_skipped = len(dups)
                new_rows = [r for r in new_rows if self.document_key(r) not in known]
                if not new_rows: return 0, rows_skipped
                next_lp = {'SPRZEDAŻ': int(max_sprz + 1), 'ZAKUP': int(max_zakp + 1)}
                for r in new_rows:
                    r['Lp_JPK'] = next_lp[r['Kierunek']]; next_lp[r['Kierunek']] += 1
            
        new_df = pd.DataFrame(new_rows)
        
        def safe_num(x):
            if pd.isna(x) or str(x).strip() == "": return 0.0
            try: return float(str(x).replace(',', '.'))
            except: return str(x).strip()
            
        for col in new_df.columns:
            if col.startswith('K_') or "Lp" in col: new_df[col] = new_df[col].apply(safe_num)
            else: new_df[col] = new_df[col].fillna("") 
        
        new_df = new_df.rename(columns={c: f"{c} ({JPK_DESCRIPTIONS[c]})" if c in JPK_DESCRIPTIONS else c for c in new_df.columns})
        
        # Dodaj kolumny z nowego pliku do istniejącego DataFrame (np. NrKSeF może brakować w pierwszym pliku)
        for col in list(new_df.columns):
            if col not in df_curr.columns:
                df_curr[col] = 0.0 if ("K_" in col or "Lp" in col) else ""
        # Dodaj kolumny z istniejącego DataFrame do nowego
        for col in df_curr.columns:
            if col not in new_df.columns:
                new_df[col] = False if col == "INTERNAL_ERROR_FLAG" else (0.0 if "K_" in col else "")
        
        new_df = new_df[df_curr.columns]
        
        s_idx_name = next((c for c in new_df.columns if c == "SEARCH_INDEX"), None)
        if s_idx_name:
            new_df[s_idx_name] = new_df.drop(columns=['INTERNAL_ERROR_FLAG', 'SEARCH_INDEX'], errors='ignore').astype(str).agg(' '.join, axis=1)

        self.model.layoutAboutToBeChanged.emit()
        self.model._data = pd.concat([df_curr, new_df], ignore_index=True)
        self.model.layoutChanged.emit()
        return len(new_df), rows_skipped

    def add_row(self):
        item, ok = QInputDialog.getItem(self, "Nowy wiersz", "Sekcja:", ["SPRZEDAŻ", "ZAKUP"], 0, False)
        if ok: self.model.add_new_row(item); self.run_data_audit()

    def delete_row(self):
        idx = self.table.currentIndex()
        if idx.isValid(): self.model.delete_row_native(self.proxy.mapToSource(idx).row()); self.run_data_audit()

    def get_col_sum(self, dataf, tag):
        cols = [c for c in dataf.columns if c.split(' ')[0] == tag]
        return pd.to_numeric(dataf[cols[0]], errors='coerce').fillna(0).sum() if cols else 0.0

    def show_summary(self):
        vis_indices = [self.proxy.mapToSource(self.proxy.index(r, 0)).row() for r in range(self.proxy.rowCount())]
        df = self.model._data.iloc[vis_indices].copy()
        
        col_typ = next((c for c in df.columns if "TypDokumentu" in c), None)
        col_kier = next((c for c in df.columns if "Kierunek" in c), None)
        col_nip_sprz = [c for c in df.columns if "NrKontrahenta" in c]
        
        if col_nip_sprz and col_kier and col_typ:
            mask_sprz = df[col_kier].astype(str).str.strip().str.upper() == 'SPRZEDAŻ'
            mask_faktura = df[col_typ].astype(str).str.strip().str.upper() == 'FAKTURA'
            mask_no_nip = df[col_nip_sprz[0]].astype(str).str.strip().str.lower().isin(['', 'nan', 'none', 'brak', 'null', '<na>'])
            df.loc[mask_sprz & mask_faktura & mask_no_nip, col_typ] = 'FP'
        
        def get_total(group, tags): 
            total = 0.0
            for c in group.columns:
                if c.split(' ')[0] in tags:
                    total += pd.to_numeric(group[c], errors='coerce').fillna(0).sum()
            return total
            
        def get_dekl_val(key):
            if key in self.deklaracja_data and self.deklaracja_data[key]:
                try: return int(float(self.deklaracja_data[key].replace(',', '.')))
                except: pass
            return None

        res = []
        for (kier, typ), group in df.groupby([col_kier, col_typ]):
            res.append({'Kierunek': kier, 'TypDokumentu': str(typ), 'Ilość': len(group), 'Netto': get_total(group, NETTO_TAGS), 'VAT': get_total(group, VAT_TAGS)})

        df_zakp = df[df[col_kier] == 'ZAKUP']; rates_zakup = []
        PURCH_MAPPING = [("Nabycie środków trwałych", "K_40", "K_41"), ("Nabycie pozostałe", "K_42", "K_43")]
        for rate_name, n_idx, v_idx in PURCH_MAPPING:
            n_sum = self.get_col_sum(df_zakp, n_idx); v_sum = self.get_col_sum(df_zakp, v_idx)
            n_dekl = get_dekl_val(n_idx.replace("K_", "P_")); v_dekl = get_dekl_val(v_idx.replace("K_", "P_"))
            if n_sum != 0.0 or v_sum != 0.0 or (n_dekl is not None and n_dekl != 0) or (v_dekl is not None and v_dekl != 0):
                rates_zakup.append({'Stawka': rate_name, 'Netto': n_sum, 'VAT': v_sum, 'Netto_dekl': n_dekl if n_dekl is not None else 0, 'VAT_dekl': v_dekl if v_dekl is not None else 0, 'Netto_warn': n_dekl is not None and int(math.floor(n_sum + 0.5)) != n_dekl, 'VAT_warn': v_dekl is not None and int(math.floor(v_sum + 0.5)) != v_dekl})

        df_sprz = df[df[col_kier] == 'SPRZEDAŻ']; df_sprz_main = df_sprz[~df_sprz[col_typ].isin(['FP', 'DI'])]
        rates_sprz = []
        SALES_MAPPING = [
            ("Krajowa 22/23%", "K_19", "K_20"), ("Krajowa 7/8%", "K_17", "K_18"), ("Krajowa 5%", "K_15", "K_16"), ("Krajowa 0%", "K_13", None), ("Krajowa Zwolniona", "K_10", None), ("Eksport Towarów", "K_22", None), ("WDT", "K_21", None), ("WNT", "K_23", "K_24"), ("Dostawa poza teryt. kraju", "K_11", None), ("Świadczenie usług poza teryt.", "K_12", None), ("Usługi transportowe (art. 100)", "K_14", None), ("Import usług (art. 28b)", "K_29", "K_30"), ("Import usług (bez art. 28b)", "K_27", "K_28"), ("Import towarów (art. 33a)", "K_25", "K_26"), ("Odwrotne obciążenie (sprzedawca)", "K_31", "K_32"), ("Odwrotne obciążenie (nabywca)", "K_34", "K_35"), ("Podatek od spisu z natury", None, "K_33"), ("VAT od wewn. nabycia paliw", None, "K_36"),
        ]
        for rate_name, n_idx, v_idx in SALES_MAPPING:
            n_sum = self.get_col_sum(df_sprz_main, n_idx) if n_idx else 0.0
            v_sum = self.get_col_sum(df_sprz_main, v_idx) if v_idx else 0.0
            n_dekl = get_dekl_val(n_idx.replace("K_", "P_")) if n_idx else None
            v_dekl = get_dekl_val(v_idx.replace("K_", "P_")) if v_idx else None
            if n_sum != 0.0 or v_sum != 0.0 or (n_dekl is not None and n_dekl != 0) or (v_dekl is not None and v_dekl != 0):
                rates_sprz.append({'Stawka': rate_name, 'Netto': n_sum, 'VAT': v_sum, 'Netto_dekl': n_dekl if n_dekl is not None else 0, 'VAT_dekl': v_dekl if v_dekl is not None else 0, 'Netto_warn': n_dekl is not None and int(math.floor(n_sum + 0.5)) != n_dekl, 'VAT_warn': v_dekl is not None and int(math.floor(v_sum + 0.5)) != v_dekl})
                
        df_fp = df_sprz[df_sprz[col_typ] == 'FP']
        rates_fp = []
        if not df_fp.empty:
            for rate_name, n_idx, v_idx in SALES_MAPPING:
                n_sum = self.get_col_sum(df_fp, n_idx) if n_idx else 0.0
                v_sum = self.get_col_sum(df_fp, v_idx) if v_idx else 0.0
                if n_sum != 0.0 or v_sum != 0.0:
                    rates_fp.append({'Stawka': rate_name, 'Netto': n_sum, 'VAT': v_sum})

        SummaryDialog(pd.DataFrame(res), self.deklaracja_data, rates_sprz, rates_zakup, rates_fp, self).exec()

    def confirm_save(self):
        df = self.model._data.copy()
        col_typ = next((c for c in df.columns if "TypDokumentu" in c), None)
        col_kier = next((c for c in df.columns if "Kierunek" in c), None)
        col_nip_sprz = [c for c in df.columns if "NrKontrahenta" in c]
        col_kontr_sprz = next((c for c in df.columns if "NazwaKontrahenta" in c), None)
        
        # Faktura bez NIP jest oznaczana jako FP przed wyborem typów, żeby podlegała temu samemu filtrowi
        no_nip_idx = pd.Index([])
        if col_nip_sprz and col_kier and col_typ:
            mask_sprz = df[col_kier].astype(str).str.strip().str.upper() == 'SPRZEDAŻ'
            mask_faktura = df[col_typ].astype(str).str.strip().str.upper().isin(['FAKTURA', ''])
            mask_no_nip = df[col_nip_sprz[0]].astype(str).str.strip().str.lower().isin(['', 'nan', 'none', 'brak', 'null', '<na>'])
            no_nip_idx = df.index[mask_sprz & mask_faktura & mask_no_nip]
            df.loc[no_nip_idx, col_typ] = 'FP'
        
        counts_all = df[col_typ].fillna("").astype(str).str.strip().value_counts() if col_typ else None
        receipts_dropped = 0
        
        if col_typ:
            unique_types = df[col_typ].fillna("").astype(str).str.strip().unique().tolist()
            unique_types = [t for t in unique_types if t.lower() not in ['nan', '<na>']]
            
            dlg = ExportFilterDialog(unique_types, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                selected_types = dlg.get_selected()
                skip_receipts = dlg.cb_skip_receipts.isChecked()
                
                df = df[df[col_typ].fillna("").astype(str).str.strip().isin(selected_types)]
                
                if skip_receipts and col_kontr_sprz and col_nip_sprz:
                    mask_fp = df[col_typ].fillna("").astype(str).str.strip().str.upper() == 'FP'
                    mask_nip = ~df[col_nip_sprz[0]].fillna("").astype(str).str.strip().isin(['', 'nan', 'none', 'brak', 'null', '<na>'])
                    mask_brak = df[col_kontr_sprz].fillna("").astype(str).str.upper().str.contains('BRAK')
                    
                    mask_to_drop = mask_fp & mask_nip & mask_brak
                    receipts_dropped = int(mask_to_drop.sum())
                    df = df[~mask_to_drop]
            else:
                return 
                
        if df.empty:
            QMessageBox.warning(self, "Brak dokumentów", "Nie wybrano żadnych typów dokumentów lub wszystkie zostały odfiltrowane. Eksport przerwany.")
            return

        if self.deklarowany_rok and self.deklarowany_miesiac and not df.empty:
            req_rok = str(self.deklarowany_rok).strip()
            req_miesiac = str(self.deklarowany_miesiac).strip().zfill(2)
            semantic_errors = []
            
            col_dowod_sprz = next((c for c in df.columns if "DowodSprzedazy" in c), 'DowodSprzedazy')
            col_kontr_zak = next((c for c in df.columns if "NazwaDostawcy" in c), 'NazwaDostawcy')
            col_dowod_zak = next((c for c in df.columns if "DowodZakupu" in c), 'DowodZakupu')
            
            col_dwyst = next((c for c in df.columns if "DataWystawienia" in c), None)
            col_dsprz = next((c for c in df.columns if "DataSprzedazy" in c), None)
            col_dzak = next((c for c in df.columns if "DataZakupu" in c), None)
            col_dwpl = next((c for c in df.columns if "DataWplywu" in c), None)
            col_kraj = next((c for c in df.columns if "KodKrajuNadaniaTIN" in c), None)

            df_sprzedaz = df[df[col_kier] == 'SPRZEDAŻ']
            for _, row in df_sprzedaz.iterrows():
                f_nr = str(row.get(col_dowod_sprz, '?'))
                f_kontr = str(row.get(col_kontr_sprz, '?')) if col_kontr_sprz else "?"
                
                if col_dwyst:
                    d_wyst = str(row.get(col_dwyst, ''))
                    if d_wyst and d_wyst not in ['nan', 'None', '']:
                        parts = d_wyst.split('-')
                        if len(parts) >= 2 and (parts[0] != req_rok or parts[1] != req_miesiac):
                            semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': f"{req_rok}-{req_miesiac}", 'found': f"Wystawiono: {d_wyst}", 'type': "Zła data (Sprzedaż)"})
                            
                if col_dsprz:
                    d_sprz = str(row.get(col_dsprz, ''))
                    if d_sprz and d_sprz not in ['nan', 'None', '']:
                        parts = d_sprz.split('-')
                        if len(parts) >= 2 and (parts[0] != req_rok or parts[1] != req_miesiac):
                            semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': f"{req_rok}-{req_miesiac}", 'found': f"Sprzedano: {d_sprz}", 'type': "Zła data (Sprzedaż)"})

                nip = str(row.get('NrKontrahenta', ''))
                kraj = str(row.get(col_kraj, '')) if col_kraj else ""
                if not self.is_valid_nip(nip, kraj):
                    semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': "Prawidłowy NIP (10 cyfr)", 'found': f"NIP: {nip}", 'type': "Zły format NIP"})

            df_zakup = df[df[col_kier] == 'ZAKUP']
            for _, row in df_zakup.iterrows():
                f_nr = str(row.get(col_dowod_zak, '?'))
                f_kontr = str(row.get(col_kontr_zak, '?'))

                for c_date in [col_dzak, col_dwpl, col_dwyst]:
                    if c_date:
                        d_val = str(row.get(c_date, ''))
                        if d_val and d_val not in ['nan', 'None', '']:
                            parts = d_val.split('-')
                            if len(parts) >= 1 and parts[0].isdigit():
                                try:
                                    if abs(int(parts[0]) - int(req_rok)) > 1:
                                        semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': f"Rok ~{req_rok}", 'found': f"{c_date}: {d_val}", 'type': "Gruba literówka roku (Zakup)"})
                                except ValueError:
                                    pass

                nip = str(row.get('NrDostawcy', ''))
                kraj = str(row.get(col_kraj, '')) if col_kraj else ""
                if not self.is_valid_nip(nip, kraj):
                    semantic_errors.append({'context': f"{f_nr} ({f_kontr})", 'expected': "Prawidłowy NIP (10 cyfr)", 'found': f"NIP: {nip}", 'type': "Zły format NIP"})

            if semantic_errors:
                dlg = SemanticErrorsDialog(semantic_errors, req_rok, req_miesiac, mode="save", parent=self)
                if dlg.exec() != QDialog.DialogCode.Accepted: return 

        is_special = df[col_typ].astype(str).str.strip().str.upper().isin(['FP', 'RO', 'WEW', 'DI'])
        df_for_nip_check = df[~is_special]
        nip_cols = [c for c in df_for_nip_check.columns if "NrKontrahenta" in c or "NrDostawcy" in c]
        
        if nip_cols:
            empty_nips_mask = pd.Series([True] * len(df_for_nip_check), index=df_for_nip_check.index)
            for col in nip_cols: empty_nips_mask &= df_for_nip_check[col].astype(str).str.strip().str.lower().isin(["", "none", "nan", "brak", "null", "<na>"])
            empty_nips = df_for_nip_check[empty_nips_mask]
            
            if not empty_nips.empty:
                msg = QMessageBox(self); msg.setWindowTitle("⚠️ Uwaga - Wykryto braki w NIP!")
                msg.setText(f"Znaleziono {len(empty_nips)} standardowych faktur B2B bez NIP-u.\n\nCzy chcesz kontynuować zapis mimo błędów?")
                msg.setIcon(QMessageBox.Icon.Warning); t = msg.addButton("Tak, kontynuuj", QMessageBox.ButtonRole.YesRole); n = msg.addButton("Przerwij zapis", QMessageBox.ButtonRole.NoRole)
                msg.setDefaultButton(n); msg.exec()
                if msg.clickedButton() == n: return

        report = []
        if col_typ:
            counts_out = df[col_typ].fillna("").astype(str).str.strip().value_counts()
            report.append(f"Wyeksportowano wierszy: {len(df)} (" + ", ".join(f"{t or 'pusty typ'}: {n}" for t, n in counts_out.items()) + ")")
            for t, n in counts_all.items():
                dropped = n - int(counts_out.get(t, 0))
                if t == 'FP': dropped -= receipts_dropped
                if dropped > 0: report.append(f"Pominięto typ {t or 'pusty'}: {dropped}")
            if receipts_dropped: report.append(f"Pominięto paragony z NIP: {receipts_dropped}")
            no_nip_kept = int(no_nip_idx.isin(df.index).sum())
            if no_nip_kept: report.append(f"Faktury bez NIP wyeksportowane jako FP: {no_nip_kept}")
            elif len(no_nip_idx): report.append(f"W tym pominięte faktury bez NIP: {len(no_nip_idx)}")

        self.save_xml(df, "\n".join(report))

    def save_xml(self, df, report=""):
        path, _ = QFileDialog.getSaveFileName(self, "Zapisz", "JPK_SCALONY.xml", "XML (*.xml)")
        if not path: return
        try:
            root = self.original_tree.getroot(); ns_url = f"{{{self.ns}}}"
            
            col_typ = next((c for c in df.columns if "TypDokumentu" in c), None)
            col_kier = next((c for c in df.columns if "Kierunek" in c), None)
            
            is_fp = df[col_typ].astype(str).str.strip().str.upper() == 'FP' if col_typ else pd.Series(False, index=df.index)
            df_for_sums = df[~is_fp] 
            
            pozycje = root.find(f'.//{ns_url}PozycjeSzczegolowe')
            if pozycje is not None:
                k_sums = {}
                for col in df_for_sums.columns:
                    raw_k = col.split(' ')[0]
                    if raw_k.startswith("K_"): k_sums[raw_k] = self.get_col_sum(df_for_sums, raw_k)
                for child in pozycje:
                    tag_name = child.tag.split('}')[-1]
                    if tag_name.startswith("P_") and tag_name[2:].isdigit():
                        k_equivalent = f"K_{tag_name[2:]}"
                        if k_equivalent in k_sums: child.text = str(int(math.floor(k_sums[k_equivalent] + 0.5)))

            ewidencja = root.find(f'.//{ns_url}Ewidencja')
            if ewidencja is None: ewidencja = ET.SubElement(root, f"{ns_url}Ewidencja")
            else:
                for child in list(ewidencja): ewidencja.remove(child)

            def build(data, tag, parent):
                PAIRS = [("K_15", "K_16"), ("K_17", "K_18"), ("K_19", "K_20"), 
                         ("K_23", "K_24"), ("K_25", "K_26"), ("K_27", "K_28"), 
                         ("K_29", "K_30"), ("K_31", "K_32"), ("K_40", "K_41"), ("K_42", "K_43")]
                
                # Słownik normalizacji wielkości liter: 'nrksef' -> 'NrKSeF' itp.
                # Obsługuje pliki źródłowe z tagami w innej wielkości liter
                TAG_NORMALIZE = {t.lower(): t for t in MF_ORDER}

                for _, row in data.iterrows():
                    el = ET.SubElement(parent, f"{ns_url}{tag}"); row_dict = {}
                    
                    for col in data.columns:
                        if col == col_kier or "SEARCH_INDEX" in col or "INTERNAL_ERROR" in col: continue
                        raw_tag = col.split(' ')[0]; val = row[col]
                        if raw_tag == 'Lp_JPK': raw_tag = 'LpSprzedazy' if tag == 'SprzedazWiersz' else 'LpZakupu'
                        
                        # Normalizacja wielkości liter tagu do standardu schematu
                        raw_tag = TAG_NORMALIZE.get(raw_tag.lower(), raw_tag)
                        
                        # TypDokumentu: zachowaj strukturę źródłową
                        # Jeśli źródło miało flagę (DI=1/FP=1/RO=1/WEW=1) - flaga idzie do XML, TypDokumentu pomijamy
                        # Jeśli źródło miało <TypDokumentu>FP</TypDokumentu> bez flagi - piszemy TypDokumentu
                        if raw_tag == 'TypDokumentu':
                            if tag == 'SprzedazWiersz':
                                typ_val = str(val).strip().upper()
                                if typ_val == 'FAKTURA':
                                    continue  # Domyślny typ - brak elementu
                                # Sprawdź czy źródło miało odpowiednią flagę (np. DI=1, FP=1)
                                flag_cols = [c for c in data.columns if c.split(' ')[0].upper() == typ_val]
                                if flag_cols:
                                    flag_val = str(row[flag_cols[0]]).strip()
                                    if flag_val in ['1', '1.0']:
                                        continue  # Źródło miało flagę - piszemy flagę, nie TypDokumentu
                                # Źródło miało TypDokumentu bezpośrednio - zachowaj go
                            else:  # ZakupWiersz
                                continue  # Dla zakupu używamy DokumentZakupu
                        if tag == 'SprzedazWiersz' and raw_tag == 'DokumentZakupu': continue

                        if val == "": continue 
                        row_dict[raw_tag] = val

                    for net, vat in PAIRS:
                        has_net = net in row_dict and str(row_dict[net]) not in ["", "0.0", "0", "0.00", "nan"]
                        has_vat = vat in row_dict and str(row_dict[vat]) not in ["", "0.0", "0", "0.00", "nan"]
                        if not has_net and not has_vat:
                            row_dict.pop(net, None); row_dict.pop(vat, None)
                        else:
                            if net not in row_dict or str(row_dict[net]) in ["", "nan"]: row_dict[net] = 0.0
                            if vat not in row_dict or str(row_dict[vat]) in ["", "nan"]: row_dict[vat] = 0.0

                    for k in list(row_dict.keys()):
                        if k.startswith("K_"):
                            is_paired = any(k in pair for pair in PAIRS)
                            if not is_paired and str(row_dict[k]) in ["", "0.0", "0", "0.00", "nan"]:
                                row_dict.pop(k, None)

                    for ordered_tag in MF_ORDER:
                        if ordered_tag in row_dict:
                            val = row_dict.pop(ordered_tag)
                            sub = ET.SubElement(el, f"{ns_url}{ordered_tag}")
                            if "Lp" in ordered_tag:
                                try: sub.text = str(int(float(val)))
                                except: sub.text = str(val)
                            elif isinstance(val, float) or ordered_tag.startswith("K_"): 
                                try: sub.text = f"{float(val):.2f}"
                                except: sub.text = str(val)
                            else: sub.text = str(val)
                            
                    for remaining_tag, val in row_dict.items():
                        sub = ET.SubElement(el, f"{ns_url}{remaining_tag}")
                        if "Lp" in remaining_tag:
                            try: sub.text = str(int(float(val)))
                            except: sub.text = str(val)
                        elif isinstance(val, float) or remaining_tag.startswith("K_"): 
                            try: sub.text = f"{float(val):.2f}"
                            except: sub.text = str(val)
                        else: sub.text = str(val)

            sprz = df[df[col_kier].astype(str).str.contains("SPRZEDAŻ")]
            zakp = df[df[col_kier].astype(str).str.contains("ZAKUP")]
            sprz_for_ctrl = df_for_sums[df_for_sums[col_kier].astype(str).str.contains("SPRZEDAŻ")]
            zakp_for_ctrl = df_for_sums[df_for_sums[col_kier].astype(str).str.contains("ZAKUP")]

            build(sprz, "SprzedazWiersz", ewidencja)
            
            c_sprz = ET.SubElement(ewidencja, f"{ns_url}SprzedazCtrl")
            ET.SubElement(c_sprz, f"{ns_url}LiczbaWierszySprzedazy").text = str(len(sprz))
            v_cols_s = [c for c in sprz_for_ctrl.columns if c.split(' ')[0] in VAT_TAGS]
            ET.SubElement(c_sprz, f"{ns_url}PodatekNalezny").text = f"{sprz_for_ctrl[v_cols_s].sum().sum():.2f}"
            
            build(zakp, "ZakupWiersz", ewidencja)
            
            c_zakp = ET.SubElement(ewidencja, f"{ns_url}ZakupCtrl")
            ET.SubElement(c_zakp, f"{ns_url}LiczbaWierszyZakupow").text = str(len(zakp))
            v_cols_z = [c for c in zakp_for_ctrl.columns if c.split(' ')[0] in ['K_41','K_43','K_45']]
            ET.SubElement(c_zakp, f"{ns_url}PodatekNaliczony").text = f"{zakp_for_ctrl[v_cols_z].sum().sum():.2f}"

            custom_urzad = self.settings.value("custom_urzad", "").strip()
            if custom_urzad:
                urzad_node = root.find(f'.//{ns_url}KodUrzedu')
                if urzad_node is not None:
                    urzad_node.text = custom_urzad

            custom_company = self.settings.value("custom_company_name", "").strip()
            custom_email = self.settings.value("custom_email", "").strip()

            if custom_company:
                nazwa_node = root.find(f'.//{ns_url}PelnaNazwa')
                if nazwa_node is not None:
                    nazwa_node.text = custom_company
                else:
                    osoba_niefiz = root.find(f'.//{ns_url}OsobaNiefizyczna')
                    osoba_fiz = root.find(f'.//{ns_url}OsobaFizyczna')
                    
                    if osoba_niefiz is not None:
                        new_nazwa = ET.Element(f"{ns_url}PelnaNazwa")
                        new_nazwa.text = custom_company
                        nip_node = osoba_niefiz.find(f'.//{ns_url}NIP')
                        if nip_node is not None:
                            nip_index = list(osoba_niefiz).index(nip_node)
                            osoba_niefiz.insert(nip_index + 1, new_nazwa)
                        else:
                            osoba_niefiz.append(new_nazwa)
                    elif osoba_fiz is not None:
                        imie_node = osoba_fiz.find(f'.//{ns_url}ImiePierwsze')
                        nazwisko_node = osoba_fiz.find(f'.//{ns_url}Nazwisko')
                        
                        parts = custom_company.split(' ', 1)
                        new_imie_txt = parts[0] if len(parts) > 1 else "-"
                        new_nazwisko_txt = parts[1] if len(parts) > 1 else custom_company
                        
                        if imie_node is not None: imie_node.text = new_imie_txt
                        if nazwisko_node is not None: nazwisko_node.text = new_nazwisko_txt

            if custom_email:
                email_node = root.find(f'.//{ns_url}Email')
                if email_node is not None:
                    email_node.text = custom_email
                else:
                    for osoba_type in ['OsobaNiefizyczna', 'OsobaFizyczna']:
                        target = root.find(f'.//{ns_url}{osoba_type}')
                        if target is not None:
                            tel_node = target.find(f'.//{ns_url}Telefon')
                            new_email = ET.Element(f"{ns_url}Email")
                            new_email.text = custom_email
                            if tel_node is not None:
                                tel_index = list(target).index(tel_node)
                                target.insert(tel_index, new_email)
                            else:
                                target.append(new_email)
                            break

            out_buffer = io.BytesIO()
            self.original_tree.write(out_buffer, encoding='UTF-8', xml_declaration=True)
            out_buffer.seek(0)
            
            raw_xsd_path = self.settings.value("xsd_path", "schema_v7m.xsd")
            xsd_path = resource_path(raw_xsd_path)
            
            if lxml_etree and os.path.exists(xsd_path):
                try:
                    parser = lxml_etree.XMLParser()
                    parser.resolvers.add(LocalXSDResolver(os.path.dirname(xsd_path)))
                    
                    xmlschema_doc = lxml_etree.parse(xsd_path, parser=parser)
                    xmlschema = lxml_etree.XMLSchema(xmlschema_doc)
                    xml_doc = lxml_etree.parse(out_buffer)
                    if not xmlschema.validate(xml_doc):
                        errors = []
                        for error in xmlschema.error_log:
                            target_elem = None; closest_line = -1
                            for elem in xml_doc.iter():
                                sl = getattr(elem, 'sourceline', -1)
                                if sl is not None and closest_line < sl <= error.line:
                                    closest_line = sl; target_elem = elem
                                    if sl == error.line: break
                            kontekst = "Nieznany obszar"
                            if target_elem is not None:
                                curr = target_elem
                                while curr is not None:
                                    tag = curr.tag.split('}')[-1] if '}' in curr.tag else curr.tag
                                    if tag in ['SprzedazWiersz', 'ZakupWiersz']:
                                        dowod = "?"; kontr = "?"
                                        for ch in curr:
                                            ctag = ch.tag.split('}')[-1] if '}' in ch.tag else ch.tag
                                            if ctag in ['DowodSprzedazy', 'DowodZakupu']: dowod = ch.text or "?"
                                            elif ctag in ['NazwaKontrahenta', 'NazwaDostawcy']: kontr = ch.text or "?"
                                        kontekst = f"Faktura: {dowod} ({kontr})"
                                        break
                                    elif tag in ['Naglowek', 'Deklaracja', 'SprzedazCtrl', 'ZakupCtrl']:
                                        kontekst = f"Sekcja główna: {tag}"; break
                                    curr = curr.getparent()
                            errors.append({'line': error.line, 'column': error.column, 'message': error.message, 'context': kontekst})
                        dlg = ValidationErrorsDialog(errors, mode="save", parent=self)
                        if dlg.exec() != QDialog.DialogCode.Accepted: return 
                except Exception as e: logging.error(f"Błąd walidatora XSD przy zapisie: {e}")

            with open(path, 'wb') as f: f.write(out_buffer.getvalue())
            QMessageBox.information(self, "Sukces scalania", "Eksport zakończony sukcesem!\nStruktura zoptymalizowana i poprawnie przeliczona." + (f"\n\n{report}" if report else ""))
            self.model.modified_indices.clear(); self.table.viewport().update()
        except Exception as e: QMessageBox.critical(self, "Błąd", str(e))

if __name__ == "__main__":
    # macOS 27 + Qt 6.10: natywne okna dialogowe (NSAlert po NSSavePanel) wywalają aplikację
    # z SIGTRAP ("trace trap") przy komunikacie po zapisie. Używamy dialogów rysowanych przez Qt.
    if sys.platform == "darwin":
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    app = QApplication(sys.argv); app.setStyle("Fusion"); window = JPKApp(); window.show(); sys.exit(app.exec())