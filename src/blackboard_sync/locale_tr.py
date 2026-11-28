"""Turkish for every text the app shows: English text -> Turkish text.

The keys are the exact strings passed to ``i18n.tr`` / ``ntr`` in the code;
``tests/test_i18n.py`` checks that each one is here with the same ``{fields}``.
Turkish keeps the noun singular after a number, so "1 file" and "2 files" are
both "dosya".
"""

CATALOG = {
    # Announcements
    "Announcements": "Duyurular",
    "Every announcement synced from your current-term courses.":
        "Güncel dönem derslerinizden senkronize edilen tüm duyurular.",
    "No announcements yet. They show up here once they are synced.":
        "Henüz duyuru yok. Duyurular senkronize edildiğinde burada görünecek.",
    "No date given": "Tarih belirtilmemiş",
    "Open announcement": "Duyuruyu aç",
    "Announcement": "Duyuru",

    # Blackboard and the command line
    "Your Blackboard session has expired.": "Blackboard oturumunuzun süresi doldu.",
    "Blackboard redirected to a sign-in page.": "Blackboard bir giriş sayfasına yönlendirdi.",
    "Blackboard answered with a web page instead of data.": "Blackboard veri yerine bir web sayfası döndürdü.",
    "Blackboard answered a download with a web page.": "Blackboard bir indirmeye web sayfasıyla yanıt verdi.",
    "Next: run `blackboard-sync sync` to download your courses.":
        "Sıradaki adım: derslerinizi indirmek için `blackboard-sync sync` çalıştırın.",
    "Blackboard Sync's app data was removed.": "Blackboard Sync uygulama verileri kaldırıldı.",
    "Session OK: signed in as {name}.": "Oturum geçerli: {name} olarak giriş yapıldı.",
    "Term(s): {terms}": "Dönem(ler): {terms}",
    "No courses found on Blackboard, so the current term could not be determined. "
    "Your courses will be synced as soon as Blackboard lists them.":
        "Blackboard'da ders bulunamadı, bu yüzden güncel dönem belirlenemedi. "
        "Dersleriniz Blackboard'da görünür görünmez senkronize edilecek.",
    "none found": "bulunamadı",
    "Network error talking to Blackboard: {error}": "Blackboard ile bağlantıda ağ hatası: {error}",
    "Unexpected error: {error}": "Beklenmeyen hata: {error}",
    "Error: {error}": "Hata: {error}",
    "Run `blackboard-sync login` to sign in to Blackboard.":
        "Blackboard'a giriş yapmak için `blackboard-sync login` çalıştırın.",

    # Courses
    "Courses": "Dersler",
    "This folder is a copy of Blackboard: the files of the ticked courses are matched to Blackboard on every "
    "sync, and deleted or damaged files are downloaded again. To keep files your own way, copy them to another "
    "folder.":
        "Bu klasör Blackboard'un bir kopyasıdır: işaretli derslerin dosyaları her senkronda Blackboard'la "
        "eşitlenir, silinen veya bozulan dosyalar yeniden indirilir. Dosyaları kendi düzeninize göre saklamak "
        "için başka bir klasöre kopyalayın.",
    "A course you untick is no longer synced and does not show in Calendar or Announcements. Its downloaded "
    "files are not deleted. Tick it again and its missing files come right away.":
        "İşaretini kaldırdığınız ders artık senkronize edilmez, Takvim'de ve Duyurular'da görünmez. İndirilmiş "
        "dosyaları silinmez. Yeniden işaretlediğinizde eksik dosyaları hemen gelir.",
    "Courses without a term, such as guidance or orientation pages, are not synced unless you tick them.":
        "Rehberlik veya oryantasyon sayfaları gibi dönemi olmayan dersler, işaretlemediğiniz sürece eşitlenmez.",
    "Your courses are listed here after the first sync.": "Dersleriniz ilk senkrondan sonra burada listelenir.",
    # The card before the first download at a school whose current term is not clear
    "Check your courses before the first download": "İlk indirmeden önce derslerinizi kontrol edin",
    "Blackboard Sync could not be sure which term is current at this school. It found {terms}. "
    "Untick any course you do not want, then confirm. Nothing is downloaded until you do.":
        "Blackboard Sync bu okulda hangi dönemin güncel olduğundan emin olamadı. Bulunan dönem(ler): {terms}. "
        "İstemediğiniz derslerin işaretini kaldırıp onaylayın. Onaylayana kadar hiçbir şey indirilmez.",
    "Confirm": "Onayla",
    "Not now": "Şimdi değil",
    "Waiting for you to confirm the courses to download.": "İndirilecek derslerin onaylanması bekleniyor.",

    # Calendar
    "Calendar": "Takvim",
    "Due dates are updated during a sync. Times are in this computer's local time.":
        "Son teslim tarihleri senkron sırasında güncellenir. Saatler bu bilgisayarın yerel saatine göredir.",
    "Upcoming": "Yaklaşan teslimler",
    "Past due": "Tarihi geçenler",
    "Submissions are not checked; work you already handed in may show here too.":
        "Teslim durumu kontrol edilmez; tamamladığınız çalışmalar da burada görünebilir.",
    "No due dates saved.": "Kayıtlı son teslim tarihi yok.",
    "Sync to see due dates.": "Tarihleri görmek için senkronize edin.",
    "Some courses' due dates could not be updated. Earlier ones are shown where there are any.":
        "Bazı derslerin tarihleri güncellenemedi. Varsa önceki kayıtlar gösteriliyor.",
    "January": "Ocak",
    "February": "Şubat",
    "March": "Mart",
    "April": "Nisan",
    "May": "Mayıs",
    "June": "Haziran",
    "July": "Temmuz",
    "August": "Ağustos",
    "September": "Eylül",
    "October": "Ekim",
    "November": "Kasım",
    "December": "Aralık",
    "Monday": "Pazartesi",
    "Tuesday": "Salı",
    "Wednesday": "Çarşamba",
    "Thursday": "Perşembe",
    "Friday": "Cuma",
    "Saturday": "Cumartesi",
    "Sunday": "Pazar",
    "Due in 1 hour": "Teslime 1 saat kaldı",
    "Deadline coming up": "Teslim tarihi yaklaşıyor",
    "Today": "Bugün",
    "Tomorrow": "Yarın",
    "{month} {day}": "{day} {month}",
    "{month} {day}, {year}": "{day} {month} {year}",
    "Untitled work": "Adsız çalışma",
    "today {time}": "bugün {time}",
    "tomorrow {time}": "yarın {time}",
    "yesterday {time}": "dün {time}",
    "Due: {time}": "Teslim: {time}",

    # Signing in
    "Blackboard Sync – Sign in": "Blackboard Sync – Giriş",
    "The sign-in window was closed before sign-in finished.": "Giriş penceresi, giriş tamamlanmadan kapatıldı.",
    "The sign-in window needs the Microsoft Edge WebView2 Runtime, which is missing on this computer. Install "
    "it from https://go.microsoft.com/fwlink/p/?LinkId=2124703 or install Google Chrome or Microsoft Edge, then "
    "sign in again.":
        "Giriş penceresi için bu bilgisayarda eksik olan Microsoft Edge WebView2 Runtime gerekiyor. "
        "https://go.microsoft.com/fwlink/p/?LinkId=2124703 adresinden yükleyin ya da Google Chrome veya "
        "Microsoft Edge kurun, sonra tekrar giriş yapın.",
    "Sign-in was not completed within {n} minutes.": "Giriş {n} dakika içinde tamamlanmadı.",
    "The sign-in window is unavailable ({error}); run ./scripts/setup.sh again or install a Chromium-based "
    "browser.":
        "Giriş penceresi kullanılamıyor ({error}); ./scripts/setup.sh'i yeniden çalıştırın ya da Chromium "
        "tabanlı bir tarayıcı kurun.",
    "The sign-in window is unavailable: {error}": "Giriş penceresi kullanılamıyor: {error}",
    "Close Sign-in Window": "Giriş penceresini kapat",
    "The browser did not start. If a sign-in window from an earlier attempt is still open, close it and run "
    "`blackboard-sync login` again.":
        "Tarayıcı açılmadı. Önceki denemeden kalan bir giriş penceresi açıksa kapatıp `blackboard-sync login` "
        "komutunu yeniden çalıştırın.",
    "Sign in to Blackboard in that window. It closes by itself once you are in.":
        "Açılan pencerede Blackboard'a giriş yapın. Giriş yapınca pencere kendiliğinden kapanır.",
    "Could not find a supported browser (Google Chrome, Microsoft Edge, Brave, Vivaldi, Opera, Opera GX, "
    "Chromium or Arc) on this computer.":
        "Bu bilgisayarda desteklenen bir tarayıcı (Google Chrome, Microsoft Edge, Brave, Vivaldi, Opera, "
        "Opera GX, Chromium veya Arc) bulunamadı.",
    "Could not find {browser} on this computer.": "Bu bilgisayarda {browser} bulunamadı.",
    "Signed in as {name}; session saved ({n} cookies).": "{name} olarak giriş yapıldı; oturum kaydedildi ({n} çerez).",
    "Opening {browser} on {url} ...": "{browser} ile {url} açılıyor...",
    "Opening the sign-in window on {url} ...": "{url} için giriş penceresi açılıyor...",
    "The browser was closed before sign-in finished.": "Tarayıcı, giriş tamamlanmadan kapatıldı.",
    "The browser window was closed before sign-in finished.": "Tarayıcı penceresi, giriş tamamlanmadan kapatıldı.",
    "Playwright is not installed; see the README's setup steps.":
        "Playwright kurulu değil; README'deki kurulum adımlarına bakın.",
    "Unknown browser {name}; use {choices}.": "Bilinmeyen tarayıcı {name}; şunlardan birini kullanın: {choices}.",
    "Could not open {browser}: {error}": "{browser} açılamadı: {error}",
    "Using the app's own sign-in window instead.": "Bunun yerine uygulamanın kendi giriş penceresi kullanılıyor.",
    "Could not connect to {browser}: {error}": "{browser} ile bağlantı kurulamadı: {error}",
    "Could not start the browser connection: {error}": "Tarayıcı bağlantısı başlatılamadı: {error}",
    "You are not signed in yet.": "Henüz giriş yapılmadı.",
    "The saved session could not be read.": "Kayıtlı oturum okunamadı.",
    "The saved session belongs to {url}.": "Kayıtlı oturum {url} adresine ait.",
    "Some sign-in data could not be removed; close the sign-in browser if it is still open and sign out again.":
        "Giriş verilerinin bir kısmı silinemedi; açık kalan giriş tarayıcısını kapatıp tekrar çıkış yapın.",

    # macOS menus
    "Edit": "Düzen",
    "Window": "Pencere",
    "Hide Blackboard Sync": "Blackboard Sync'i gizle",
    "Hide Others": "Diğerlerini gizle",
    "Show All": "Tümünü göster",
    "Quit Blackboard Sync": "Blackboard Sync'ten çık",
    "Undo": "Geri al",
    "Redo": "Yinele",
    "Cut": "Kes",
    "Copy": "Kopyala",
    "Paste": "Yapıştır",
    "Select All": "Tümünü seç",
    "Minimize": "Küçült",
    "Close": "Kapat",

    # The menu bar / tray app
    "Blackboard Sync": "Blackboard Sync",
    "Blackboard Sync: syncing": "Blackboard Sync: senkronize ediliyor",
    "Blackboard Sync: session expired": "Blackboard Sync: oturum sona erdi",
    "Blackboard Sync: error": "Blackboard Sync: hata",
    "Blackboard Sync: paused": "Blackboard Sync: duraklatıldı",
    "Blackboard Sync {version} downloaded": "Blackboard Sync {version} indirildi",
    "In the window that opened, drag “Blackboard Sync” onto the “Applications” folder and choose “Replace” to "
    "put it in place of the old version. Quit Blackboard Sync first, then open the app again from the "
    "Applications folder. Your settings and downloaded course files are kept.":
        "Açılan pencerede “Blackboard Sync” simgesini “Applications” klasörüne sürükleyin ve eski sürümün "
        "yerine koymak için “Değiştir”i seçin. Bunun için önce Blackboard Sync'ten çıkmanız gerekir; sonra "
        "uygulamayı Applications klasöründen yeniden açın. Ayarlarınız ve indirdiğiniz ders dosyaları korunur.",
    "File not found.": "Dosya bulunamadı.",
    "Could not install the update.": "Güncelleme yüklenemedi.",
    "Could not install the update": "Güncelleme yüklenemedi",
    "Could not change the start-at-login setting.": "Açılışta başlatma ayarı değiştirilemedi.",
    "Could not restart Blackboard Sync; quit it and open it again.":
        "Blackboard Sync yeniden başlatılamadı; uygulamadan çıkıp yeniden açın.",
    "Sign out?": "Hesaptan çıkış yapılsın mı?",
    "All sign-in data is removed; you will need to enter your school details again to sign in. Your downloaded "
    "files are kept.":
        "Tüm giriş verileri silinir; yeniden giriş yaparken okul bilgilerinizi tekrar girmeniz gerekir. "
        "İndirilen dosyalarınız korunacak.",
    "Could not sign out.": "Hesaptan çıkış yapılamadı.",
    "The update cannot be installed now": "Güncelleme şimdi yüklenemiyor",
    "Later": "Daha sonra",
    "The {folder} folder does not exist yet; sync first.": "{folder} klasörü henüz yok; önce senkronize edin.",
    "Sign out": "Çıkış yap",
    "Cancel": "Vazgeç",
    "Could not save the update: {error}": "Güncelleme kaydedilemedi: {error}",
    "Could not save the course choice: {error}": "Ders seçimi kaydedilemedi: {error}",
    "Could not save the settings: {error}": "Ayarlar kaydedilemedi: {error}",
    "timed out": "zaman aşımı",
    "Upcoming deadlines": "Yaklaşan teslim tarihleri",
    "The sync took too long and was stopped.": "Senkron çok uzun sürdü ve durduruldu.",
    "exit status {code}": "çıkış kodu {code}",
    "Could not start the menu bar app: {error}": "Menü çubuğu uygulaması başlatılamadı: {error}",
    "Blackboard Sync is running in the background": "Blackboard Sync arka planda çalışıyor",
    "Right-click the Blackboard Sync icon next to the clock for the menu. If you don't see it, click the ^ "
    "arrow that shows hidden icons.":
        "Menü için saatin yanındaki Blackboard Sync simgesine sağ tıklayın. Simge görünmüyorsa gizli "
        "simgeleri gösteren ^ okuna tıklayın.",
    "Wait for the running job to finish before updating, then try again.":
        "Güncellemeden önce çalışan işlemin tamamlanmasını bekleyin; sonra tekrar deneyin.",
    "Could not open the announcement.": "Duyuru açılamadı.",
    "The file or folder does not exist yet; sync first.": "Dosya veya klasör henüz yok; önce senkronize edin.",
    "Could not open the file or folder.": "Dosya veya klasör açılamadı.",
    "Blackboard Sync stopped because of an unexpected error.": "Blackboard Sync beklenmeyen bir hata nedeniyle durdu.",
    "The details are in this file:\n{path}": "Ayrıntılar bu dosyada:\n{path}",

    # The main window
    "Applications or Launchpad": "Uygulamalar klasöründen veya Launchpad'den",
    "the Start menu": "Başlat menüsünden",
    "Uninstall": "Kaldır",
    "The folder whose files go to the Trash:": "Çöp Sepeti'ne taşınacak dosyaların klasörü:",
    "The folder whose files go to the Recycle Bin:": "Geri Dönüşüm Kutusu'na taşınacak dosyaların klasörü:",
    "Open the downloaded note": "İndirilen notu aç",
    "Open in Blackboard": "Blackboard'da aç",
    "Get started": "Başlangıç",
    "Home": "Ana sayfa",
    "Sync activity": "Senkron etkinliği",
    "Settings": "Ayarlar",
    "Your course files start here.": "Ders dosyalarınız burada başlayacak.",
    "Connect your Blackboard account and your course files come to this computer by themselves; no more "
    "checking the site every time.":
        "Blackboard hesabınıza bağlanın, ders dosyalarınız kendiliğinden bu bilgisayara insin; siteyi her "
        "seferinde kontrol etmenize gerek kalmasın.",
    "Let's get started": "Başlayalım",
    "Open folder": "Klasörü aç",
    "NEW": "YENİ",
    "Update": "Güncelle",
    "Update to get the latest version.": "En yeni sürüme geçmek için güncelleyin.",
    "Syncing": "Senkron sürüyor",
    "Session expired": "Oturum sona erdi",
    "Not signed in": "Giriş yapılmadı",
    "Waiting for sign-in": "Giriş bekleniyor",
    "Not synced yet": "Henüz senkronize edilmedi",
    "Downloading your files for the first time…": "Dosyalarınız ilk kez indiriliyor…",
    "Unsaved changes": "Kaydedilmemiş değişiklikler",
    "View all": "Tümünü gör",
    "Open": "Aç",
    "Show in folder": "Klasörde göster",
    "Recent downloads": "Son indirilenler",
    "Open calendar": "Takvimi aç",
    "No upcoming deadlines.": "Yaklaşan teslim yok.",
    "Nothing downloaded yet.": "Henüz indirilen bir şey yok.",
    "Pause": "Duraklat",
    "Up to date": "Güncel",
    "Syncing…": "Senkronize ediliyor…",
    "Paused": "Duraklatıldı",
    "Sign-in needed": "Giriş gerekli",
    "Sync did not finish": "Senkron tamamlanamadı",
    "Sync did not finish: {error}": "Senkron tamamlanamadı: {error}",
    "Name": "Ad",
    "File size": "Dosya boyutu",
    "Status": "Durum",
    "Good morning": "Günaydın",
    "Good afternoon": "İyi günler",
    "Good evening": "İyi akşamlar",
    "{greeting}, {name}": "{greeting}, {name}",
    "No deadlines this week": "Bu hafta teslim tarihi yok",
    "{n} deadline this week": "Bu hafta {n} teslim tarihi",
    "{n} deadlines this week": "Bu hafta {n} teslim tarihi",
    "{n} deadline today": "Bugün {n} teslim tarihi",
    "{n} deadlines today": "Bugün {n} teslim tarihi",
    "{n} this week": "bu hafta {n}",
    "Choose your school and folder": "Okulunuzu ve klasörünüzü seçin",
    "You decide where the files are saved.": "Dosyaların nereye kaydedileceğini siz belirleyin.",
    "Sign in to Blackboard": "Blackboard'a giriş yapın",
    "Your school's sign-in page opens. The first sync starts after you sign in.":
        "Okulunuzun giriş ekranı açılır. Girişten sonra ilk senkron başlar.",
    "Your files stay up to date": "Dosyalarınız kendiliğinden güncellensin",
    "Every hour by default. You can change how often in Settings.":
        "Varsayılan olarak her saat. Sıklığı Ayarlar'dan değiştirebilirsiniz.",
    "You can close this window. To see it again, open Blackboard Sync from {where}.":
        "Bu pencereyi kapatabilirsiniz. Tekrar görmek için Blackboard Sync'i {where} açmanız yeterli.",
    "Last synced: {time}": "Son senkron: {time}",
    "Last attempt: {time}": "Son deneme: {time}",
    "Downloading…": "İndiriliyor…",
    "Blackboard Sync {version} is ready": "Blackboard Sync {version} hazır",
    "Your internet connection seems unstable": "İnternet bağlantınız dengesiz görünüyor",
    "syncing": "senkronize ediliyor",
    "not syncing": "senkronize edilmiyor",

    # The menu and the app's state
    "Sync now": "Şimdi senkronize et",
    "Sign in": "Giriş yap",
    "Waiting for sign-in…": "Giriş bekleniyor…",
    "⚠ Session expired — Sign in": "⚠ Oturum sona erdi — Giriş yap",
    "Nothing new yet": "Henüz yeni bir şey yok",
    "Pause syncing": "Senkronu duraklat",
    "Resume syncing": "Senkronu sürdür",
    "Settings…": "Ayarlar…",
    "Quit": "Çık",
    "automatic sync off": "otomatik senkron kapalı",
    "Check now": "Şimdi denetle",
    "Checking for updates…": "Güncellemeler denetleniyor…",
    "Downloading update…": "Güncelleme indiriliyor…",
    "Successfully downloaded": "Başarıyla indirildi",
    "Updated": "Güncellendi",
    "Note saved": "Not kaydedildi",
    "Note updated": "Not güncellendi",
    "Announcement saved": "Duyuru kaydedildi",
    "Announcement updated": "Duyuru güncellendi",
    "Waiting for you to sign in in the browser…": "Tarayıcıda giriş yapmanız bekleniyor…",
    "Waiting for you to sign in in the window that opened…": "Açılan pencerede giriş yapmanız bekleniyor…",
    "Waiting for you to sign in in {browser}…": "{browser} penceresinde giriş yapmanız bekleniyor…",
    "new file": "yeni dosya",
    "new files": "yeni dosya",
    "updated file": "güncellenen dosya",
    "updated files": "güncellenen dosya",
    "new note": "yeni not",
    "new notes": "yeni not",
    "updated note": "güncellenen not",
    "updated notes": "güncellenen not",
    "new announcement": "yeni duyuru",
    "new announcements": "yeni duyuru",
    "updated announcement": "güncellenen duyuru",
    "updated announcements": "güncellenen duyuru",
    "large file not downloaded": "büyük dosya indirilmedi",
    "large files not downloaded": "büyük dosya indirilmedi",
    "nothing new": "yeni bir şey yok",
    "{n} file": "{n} dosya",
    "{n} files": "{n} dosya",
    "{n} warning": "{n} uyarı",
    "{n} file could not be downloaded": "{n} dosya indirilemedi",
    "{n} files could not be downloaded": "{n} dosya indirilemedi",
    "{n} course could not be read": "{n} ders okunamadı",
    "{n} courses could not be read": "{n} ders okunamadı",
    "Something went wrong during the last sync": "Son senkronda bir sorun oluştu",
    "{n} warnings": "{n} uyarı",
    "({n} new)": "({n} yeni)",
    "No files were moved.": "Hiçbir dosya taşınmadı.",
    "{files} moved to the new folder.": "{files} yeni klasöre taşındı.",
    "{files} moved to the {folder} folder.": "{files} {folder} klasörüne taşındı.",
    "{files} could not be moved and stayed in the old folder.": "{files} taşınamadı ve eski klasörde kaldı.",
    "{files} could not be moved and stayed where they were.": "{files} taşınamadı ve eski yerinde kaldı.",
    "Open {folder} folder": "{folder} klasörünü aç",
    "Blackboard: new content": "Blackboard: yeni içerik",
    "Click to download the new version.": "Yeni sürümü indirmek için tıklayın.",
    "Blackboard session expired": "Blackboard oturumu sona erdi",
    "Choose “Sign in” in the menu to get new files.": "Yeni dosyaları almak için menüden “Giriş yap”ı seçin.",
    "Some files could not be moved": "Bazı dosyalar taşınamadı",
    "Another sync is running; trying again shortly.": "Başka bir senkron sürüyor; birazdan tekrar denenecek.",
    "Another sync is running; the files will be moved shortly.":
        "Başka bir senkron sürüyor; dosyalar birazdan taşınacak.",
    "Sign in for the new school.": "Yeni okul için giriş yapın.",
    "not synced yet": "henüz senkronize edilmedi",
    "synced at {time}": "{time} senkronize edildi",
    "tried at {time}": "{time} denendi",
    "tried at {time} · error": "{time} denendi · hata",
    "next: {time}": "sonraki: {time}",
    "soon": "birazdan",
    "Checking for new content…": "Yeni içerik kontrol ediliyor…",
    "Moving files to the new folder…": "Dosyalar yeni klasöre taşınıyor…",
    "Moving files to the {folder} folder…": "Dosyalar {folder} klasörüne taşınıyor…",
    "Choose “{settings}” to finish setting up": "Kurulumu tamamlamak için “{settings}” seçeneğini seçin",
    "Blackboard Sync {version} is ready — Update": "Blackboard Sync {version} hazır — Güncelle",
    "Blackboard Sync is up to date": "Blackboard Sync güncel",
    "You have the latest version ({version}).": "Kullandığınız sürüm ({version}) en yenisi.",
    "Your settings and downloaded course files were kept.": "Ayarlarınız ve indirdiğiniz ders dosyaları korundu.",
    "Files moved": "Dosyalar taşındı",
    "Files moved to the {folder} folder": "Dosyalar {folder} klasörüne taşındı",
    "Could not check for updates": "Güncellemeler denetlenemedi",
    "Check your internet connection and try again later.":
        "İnternet bağlantınızı kontrol edin ve daha sonra tekrar deneyin.",
    "Blackboard Sync {version} could not be put in place; version {current} is still in use.":
        "Blackboard Sync {version} yerine konamadı; {current} sürümü kullanılmaya devam ediyor.",
    "Blackboard Sync was updated to {version}": "Blackboard Sync {version} sürümüne güncellendi",
    "Update available: {version} — Update": "Güncelleme var: {version} — Güncelle",
    "Could not move the files: {error}": "Dosyalar taşınamadı: {error}",
    "Sign-in did not finish: {error}": "Giriş tamamlanamadı: {error}",
    "No courses yet": "Henüz ders yok",
    "Blackboard: no courses found": "Blackboard: ders bulunamadı",
    "no courses found": "ders bulunamadı",

    # Settings
    "Automatic sync": "Otomatik senkron",
    "Every 30 minutes": "30 dakikada bir",
    "Every hour": "Saatte bir",
    "Every 3 hours": "3 saatte bir",
    "Only manually": "Yalnızca elle",
    "Language": "Dil",
    "Danger zone": "Tehlikeli bölge",
    "How often Blackboard is checked for new files.": "Blackboard'da yeni dosyaların ne sıklıkla aranacağı.",
    "Keeps syncing in the background after you sign in to the computer.":
        "Bilgisayarda oturum açtığınızda arka planda senkronize etmeye devam eder.",
    "Looks for a new version once a day.": "Günde bir kez yeni sürüm arar.",
    "Uninstall Blackboard Sync": "Blackboard Sync'i kaldır",
    "Restart Blackboard Sync to change the language?": "Dili değiştirmek için Blackboard Sync yeniden başlatılsın mı?",
    "The new language is used once the app starts again.": "Yeni dil, uygulama yeniden başladığında kullanılır.",
    "Restart now": "Şimdi yeniden başlat",
    "Account": "Hesap",
    "Folder": "Klasör",
    "Sync": "Senkron",
    "Updates": "Güncellemeler",
    "Your school's Blackboard address": "Okulunuzun Blackboard adresi",
    "School name or https://blackboard.school.edu": "Okul adı veya https://blackboard.okul.edu.tr",
    "If you change the address you need to sign in again for the new school.":
        "Adresi değiştirirseniz yeni okul için tekrar giriş yapmanız gerekir.",
    "Folder to save files in": "Dosyaların kaydedileceği klasör",
    "Files are saved in the University folder inside the folder you choose.":
        "Dosyalar seçtiğiniz klasörün içindeki University klasörüne kaydedilir.",
    "If you change the folder you can move the downloaded files to the new one or download them again.":
        "Klasörü değiştirirseniz indirilmiş dosyaları yeni klasöre taşımayı ya da yeniden indirmeyi "
        "seçebilirsiniz.",
    "Start when the computer starts": "Bilgisayar açılınca başlat",
    "Check for updates automatically": "Güncellemeleri otomatik denetle",
    "Automatic re-sign-in": "Otomatik yeniden giriş",
    "Keeps your session alive and signs in again in the background when your school allows it. Your password is never stored.":
        "Oturumunuzu açık tutar ve okulunuz izin verdiğinde arka planda yeniden giriş yapar. Parolanız asla saklanmaz.",
    "Session refreshed automatically": "Oturum otomatik yenilendi",
    "Could not refresh the session without you: {reason}": "Oturum sizsiz yenilenemedi: {reason}",
    "Another sign-in is in progress; try again in a minute.": "Başka bir giriş sürüyor; bir dakika sonra yeniden deneyin.",
    "Choose…": "Seç…",
    "Use this folder": "Bu klasörü kullan",
    "Choose the folder to save your course files in.": "Ders dosyalarının kaydedileceği klasörü seçin.",
    "Save": "Kaydet",
    "Wait for the running job to finish first.": "Önce çalışan işlemin tamamlanmasını bekleyin.",
    "The folder was not changed.": "Klasör değiştirilmedi.",
    "What should happen to the downloaded files?": "İndirilen dosyalar ne olsun?",
    "Move": "Taşı",
    "Download again": "Yeniden indir",
    "“{folder}” holds {n} file downloaded from Blackboard.":
        "“{folder}” klasöründe Blackboard'dan indirilmiş {n} dosya var.",
    "“{folder}” holds {n} files downloaded from Blackboard.":
        "“{folder}” klasöründe Blackboard'dan indirilmiş {n} dosya var.",
    "{move}: the files are moved to “{folder}”, not downloaded again. Files you added yourself stay in the old "
    "folder.":
        "{move}: dosyalar “{folder}” klasörüne taşınır, yeniden indirilmez. Kendi eklediğiniz dosyalar eski "
        "klasörde kalır.",
    "{redownload}: the files are downloaded again into the new folder; the old folder is not touched.":
        "{redownload}: dosyalar yeni klasöre yeniden indirilir; eski klasöre dokunulmaz.",
    "Checking…": "Denetleniyor…",
    "Your session expired; sign in again.": "Oturum sona erdi; tekrar giriş yapın.",
    "Not signed in yet.": "Henüz giriş yapılmadı.",
    "Version {version}": "Sürüm {version}",
    "Signed in as {name}": "Giriş yapıldı: {name}",
    "Update to {version}": "{version} sürümüne güncelle",
    "Enter a valid address, for example https://blackboard.school.edu":
        "Geçerli bir adres yazın, örneğin https://blackboard.okul.edu.tr",
    "Enter your school's Blackboard address.": "Okulunuzun Blackboard adresini yazın.",
    "The address must start with https://.": "Adres https:// ile başlamalı.",
    "Choose the folder to save the files in.": "Dosyaların kaydedileceği klasörü seçin.",
    "Enter the folder's full path, for example ~/Documents/University":
        "Klasörü tam yoluyla yazın, örneğin ~/Documents/University",
    "This path is not a folder.": "Bu yol bir klasör değil.",

    # The sync report
    "Would sync {n} course(s) for {terms} into {folder}":
        "{terms} için {n} ders {folder} klasörüne senkronize edilecekti",
    "Synced {n} course(s) for {terms} into {folder}": "{terms} için {n} ders {folder} klasörüne senkronize edildi",
    "Nothing new.": "Yeni bir şey yok.",
    "no changes": "değişiklik yok",
    "Moved {n} file(s) into {folder}": "{n} dosya {folder} klasörüne taşındı",
    "{n} file(s) could not be moved and stayed where they were:": "{n} dosya taşınamadı ve eski yerinde kaldı:",
    "no term": "dönem yok",
    "{n} course(s) had changes.": "{n} derste değişiklik var.",

    # The sync
    "Could not read {name} ({error}); moved it to {saved} and continued with an empty state. Files already on "
    "disk that match Blackboard's copy are kept as they are, not duplicated.":
        "{name} okunamadı ({error}); {saved} adıyla kenara alındı ve boş bir kayıtla devam edildi. Diskte "
        "Blackboard'daki kopyayla aynı olan dosyalar olduğu gibi korunur, ikinci kez indirilmez.",
    "Could not read {name} ({error}); it would be set aside on a real sync.":
        "{name} okunamadı ({error}); gerçek bir senkronda kenara alınacak.",
    "Blackboard did not identify the signed-in user.": "Blackboard giriş yapan kullanıcıyı tanımlamadı.",
    "Another blackboard-sync run is already in progress.": "Başka bir blackboard-sync çalışması zaten sürüyor.",
    "Kept folder {old}: could not rename it to {new} because that folder already exists. Move your files into "
    "one of them to finish.":
        "{old} klasörü korundu: {new} olarak yeniden adlandırılamadı, çünkü o klasör zaten var. Tamamlamak "
        "için dosyalarınızı bunlardan birine taşıyın.",
    "Kept folder {old}: could not rename it to {new} ({error}).":
        "{old} klasörü korundu: {new} olarak yeniden adlandırılamadı ({error}).",
    "Could not read course content: {error}": "Ders içeriği okunamadı: {error}",
    "Could not sync announcements: {error}": "Duyurular senkronize edilemedi: {error}",
    "Could not read due dates: {error}": "Teslim tarihleri okunamadı: {error}",
    "Could not read term {term}; using its id as folder name.":
        "{term} dönemi okunamadı; klasör adı olarak kimliği kullanılıyor.",
    "Skipped course {course}: {error}": "{course} dersi atlandı: {error}",
    "Could not open folder {name}: {error}": "{name} klasörü açılamadı: {error}",
    "Skipped {name}: {error}": "{name} atlandı: {error}",

    # Uninstalling
    "Uninstall Blackboard Sync?": "Blackboard Sync kaldırılsın mı?",
    "Uninstall app…": "Uygulamayı kaldır…",
    "Also delete the downloaded course files": "İndirilmiş ders dosyalarını da sil",
    "The app and all of its records, logs, settings and sign-in data are removed, and so is its start-at-login "
    "entry. Downloaded course files are kept unless you tick this option.":
        "Uygulama, tüm uygulama kayıtları, günlükler, ayarlar ve giriş verileri kaldırılır. Bilgisayar açılınca "
        "başlatma kaydı da silinir. İndirilmiş ders dosyaları bu seçeneği işaretlemediğiniz sürece korunur.",
    "Wait for the sync or the folder move to finish before uninstalling.":
        "Kaldırmadan önce senkronizasyonun veya klasör taşıma işleminin tamamlanmasını bekleyin.",
    "You can uninstall Blackboard Sync from Windows Settings → Apps.":
        "Blackboard Sync'i Windows Ayarlar → Uygulamalar bölümünden kaldırabilirsiniz.",
    "Remove the app's files yourself.": "Uygulama dosyalarını elle kaldırın.",
    "The download records could not be read; the course files were kept to be safe.":
        "İndirme kayıtları okunamadı; güvenlik için ders dosyaları korundu.",
    "The app data folder contains the download folder or the home folder; uninstall cancelled.":
        "Uygulama veri klasörü indirme klasörünü veya ev klasörünü içeriyor; kaldırma iptal edildi.",
    "Quit Blackboard Sync first, or use Uninstall app… in its settings.":
        "Önce Blackboard Sync'ten çıkın veya ayarlarındaki Uygulamayı kaldır… seçeneğini kullanın.",
    "A lock file is a link; the app could not be removed safely.":
        "Kilit dosyası bir bağlantı; güvenli kaldırma yapılamadı.",
    "The uninstaller could not be started. Uninstall Blackboard Sync from Windows Settings → Apps; if needed, "
    "delete this folder yourself: {path}":
        "Uygulama kaldırıcısı başlatılamadı. Windows Ayarlar → Uygulamalar bölümünden Blackboard Sync'i "
        "kaldırın; gerekirse bu klasörü elle silin: {path}",
    "The app could not be removed; delete it yourself: {error}": "Uygulama kaldırılamadı; uygulamayı elle silin: {error}",
    "Could not move an empty folder to the Trash: {path} ({error})":
        "Boş klasör Çöp Sepeti'ne taşınamadı: {path} ({error})",
    "Could not delete a lock file: {name} ({error})": "Kilit dosyası silinemedi: {name} ({error})",
    "The app could not be moved to the Trash. Delete it in Finder yourself: {path}":
        "Uygulama Çöp Sepeti'ne taşınamadı. Finder'da bu uygulamayı elle silin: {path}",
    "Could not move a file to the Trash: {path} ({error})": "Dosya Çöp Sepeti'ne taşınamadı: {path} ({error})",
    "Could not clear the sign-in data: {error}": "Giriş verileri temizlenemedi: {error}",
    "Could not remove the start-at-login entry: {error}": "Açılışta başlatma kaydı silinemedi: {error}",
    "Could not clear the app data folder: {path} ({error})": "Uygulama veri klasörü temizlenemedi: {path} ({error})",
    "Could not move the course files to the Trash: {error}": "Ders dosyaları Çöp Sepeti'ne taşınamadı: {error}",
    "Could not delete app data: {path}": "Uygulama verisi silinemedi: {path}",
    "The Recycle Bin API could not be loaded; the file was kept.":
        "Geri Dönüşüm Kutusu API'si yüklenemedi; dosya korundu.",
    "The file could not be moved to the Recycle Bin; it was kept.":
        "Dosya Geri Dönüşüm Kutusu'na taşınamadı; dosya korundu.",
    "The file cannot be recycled; permanent deletion was cancelled.":
        "Dosya geri dönüştürülemiyor; kalıcı silme iptal edildi.",
    "The Recycle Bin operation failed: {error}": "Geri Dönüşüm Kutusu işlemi başarısız: {error}",

    # Updates
    "The update cannot be installed while a sync or a folder move runs; try again once it has finished.":
        "Senkronizasyon veya klasör taşıma sürerken güncelleme yüklenemez; tamamlandıktan sonra tekrar deneyin.",
    "the current version is kept.": "mevcut sürüm korunuyor.",
    "Blackboard Sync runs from its disk image, so it cannot update itself.":
        "Blackboard Sync disk görüntüsünden çalıştığı için kendini güncelleyemiyor.",
    "macOS runs Blackboard Sync from a temporary location, so the app cannot update itself.":
        "macOS, Blackboard Sync'i geçici bir konumdan çalıştırdığı için uygulama kendini güncelleyemiyor.",
    "The folder Blackboard Sync is in cannot be written to, so the app cannot update itself.":
        "Blackboard Sync'in bulunduğu klasöre yazılamadığı için uygulama kendini güncelleyemiyor.",
    "This version is unsigned, so the update cannot be verified and installed automatically.":
        "Bu sürüm imzasız olduğu için güncelleme otomatik doğrulanıp yüklenemiyor.",
    "The update's disk image could not be opened;": "Güncellemenin disk görüntüsü açılamadı;",
    "Blackboard Sync was not found in the disk image;": "Disk görüntüsünde Blackboard Sync bulunamadı;",
    "The downloaded update is not the expected Blackboard Sync version;":
        "İndirilen güncelleme beklenen Blackboard Sync sürümü değil;",
    "The update's signature is not valid;": "Güncellemenin imzası geçersiz;",
    "The update is not signed by the Blackboard Sync developer;":
        "Güncelleme Blackboard Sync geliştiricisi tarafından imzalanmamış;",
    "The update is not notarized by Apple;": "Güncelleme Apple tarafından onaylanmamış (notarization);",
    "The new version could not be copied;": "Yeni sürüm kopyalanamadı;",
    "The update could not be started;": "Güncelleme başlatılamadı;",
    "Updates are installed through the Microsoft Store.": "Güncellemeler Microsoft Store üzerinden yüklenir.",
    "The update could not be verified.": "Güncelleme doğrulanamadı.",
    "The update does not come from this app's page; it was not downloaded.":
        "Güncelleme bu uygulamanın sayfasından gelmiyor; indirilmedi.",
    "The downloaded update could not be verified; it was not installed.":
        "İndirilen güncelleme doğrulanamadı; yüklenmedi.",
    "The update could not be downloaded; check your internet connection.":
        "Güncelleme indirilemedi; internet bağlantınızı kontrol edin.",
    "The update could not be downloaded.": "Güncelleme indirilemedi.",
    'Google Calendar needs to be reconnected': 'Google Takvim bağlantısının yenilenmesi gerekiyor',
    'Google Calendar authorization state did not match.': 'Google Takvim yetkilendirme durumu eşleşmedi.',
    'Google Calendar authorization was cancelled.': 'Google Takvim yetkilendirmesi iptal edildi.',
    'Google Calendar operation was cancelled.': 'Google Takvim işlemi iptal edildi.',
    'Set BBSYNC_GOOGLE_CLIENT_ID to your Desktop OAuth client ID.': 'BBSYNC_GOOGLE_CLIENT_ID değişkenine Masaüstü OAuth istemci kimliğinizi yazın.',
    'A Google Calendar operation is already running.': 'Bir Google Takvim işlemi zaten çalışıyor.',
    'Could not access the Google Calendar credential store.': 'Google Takvim kimlik bilgisi deposuna erişilemedi.',
    'Could not open the browser for Google Calendar.': 'Google Takvim için tarayıcı açılamadı.',
    'The saved Google Calendar is not a dedicated secondary calendar.': 'Kayıtlı Google Takvim, uygulamaya ayrılmış ikincil bir takvim değil.',
    'Sync Blackboard successfully before syncing Google Calendar.': 'Google Takvim senkronizasyonundan önce Blackboard senkronizasyonunu tamamlayın.',
    'Google Calendar sync failed.': 'Google Takvim senkronizasyonu başarısız oldu.',
    'Could not reach Google Calendar.': 'Google Takvim’e ulaşılamadı.',
    'Google Calendar authorization timed out.': 'Google Takvim yetkilendirmesi zaman aşımına uğradı.',
    'You can close this browser window and return to Blackboard Sync.': 'Bu tarayıcı penceresini kapatıp Blackboard Sync’e dönebilirsiniz.',
    'This event is managed by Blackboard Sync.': 'Bu etkinlik Blackboard Sync tarafından yönetilir.',
    'Google Calendar operation failed.': 'Google Takvim işlemi başarısız oldu.',
    'Disconnect Google Calendar?': 'Google Takvim bağlantısı kesilsin mi?',
    'Access will be revoked and local Calendar connection data removed.': 'Erişim iptal edilecek ve yerel Takvim bağlantı verileri silinecek.',
    'Disconnect': 'Bağlantıyı kes',
    'Also delete the Blackboard Deadlines calendar from Google': 'Blackboard Deadlines takvimini Google’dan da sil',
    'Reconnect': 'Yeniden bağlan',
    'Google Calendar error': 'Google Takvim hatası',
    'Not connected': 'Bağlı değil',
    'Connect to see Blackboard deadlines in Google Calendar.': 'Blackboard teslim tarihlerini Google Takvim’de görmek için bağlanın.',
    'Connect Google Calendar': 'Google Takvim’e bağlan',
    'Google Calendar operation in progress…': 'Google Takvim işlemi sürüyor…',
    'You can cancel while authorization is waiting in the browser.': 'Tarayıcıda yetkilendirme beklenirken iptal edebilirsiniz.',
    'Connected': 'Bağlı',
    'Google Calendar': 'Google Takvim',
    'Calendar has not synced yet.': 'Takvim henüz senkronize edilmedi.',
    'Sends deadlines to a dedicated Blackboard Deadlines calendar. Your other calendars stay private.': 'Teslim tarihlerini ayrı bir Blackboard Deadlines takvimine gönderir. Diğer takvimleriniz gizli kalır.',
    'Sync calendar now': 'Takvimi şimdi senkronize et',
    'Disconnect Google Calendar': 'Google Takvim bağlantısını kes',
    'Last calendar sync: {time}': 'Son takvim senkronizasyonu: {time}',
    "Google Calendar returned an invalid response.": "Google Takvim geçersiz bir yanıt döndürdü.",
    "Google requires this Desktop client's secret. Set BBSYNC_GOOGLE_CLIENT_SECRET locally and connect again.": "Google bu Masaüstü istemcisinin secret değerini istiyor. BBSYNC_GOOGLE_CLIENT_SECRET değişkenini yerel olarak ayarlayıp yeniden bağlanın.",
    "The calendar's saved ID is missing. Delete the existing Blackboard Deadlines calendar in Google Calendar settings.": 'Takvimin kayıtlı kimliği eksik. Mevcut Blackboard Deadlines takvimini Google Takvim ayarlarından silin.',
    'Please wait for the calendar operation to finish.': 'Takvim işleminin tamamlanmasını bekleyin.',
    # Settings → Appearance (the Windows window)
    "Appearance": "Görünüm",
    "Theme": "Tema",
    "System follows the light or dark mode chosen in Windows.": "Sistem, Windows'ta seçili açık veya koyu modu izler.",
    "System": "Sistem",
    "Light": "Açık",
    "Dark": "Koyu",

    # Settings → AI assistant (ai_launcher)
    "AI assistant": "Yapay zekâ asistanı",
    "Continue my last session in this folder": "Bu klasördeki son oturumumdan devam et",
    "When it is off, a new session starts every time.": "Kapalıyken her seferinde yeni bir oturum başlar.",
    "The app only opens a terminal in your course folder. The AI tool runs with your own account and its own "
    "rules.":
        "Uygulama yalnızca ders klasörünüzde bir terminal açar. Yapay zekâ aracı kendi hesabınız ve kendi "
        "kurallarıyla çalışır.",
    "No earlier session here, starting a new one.": "Burada önceki oturum yok, yeni bir oturum başlıyor.",
    "AI study session": "Yapay zekâ ile çalış",
    "Click a tool to open {term}, continuing your last session there.":
        "Bir araca tıklayın: {term} açılır, oradaki son oturumunuz sürer.",
    "Click a tool to open {term} in a new session.":
        "Bir araca tıklayın: {term} yeni bir oturumla açılır.",
    "Looking for AI tools…": "Yapay zekâ araçları aranıyor…",
    "Terminal": "Terminal",
    "The terminal app that opens for AI tools.": "Yapay zekâ araçlarının açılacağı terminal uygulaması.",
    "Command Prompt": "Komut İstemi",
    "No AI tool is installed. Install Claude Code, Gemini CLI, Codex or Antigravity, then try again.":
        "Kurulu bir yapay zekâ aracı yok. Claude Code, Gemini CLI, Codex veya Antigravity'yi kurup yeniden deneyin.",
    "{name} wasn't found. Using {default} instead.": "{name} bulunamadı. Onun yerine {default} kullanılıyor.",
    "Open in {name}": "{name} ile aç",
    "Opening…": "Açılıyor…",
    "{name} is not installed. Install it, then try again.": "{name} kurulu değil. Kurup yeniden deneyin.",
    "How to install": "Nasıl kurulur",
    "Try again": "Yeniden dene",
    "The {term} folder isn't there yet. Sync first.": "{term} klasörü henüz yok. Önce eşitleyin.",
    "Could not open a terminal: {error}": "Terminal açılamadı: {error}",
    "Could not open a terminal.": "Terminal açılamadı.",
    "Open {name} in {term}": "{term} klasöründe {name} aç",

    # NotebookLM
    "Sign in to Google again to keep adding files.": "Dosya eklemek için Google'da yeniden oturum açın.",
    "Disconnect Gemini Notebook?": "Gemini Notebook bağlantısı kesilsin mi?",
    "The Google session is deleted from this computer. Files already in Gemini Notebook stay there, and new ones "
    "are no longer added.":
        "Google oturumu bu bilgisayardan silinir. Gemini Notebook'taki dosyalar orada kalır, "
        "yenileri artık eklenmez.",
    "Connect Gemini Notebook": "Gemini Notebook'u bağla",
    "Your course files are added after each sync.": "Ders dosyalarınız her senkrondan sonra eklenir.",
    "Checking what is already in Gemini Notebook…": "Gemini Notebook'ta nelerin olduğuna bakılıyor…",
    "Sign in to Google in the browser window.": "Tarayıcı penceresinde Google'da oturum açın.",
    "Adding {done} of {total}: {file}": "Ekleniyor {done}/{total}: {file}",
    "Gemini Notebook is reading the new files…": "Gemini Notebook yeni dosyaları okuyor…",
    "All your files are already in Gemini Notebook": "Tüm dosyalarınız zaten Gemini Notebook'ta",
    "Checking the connection…": "Bağlantı kontrol ediliyor…",
    "Google took the sign-in, but Gemini Notebook did not open. Try again.":
        "Google girişi kabul etti ama Gemini Notebook açılmadı. Yeniden deneyin.",
    "{n} new file added to your notebooks": "Defterlerinize {n} yeni dosya eklendi",
    "{n} new files added to your notebooks": "Defterlerinize {n} yeni dosya eklendi",
    "No new files were added": "Yeni dosya eklenmedi",
    "Last checked: {time}": "Son kontrol: {time}",
    "{n} course blocked": "{n} ders engellendi",
    "{n} courses blocked": "{n} ders engellendi",
    "{n} failed": "{n} başarısız",
    "Add new files to Gemini Notebook after each sync": "Her senkrondan sonra yeni dosyaları Gemini Notebook'a ekle",
    "Disconnect Gemini Notebook": "Gemini Notebook bağlantısını kes",
    "Files in Gemini Notebook stay there.": "Gemini Notebook'taki dosyalar orada kalır.",
    "Unofficial connection: it may stop working if Google changes Gemini Notebook.":
        "Resmi olmayan bağlantı: Google Gemini Notebook'u değiştirirse çalışmayabilir.",
    "{course}: {n} over the {limit} source limit; nothing added.":
        "{course}: {limit} kaynak sınırı {n} aşıldı; hiçbir şey eklenmedi.",
    "{course}: several notebooks have this name, so it was skipped.":
        "{course}: bu ada sahip birden fazla not defteri var, bu yüzden atlandı.",
    "{n} file could not be added; the next sync tries again.":
        "{n} dosya eklenemedi; sonraki senkron yeniden deneyecek.",
    "{n} files could not be added; the next sync tries again.":
        "{n} dosya eklenemedi; sonraki senkron yeniden deneyecek.",
    "The browser did not start. If a sign-in window from an earlier attempt is still open, close it and try again.":
        "Tarayıcı başlatılamadı. Önceki denemeden kalan bir giriş penceresi açıksa kapatıp yeniden deneyin.",
    "Gemini Notebook needs Chrome, Edge or Brave to sign in to Google; install one and try again.":
        "Gemini Notebook, Google'da oturum açmak için Chrome, Edge veya Brave gerektirir; "
        "birini kurup yeniden deneyin.",

    # Store trial and purchase (licensing)
    "Purchases are not available in this build.": "Bu sürümde satın alma kullanılamıyor.",
    "Could not reach the Microsoft Store. Check your internet connection and try again.":
        "Microsoft Store'a ulaşılamadı. İnternet bağlantınızı kontrol edip yeniden deneyin.",
    "Could not complete the purchase in the Microsoft Store. Try again in a moment.":
        "Microsoft Store'daki satın alma tamamlanamadı. Biraz sonra yeniden deneyin.",
    "No purchase was found for this account yet.": "Bu hesap için henüz bir satın alma bulunamadı.",
    "Free trial ended": "Ücretsiz deneme sona erdi",
    "{n} minute left": "{n} dakika kaldı",
    "{n} minutes left": "{n} dakika kaldı",
    "{n} hour left": "{n} saat kaldı",
    "{n} hours left": "{n} saat kaldı",
    "{n} day left": "{n} gün kaldı",
    "{n} days left": "{n} gün kaldı",
    "Free trial · {remaining}": "Ücretsiz deneme · {remaining}",
    "Free trial": "Ücretsiz deneme",
    "Buy": "Satın al",
    "Buy for {price}": "Satın al ({price})",
    "Opening Store…": "Mağaza açılıyor…",
    "Your free trial has ended": "Ücretsiz deneme süreniz sona erdi",
    "Buy Blackboard Sync once ({price}) to keep syncing your courses. Your downloaded files are still in your folder.":
        "Derslerinizi senkronize etmeye devam etmek için Blackboard Sync'i bir kez satın alın ({price}). "
        "İndirdiğiniz dosyalar klasörünüzde duruyor.",
    "Buy Blackboard Sync once to keep syncing your courses. Your downloaded files are still in your folder.":
        "Derslerinizi senkronize etmeye devam etmek için Blackboard Sync'i bir kez satın alın. "
        "İndirdiğiniz dosyalar klasörünüzde duruyor.",
    "I already bought it": "Zaten satın aldım",

    # Mac App Store (App Sandbox, folder bookmark, copy-command, demo mode)
    "Choose a folder…": "Bir klasör seçin…",
    "Choose the folder using “Choose…” so macOS grants access to it.":
        "macOS'un erişim izni verebilmesi için klasörü “Seç…” düğmesiyle seçin.",
    "To start AI tools in your terminal, Blackboard Sync needs its helper in this folder. Click Install without changing the folder.":
        "AI araçlarını terminalinizde başlatmak için Blackboard Sync'in yardımcısının bu klasörde olması gerekir. Klasörü değiştirmeden Yükle'ye tıklayın.",
    "Install":
        "Yükle",
    "The helper did not answer.":
        "Yardımcı yanıt vermedi.",
    "The helper must go in the folder the window opened at. Click Set up and then Install without changing the folder.":
        "Yardımcı, pencerenin açıldığı klasöre yüklenmelidir. Kur'a tıklayın, ardından klasörü değiştirmeden Yükle'ye tıklayın.",
    "Could not install the helper: {error}":
        "Yardımcı yüklenemedi: {error}",
    "The helper is not installed.":
        "Yardımcı yüklü değil.",
    "Could not find the folder for the helper.":
        "Yardımcının klasörü bulunamadı.",
    "Set up…":
        "Kur…",
    "Copy command instead":
        "Bunun yerine komutu kopyala",
    "To start {name} in your terminal, Blackboard Sync needs its helper, once. Click Set up, then Install in the window that opens.":
        "{name} aracını terminalinizde başlatmak için Blackboard Sync'in yardımcısı bir kez kurulmalıdır. Kur'a, ardından açılan pencerede Yükle'ye tıklayın.",
    "The first time you click a tool on Home, the app asks you to install its small helper, which opens the terminal for it.":
        "Ana sayfada bir araca ilk tıkladığınızda uygulama, terminali sizin için açan küçük yardımcısını yüklemenizi ister.",
    "Command copied. Paste it in your terminal and press Enter.":
        "Komut kopyalandı. Terminale yapıştırın ve Enter’a basın.",
    "Could not copy the command.": "Komut kopyalanamadı.",
    # Gemini Notebook through Safari (Mac App Store build)
    "Opening Gemini Notebook in Safari…": "Gemini Notebook Safari'de açılıyor…",
    "Set up in Safari": "Safari'de kur",
    "Turn on the Safari extension": "Safari uzantısını açın",
    "Safari > Settings > Extensions > Blackboard Sync": "Safari > Ayarlar > Uzantılar > Blackboard Sync",
    "Allow it on notebook.google.com": "notebook.google.com'da izin verin",
    "Click Blackboard Sync in Safari's toolbar: Always Allow":
        "Safari araç çubuğunda Blackboard Sync'e tıklayın: Her Zaman İzin Ver",
    "Sign in to Google in Safari": "Safari'de Google'da oturum açın",
    "Set up":
        "Kur",
    "Setting up in Safari…":
        "Safari'de kuruluyor…",
    "Show setup":
        "Kurulumu göster",
    "Set up Gemini Notebook":
        "Gemini Notebook'u kur",
    "Blackboard Sync adds your course files to Gemini Notebook through Safari. Do these steps in order; each one ticks itself off when it is done.":
        "Blackboard Sync ders dosyalarınızı Safari üzerinden Gemini Notebook'a ekler. Bu adımları sırayla yapın; her biri tamamlanınca kendiliğinden işaretlenir.",
    "Blackboard Sync never sees your Google password. The extension works only on notebook.google.com.":
        "Blackboard Sync Google şifrenizi asla görmez. Uzantı yalnızca notebook.google.com'da çalışır.",
    "Gemini Notebook is ready":
        "Gemini Notebook hazır",
    "Press Sync now on the Gemini Notebook card whenever you want to add new course files. Safari opens and adds them.":
        "Yeni ders dosyalarını eklemek istediğinizde Gemini Notebook kartındaki Şimdi senkronize et'e basın. Safari açılır ve dosyaları ekler.",
    "Done":
        "Bitti",
    "Waiting for Safari…":
        "Safari bekleniyor…",
    "Open notebook.google.com":
        "notebook.google.com'u aç",
    "In Safari Settings > Extensions, tick the box next to “Blackboard Sync for Gemini Notebook”.":
        "Safari Ayarlar > Uzantılar'da “Blackboard Sync for Gemini Notebook” kutusunu işaretleyin.",
    "The extension is still off. Tick its box in the list, then come back to this window.":
        "Uzantı hâlâ kapalı. Listede kutusunu işaretleyin, sonra bu pencereye dönün.",
    "This test build's extension is not signed, so Safari hides it. In Safari, choose Settings > Advanced and tick “Show features for web developers”. Then, in Settings > Developer, tick “Allow unsigned extensions”. Safari forgets this every time it quits.":
        "Bu test sürümünün uzantısı imzalı değil, bu yüzden Safari onu gizler. Safari'de Ayarlar > Gelişmiş'i seçin ve “Web geliştiricileri için özellikleri göster” kutusunu işaretleyin. Sonra Ayarlar > Geliştirici'de “İmzalanmamış uzantılara izin ver” kutusunu işaretleyin. Safari bunu her kapandığında unutur.",
    "Safari has not found the extension yet. Quit Safari, open it again, then look in Safari Settings > Extensions.":
        "Safari uzantıyı henüz bulamadı. Safari'den çıkın, yeniden açın, sonra Safari Ayarlar > Uzantılar'a bakın.",
    "Safari opens notebook.google.com. Click the Blackboard Sync icon in Safari's toolbar, next to the address bar, and choose “Always Allow on This Website”.":
        "Safari notebook.google.com'u açar. Safari araç çubuğunda, adres çubuğunun yanındaki Blackboard Sync simgesine tıklayın ve “Bu Web Sitesinde Her Zaman İzin Ver”i seçin.",
    "The page has not answered yet, so Safari is not letting the extension run there. No icon? In Safari Settings > Extensions, select Blackboard Sync, click Edit Websites and set notebook.google.com to Allow. Then reload the page.":
        "Sayfa henüz yanıt vermedi; Safari uzantının orada çalışmasına izin vermiyor. Simge yok mu? Safari Ayarlar > Uzantılar'da Blackboard Sync'i seçin, Web Sitelerini Düzenle'ye tıklayın ve notebook.google.com'u İzin Ver yapın. Sonra sayfayı yeniden yükleyin.",
    "Sign in on the notebook.google.com page in Safari with your Google account. This step ticks itself off when you are back on the page.":
        "Safari'deki notebook.google.com sayfasında Google hesabınızla oturum açın. Sayfaya döndüğünüzde bu adım kendiliğinden işaretlenir.",
    "You are not signed in yet. Finish signing in in Safari; if you closed the page, open it again.":
        "Henüz oturum açmadınız. Safari'de oturum açmayı bitirin; sayfayı kapattıysanız yeniden açın.",
    "Checking that your notebooks open…":
        "Defterlerinizin açıldığı kontrol ediliyor…",
    "Connect to Gemini Notebook":
        "Gemini Notebook'a bağlan",
    "Connected through Safari":
        "Safari üzerinden bağlı",
    "Not set up":
        "Kurulmadı",
    "Set up…":
        "Kur…",
    "Gemini Notebook did not open with your Google account. Try again.":
        "Gemini Notebook Google hesabınızla açılmadı. Yeniden deneyin.",
    "Add your course files to Gemini Notebook and ask it about them.":
        "Ders dosyalarınızı Gemini Notebook'a ekleyin ve onlar hakkında soru sorun.",
    "Open Safari to allow unsigned extensions":
        "İmzasız uzantılara izin vermek için Safari'yi aç",
    "In Safari Settings > Extensions, tick “Blackboard Sync for Gemini Notebook” (if it is listed twice, tick one), then click Continue.":
        "Safari Ayarlar > Uzantılar'da “Blackboard Sync for Gemini Notebook” kutusunu işaretleyin (iki kez listeleniyorsa birini), sonra Devam'a tıklayın.",
    "Not in the list? This test build's extension is not signed: in Safari Settings > Advanced, tick “Show features for web developers”, then in Settings > Developer, tick “Allow unsigned extensions”.":
        "Listede yok mu? Bu test sürümünün uzantısı imzalı değil: Safari Ayarlar > Gelişmiş'te “Web geliştiricileri için özellikleri göster” kutusunu, sonra Ayarlar > Geliştirici'de “İmzalanmamış uzantılara izin ver” kutusunu işaretleyin.",
    "Continue":
        "Devam",
    "Open Safari Settings": "Safari Ayarlarını Aç",
    "Turn on the Blackboard Sync extension in Safari, then try again.":
        "Safari'de Blackboard Sync uzantısını açın, sonra yeniden deneyin.",
    "Safari did not answer. Allow Blackboard Sync on notebook.google.com in Safari, then try again.":
        "Safari yanıt vermedi. Safari'de notebook.google.com için Blackboard Sync'e izin verin, sonra yeniden deneyin.",
    "Sign in to Google in Safari, then try again.": "Safari'de Google'da oturum açın, sonra yeniden deneyin.",
    "The Safari tab closed before all files were added. Sync again to go on.":
        "Tüm dosyalar eklenmeden Safari sekmesi kapandı. Devam etmek için yeniden senkronize edin.",
    "Could not open Safari.": "Safari açılamadı.",
    "Try the demo": "Demoyu dene",
    "Updates are installed through the App Store.": "Güncellemeler App Store üzerinden yüklenir.",
    "You can uninstall Blackboard Sync from Launchpad or the Applications folder.":
        "Blackboard Sync'i Launchpad'den veya Uygulamalar klasöründen kaldırabilirsiniz.",

    # Minimum-version enforcement (min_version)
    "Update required": "Güncelleme gerekli",
    "Update required — Update": "Güncelleme gerekli — Güncelle",
    "Updating…": "Güncelleniyor…",
    "Update Blackboard Sync to version {version} or newer to keep syncing your courses. Your downloaded files are still in your folder.":
        "Derslerinizi senkronize etmeye devam etmek için Blackboard Sync'i {version} veya daha yeni bir sürüme "
        "güncelleyin. İndirdiğiniz dosyalar klasörünüzde duruyor.",
    "Update Blackboard Sync to the latest version to keep syncing your courses. Your downloaded files are still in your folder.":
        "Derslerinizi senkronize etmeye devam etmek için Blackboard Sync'i en son sürüme güncelleyin. "
        "İndirdiğiniz dosyalar klasörünüzde duruyor.",
    "Blackboard Sync moved to the Mac App Store": "Blackboard Sync Mac App Store'a taşındı",
    "Get Blackboard Sync from the Mac App Store to keep syncing your courses. Your downloaded files are still in your folder.":
        "Derslerinizi senkronize etmeye devam etmek için Blackboard Sync'i Mac App Store'dan edinin. "
        "İndirdiğiniz dosyalar klasörünüzde duruyor.",
    "Open Mac App Store": "Mac App Store'u aç",
    "Could not open the Mac App Store.": "Mac App Store açılamadı.",
}
