"""
Sabah Brifingi AI — Lisans ve Aktivasyon Anahtarı Üretici (Yönetici Aracı)
Müşterinin donanım kimliğini (Hardware ID) girerek Faz 1 veya Faz 2 lisans anahtarı üretir.
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.core.licensing import (
    get_formatted_hardware_id,
    generate_license_key,
    save_license,
    check_current_license
)

def main():
    print("=" * 60)
    print("   SABAH BRİFİNGİ AI — LİSANS VE AKTİVASYON ÜRETİCİ")
    print("=" * 60)
    print()

    current_hwid = get_formatted_hardware_id()
    print(f"Bu Bilgisayarın Donanım Kimliği: {current_hwid}")
    status = check_current_license()
    print(f"Mevcut Lisans Durumu            : {status['tier']} ({'Aktif' if status['is_licensed'] else 'Lisanssız'})")
    print("-" * 60)
    print("1) Bu bilgisayarı FAZ 1 (Standart) olarak hemen lisansla")
    print("2) Bu bilgisayarı FAZ 2 (Kurumsal Ağ İzleyicili) olarak hemen lisansla")
    print("3) Müşteri/Hedef PC donanım kimliği girerek anahtar üret")
    print("4) Çıkış")
    print("-" * 60)

    choice = input("Seçiminiz (1-4): ").strip()

    if choice == "1":
        key = generate_license_key(current_hwid, phase2_enabled=False)
        save_license(key, "Geliştirici / Test Cihazı")
        print()
        print(f"[BAŞARILI] Bu bilgisayar Standart (Faz 1) olarak lisanslandı!")
        print(f"Üretilen Anahtar: {key}")
    elif choice == "2":
        key = generate_license_key(current_hwid, phase2_enabled=True)
        save_license(key, "Geliştirici / Kurumsal Test Cihazı")
        print()
        print(f"[BAŞARILI] Bu bilgisayar Kurumsal (Faz 2) olarak lisanslandı!")
        print(f"Üretilen Anahtar: {key}")
    elif choice == "3":
        target_hwid = input("\nMüşterinin Donanım Kimliğini Giriniz (Örn: SB-XXXX-YYYY-ZZZZ-WWWW): ").strip().upper()
        if not target_hwid:
            print("[HATA] Geçersiz kimlik!")
            return
        is_p2 = input("Faz 2 (Ortak Ağ İzleyicisi) dahil edilsin mi? (e/H): ").strip().lower() == "e"
        key = generate_license_key(target_hwid, phase2_enabled=is_p2)
        print()
        print("=" * 60)
        print(f"MÜŞTERİ DONANIM KİMLİĞİ : {target_hwid}")
        print(f"LİSANS TİPİ             : {'KURUMSAL (FAZ 2)' if is_p2 else 'STANDART (FAZ 1)'}")
        print(f"AKTİVASYON ANAHTARI     : {key}")
        print("=" * 60)
        print("Bu anahtarı müşteriye iletiniz.")
    else:
        print("Çıkıldı.")

if __name__ == "__main__":
    main()
