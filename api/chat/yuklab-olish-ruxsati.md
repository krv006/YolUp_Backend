# Yuklab olish ruxsati

Har bir guruh, klub va kanalda o'qituvchi tanlaydi: a'zolar chatdagi fayl va rasmlarni qurilmasiga saqlay oladimi yoki faqat platforma
ichida ko'radimi. Odatda yoniq (`true`).

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| PATCH | `/api/v1/chat/rooms/<id>/` | guruh o'qituvchisi yoki kanal egasi | `{"allow_downloads": false}` -> yangilangan xona |
| GET | `/api/v1/chat/attachments/<attachment_id>/?download=1` | `chat.use`, xona a'zosi | Faylni saqlash (`Content-Disposition: attachment`) |
| GET | `/api/v1/chat/files/<message_id>/?download=1` | `chat.use`, xona a'zosi | Xuddi shu, eski bitta-fayl xabarlari uchun |

## `allow_downloads: false` bo'lganda

| Amal | A'zo | O'qituvchi va faylni yuborgan odam |
|---|---|---|
| Rasm, video, audio, PDF ni ko'rish (`url`, `thumbnail_url`) | mumkin | mumkin |
| CSV, XLSX, TXT, MD, DOCX ni ko'rish (`preview_url`) | mumkin | mumkin |
| Saqlash (`?download=1`) | `403` | mumkin |
| Boshqa hujjat va arxivlar (DOC, XLS, PPT, PPTX, ZIP...) | `403`: platforma ichida ko'rib bo'lmaydi | mumkin |
| Faylli xabarni boshqa chatga uzatish | `403` | mumkin |

Shaxsiy chatda sozlama yo'q: saqlash doim mumkin. Avval yuborilgan fayllarga ham shu zahoti qo'llanadi.

## Maydonlar

| Qayerda | Maydon | Ma'nosi |
|---|---|---|
| Xona | `allow_downloads` | Sozlamaning qiymati |
| Xona | `capabilities.manage_downloads` | Sozlama tugmasini ko'rsatish |
| Xona | `capabilities.download` | Shu foydalanuvchi guruh fayllarini saqlay oladimi |
| Xabar | `capabilities.download`, `capabilities.forward` | Shu xabar faylini saqlash va uzatish tugmalari |
| `rooms/<id>/attachments/` qatori | `can_download` | "Fayllar" va "Media" ro'yxatidagi saqlash tugmasi |

O'zgarganda hamma a'zoga [`chat_room_updated`](../../websocket/bildirishnomalar.md), ochiq chatga [`room_updated`](../../websocket/chat.md)
yangi `allow_downloads` bilan keladi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `allow_downloads` `true` yoki `false` emas |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | `download_forbidden`: yuklab olish yopiq; sozlamani o'qituvchi bo'lmagan odam o'zgartirmoqda |
| 404 | Chat yoki fayl topilmadi |

## Bog'liq hujjatlar

- [Chat fayllari](fayllar.md)
- [Faylni platforma ichida ko'rish](fayl-korish.md)
- [Xona sozlamalari](xona-sozlamalari.md)
- [Modul indeksi](README.md)
