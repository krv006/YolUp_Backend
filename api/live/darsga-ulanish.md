# Jonli darsga ulanish

Xona tokeni olish, chiqish va xonadagilar.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/token/` | `room.token` | `{lesson_id, recording_prompt?}` -> `{token, url, room, is_teacher, join_delay_ms, open_mic, open_camera, camera_on_join, host, is_host, chat_room_id, recording}` |
| POST | `/api/v1/live/leave/` | `room.leave` | `{lesson_id}` -> `{updated}` |
| GET | `/api/v1/live/lesson/<lesson_id>/presence/` | `room.token` | `{count, avatars}`; `count` ga o'qituvchi ham kiradi (faqat xonada bo'lsa; `0` mumkin), o'quvchilar soni uchun darsdagi `joined_count` ni oling |

## Qoidalar

Video aloqa LiveKit orqali: backend token va server manzilini beradi, mijoz LiveKit SDK bilan ulanadi.

- Darsni faqat o'qituvchi boshlaydi: o'qituvchi `token` olgan zahoti dars `live` bo'ladi. Rejalashtirilgan soatdan ko'pi bilan 30 daqiqa oldin kirsa bo'ladi (16:00 dagi darsga 15:30 dan); undan ertaroq `400` ("Dars vaqti hali kelmagan"), dars `scheduled` bo'lib qoladi. Kuni o'tib ketgan darsni kechikib boshlash mumkin. Avtomatik yakunlash vaqti haqiqiy boshlangan vaqtdan hisoblanadi; o'qituvchi qayta kirsa ham dars birinchi boshlanganidan `duration_min` + 3 soatdan oshmaydi.
- O'quvchi darsga faqat o'qituvchi boshlagandan keyin kira oladi.
- Dars boshlanganda guruhning tasdiqlangan o'quvchilariga bildirishnoma va push keladi (pastda).
- **Har kirishda yangi token oling** (2026-12-24). Server xonadagi ishtirokchilarni vaqti-vaqti bilan tekshiradi: kirish huquqi qolmagan foydalanuvchi uziladi va LiveKit SDK `Disconnected` hodisasini `PARTICIPANT_REMOVED` sababi bilan beradi. Bu holatda o'zi qayta ulanmang: `token` so'rang, `403` bo'lsa sababini ko'rsating.
- `join_delay_ms > 0` bo'lsa ulanishdan oldin shuncha kuting va foydalanuvchiga "Navbatda" holatini ko'rsating.

## Dars boshlandi bildirishnomasi

O'qituvchi darsga birinchi marta kirganda (dars `live` ga o'tganda) guruhning tasdiqlangan o'quvchilariga:

```json
{
  "kind": "lesson.started",
  "description": "Malika Karimova darsga kirdi. «Present Perfect» darsiga qo'shiling!",
  "link_type": "lesson",
  "link_id": "<lesson_id>",
  "data": {"lesson_id": "...", "course_id": "...", "teacher_id": "..."}
}
```

- `ws/notifications/` orqali real vaqtda, web push va mobil push bilan keladi.
- O'qituvchi chiqib qayta kirsa qayta yuborilmaydi. Foydalanuvchi `lesson.started` ni `muted_kinds` ga qo'shsa, unga kelmaydi.
- Frontend: bildirishnoma bosilganda (yoki toast'dagi "Qo'shilish" tugmasi) `link_id` darsiga kirish oynasini oching.

## Darsdan chiqishni tasdiqlash (frontend)

Darsdan tasodifan chiqib ketmaslik uchun "orqaga" tugmasi, brauzer/telefonning "back" tugmasi, Android back gesture va "Chiqish" tugmasi darsni darhol yopmaydi. Avval tasdiqlash oynasi chiqadi:

- **O'qituvchi:** "Darsni yakunlaysizmi?"
  - "Darsni yakunlash" -> `POST /api/v1/lessons/<id>/finish/` va xonadan chiqish (dars hamma uchun tugaydi).
  - "Shunchaki chiqish" -> `POST /api/v1/live/leave/` va xonadan chiqish (dars davom etadi, o'qituvchi qayta kira oladi).
  - "Bekor qilish" -> darsda qoladi.
- **O'quvchi:** "Darsdan rostdan ham chiqmoqchimisiz?"
  - "Chiqish" -> `POST /api/v1/live/leave/` va xonadan chiqish.
  - "Bekor qilish" -> darsda qoladi.

Texnik eslatma:
- Veb: dars sahifasida `history.pushState` bilan bitta yozuv qo'shing va `popstate` da oynani ko'rsating; sahifani yopish/yangilashda `beforeunload` brauzerning standart ogohlantirishini chiqaradi.
- Mobil: Android `onBackPressed` / `PopScope` (Flutter) yoki `BackHandler` (React Native), iOS'da swipe-back o'chiriladi va o'rniga oyna chiqadi.
- Dars server tomondan tugaganda (`lesson_ended` hodisasi) oyna chiqmaydi, to'g'ridan-to'g'ri chiqiladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Dars tugagan yoki bekor qilingan; dars hali boshlanmagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Darsga kirish huquqi yo'q yoki chetlatilgansiz |
| 404 | Dars topilmadi |

## Token javobidagi qo'shimcha maydonlar (2026-12-06)

- `camera_on_join` (2026-12-20) — `true` bo'lsa ulangan zahoti o'quvchining kamerasini yoqing: [changelog](../../changelog/2026-12-20-oquvchi-kamerasi-yoniq.md).
- `recording` (2026-12-28) — dars yozuvi holati, o'quvchida `null`: [dars-yozuvini-boshqarish.md](dars-yozuvini-boshqarish.md).
- `host`, `is_host` — boshqaruv kimda: [tashkilotchi.md](tashkilotchi.md).
- `chat_room_id` — meeting ichida ochiladigan guruh chati: [dars-ichida-chat.md](dars-ichida-chat.md).

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
