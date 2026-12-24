# Gapirish tartibi

Xona egasi hamma gapirishini yoki faqat ruxsat olganlar gapirishini tanlaydi (xona ochishda yoki suhbat davomida).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/voice-rooms/<id>/speak-mode/` | xona egasi yoki guruh o'qituvchisi | `{speak_mode: open\|raise_hand}`, javob: xona |

## Tartiblar

| Tartib | Kirishda | `allow` | `dismiss` yoki qo'lni tushirish |
|---|---|---|---|
| `open` | hamma gapira oladi | faqat belgi | faqat belgi |
| `raise_hand` | o'quvchi faqat tinglaydi | mikrofon ochiladi | mikrofon yopiladi |

- `raise_hand` ga o'tilganda barcha o'quvchilarning mikrofoni darhol yopiladi va oldingi ruxsatlar bekor bo'ladi.
- `open` ga qaytilganda hamma yana gapira oladi.
- Ruxsat olgan o'quvchi qayta `POST raise-hand/` qilsa ruxsati saqlanadi (`status: allowed`).
- Ruxsat o'zgarishi mijozga LiveKit `ParticipantPermissionsChanged` hodisasi bilan keladi.
- Xona egasi va guruh o'qituvchisi har doim gapira oladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `speak_mode` noto'g'ri yoki xona yopilgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Faqat xona egasi yoki guruh o'qituvchisi |
| 404 | Xona topilmadi |

## Bog'liq hujjatlar

- [Qo'l ko'tarish](qol-kotarish.md)
- [Ulanish](ulanish.md)
- [Modul indeksi](README.md)
