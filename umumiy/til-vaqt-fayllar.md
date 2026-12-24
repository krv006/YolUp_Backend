# Til, vaqt, fayllar

- `Accept-Language: uz` (standart), `ru`, `en`. Xato matnlari va ayrim yorliqlar shu tilda keladi. Hamma matn ham tarjima qilinmagan bo'lishi mumkin.
- Sana-vaqt ISO 8601, server vaqt zonasi `Asia/Tashkent`.
- Fayl yuklash `multipart/form-data`.
- Fayllarni olish endpointlari odatda `Authorization` sarlavhasini talab qiladi: faylni so'rov bilan yuklab oling (blob). Imzolangan `?t=` parametrli havolalar (dars yozuvi, doska preview) sarlavhasiz ishlaydi, lekin muddati cheklangan: eskirsa tegishli ma'lumotni qayta so'rang.
- Brauzer so'rovlarida `X-Request-ID` sarlavhasini yuborish mumkin, javobda ham o'qiladi (muammoni qidirishda foydali, [batafsil](xato-kuzatuvi.md)).

## Bog'liq hujjatlar

- [Umumiy shartnoma indeksi](README.md)
