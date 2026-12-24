# Ovozli xonalar

Xona ro'yxati, yaratish, ko'rish va yopish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/voice-rooms/?course=` | `voice.join` | Ro'yxat |
| POST | `/api/v1/voice-rooms/` | faqat guruh o'qituvchisi (`voice.create`) | `{course, title, access_mode, speak_mode? (open|raise_hand), scheduled_at? (kelajakda)}` |
| GET | `/api/v1/voice-rooms/<id>/` | `voice.join` | |
| POST | `/api/v1/voice-rooms/<id>/close/` | xona egasi yoki guruh o'qituvchisi | |

## Xona maydonlari

Xona maydonlari: `id, course, created_by, created_by_name, title, access_mode, speak_mode, status, scheduled_at, started_at, ended_at, participant_count, created_at, host_id, host_identity ("user-<id>"), host_name, my_request_status, can_join`.

- `speak_mode`: `open` (standart) hamma gapiradi, `raise_hand` faqat ruxsat olgan ([gapirish tartibi](gapirish-tartibi.md)).
- `host_name`: xona egasining ismi.
- `my_request_status`: shu foydalanuvchining kirish so'rovi yoki taklifi holati (`pending`, `approved`, `denied`), bo'lmasa `null`. Ochiq xonada doim `null`.
- `can_join`: hozir kira oladimi. `true` bo'lsa "Kirish" tugmasi, `false` va `access_mode: "invite_only"` bo'lsa "So'rov yuborish" (`pending` da "Kutilmoqda"). Rejalashtirilgan xonada vaqti kelguncha `false` (xona egasi va o'qituvchidan tashqari).

`scheduled_at` kelajakda va ko'pi bilan 2 yil keyin bo'ladi.

## Bildirishnomalar

Xona ochilganda guruh a'zolariga `voice.opened`, rejalashtirilganda `voice.scheduled` boradi. To'liq ro'yxat: [bildirishnoma turlari](../notifications/bildirishnoma-turlari.md).

## Yopilish (2026-12-22)

- `close` xonadagi hammani darhol chiqaradi: media ulanishi uziladi, ilova xona oynasini yopsin.
- Rejalashtirilgan, lekin hech kim boshlamagan xona keyinroq o'zi yopiladi va yangi xona ochishga xalaqit bermaydi.
- Guruhdan chiqarilgan o'quvchi ovozli xonadan ham chiqariladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Guruhda allaqachon faol ovozli xona bor; `scheduled_at` o'tib ketgan yoki 2 yildan uzoq |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | O'quvchi xona ochmoqchi bo'ldi; Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Guruh a'zosi emassiz; yopish faqat xona egasi yoki guruh o'qituvchisi |
| 404 | Xona topilmadi |

## Bog'liq hujjatlar

- [Taklif qilish](taklif-qilish.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
