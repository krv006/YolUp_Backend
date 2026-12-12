# O'qituvchiga yozish (topshiriq bo'yicha)

O'quvchi o'z topshirig'i yoki bahosi bo'yicha savolini o'qituvchining **shaxsiy chatiga** yozadi (kurs guruhiga emas).
Xabarga qaysi vazifa ekani avtomatik qo'shiladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/homework/submissions/<id>/ask-teacher/` | topshiriq egasi (o'quvchi, `homework.submit`) | `{text}` -> `201 {room_id, message}` |

## Qoidalar

- Faqat o'z topshirig'i bo'yicha. `text` bo'sh bo'lmasligi kerak, 2000 belgigacha.
- Xabar o'quvchi va kurs o'qituvchisi o'rtasidagi shaxsiy (direct) chatga tushadi. Chat bo'lmasa yaratiladi; kutilayotgan
  so'rov bo'lsa ochiladi (o'quvchi shu o'qituvchining kursida o'qiydi). O'qituvchi chatni bloklagan bo'lsa 403.
- Xabar matni avtomatik sarlavha bilan boshlanadi: `«<vazifa nomi>» uy vazifasi (baho: 4) bo'yicha:` va keyingi qatorda
  o'quvchi yozgan matn. Baho faqat tasdiqlangan topshiriqda qo'shiladi.
- Xabarning `assignment` maydonida vazifa (`{id, title, ...}`) bor: chatda vazifa kartasi sifatida ko'rsating, bosilganda
  vazifa ochiladi. Xabar turi (`type`) — `text`.
- `message` — chat xabarining odatdagi shakli ([xabar maydonlari](../chat/xabar-yuborish.md)). Xabar chat WebSocket'i va push orqali
  o'qituvchiga odatdagidek yetadi.

## Frontend

"O'qituvchiga yozish" tugmasi matn oynasini ochadi va shu endpointga yuboradi; javobdagi `room_id` bilan shaxsiy chatga
o'tish mumkin.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `text` bo'sh |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | O'z topshirig'i emas; kursga yozilmagan; o'qituvchi bilan chat bloklangan |
| 404 | Topshiriq topilmadi |

## Bog'liq hujjatlar

- [Topshiriq maydonlari](topshiriqlar.md)
- [Modul indeksi](README.md)
