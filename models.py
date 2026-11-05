import pandas as pd
from PyQt6.QtCore import QAbstractTableModel, Qt, QSortFilterProxyModel, QModelIndex
from PyQt6.QtGui import QColor

class CustomProxyModel(QSortFilterProxyModel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.filter_text = ""
        self.filter_kierunek = "Pokaż Wszystko"
        self.filter_typ = "Wszystkie Typy"
        self.filter_kontrahent = "Wszyscy Kontrahenci"
        self.filter_vat = "Wszystkie Stawki"
        self.filter_errors_only = False

    def set_filters(self, text, kierunek, typ, kontrahent, vat, errors_only):
        self.filter_text = text.lower()
        self.filter_kierunek = kierunek
        self.filter_typ = typ
        self.filter_kontrahent = kontrahent
        self.filter_vat = vat
        self.filter_errors_only = errors_only
        self.invalidateFilter()
    
    def filterAcceptsRow(self, source_row, source_parent):
        m = self.sourceModel()
        df = m._data
        
        # 1. Filtr błędów krytycznych
        if self.filter_errors_only:
            col_err_idx = next((i for i, c in enumerate(df.columns) if c == "INTERNAL_ERROR_FLAG"), -1)
            if col_err_idx >= 0:
                if not bool(df.iloc[source_row, col_err_idx]): return False

        # 2. Filtr Kierunek i Braki NIP
        if self.filter_kierunek != "Pokaż Wszystko":
            if self.filter_kierunek == "⚠️ Braki NIP":
                col_typ_idx = next((i for i, c in enumerate(df.columns) if "TypDokumentu" in c), -1)
                if col_typ_idx >= 0:
                    typ_val = str(df.iloc[source_row, col_typ_idx]).strip().upper()
                    if typ_val in ['FP', 'RO', 'WEW']: 
                        return False 
                
                nip_cols_idx = [i for i, c in enumerate(df.columns) if "NrKontrahenta" in c or "NrDostawcy" in c]
                has_valid_nip = False
                for i in nip_cols_idx:
                    val = str(df.iloc[source_row, i]).strip().lower()
                    if val not in ["", "nan", "none", "brak", "null", "<na>"]:
                        has_valid_nip = True
                        break
                        
                if has_valid_nip: 
                    return False
            else:
                col_kier_idx = next((i for i, c in enumerate(df.columns) if "Kierunek" in c), -1)
                if col_kier_idx >= 0:
                    kier_val = str(df.iloc[source_row, col_kier_idx]).strip().upper()
                    target_kier = "SPRZEDAŻ" if "SPRZEDAŻ" in self.filter_kierunek else "ZAKUP"
                    if target_kier not in kier_val: return False
        
        # 3. Filtr Typu 
        if self.filter_typ != "Wszystkie Typy":
            col_typ_idx = next((i for i, c in enumerate(df.columns) if "TypDokumentu" in c), -1)
            if col_typ_idx >= 0:
                if str(df.iloc[source_row, col_typ_idx]).strip() != self.filter_typ: return False
        
        # 4. Filtr Kontrahenta
        if self.filter_kontrahent != "Wszyscy Kontrahenci":
            kontr_cols_idx = [i for i, c in enumerate(df.columns) if "NazwaKontrahenta" in c or "NazwaDostawcy" in c]
            match_kontr = False
            for i in kontr_cols_idx:
                if str(df.iloc[source_row, i]).strip() == self.filter_kontrahent: match_kontr = True; break
            if not match_kontr: return False

        # 5. Filtr VAT
        if self.filter_vat != "Wszystkie Stawki":
            vat_map = {"Stawka 23%": ["K_19", "K_20"], "Stawka 8%": ["K_17", "K_18"], "Stawka 5%": ["K_15", "K_16"], "Stawka 0%": ["K_13"], "Zwolnione (ZW)": ["K_10"]}
            tags = vat_map.get(self.filter_vat, [])
            match_vat = False
            for tag in tags:
                c_idx = next((i for i, c in enumerate(df.columns) if c.startswith(tag)), -1)
                if c_idx >= 0:
                    try:
                        if float(str(df.iloc[source_row, c_idx]).replace(',', '.')) != 0.0: match_vat = True; break
                    except: pass
            if not match_vat: return False

        # 6. Wyszukiwarka
        if self.filter_text:
            s_idx = next((i for i, c in enumerate(df.columns) if c == "SEARCH_INDEX"), -1)
            if s_idx >= 0:
                s_val = str(df.iloc[source_row, s_idx]).lower()
                if not all(t in s_val for t in self.filter_text.split()): return False
            
        return True

    def lessThan(self, left, right):
        left_val = self.sourceModel()._data.iloc[left.row(), left.column()]
        right_val = self.sourceModel()._data.iloc[right.row(), right.column()]
        if pd.isna(left_val) or left_val == "": return False
        if pd.isna(right_val) or right_val == "": return True
        try: return float(left_val) < float(right_val)
        except (ValueError, TypeError): return str(left_val).lower() < str(right_val).lower()

class PandasModel(QAbstractTableModel):
    def __init__(self, data, req_rok=None, req_miesiac=None):
        super().__init__()
        self._data = data
        self.modified_indices = set()
        self.is_editable = False 
        self.req_rok = str(req_rok).strip() if req_rok else None
        self.req_miesiac = str(req_miesiac).strip().zfill(2) if req_miesiac else None

    def rowCount(self, p=None): return self._data.shape[0]
    def columnCount(self, p=None): return self._data.shape[1]
    
    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        row, col = index.row(), index.column()
        val = self._data.iloc[row, col]
        col_name = self._data.columns[col]
        
        if role == Qt.ItemDataRole.ForegroundRole and (row, col) in self.modified_indices: 
            return QColor("red")
        
        if role == Qt.ItemDataRole.BackgroundRole:
            # Kolorowanie błędów NIP
            if "NrKontrahenta" in col_name or "NrDostawcy" in col_name:
                nip_val = str(val).strip()
                if nip_val.lower() not in ["", "nan", "none", "brak", "null", "<na>"]:
                    col_kraj = next((c for c in self._data.columns if "KodKrajuNadaniaTIN" in c), None)
                    kraj_val = str(self._data.iloc[row][col_kraj]) if col_kraj else ""
                    
                    nip = nip_val.upper().replace('-', '').replace(' ', '')
                    if nip.startswith('PL'): nip = nip[2:]
                    kod = kraj_val.upper().strip()
                    
                    bad_nip = False
                    if kod == 'PL' or not kod or nip.isdigit():
                        if not nip.isdigit():
                            if kod == 'PL': bad_nip = True
                        elif len(nip) != 10:
                            bad_nip = True
                        else:
                            weights = [6, 5, 7, 2, 3, 4, 5, 6, 7]
                            try:
                                chk = sum(int(nip[i]) * weights[i] for i in range(9)) % 11
                                if chk == 10 or chk != int(nip[9]): bad_nip = True
                            except:
                                bad_nip = True
                    if bad_nip: return QColor("#ffb3b3") # Jasnoczerwony dla złego NIP
            
            # Kolorowanie błędnych kwot (K_)
            if ("K_" in col_name or "Lp" in col_name) and isinstance(val, str) and val.strip() != "": 
                return QColor("#ffcccc")

            # Kolorowanie błędów Daty
            if self.req_rok and self.req_miesiac and "Data" in col_name and isinstance(val, str) and "-" in val:
                col_kier = next((c for c in self._data.columns if "Kierunek" in c), None)
                kier = str(self._data.iloc[row][col_kier]) if col_kier else ""
                parts = val.split('-')
                
                if kier == "SPRZEDAŻ":
                    if len(parts) >= 2 and (parts[0] != self.req_rok or parts[1] != self.req_miesiac):
                        return QColor("#ffdd99")
                elif kier == "ZAKUP":
                    if len(parts) >= 1 and parts[0].isdigit() and abs(int(parts[0]) - int(self.req_rok)) > 1:
                        return QColor("#ffdd99")

        if role in [Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole]:
            if pd.isna(val) or val == "": return ""
            
            if "Lp" in col_name:
                try: return str(int(float(val)))
                except: return str(val)
                
            if isinstance(val, (float, int)) and "K_" in col_name: 
                return f"{val:.2f}"
            return str(val)
        return None
        
    def setData(self, index, value, role):
        if role == Qt.ItemDataRole.EditRole and self.is_editable: 
            row, col = index.row(), index.column()
            col_name = self._data.columns[col]
            try:
                if "K_" in col_name or "Lp" in col_name:
                    try: val = float(str(value).replace(',', '.'))
                    except ValueError: val = str(value).strip()
                else: val = str(value)
                    
                self._data.iloc[row, col] = val
                self.modified_indices.add((row, col))
                s_idx = next((i for i, c in enumerate(self._data.columns) if c == "SEARCH_INDEX"), -1)
                if s_idx >= 0:
                    self._data.iloc[row, s_idx] = " ".join(self._data.drop(columns=['SEARCH_INDEX', 'INTERNAL_ERROR_FLAG'], errors='ignore').iloc[row].astype(str))
                
                self.dataChanged.emit(index, index)
                return True
            except: return False
        return False
        
    def flags(self, index):
        fl = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if self.is_editable: fl |= Qt.ItemFlag.ItemIsEditable
        return fl
        
    def headerData(self, s, o, r):
        if o == Qt.Orientation.Horizontal and r == Qt.ItemDataRole.DisplayRole: return str(self._data.columns[s])
        return None
        
    def add_new_row(self, sec):
        idx = len(self._data)
        self.beginInsertRows(QModelIndex(), idx, idx)
        col_kier = next((c for c in self._data.columns if "Kierunek" in c), "Kierunek")
        
        nr = []
        for c in self._data.columns:
            if "K_" in c: nr.append(0.0)
            elif "Kierunek" in c: nr.append(sec)
            elif "Lp_JPK" in c:
                m = pd.to_numeric(self._data[self._data[col_kier] == sec][c], errors='coerce').max()
                nr.append((m + 1) if pd.notna(m) else 1)
            elif "TypDokumentu" in c: nr.append("FAKTURA")
            elif "SEARCH_INDEX" in c: nr.append(sec)
            elif "INTERNAL_ERROR_FLAG" in c: nr.append(False)
            else: nr.append("")
        self._data.loc[idx] = nr
        self.endInsertRows()
        return idx
        
    def delete_row_native(self, idx):
        self.beginRemoveRows(QModelIndex(), idx, idx); self._data = self._data.drop(self._data.index[idx]).reset_index(drop=True)
        self.modified_indices = {(r-1 if r>idx else r, c) for r, c in self.modified_indices if r != idx}; self.endRemoveRows()