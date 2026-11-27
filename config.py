import os
import sys

def resource_path(relative_path):
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

DEFAULT_XSD = os.path.join("schemat3", "schemat.xsd")

def get_xsd_path(settings):
    """Ścieżka XSD z ustawień; jeśli plik nie istnieje (np. po przeniesieniu projektu) - schemat z repo."""
    path = resource_path(settings.value("xsd_path", DEFAULT_XSD) or DEFAULT_XSD)
    return path if os.path.exists(path) else resource_path(DEFAULT_XSD)

JPK_DESCRIPTIONS = {
    "K_10": "Sprzedaż zwolniona z VAT",
    "K_11": "Sprzedaż poza krajem",
    "K_12": "Świadczenie usług poza krajem",
    "K_13": "Sprzedaż 0%",
    "K_14": "Usługi transportowe 0% (art. 100)",
    "K_15": "Sprzedaż 5% (Netto)",
    "K_16": "Sprzedaż 5% (VAT)",
    "K_17": "Sprzedaż 8% (Netto)",
    "K_18": "Sprzedaż 8% (VAT)",
    "K_19": "Sprzedaż 23% (Netto)",
    "K_20": "Sprzedaż 23% (VAT)",
    "K_21": "WDT (Wewnątrzwspólnotowa Dostawa Towarów)",
    "K_22": "Eksport towarów",
    "K_23": "WNT (Netto)",
    "K_24": "WNT (VAT)",
    "K_25": "Import towarów art. 33a (Netto)",
    "K_26": "Import towarów art. 33a (VAT)",
    "K_27": "Import usług bez art. 28b (Netto)",
    "K_28": "Import usług bez art. 28b (VAT)",
    "K_29": "Import usług art. 28b (Netto)",
    "K_30": "Import usług art. 28b (VAT)",
    "K_31": "Odwrotne obciążenie - sprzedawca (Netto)",
    "K_32": "Odwrotne obciążenie - sprzedawca (VAT)",
    "K_33": "Podatek od spisu z natury",
    "K_34": "Odwrotne obciążenie - nabywca (Netto)",
    "K_35": "Odwrotne obciążenie - nabywca (VAT)",
    "K_36": "VAT od wewn. nabycia paliw",
    "K_40": "Nabycie środków trwałych (Netto)",
    "K_41": "Nabycie środków trwałych (VAT)",
    "K_42": "Nabycie pozostałe (Netto)",
    "K_43": "Nabycie pozostałe (VAT)",
    "K_44": "Korekta nabycia środków trwałych",
    "K_45": "Korekta nabycia pozostałych",
    "K_46": "Korekta VAT - zła długa (Netto)",
    "K_47": "Korekta VAT - zła długa (VAT)"
}

NETTO_TAGS = ['K_10','K_11','K_12','K_13','K_14','K_15','K_17','K_19','K_21','K_22','K_23','K_25','K_27','K_29','K_31','K_34','K_40','K_42']
VAT_TAGS = ['K_16','K_18','K_20','K_24','K_26','K_28','K_30','K_32','K_33','K_35','K_36','K_41','K_43','K_44','K_45','K_46','K_47']

# ZAKTUALIZOWANA MAPA DLA JPK_V7 V3 (KSeF)
MF_ORDER = [
    # --- Dane podstawowe ---
    "LpSprzedazy", "LpZakupu",
    "KodKrajuNadaniaTIN", "NrKontrahenta", "NrDostawcy", 
    "NazwaKontrahenta", "NazwaDostawcy", 
    "DowodSprzedazy", "DowodZakupu", 
    "DataWystawienia", "DataZakupu", "DataWplywu",
    "DataSprzedazy",
    
    # --- NOWE POLA KSeF (Muszą być dokładnie tutaj!) ---
    "NrKSeF", "OFF", "BFK", "DI",
    # --- Flagi typu dokumentu lub tekst TypDokumentu ---
    "FP", "RO", "WEW",
    "TypDokumentu", "DokumentZakupu",
    
    # --- Kody GTU i procedury ---
    "GTU_01", "GTU_02", "GTU_03", "GTU_04", "GTU_05", 
    "GTU_06", "GTU_07", "GTU_08", "GTU_09", "GTU_10", 
    "GTU_11", "GTU_12", "GTU_13",
    "SW", "EE", "TP", "TT_WNT", "TT_D", "MR_T", "MR_UZ", "I_42", "I_63", 
    "B_SPV", "B_SPV_DOSTAWA", "B_MPV_PROWIZJA", "MPP", "KorektaPodstawyOpodt",
    "IMP",
    
    # --- Pola kwotowe ---
    "K_10", "K_11", "K_12", "K_13", "K_14", "K_15", "K_16", "K_17", "K_18", "K_19", "K_20", 
    "K_21", "K_22", "K_23", "K_24", "K_25", "K_26", "K_27", "K_28", "K_29", "K_30", 
    "K_31", "K_32", "K_33", "K_34", "K_35", "K_36", "K_37", "K_38", "K_39", 
    "K_40", "K_41", "K_42", "K_43", "K_44", "K_45", "K_46", "K_47"
]