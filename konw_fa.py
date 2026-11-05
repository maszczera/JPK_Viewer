import sys
import xml.etree.ElementTree as ET
from decimal import Decimal, ROUND_HALF_UP

def konwertuj_fa_do_v7m(plik_wejsciowy, plik_wyjsciowy):
    try:
        # Parsowanie pliku JPK_FA
        tree_fa = ET.parse(plik_wejsciowy)
        root_fa = tree_fa.getroot()
    except Exception as e:
        print(f"Błąd podczas wczytywania pliku FA: {e}")
        return

    # Inicjalizacja głównego drzewa dla JPK_V7M(3)
    ns_v7m = "http://crd.gov.pl/wzor/2021/12/27/11149/"
    ET.register_namespace('tns', ns_v7m)
    
    root_v7m = ET.Element(f"{{{ns_v7m}}}JPK")
    
    # --- 1. NAGŁÓWEK ---
    naglowek = ET.SubElement(root_v7m, f"{{{ns_v7m}}}Naglowek")
    
    kod_formularza = ET.SubElement(naglowek, f"{{{ns_v7m}}}KodFormularza", 
                                   kodSystemowy="JPK_V7M (3)", 
                                   wersjaSchemy="3-0E")
    kod_formularza.text = "JPK_V7M"
    ET.SubElement(naglowek, f"{{{ns_v7m}}}WariantFormularza").text = "3"
    ET.SubElement(naglowek, f"{{{ns_v7m}}}CelZlozenia").text = "1"
    
    # Znalezienie daty z FA, by ustawić początek okresu w Nagłówku
    pierwsza_faktura = root_fa.find('.//{*}Faktura')
    if pierwsza_faktura is not None:
        data_wyst = pierwsza_faktura.find('.//{*}P_1')
        if data_wyst is not None and data_wyst.text:
            data_od = data_wyst.text[:7] + "-01" # Wyciąga RRRR-MM i dodaje -01
            ET.SubElement(naglowek, f"{{{ns_v7m}}}DataOd").text = data_od
    
    # --- 2. EWIDENCJA ---
    ewidencja = ET.SubElement(root_v7m, f"{{{ns_v7m}}}Ewidencja")
    
    liczba_wierszy = 0
    # Użycie Decimal do dokładnych obliczeń finansowych
    podatek_nalezny = Decimal('0.00')

    # Iteracja po wszystkich fakturach w pliku FA
    for faktura in root_fa.findall('.//{*}Faktura'):
        wiersz = ET.SubElement(ewidencja, f"{{{ns_v7m}}}SprzedazWiersz")
        
        liczba_wierszy += 1
        ET.SubElement(wiersz, f"{{{ns_v7m}}}LpSprzedazy").text = str(liczba_wierszy)
        
        nr_faktury = faktura.find('.//{*}P_2')
        ET.SubElement(wiersz, f"{{{ns_v7m}}}DowodSprzedazy").text = nr_faktury.text if (nr_faktury is not None and nr_faktury.text) else "BRAK"
        
        data_wyst = faktura.find('.//{*}P_1')
        if data_wyst is not None and data_wyst.text:
            ET.SubElement(wiersz, f"{{{ns_v7m}}}DataWystawienia").text = data_wyst.text
        
        # FP - Faktura do paragonu
        ET.SubElement(wiersz, f"{{{ns_v7m}}}TypDokumentu").text = "FP"
        
        # Logika KSeF / BFK
        nr_ksef = faktura.find('.//{*}NrKSeF')
        if nr_ksef is not None and nr_ksef.text and nr_ksef.text.strip():
            ET.SubElement(wiersz, f"{{{ns_v7m}}}NrKSeF").text = nr_ksef.text.strip()
        else:
            ET.SubElement(wiersz, f"{{{ns_v7m}}}BFK").text = "1"
        
        # Nazwa nabywcy (zabezpieczenie przed pustym polem)
        nazwa_nab = faktura.find('.//{*}P_3A')
        ET.SubElement(wiersz, f"{{{ns_v7m}}}NazwaKontrahenta").text = nazwa_nab.text if (nazwa_nab is not None and nazwa_nab.text) else "SPRZEDAŻ DETALICZNA"
        
        nip = faktura.find('.//{*}P_5B')
        if nip is not None and nip.text:
            ET.SubElement(wiersz, f"{{{ns_v7m}}}NrKontrahenta").text = nip.text

        # Kwoty (23%)
        p13_1 = faktura.find('.//{*}P_13_1')
        if p13_1 is not None and p13_1.text:
            ET.SubElement(wiersz, f"{{{ns_v7m}}}K_19").text = p13_1.text
            
        p14_1 = faktura.find('.//{*}P_14_1')
        if p14_1 is not None and p14_1.text:
            ET.SubElement(wiersz, f"{{{ns_v7m}}}K_20").text = p14_1.text
            podatek_nalezny += Decimal(p14_1.text)
            
        # Kwoty (8%)
        p13_2 = faktura.find('.//{*}P_13_2')
        if p13_2 is not None and p13_2.text:
            ET.SubElement(wiersz, f"{{{ns_v7m}}}K_21").text = p13_2.text
            
        p14_2 = faktura.find('.//{*}P_14_2')
        if p14_2 is not None and p14_2.text:
            ET.SubElement(wiersz, f"{{{ns_v7m}}}K_22").text = p14_2.text
            podatek_nalezny += Decimal(p14_2.text)

    # --- 3. SEKCJA KONTROLNA ---
    ctrl = ET.SubElement(ewidencja, f"{{{ns_v7m}}}SprzedazCtrl")
    ET.SubElement(ctrl, f"{{{ns_v7m}}}LiczbaWierszySprzedazy").text = str(liczba_wierszy)
    
    # Formatowanie podatku do dwóch miejsc po przecinku
    podatek_nalezny_str = str(podatek_nalezny.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
    ET.SubElement(ctrl, f"{{{ns_v7m}}}PodatekNalezny").text = podatek_nalezny_str

    # Formatuje XML (wymaga Pythona 3.9+)
    if hasattr(ET, 'indent'):
        ET.indent(root_v7m, space="  ", level=0) 
    
    xml_str = ET.tostring(root_v7m, encoding='utf-8', xml_declaration=True).decode('utf-8')
    
    with open(plik_wyjsciowy, 'w', encoding='utf-8') as f:
        f.write(xml_str)
        
    print(f"Pomyślnie zapisano plik {plik_wyjsciowy}. Przetworzono faktur: {liczba_wierszy}")

if __name__ == "__main__":
    # Obsługa argumentów z konsoli
    if len(sys.argv) != 3:
        print("Błąd: Niewłaściwa liczba argumentów.")
        print("Użycie programu:")
        print("python konw_fa.py <plik_wejsciowy_FA.xml> <plik_wyjsciowy_V7M.xml>")
    else:
        plik_wejsciowy = sys.argv[1]
        plik_wyjsciowy = sys.argv[2]
        konwertuj_fa_do_v7m(plik_wejsciowy, plik_wyjsciowy)