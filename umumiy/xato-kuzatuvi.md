# Xato kuzatuvi va `X-Request-ID`

Backend xatolari Sentry'ga yuboriladi. Frontend yoki mobil ilova so'rov ID'sini yuborsa, bitta muammoni ikkala tomondan topish mumkin bo'ladi. Bularning hammasi ixtiyoriy: eski mijozlar o'zgarishsiz ishlayveradi.

## `X-Request-ID`

- Har so'rovga qisqa noyob qiymat (masalan UUID, 64 belgigacha) qo'shing. Yubormasangiz server o'zi yaratadi.
- Server uni javob sarlavhasida qaytaradi (brauzer o'qiy oladi) va shu so'rovdagi xato hisobotiga `request_id` tegi bilan biriktiradi.
- O'z xato hisobotingizga ham shu qiymatni `request_id` tegi qilib yozing: foydalanuvchi xatosini backenddagi xato bilan bir ID bo'yicha bog'lash mumkin.
- ID ichiga shaxsiy ma'lumot (telefon, email, token) qo'ymang.

## Sentry tracing sarlavhalari

Brauzer so'rovlarida `sentry-trace` va `baggage` sarlavhalariga ruxsat berilgan (CORS). Web'da Sentry SDK tracing yoqilsa, so'rovlar preflight'da yiqilmaydi va frontend bilan backend bitta trace'da ko'rinadi.

SDK'da bu sarlavhalar faqat YolUp API manziliga qo'shiladigan qilib sozlang (`tracePropagationTargets`).

## Bog'liq hujjatlar

- [Umumiy shartnoma indeksi](README.md)
