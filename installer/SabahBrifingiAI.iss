; =============================================================================
; Sabah Brifingi AI — Windows Kurulum Sihirbazı (Inno Setup 6)
; - Türkçe kurulum arayüzü
; - Admin parolası gerektirmeyen kullanıcı bazlı kurulum (%LOCALAPPDATA%\Programs\SabahBrifingiAI)
; - Otomatik Masaüstü kısayolu + Başlat Menüsü kısayolu + Program Ekle/Kaldır
; - Güncelleme ve kaldırma sırasında müşteri veritabanı ve lisansı (%LOCALAPPDATA%\SabahBrifingiAI\data) KORUNUR
; =============================================================================

#ifndef SOURCE_DIR
  #define SOURCE_DIR "..\dist\SabahBrifingiAI"
#endif

#ifndef APP_VERSION
  #define APP_VERSION "1.0.0"
#endif

#define MyAppName "Sabah Brifingi AI"
#define MyAppPublisher "Sabah Brifingi AI"
#define MyAppEmail "guneyerdemir@gmail.com"
#define MyAppExeName "SabahBrifingiAI.exe"

[Setup]
AppId={{8E2C1B44-4B8F-4A9E-9D6E-2A7E9C4F6B12}
AppName={#MyAppName}
AppVersion={#APP_VERSION}
AppVerName={#MyAppName} {#APP_VERSION}
AppPublisher={#MyAppPublisher}
AppContact={#MyAppEmail}
AppSupportURL=mailto:{#MyAppEmail}
DefaultDirName={autopf}\SabahBrifingiAI
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=output
OutputBaseFilename=SabahBrifingiAI_Setup_v{#APP_VERSION}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "Masaüstünde kısayol oluştur (&Sabah Brifingi AI)"; GroupDescription: "Kısayol Seçenekleri:"

[Files]
; Derlenmiş temiz EXE paketi (geliştirici DB, yedekler ve gizli anahtarlar hariçtir)
Source: "{#SOURCE_DIR}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "*.db,*.sqlite,*.lic,*.key,*.dump,.env,.machine_secret_key,backups\*,test_data\*"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{#MyAppName} Kaldır"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{#MyAppName} uygulamasını şimdi başlat"; Flags: nowait postinstall skipifsilent

[Messages]
WelcomeLabel1=Sabah Brifingi AI Kurulum Sihirbazına Hoş Geldiniz
WelcomeLabel2=Bu sihirbaz bilgisayarınıza Sabah Brifingi AI {#APP_VERSION} sürümünü kuracak ve masaüstüne kısayol ekleyecektir.%n%nİlk kurulumda 15 gün boyunca ücretsiz tam sürüm deneme hakkınız otomatik olarak tanımlanır.%nDestek ve lisans: {#MyAppEmail}
FinishedLabel=Sabah Brifingi AI kurulumu başarıyla tamamlandı. Masaüstündeki kısayoldan veya aşağıdaki seçenekle uygulamayı hemen başlatabilirsiniz.
