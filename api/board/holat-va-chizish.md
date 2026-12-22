# Doska holati va chizish

Doskani olish, element qo'shish, o'zgartirish va o'chirish.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/board/<lesson_id>/` | `room.token` | Doskaning joriy holati |
| POST | `/api/v1/board/<lesson_id>/stroke/` | `room.token` (chizish huquqi) | `{sheet, stroke}` -> `201` |
| PATCH | `/api/v1/board/<lesson_id>/stroke/<stroke_id>/` | `room.token` (chizish huquqi) | `{sheet, changes?, move?}` |
| POST | `/api/v1/board/<lesson_id>/erase/` | `room.token` (chizish huquqi) | `{sheet, stroke_ids, reason?}` -> `{removed}` |

## O'quvchi doskani qachon ochadi

| Dars holati | O'quvchi | O'qituvchi |
|---|---|---|
| boshlanmagan (`scheduled`) | `403`, "Dars hali boshlanmagan." | ochiq, oldindan tayyorlashi mumkin |
| jonli (`live`) | ochiq | ochiq |
| tugagan (`finished`) | faqat ko'rish | ochiq |
| bekor qilingan (`cancelled`) | `403`, "Dars bekor qilingan." | ochiq |

Ota-ona doskani ochmaydi (`403`). O'quvchining WebSocket ulanishi shu holatda `4409` bilan yopiladi ([doska kanali](../../websocket/doska.md)).

## Elementlar

Chizilgan element (`stroke`) turi bo'yicha tekshiriladi. Masalan kod bloki: `{type: "code", text, language, x, y, size?, color?, w?}`; formula bloki LaTeX matn sifatida saqlanadi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Element noto'g'ri (koordinata, qalinlik `width`, o'lcham `size` son emas, bo'sh matn, formula yoki kod, noma'lum til); sahifa raqami 0..199 oralig'ida emas; sahifa to'lgan; o'zgarish ko'rsatilmagan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Dars hali boshlanmagan yoki bekor qilingan (o'quvchi); Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); Ko'rish yoki chizish ruxsati yo'q; faqat o'z elementingizni tahrirlaysiz |
| 404 | Dars, sahifa yoki element topilmadi |

## Bog'liq hujjatlar

- [Doska WebSocket](../../websocket/doska.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
