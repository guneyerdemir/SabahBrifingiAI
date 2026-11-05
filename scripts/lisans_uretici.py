"""
Sabah Brifingi AI — Lisans ve Aktivasyon Anahtarı Üretici (Üretici Yönetim Aracı)
Asimetrik Ed25519 Özel Anahtarı (Private Key) kullanarak müşterinin donanım kimliğine özel
kriptografik imzalı lisans üretir.
Özel anahtar YALNIZCA bu araçta (.vendor_keys/) bulunur, istemci yazılıma asla eklenmez.
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime, date

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

from backend.app.core.licensing import (
    get_formatted_hardware_id,
    canonical_payload_bytes,
    encode_license_token,
    save_license,
    check_current_license
)

VENDOR_KEY_PATH = ROOT_DIR / ".vendor_keys" / "license_vendor_ed25519.key"


def get_or_create_vendor_private_key() -> ed25519.Ed25519PrivateKey:
    """Üretici özel anahtarını yükler veya yoksa yeni anahtar çifti oluşturur."""
    VENDOR_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if VENDOR_KEY_PATH.exists():
        with open(VENDOR_KEY_PATH, "rb") as f:
            return serialization.load_pem_private_key(f.read(), password=None)

    priv = ed25519.Ed25519PrivateKey.generate()
    pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )
    with open(VENDOR_KEY_PATH, "wb") as f:
        f.write(pem)

    pub = priv.public_key()
    pub_hex = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    print(f"[BİLGİ] Yeni Üretici Anahtar Çifti Oluşturuldu.")
    print(f"İstemciye verilecek Public Key (Hex): {pub_hex}")
    return priv


def sign_license(
    hardware_id: str,
    client_name: str = "Lisanslı Müşteri",
    tier: str = "STANDART (FAZ 1)",
    phase2_unlocked: bool = False,
    expires_at: str = "LIFETIME"
) -> str:
    """Belirtilen donanım kimliği için Ed25519 imzalı aktivasyon token'ı üretir."""
    priv = get_or_create_vendor_private_key()

    payload = {
        "hardware_id": hardware_id.strip().upper(),
        "client_name": client_name.strip(),
        "tier": tier,
        "phase2_unlocked": phase2_unlocked,
        "issued_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "expires_at": expires_at,
        "algorithm": "Ed25519"
    }

    data_bytes = canonical_payload_bytes(payload)
    sig = priv.sign(data_bytes)
    payload["signature"] = sig.hex()

    return encode_license_token(payload)


def main():
    print("=" * 65)
    print("   SABAH BRİFİNGİ AI — ASİMETRİK (Ed25519) LİSANS ÜRETİCİ")
    print("=" * 65)
    print()

    current_hwid = get_formatted_hardware_id()
    print(f"Bu Bilgisayarın Donanım Kimliği: {current_hwid}")
    status = check_current_license()
    print(f"Mevcut Lisans Durumu            : {status['tier']} ({'Aktif' if status['is_licensed'] else 'Lisanssız'})")
    print("-" * 65)
    print("1) Bu bilgisayarı FAZ 1 (Standart) olarak hemen lisansla")
    print("2) Bu bilgisayarı FAZ 2 (Kurumsal Ağ İzleyicili) olarak hemen lisansla")
    print("3) Müşteri donanım kimliği girerek aktivasyon token'ı üret")
    print("4) Çıkış")
    print("-" * 65)

    choice = input("Seçiminiz (1-4): ").strip()

    if choice == "1":
        token = sign_license(current_hwid, "Geliştirici / Test Cihazı", "STANDART (FAZ 1)", phase2_unlocked=False)
        success = save_license(token, "Geliştirici / Test Cihazı")
        print()
        print(f"[BAŞARILI: {success}] Bu bilgisayar Standart (Faz 1) olarak lisanslandı!")
    elif choice == "2":
        token = sign_license(current_hwid, "Geliştirici / Kurumsal Test Cihazı", "KURUMSAL (FAZ 2)", phase2_unlocked=True)
        success = save_license(token, "Geliştirici / Kurumsal Test Cihazı")
        print()
        print(f"[BAŞARILI: {success}] Bu bilgisayar Kurumsal (Faz 2) olarak lisanslandı!")
    elif choice == "3":
        target_hwid = input("\nMüşteri Donanım Kimliği (Örn: SB-XXXX-YYYY-ZZZZ-WWWW): ").strip().upper()
        if not target_hwid:
            print("[HATA] Donanım kimliği boş olamaz!")
            return
        client_name = input("Müşteri Firma/Yetkili Adı: ").strip() or "Müşteri"
        is_p2 = input("Faz 2 (Ortak Ağ İzleyicisi) dahil edilsin mi? (e/H): ").strip().lower() == "e"
        tier = "KURUMSAL (FAZ 2)" if is_p2 else "STANDART (FAZ 1)"
        token = sign_license(target_hwid, client_name, tier, phase2_unlocked=is_p2)
        print()
        print("=" * 65)
        print(f"MÜŞTERİ FIRMA           : {client_name}")
        print(f"DONANIM KİMLİĞİ         : {target_hwid}")
        print(f"LİSANS TİPİ             : {tier}")
        print(f"AKTİVASYON TOKEN'I      :\n{token}")
        print("=" * 65)
        print("Bu token'ı müşteriye iletiniz. Lisanslama diyaloguna yapıştıracaktır.")
    else:
        print("Çıkıldı.")


if __name__ == "__main__":
    main()
