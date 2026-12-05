# Doskada qisman o'chirish

Silgich chiziqning o'rtasidan o'tganda bitta qo'lda chizilgan chiziq qolgan bo'laklariga almashtiriladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/board/<lesson_id>/replace/` | `room.token` (chizish huquqi) | `{sheet, stroke_id, pieces: [{points, color?, width?}]}` -> `{pieces}` (yangi `id` lar bilan) |

## Maydonlar

- `pieces`: ko'pi bilan 64 ta. Bo'sh ro'yxat — chiziq butunlay o'chiriladi.
- Bo'laklar asl chiziqning qatlamdagi joyini, muallifini va shaffofligini saqlaydi.
- Faqat qo'lda chizilgan chiziq bo'laklanadi (matn, shakl va boshqalar emas).
- **Birovning chizig'ida** (o'qituvchi bo'lmagan foydalanuvchi uchun) faqat o'chirish mumkin: bo'lak nuqtalari asl chiziq ustida bo'lishi shart, `color` va `width` e'tiborga olinmaydi, nuqtalar soni cheklangan.
- Hamma ishtirokchiga bitta `board_replace` hodisasi keladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `pieces` ro'yxat emas yoki juda ko'p; bo'lak noto'g'ri; element qo'lda chizilgan chiziq emas; sahifa to'lgan |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Chizish ruxsati yo'q; birovning chizig'ida bo'lak asl chiziqdan chetga chiqqan |
| 404 | Dars, sahifa yoki element topilmadi |

## Bog'liq hujjatlar

- [Doska holati va chizish](holat-va-chizish.md)
- [Doska WebSocket](../../websocket/doska.md)
- [Modul indeksi](README.md)
