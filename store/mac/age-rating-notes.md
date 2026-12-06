# Mac App Store Yaş Derecelendirmesi (Age Rating) Raporu — Blackboard Sync 2.0.0

## 1. Apple Yaş Derecelendirme Politikasındaki Son Değişiklikler
Apple, OS 26 (`iOS 26, iPadOS 26, macOS Tahoe 26, tvOS 26, visionOS 26, watchOS 26`) ile yaş derecelendirme sistemini yeniledi (OS < 26 cihazlarda eski `4+, 9+, 12+, 17+` gösterimi sürer). Güncel kademeler: **4+, 9+, 13+, 16+, 18+** (artı App Store'da yayınlanamayan **Unrated**).
Kaynak: [Age ratings values and definitions](https://developer.apple.com/help/app-store-connect/reference/app-information/age-ratings-values-and-definitions) | [Set an app age rating](https://developer.apple.com/help/app-store-connect/manage-app-information/set-an-app-age-rating)

Üç aşamada gelen değişiklikler, yürürlük/son tarihler ve Apple ifadeleri:
1. **Yeni kademeler ve genişletilmiş anket (Duyuru: 24 Temmuz 2025 · Yürürlük & Son tarih: 31 Ocak 2026)** — [Upcoming Requirements](https://developer.apple.com/support/upcoming-requirements/?id=07242025a)
   - *In-App Controls* (`Parental Controls`, `Age Assurance`), *Capabilities* (`Unrestricted Web Access`, `User-Generated Content`, `Messaging and Chat`, `Advertising`), *Medical or Wellness* (`Medical or Treatment Information`, `Health or Wellness Topics`), *Chance-Based Activities* (`Loot Boxes`) ve Vietnam/Brezilya bölgesel tabloları eklendi.
   - Apple alıntısı: `"Ratings for all apps and games on the App Store have been automatically updated to align with our new age rating system... Provide responses to the updated age rating questions for each of your apps by January 31, 2026, to avoid an interruption when submitting your app updates in App Store Connect."`
2. **Sosyal medya soruları (Duyuru: 9 Temmuz 2026 · Zorunlu: Eylül 2026)** — [Apple News (tlur8uvi)](https://developer.apple.com/news/?id=tlur8uvi)
   - `Social Media` ve `Social Media Disabled for Users Under 13` (iOS/macOS 27 Time Allowances için) eklendi.
   - Apple alıntısı: `"the age rating questionnaire in App Store Connect now includes questions about your app’s social media capabilities. A social media capability is defined as the ability to redistribute, amplify, or interact with user-generated content through a social feed or similar discovery method."` / `"beginning in September 2026, responses will be required when submitting new apps or updates..."`
3. **Konum paylaşımı ve Flört/İlişki tanımlayıcıları (Duyuru: 2 Kasım 2026 · ASC: 16 Kasım 2026 · Son tarih: 12 Ocak 2027)** — [Apple News (yxkh08us)](https://developer.apple.com/news/?id=yxkh08us)
   - Apple alıntısı: `"Starting November 16, 2026, App Store Connect will include new content descriptors... Shared Location: Sharing of real-world location with another person or group."` ve `"Dating and Relationships: Features that enable dating or relationship connections between real people and/or a virtual companion that engages a user in sexual or romantic content."` / `"All apps must have these declarations completed by January 12, 2027."` (`Dating and Relationships` otomatik **18+** verir.)

## 2. Güncel Anket ve Blackboard Sync 2.0.0 İçin Önerilen Yanıtlar
Kanıtlar: `store/mac/README.md`, `store/mac/listing-en.md`, `docs/MAC_APP_STORE.md`, `src/blackboard_sync/inapp_macos.py`.

| Kategori | Soru / Tanımlayıcı | Önerilen Yanıt | Gerekçe |
| --- | --- | --- | --- |
| In-App Controls | Parental Controls | Hayır | Ebeveyn kısıtlama/filtreleme aracı yok (`store/mac/README.md`). |
| In-App Controls | Age Assurance | Hayır | Yaş doğrulama veya Declared Age Range API yok. |
| Capabilities | Unrestricted Web Access | Hayır *(Karar)* | `WKWebView` yalnız okul SSO girişi için açılır, adres çubuğu yok (bkz. Bölüm 3). |
| Capabilities | User-Generated Content | Hayır | Kullanıcı içeriği paylaşımı/dağıtımı yok (`store/mac/listing-en.md`). |
| Capabilities | Social Media | Hayır | Sosyal akış, beğeni, yorum veya UGC yayılımı yok. |
| Capabilities | Social Media Disabled <13 | Uygulanamaz / Hayır | Sosyal medya özelliği yok. |
| Capabilities | Messaging and Chat | Hayır | Yalnızca kullanıcının kendi ders dosyaları, duyurular ve teslim tarihleri gösterilir. |
| Capabilities | Shared Location | Hayır | Konum paylaşımı yok (`docs/MAC_APP_STORE.md` entitlements). |
| Capabilities | Advertising | Hayır | Ücretsiz uygulama, reklam yok (`store/mac/README.md:16`). |
| Mature Themes | Profanity or Crude Humor | None | Uygulama metinlerinde küfür/kaba mizah yok. |
| Mature Themes | Horror/Fear Themes | None | Korku/gerilim teması yok. |
| Mature Themes | Alcohol, Tobacco, or Drug | None | Alkol, tütün, uyuşturucu referansı yok. |
| Mature Themes | Dating and Relationships | Hayır | Flört veya romantik/cinsel sanal eşlikçi yok. |
| Medical/Wellness | Medical or Treatment Info | None | Tıbbi/tedavi içeriği yok. |
| Medical/Wellness | Health or Wellness Topics | Hayır / None | Sağlık/diyet/egzersiz önerisi yok. |
| Sexuality/Nudity | Mature or Suggestive Themes | None | Yetişkin/ima içeren tema yok. |
| Sexuality/Nudity | Sexual Content or Nudity | None | Cinsel içerik veya çıplaklık yok. |
| Sexuality/Nudity | Graphic Sexual Content | None | Grafik cinsel içerik yok. |
| Violence | Cartoon or Fantasy Violence | None | Çizgi/fantastik şiddet yok. |
| Violence | Realistic Violence | None | Gerçekçi şiddet yok. |
| Violence | Prolonged Graphic Violence | None | Grafik/sadist şiddet yok. |
| Violence | Guns or Other Weapons | None | Silah tasviri yok. |
| Chance-Based | Gambling | Hayır / None | Gerçek paralı kumar yok. |
| Chance-Based | Simulated Gambling | None | Simüle kumar yok. |
| Chance-Based | Contests | None | Yarışma/ödül etkinliği yok. |
| Chance-Based | Loot Boxes | Hayır / None | Uygulama içi satın alma veya ganimet kutusu yok (`docs/MAC_APP_STORE.md:7`). |

**Özel özellik kontrolleri:**
- **Gömülü WebView (`inapp_macos.py`):** `WKWebView` yalnızca öğrencinin seçtiği üniversitenin Blackboard oturum açma sayfasını (`base_url + "/"`) yükler, adres çubuğu yoktur ve oturum çerezi alınınca kapanır (`docs/MAC_APP_STORE.md:22`). Serbest web taraması sunmadığı için *Unrestricted Web Access* tetiklenmez; ancak `WKNavigationDelegate` alan adı kısıtlaması olmadığı için Bölüm 3'te kaptan kararı olarak işaretlendi.
- **AI Study Session & Safari Eklentisi (NotebookLM):** Apple anketinde genel **"AI veya chatbot"** sorusu **yoktur**; yapay zekâya değinen tek madde *Dating and Relationships* içindeki romantik/cinsel sohbet botu tanımıdır. AI kartı yalnızca kullanıcının ayrıca kurduğu CLI araçlarını (Claude Code, Gemini CLI, Codex, Antigravity) `NSUserUnixTask` ile terminalde başlatır (`docs/MAC_APP_STORE.md:40-55`), Safari eklentisi ise yalnızca `notebook.google.com` / `notebooklm.google.com` üzerinde kullanıcının kendi hesabına ders dosyası yükler (`docs/MAC_APP_STORE.md:80-95`).
- **Messaging and Chat:** Uygulamada kullanıcılar arası mesajlaşma/sohbet yoktur; duyurular salt okunurdur.

## 3. Sonuçlanan Derece ve Kaptan Kararı Gerektiren Noktalar
- **Sonuçlanan Yaş Derecesi:** Tüm yanıtlar Hayır/None olduğunda **4+** (OS 26+ ve OS < 26 için **4+**; Brezilya `AL`, Kore `All`, Vietnam `00+`). `store/mac/README.md:17` ile uyumludur.
- **Kaptan Kararları:**
  1. **Unrestricted Web Access (`inapp_macos.py` `WKWebView`):**
     - *Seçenek A (Önerilen):* **Hayır** — Yalnızca okul SSO girişi içindir, adres çubuğu yoktur; derece **4+** kalır. (App Review itiraz ederse `WKNavigationDelegate` ile dış linkler engellenebilir.)
     - *Seçenek B:* **Evet** — Oturum açma sayfasındaki harici linklere izin verdiği için temkinli beyan; dereceyi **16+** (eski OS'larda **17+**) yapar.
  2. **Age Categories & Override / Age Suitability URL:**
     - *Made for Kids:* Seçilmemeli (**Not Applicable**), hedef kitle üniversite öğrencileridir.
     - *Override to Higher Age Rating:* EULA'da özel yaş sınırı yoksa **Not Applicable**; varsa EULA sınırına yükseltilmeli.
     - *Age Suitability URL:* İsteğe bağlı alan; boş bırakılabilir.
