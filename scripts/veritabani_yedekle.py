"""
SabahBrifingiAI — Veritabanı Yedekleme ve Kurtarma CLI Aracı
Kullanım:
  python scripts/veritabani_yedekle.py --backup
  python scripts/veritabani_yedekle.py --list
  python scripts/veritabani_yedekle.py --restore <dosya_yolu>
"""

import sys
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.backup_service import (
    create_database_backup, restore_database_backup, list_available_backups, rotate_old_backups
)

def main():
    parser = argparse.ArgumentParser(description="SabahBrifingiAI Veritabanı Yedekleme ve Kurtarma Yöneticisi")
    parser.add_argument("--backup", action="store_true", help="Canlı veritabanından anlık sıcak yedek alır.")
    parser.add_argument("--list", action="store_true", help="Mevcut yedekleri listeler.")
    parser.add_argument("--restore", type=str, help="Belirtilen yedekten veritabanını geri yükler.")
    parser.add_argument("--rotate", type=int, default=30, help="Eski yedekleri temizleme eşiği (gün, varsayılan 30).")

    args = parser.parse_args()

    if args.backup:
        print("[*] Veritabanı yedeği alınıyor...")
        res = create_database_backup()
        print(f"[+] Yedekleme tamamlandı!")
        print(f"    Dosya:   {res['backup_file']}")
        print(f"    Boyut:   {res['size_bytes']:,} bayt")
        print(f"    SHA256:  {res['sha256']}")

    elif args.list:
        backups = list_available_backups()
        print(f"[*] Mevcut Yedekler ({len(backups)} adet):")
        for b in backups:
            print(f"    - {b['filename']} ({b['size_kb']} KB) Tarih: {b['created_at']}")

    elif args.restore:
        print(f"[*] Veritabanı geri yükleniyor: {args.restore}")
        confirm = input("DİKKAT: Canlı veritabanı üzerine yazılacaktır. Devam etmek istiyor musunuz? (evet/hayir): ")
        if confirm.lower() not in ["evet", "yes", "e", "y"]:
            print("[-] Geri yükleme iptal edildi.")
            return
        res = restore_database_backup(args.restore)
        print("[+] Veritabanı başarıyla geri yüklendi!")
        print(f"    Güvenlik snapshot'ı: {res['safety_snapshot']}")

    else:
        parser.print_help()

if __name__ == "__main__":
    main()

