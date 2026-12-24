# CHANGELOG: frontend va mobil jamoa uchun

Yangisi tepada. Har bir yozuv `changelog/` papkasida alohida faylda. Yozuv formati: [CHANGELOG_QOIDA.md](CHANGELOG_QOIDA.md).

Holat belgilari: **hali main'da emas** (kod hali commit qilinmagan), **main** (`main` branchida; productionga chiqqani alohida tasdiqlanmagan), **deploy qilingan** (productionda).

| Sana | Sarlavha | Holat | Yozuv |
|---|---|---|---|
| 2026-12-24 | Noma'lum WebSocket manzili `500` emas, rad javobi beradi | main | [ochish](changelog/2026-12-24-ws-nomalum-manzil.md) |
| 2026-12-24 | "Umumiy" papka (darssiz materiallar) o'quvchi va ota-onaga ochildi | main | [ochish](changelog/2026-12-24-umumiy-papka-ochildi.md) |
| 2026-12-24 | Informatika vazifalarida AI tekshiruv `failed` bo'lib qolishi tuzatildi | main | [ochish](changelog/2026-12-24-informatika-ai-tekshiruv.md) |
| 2026-12-24 | Xato kuzatuvi: `X-Request-ID` xato hisobotiga biriktiriladi, `sentry-trace` va `baggage` sarlavhalariga ruxsat | main | [ochish](changelog/2026-12-24-xato-kuzatuvi.md) |
| 2026-12-24 | Chat push ilova ochiq bo'lsa ham keladi, kirishda tanlangan til saqlanadi, bitta o'qituvchida bitta kanal, kanal materiallarda chiqmaydi | main | [ochish](changelog/2026-12-24-bildirishnoma-til-va-kanal.md) |
| 2026-12-24 | Guruhni kod bo'yicha ko'rish (`invite-preview/`), o'z so'rovlari (`my-requests/`), kirish huquqi xona ichida ham tekshiriladi, `finalize` dan keyin "REC" darhol o'chadi, `missing_chunks` | main | [ochish](changelog/2026-12-24-kod-korish-va-xonadan-chiqarish.md) |
| 2026-12-24 | Darsga qayta kirish davomati, "REC" belgisi o'zi o'chadi, `began_at`, yozuvda `incomplete`, web push tuzatildi | main | [ochish](changelog/2026-12-24-qayta-kirish-rec-va-push.md) |
| 2026-12-24 | Jonli darsni uzaytirish (`extend/`), keyingi darslar surilishi, `ends_at`, "davom ettirasizmi?" bildirishnomasi | main | [ochish](changelog/2026-12-24-darsni-uzaytirish.md) |
| 2026-12-24 | Darsni server o'zi yozadi: telefondagi ilovadan o'tkazilgan dars ham yoziladi | main | [ochish](changelog/2026-12-24-server-dars-yozuvi.md) |
| 2026-12-23 | Yopiq doska materiallarda ham yopiq, yangi chegaralar (`429`, WebSocket tezligi), ikki marta bosishda takror yo'q, ro'yxatlar tezlashdi (buzuvchi) | main | [ochish](changelog/2026-12-23-chegaralar-doska-va-tezlik.md) |
| 2026-12-23 | Dars o'rtasida qo'shilib darsga kirgan o'quvchi davomatda sanaladi; `attendance_rate` 100 dan oshmaydi | main | [ochish](changelog/2026-12-23-dars-ortasida-qoshilgan-oquvchi.md) |
| 2026-12-23 | Yana bir nechta matn chegarasi (buzuvchi), yarim emoji, eksport, qisqa telefon | main | [ochish](changelog/2026-12-23-matn-chegaralari-va-belgilar.md) |
| 2026-12-23 | Yozuv holati, kirish tarixi, takroriy xabarlar; mobil ilova sinovidan topilganlar | main | [ochish](changelog/2026-12-23-yozuv-seans-va-xabarlar.md) |
| 2026-12-22 | Kanalda izoh yozish olib tashlandi (buzuvchi) | main | [ochish](changelog/2026-12-22-kanal-izohlari-olib-tashlandi.md) |
| 2026-12-22 | Boshlanmagan darsning doskasi o'quvchiga yopiq, WebSocket kodi `4409` (buzuvchi) | main | [ochish](changelog/2026-12-22-boshlanmagan-dars-doskasi.md) |
| 2026-12-22 | Materiallar: oylar va darslar eskidan yangiga (buzuvchi), `label`, kanal fayllari bo'limi | main | [ochish](changelog/2026-12-22-materiallar-oylar-va-kanallar.md) |
| 2026-12-22 | Ovozli xona: taklif qilish, `can_join`, 6 ta yangi bildirishnoma | main | [ochish](changelog/2026-12-22-ovozli-xona-takliflari.md) |
| 2026-12-22 | Son, sana va matn chegaralari: qirqish o'rniga aniq `400` (buzuvchi) | main | [ochish](changelog/2026-12-22-qiymat-chegaralari.md) |
| 2026-12-22 | Test nomlari ajraladi, `attempt_number`, `other_user.children`, statistika aniqlashtirildi | main | [ochish](changelog/2026-12-22-nomlar-va-hisoblar.md) |
| 2026-12-22 | Bildirishnoma turlari hujjati: ilgari yozilmagan 27 ta `kind` | backend o'zgarmagan | [ochish](changelog/2026-12-22-bildirishnoma-turlari.md) |
| 2026-12-22 | Mobil ilovadan dars yozuvi: MP4 va M4A bo'laklari qabul qilinadi | main | [ochish](changelog/2026-12-22-mobil-dars-yozuvi.md) |
| 2026-12-22 | Ruxsatlar: telefon raqami kimga ko'rinadi, guruhdan chiqarilganda ulanishlar yopiladi, jonli dars va doska shartlari | main | [ochish](changelog/2026-12-22-ruxsat-qoidalari.md) |
| 2026-12-22 | Yangi bildirishnomalar: dars va imtihon vaqti o'zgardi, imtihon bekor qilindi, guruh yopildi; test xabari ochilganda | main | [ochish](changelog/2026-12-22-yangi-bildirishnomalar.md) |
| 2026-12-22 | Hisob va tekshiruvlar: davomat maxraji, vazifa sonlari, test baholash, imtihon testi yashirin, noto'g'ri qiymatga aniq 400 | main | [ochish](changelog/2026-12-22-hisob-va-tekshiruvlar.md) |
| 2026-12-20 | O'quvchi bosh sahifasi: "Muddati yaqin vazifalar" kartasi va ichidagi ro'yxat bir xil bo'lishi; tanlangan o'quvchilarga berilgan vazifa hamma joyda bir xil | main | [ochish](changelog/2026-12-20-vazifa-karta-va-royxat-bir-xil.md) |
| 2026-12-20 | Kuzatuvchi: farzandi va o'qituvchisiga chat, darsdan chiqish xabari chegarasi (`focus_alert_after`), real vaqtdagi oxirgi faollik | main | [ochish](changelog/2026-12-20-kuzatuvchi-chati-va-ogohlantirish.md) |
| 2026-12-20 | Chatda fayl yuborayotganda "Yuklab olishga ruxsat" tanlovi (`allow_download`) | main | [ochish](changelog/2026-12-20-fayl-yuklab-olish-tanlovi.md) |
| 2026-12-20 | Ekran ulashishda bitta ilovani (Telegram, Chrome) tanlash: frontend yo'riqnomasi | backend o'zgarmagan | [ochish](changelog/2026-12-20-ekran-ulashda-ilova-tanlash.md) |
| 2026-12-20 | O'qituvchi jonli darsda o'quvchi ekranini so'raydi: ko'rish va masofadan boshqarish | main | [ochish](changelog/2026-12-20-oquvchi-ekranini-sorash.md) |
| 2026-12-20 | O'quvchi darsga kamerasi yoniq kiradi (`camera_on_join`) | main | [ochish](changelog/2026-12-20-oquvchi-kamerasi-yoniq.md) |
| 2026-12-20 | O'quvchi: o'qituvchini username bilan qidirish, hamma guruhlar ro'yxati olib tashlandi; ovozli xonani faqat o'qituvchi ochadi | main | [ochish](changelog/2026-12-20-oquvchi-qidiruv-va-ovozli-xona.md) |
| 2026-12-19 | Bitta dars yozuvi ikkiga bo'linmaydi, guruhga bitta xabar boradi | main | [ochish](changelog/2026-12-19-bitta-yozuv.md) |
| 2026-12-19 | Xato yozilgan email kod yuborilishidan oldin aniqlanadi: `400 email_invalid` va `suggestion` | main | [ochish](changelog/2026-12-19-xato-email.md) |
| 2026-12-19 | O'qituvchi qidiruvda chiqqan istalgan o'quvchi, kuzatuvchi va o'qituvchiga yoza oladi (`can_message: write`) | main | [ochish](changelog/2026-12-19-oqituvchi-hammaga-yozadi.md) |
| 2026-12-19 | Hamma `username` kichik harfda saqlanadi va qaytadi (eskilari ham) | main | [ochish](changelog/2026-12-19-username-kichik-harfda.md) |
| 2026-12-19 | Guruh sozlamasi "Yuklab olish" (`allow_downloads`): fayl va rasmni qurilmaga saqlash yoki faqat platforma ichida ko'rish | main | [ochish](changelog/2026-12-19-yuklab-olish-ruxsati.md) |
| 2026-12-19 | Profil rasmi va ismi hamma ekranda real vaqtda almashadi (`user_updated`) | main | [ochish](changelog/2026-12-19-profil-real-vaqtda.md) |
| 2026-12-19 | Profil rasmi: `POST /auth/me/avatar/`, rasm manzili endi hamma javobda to'liq (`https://...`); o'quvchi profilini tahrirlash | main | [ochish](changelog/2026-12-19-profil-rasmi.md) |
| 2026-12-19 | Guruhdagi e'lon rejimi olib tashlandi (buzuvchi): yoqish `400`, hamma a'zo yozadi. Tugmani olib tashlang | main | [ochish](changelog/2026-12-19-elon-rejimi-olib-tashlandi.md) |
| 2026-12-19 | Guruh yoki kanal rasmi va nomi real vaqtda yangilanadi (`chat_room_updated`, `room_updated`) | main | [ochish](changelog/2026-12-19-guruh-rasmi-real-vaqtda.md) |
| 2026-12-19 | Kanal guruh yoki o'quvchi tanlanmasdan ham ochiladi (formadagi majburiy tanlovni olib tashlang) | main | [ochish](changelog/2026-12-19-azosiz-kanal.md) |
| 2026-12-19 | Darsni o'tgan vaqtga ko'chirib bo'lmaydi (`PATCH /lessons/<id>/` endi `400`) | main | [ochish](changelog/2026-12-19-otgan-vaqtga-dars.md) |
| 2026-12-19 | Kurs, klub yoki kanal o'chirilganda chat real vaqtda yo'qoladi (`chat_room_deleted`, `removed`) | main | [ochish](changelog/2026-12-19-chat-ochirilganda-real-vaqtda.md) |
| 2026-12-19 | Login katta-kichik harfga bog'liq emas (`Kamron` = `kamron`) | main | [ochish](changelog/2026-12-19-login-harf-kattaligi.md) |
| 2026-12-19 | O'qituvchi tahlili: guruhlar, guruh ichi va o'quvchi kesimi (`/analytics/teacher/overview/`, `courses/<id>/`, `students/<id>/`) | main | [ochish](changelog/2026-12-19-oqituvchi-tahlili.md) |
| 2026-12-18 | Darsni faqat qatnashgan o'quvchi baholaydi (buzuvchi), qayta qo'shilganda a'zolik tarixi saqlanadi, parallel so'rovlar, `logout`, ota-ona bildirishnomalari, `new_assignment`/`new_quiz` | main | [ochish](changelog/2026-12-18-audit-e2e-tuzatishlar.md) |
| 2026-12-18 | Guruhga yozilish Postgresda tranzaksiyada (`enroll`), davomat hamma ekranda bir xil qoidada, `404` (mic/kamera rad etish), NUL belgisi, 2FA muddati | main | [ochish](changelog/2026-12-18-postgres-xatolari-va-davomat-bir-xil.md) |
| 2026-12-18 | Yopiq guruh (`is_listed`), dars `number` / `is_missed` / `blocks_slot`, mijoz uchun eslatmalar jadvali | main | [ochish](changelog/2026-12-18-yopiq-guruh-dars-raqami.md) |
| 2026-12-18 | Davomat faqat guruhga qabuldan keyingi darslar bo'yicha, kod 5 daqiqa (`expires_in: 300`) va qayta tasdiqlash idempotent, katalog so'rovi o'qituvchiga bildirishnoma, `lesson.scheduled` va `homework_submitted` hodisalari, `can_review` | main | [ochish](changelog/2026-12-18-davomat-kod-sorov-hodisalar.md) |
| 2026-12-18 | Vaqti kelmagan darsni boshlab bo'lmaydi (30 daqiqa oldin mumkin, buzuvchi), "Dars ketmoqda" qotib qolmaydi, materiallar oyma-oy (`months`, `?month=`) | main | [ochish](changelog/2026-12-18-dars-boshlash-oyma-oy-materiallar.md) |
| 2026-12-18 | Bir xil nomli test saqlanmaydi (`400` "Boshqa nom qo'ying"), yopilgan seanslar `GET /auth/sessions/` da `active: false` bo'lib turadi (buzuvchi) | main | [ochish](changelog/2026-12-18-test-nomi-seanslar-holati.md) |
| 2026-12-16 | Kuzatuvchi: bog'lanish so'rovi bildirishnomasi (`link.request`), birinchi email parolsiz, farzand o'qituvchilari chatda avtomatik | hali main'da emas | [ochish](changelog/2026-12-16-kuzatuvchi-boglanish-email-chat.md) |
| 2026-12-12 | Uy vazifasi: bir marta topshirish (`can_submit`, `can_resubmit`), AI izohini tahrirlash (`PATCH .../result/`), "O'qituvchiga yozish" shaxsiy chatga (`POST .../ask-teacher/`) | main | [ochish](changelog/2026-12-12-uy-vazifasi-topshirish-va-izoh.md) |
| 2026-12-06 | O'qituvchi qo'shgan o'quvchi — taklif (`invitations`), bog'langan akkauntni ajratish, 2FA akkauntga o'tishda kod, telefon/email almashtirishda joriy parol va boshqa qoidalar | main | [ochish](changelog/2026-12-06-xavfsizlik-va-ruxsatlar.md) |
| 2026-12-06 | Chatda yangi fayl turlari: `.md` (ichida ko'riladi), `.rtf .odt .ods .odp`, `.zip .rar .7z` | main | [ochish](changelog/2026-12-06-chat-yangi-fayl-turlari.md) |
| 2026-12-06 | Admin panel so'rovi: e'londa `details.userIds` (400), demo o'qituvchi `credentials`, panel uchun WebSocket javoblari | main | [ochish](changelog/2026-12-06-admin-panel-sorovi.md) |
| 2026-12-06 | Kod xatida nusxalash boshqa sahifaga olib ketmaydi (havola-tugma olib tashlandi, nusxalash xatning o'zida) | main | [ochish](changelog/2026-12-06-email-nusxalash-redirectsiz.md) |
| 2026-12-06 | WebSocket uzilishlari: `ping`/`pong` heartbeat, noto'g'ri xabar ulanishni uzmaydi, qayta ulanish qoidalari | main | [ochish](changelog/2026-12-06-websocket-heartbeat.md) |
| 2026-12-06 | Bugunga bitta dars qo'shilganda o'qituvchi tanlasa o'quvchilarga xabar (`notify_students`, `lesson.scheduled_today`) | main | [ochish](changelog/2026-12-06-bugungi-dars-bildirishnomasi.md) |
| 2026-12-06 | Admin panel: e'lonni bir nechta tanlangan foydalanuvchiga, barcha o'qituvchilarga yoki o'quvchilarga yuborish (`users`, `teachers`, `students`) | main | [ochish](changelog/2026-12-06-elon-bir-nechta-foydalanuvchiga.md) |
| 2026-12-06 | Jonli dars ichida guruh chati: token javobida `chat_room_id` | main | [ochish](changelog/2026-12-06-dars-ichida-chat.md) |
| 2026-12-06 | Jonli darsda boshqaruvni o'quvchiga topshirish va qaytarib olish (tashkilotchi): `/api/v1/live/host/transfer/`, `/api/v1/live/host/reclaim/`, `host_changed` | main | [ochish](changelog/2026-12-06-tashkilotchi.md) |
| 2026-12-06 | Guruhga qo'shilish so'rovi tasdiqlansa/rad etilsa o'quvchiga bildirishnoma (`enrollment.approved`, `enrollment.declined`) | main | [ochish](changelog/2026-12-06-guruh-sorovi-tasdiqi-bildirishnomasi.md) |
| 2026-12-05 | Murojaatlar real vaqtda: `support_ticket` (ilova) va `supportTicket` (admin panel) | main | [ochish](changelog/2026-12-05-murojaatlar-real-vaqtda.md) |
| 2026-12-05 | Admin panel uchun batch: `POST /api/admin/v1/batch` (panel so'rovlari bitta so'rovda) | main | [ochish](changelog/2026-12-05-admin-panel-batch.md) |
| 2026-12-05 | Chat sarlavhasidagi "onlayn" / "oxirgi faollik" real vaqtda: `presence` xona ulanishiga ham keladi | main | [ochish](changelog/2026-12-05-chat-sarlavhasi-onlayn-real-vaqtda.md) |
| 2026-12-05 | O'qituvchi darsga kirsa o'quvchilarga `lesson.started` ("darsga kirdi, qo'shiling"); darsdan chiqishni tasdiqlash oynasi | main | [ochish](changelog/2026-12-05-dars-boshlandi-bildirishnomasi.md) |
| 2026-12-05 | O'qituvchi guruhiga qo'shilgan har qanday o'quvchiga yozadi (tasdiq kutayotgan ham); yozsa kutayotgan chat ochiladi | main | [ochish](changelog/2026-12-05-oqituvchi-guruhdagi-oquvchiga-yozadi.md) |
| 2026-12-05 | Bir nechta GET bitta so'rovda (`POST /api/v1/batch/`), `X-Client-Page` sarlavhasi | main | [ochish](changelog/2026-12-05-batch-va-client-page.md) |
| 2026-12-05 | CSV, XLSX, TXT, DOCX chat ichida ko'rinadi (`preview_url`) | main | [ochish](changelog/2026-12-05-chat-fayl-korish.md) |
| 2026-12-05 | "Hozir onlayn" noto'g'ri qolib ketishi tuzatildi: uzilgan ulanish 75 soniyada hisobdan chiqadi | main | [ochish](changelog/2026-12-05-onlayn-holat-ijara.md) |
| 2026-12-05 | Shaxsiy chat so'rovi bildirishnoma va push bilan; baholar ro'yxatida `summary` (o'rtacha, taqsimot) | main | [ochish](changelog/2026-12-05-shaxsiy-chat-bildirishnoma-baholar-summary.md) |
| 2026-12-05 | Odam qidiruvi: login platformadan, ism suhbatdoshlardan, `@` ixtiyoriy; guruhga taklif qidiruvi; "Umumiy" papka eslatmasi | main | [ochish](changelog/2026-12-05-odam-qidiruvi-login-va-ism.md) |
| 2026-12-05 | Onlayn holat: tab yashirilganda va ilova fonga o'tganda oflayn, oxirgi faollik | main | [ochish](changelog/2026-12-05-onlayn-holat-va-oxirgi-faollik.md) |
| 2026-12-05 | Shaxsiy chat so'rovi real vaqtda (`chat_room` hodisasi) | main | [ochish](changelog/2026-12-05-shaxsiy-chat-real-vaqtda.md) |
| 2026-12-05 | Muddati o'tgan test yopiladi (buzuvchi), darslar `ordering=relevance`, email kodi xatning o'zida | main | [ochish](changelog/2026-12-05-test-muddati-darslar-tartibi-email-kod.md) |
| 2026-12-05 | Chat fayllari filtrida `?type=`, email tasdiqlash kodi xati | main | [ochish](changelog/2026-12-05-fayl-filtri-email-kod-xati.md) |
| 2026-12-05 | Chetlatish natijasi, demo SMS holati, doska va AI test qoidalari | main | [ochish](changelog/2026-12-05-chetlatish-sms-doska-ai-test.md) |
| 2026-12-05 | Qisman o'chirish, bitta o'quvchini ovozsiz qilish, odamlar qidiruvi (buzuvchi) | main | [ochish](changelog/2026-12-05-qisman-ochirish-ovozsiz-qilish-qidiruv.md) |
| 2026-12-05 | Uy vazifasida AI ogohlantirishlari, dars yozuvi e'loni | main | [ochish](changelog/2026-12-05-uy-vazifasi-ai-ogohlantirishlari.md) |
| 2026-12-04 | 5 ballik baho, AI tekshiruv, qidiruvda `@`, "Umumiy" papka, email bandligi, admin panel qo'shimchalari | main | [ochish](changelog/2026-12-04-besh-ballik-baho-qidiruv-materiallar-email-admin-panel.md) |
| 2026-12-02 | Yangi admin panel API, matnli javob chegarasi, test qoralamasi | main | [ochish](changelog/2026-12-02-admin-panel-api-uy-vazifasi-testlar.md) |
| 2026-12-01 | Google Form'ni to'g'ri javoblar bilan import, AI oylik chegarasi | main | [ochish](changelog/2026-12-01-google-forms-import-ai-oylik-chegara.md) |
| 2026-11-29 | Yordam markazi | main | [ochish](changelog/2026-11-29-yordam-markazi.md) |
| 2026-11-27 | Hamma kurslar vazifalari, materiallar sanog'i, email bilan kirish | main | [ochish](changelog/2026-11-27-vazifalar-materiallar-email-kirish.md) |
| 2026-11-25 | Jadval, ovozli vazifa, testni guruhga berish va boshqalar | main | [ochish](changelog/2026-11-25-jadval-ovozli-vazifa-testni-guruhga-berish.md) |
