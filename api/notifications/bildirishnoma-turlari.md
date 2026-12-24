# Bildirishnoma turlari

Ilova bildirishnomani `kind` bo'yicha taniydi, bosilganda `link_type` va `link_id` bo'yicha sahifa ochadi. Bu yerda [ro'yxat hujjatida](inbox.md) va boshqa funksiya hujjatlarida yozilmagan turlar jamlangan.

## Qoidalar

- `title` serverdan tayyor keladi, ilovada qo'lda yozilmaydi.
- `category` ko'rsatilmagan bo'lsa, u `announcement`.
- Havola ustunida `-` bo'lsa, bosilganda sahifa ochilmaydi.
- Notanish `kind` kelsa, bildirishnomani `title` va `body` bilan oddiy ko'rsating: ro'yxatga yangi turlar qo'shilib boradi.
- Foydalanuvchi turni `muted_kinds` orqali o'chira oladi ([profil](../auth/profil.md)).

## Vazifa va test

| `kind` | Qachon | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|---|
| `homework_resubmit` | O'qituvchi qayta topshirishni so'radi | o'quvchi | Qayta topshirish | `assignment` / vazifa id (kategoriya `assignment`) |
| `homework_due_soon` | Muddatga 24 soat qoldi, farzand hali topshirmagan | tasdiqlangan ota-onalar (`notify_homework_due` yoniq bo'lsa) | Vazifa muddati yaqin | `assignment` / vazifa id (kategoriya `assignment`) |
| `quiz_result` | O'qituvchi natijalarni ota-onalarga ham e'lon qildi | tasdiqlangan ota-onalar | Test natijasi | `quiz` / test id |
| `ai_quiz_failed` | AI test yaratilmadi, sababi matnda | testni so'ragan o'qituvchi | AI test yaratilmadi | - |

`homework_due_soon` `data`: `student_id, assignment_id, name, due_at`.

## Dars, davomat va to'lov

| `kind` | Qachon | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|---|
| `lesson_invite` | O'qituvchi jonli darsga chaqirdi | guruh o'quvchilari yoki bitta o'quvchi | Darsga taklif | `lesson` / dars id |
| `attendance.joined` | Farzand darsga birinchi marta kirdi | tasdiqlangan ota-onalar | Darsga kirdi | `lesson` / dars id |
| `attendance.late` | Farzand dars boshlanganidan 5 daqiqadan ko'proq keyin kirdi | tasdiqlangan ota-onalar (`notify_child_absent` yoniq bo'lsa) | Darsga kechikdi | `lesson` / dars id |
| `attendance.missed` | Dars boshlanganiga 10 daqiqa bo'ldi, farzand kirmagan | tasdiqlangan ota-onalar (`notify_child_absent` yoniq bo'lsa) | Darsga kelmadi | `lesson` / dars id |
| `recording_ready` | Dars yozuvi guruhga e'lon qilindi | guruh o'quvchilari | Dars yozuvi tayyor | `recording` / **dars** id |
| `exam_reminder` | Foydalanuvchi o'zi qo'ygan imtihon eslatmasi vaqti keldi | eslatma qo'ygan foydalanuvchi | Imtihon eslatmasi | `exam` / imtihon id |
| `payment_reminder` | Guruh to'lovi muddati yaqin | o'quvchi va tasdiqlangan ota-onalar | To'lov eslatmasi | `course` / guruh id (kategoriya `payment`) |
| `payment_reminder` | Admin obuna to'lovini eslatdi | o'qituvchi | To'lov eslatmasi | - (kategoriya `payment`) |

`attendance.*` `data`: `student_id, lesson_id, course_id, course_title, name`. `attendance.joined` da qo'shimcha `joined_at`, `attendance.late` da `joined_at` va `late_minutes`.

Ota-onaga borgan `payment_reminder` da `data.student_id` bor, u qaysi farzand haqida ekanini bildiradi.

## Ota-ona, rozilik va seanslar

| `kind` | Qachon | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|---|
| `link.remind` | Ota-ona javobsiz so'rovini eslatdi | o'quvchi | Bog'lanish eslatmasi | `link` / bog'lanish id |
| `link.revoked` | Bog'lanish uzildi yoki so'rov rad etildi | ikkinchi tomon (ota-ona yoki o'quvchi) | Bog'lanish uzildi | - |
| `consent.changed` | Ota-ona farzandi uchun rozilikni o'zgartirdi | farzand guruhlarining o'qituvchilari | Rozilik o'zgardi | - |
| `security.new_device` | Farzand oldin hech qachon kirmagan qurilmadan kirdi (tanish qurilmadan qayta kirganda bormaydi) | tasdiqlangan ota-onalar (`notify_child_new_device` yoniq bo'lsa) | Yangi qurilmadan kirish | `login` / bo'sh |
| `security.session_ended` | Ota-ona farzandining seanslarini tugatdi | o'quvchi | Seans tugatildi | - |

`data` maydonlari:

| `kind` | `data` |
|---|---|
| `link.remind` | `parent_id, link_id, name` |
| `link.revoked` | `student_id, parent_id, name` |
| `consent.changed` | `student_id, kind, granted, name` (`kind` bu yerda rozilik turi) |
| `security.new_device` | `student_id, device, ip, at, name` |
| `security.session_ended` | `parent_id, count` |

`link.revoked` kelganda bog'lanishlar ro'yxatini, `consent.changed` kelganda rozilik holatini qayta so'rang.

## O'qituvchi hisobi

| `kind` | Qachon | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|---|
| `teacher_pending_approval` | Yangi o'qituvchi ro'yxatdan o'tdi (u darhol ishlay oladi, bu faqat xabar) | adminlar | Tasdiq kutilmoqda | `teacher` / o'qituvchi id |
| `teacher_approved` | Admin hisobni tasdiqladi | o'qituvchi | Hisob tasdiqlandi | - |
| `certificate_pending` | O'qituvchi sertifikat yukladi | adminlar | Sertifikat tekshiruvi | `certificate` / sertifikat id |
| `certificate_verified` | Admin sertifikatni tasdiqladi | o'qituvchi | Sertifikat tasdiqlandi | `certificate` / sertifikat id |
| `certificate_rejected` | Admin sertifikatni rad etdi, sababi matnda | o'qituvchi | Sertifikat rad etildi | `certificate` / sertifikat id |

## Chat va yordam

| `kind` | Qachon | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|---|
| `chat_message` | Chatga yangi xabar keldi | xona a'zolari | guruh, kanal yoki yuboruvchi nomi | `chat_room` / xona id |
| `mention` | Xabarda foydalanuvchi eslatildi (ovozsiz chatda ham boradi) | eslatilgan foydalanuvchi | Sizni eslatishdi | `chat_room` / xona id (kategoriya `mention`) |
| `spam_report` | Chatda shikoyat qilindi | adminlar | Shikoyat | `spam_report` / shikoyat id |
| `support_new` | Yangi murojaat yoki murojaatga foydalanuvchidan yangi xabar | yordam xodimlari | Yangi murojaat | `support` / murojaat id |
| `support_reply` | Murojaatga javob keldi | murojaat egasi | Murojaatga javob | `support` / murojaat id |
| `push_test` | Foydalanuvchi sinov bildirishnomasini so'radi | o'zi | Sinov xabari | - |

`chat_message` faqat push orqali keladi: bildirishnomalar ro'yxatida va `unread-count` da bo'lmaydi. Telefonga shu chatni hozir ochib turmagan a'zoga boradi (bitta suhbatdan 3 soniyada ko'pi bilan bitta, `tag` = `chat:<xona_id>`); brauzerga faqat oflayn a'zoga, 30 soniyada ko'pi bilan bitta.

`support_reply` `data`: `title, ticket_number`.

## Ovozli xona

| `kind` | Qachon | Kimga | `title` | `link_type` / `link_id` |
|---|---|---|---|---|
| `voice.opened` | Xona ochildi yoki rejalashtirilgan xona boshlandi | guruh a'zolari | Ovozli suhbat boshlandi | `voice_room` / xona id |
| `voice.scheduled` | Xona kelajakdagi vaqtga belgilandi (vaqti matnda) | guruh a'zolari | Ovozli suhbat belgilandi | `voice_room` / xona id |
| `voice.invited` | Xonaga taklif qilindi | taklif qilingan odam | Ovozli suhbatga taklif | `voice_room` / xona id |
| `voice.join_requested` | Yopiq xonaga kirish so'raldi | xona egasi va guruh o'qituvchisi | Kirish so'rovi | `voice_room` / xona id |
| `voice.request_approved` | So'rov tasdiqlandi | so'ragan odam | Kirish so'rovi qabul qilindi | `voice_room` / xona id |
| `voice.request_denied` | So'rov rad etildi | so'ragan odam | Kirish so'rovi rad etildi | `voice_room` / xona id |

Hammasida `data`: `room_id, course_id, access_mode`. Hujjat: [ovozli xonalar](../voice-rooms/README.md).

## Bog'liq hujjatlar

- [Bildirishnomalar ro'yxati](inbox.md)
- [Mobil push](mobil-push.md)
- [Bildirishnoma WebSocket](../../websocket/bildirishnomalar.md)
- [Davomat](../lessons/davomat.md)
- [Ota-ona bog'lanishi](../auth/ota-ona-boglanishi.md)
- [Murojaatlar](../support/murojaatlar.md)
- [Modul indeksi](README.md)
