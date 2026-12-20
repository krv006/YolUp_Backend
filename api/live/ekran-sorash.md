# O'quvchi ekranini so'rash va masofadan boshqarish

O'qituvchi jonli darsda o'quvchining ekranini ko'rishni yoki boshqarishni so'raydi. O'quvchi rozi bo'lmaguncha hech narsa ochilmaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/live/lesson/<lesson_id>/screen-access/` | faqat guruh o'qituvchisi | `{student_id, control?: bool}` -> `201` + access |
| GET | `/api/v1/live/lesson/<lesson_id>/screen-access/` | `room.token` | Foydalanuvchining ochiq access'lari (massiv). Sahifa yangilanganda holatni tiklash uchun |
| POST | `/api/v1/live/screen-access/<id>/accept/` | shu o'quvchi | `{control?: bool}` -> access |
| POST | `/api/v1/live/screen-access/<id>/decline/` | shu o'quvchi | access |
| POST | `/api/v1/live/screen-access/<id>/stop/` | o'qituvchi yoki shu o'quvchi | `{control_only?: bool}` -> access |

Access:

```json
{
  "id": "<uuid>", "lesson_id": "<uuid>",
  "teacher": {"id": "<uuid>", "name": "Malika Karimova"},
  "student": {"id": "<uuid>", "name": "Ali Valiyev"},
  "control_requested": true, "control": false,
  "status": "pending", "reason": "",
  "expires_at": "2026-12-20T10:01:00+00:00"
}
```

- `status`: `pending`, `active`, `declined`, `ended`.
- `reason` (yopilganda): `teacher`, `student`, `declined`, `left`, `rejoined`, `banned`, `replaced`, `lesson_ended`.

## WebSocket

Har o'zgarishda `ws/board/<lesson_id>/` orqali, faqat o'qituvchi va shu o'quvchiga:

```json
{ "type": "screen_access", "access": { } }
```

Har ikki tomon ekranini `access.status` va `access.control` ga qarab yangilaydi.

## Qoidalar

- So'rov 60 soniya kuchda (`expires_at`). Muddat tugaganda alohida hodisa kelmaydi, oynani shu vaqtda o'zingiz yoping.
- Boshqarishga alohida rozilik kerak: o'quvchi `accept/ {"control": true}` yuborgandagina `control: true` bo'ladi.
- Ko'rish ochiq turganda boshqarishni so'rash mumkin (`control: true` bilan yangi POST). O'quvchi rozi bo'lsa, eski access `replaced` bilan
  yopiladi. Bunda ekran ulashishni to'xtatmang, yangi access bilan davom eting.
- Chiqish, qayta kirish, chetlatish, `release-media {kind: "screen"}` yoki dars tugashi access'ni yopadi.

## Ekranni ko'rsatish

1. O'quvchiga oyna chiqaring: "Malika Karimova ekraningizni ko'rmoqchi". Tugmalar: "Rozi", "Rad etish". `control_requested: true` bo'lsa yana
   bitta aniq belgi: "Boshqarishga ham ruxsat beraman" (standart o'chiq).
2. "Rozi": avval `accept/`, javob `active` bo'lgach `localParticipant.setScreenShareEnabled(true, ...)`. Bitta ilovani tanlash
   sozlamalari: [ekran-ulashda-ilova-tanlash.md](ekran-ulashda-ilova-tanlash.md).
3. Brauzer/tizim qaysi ekranni ulashishni o'zi so'raydi, buni chetlab o'tib bo'lmaydi. Brauzerlarda bu oyna faqat tugma bosilganda
   ochiladi; `accept/` javobi kechiksa ochilmay qolishi mumkin, bunda "Ekranni ulashish" tugmasini ko'rsating.
4. O'quvchi ulashishni bekor qilsa yoki to'xtatsa `stop/` ni chaqiring.
5. O'qituvchi o'quvchining `screen_share` trekini katta oynada ko'radi.
6. `ended` kelganda ekran ulashishni to'xtating.

iPhone/iPad brauzeri ekran ulashmaydi: iOS ilovada ReplayKit, Androidda MediaProjection kerak.

## Masofadan boshqarish

**Brauzerdagi sahifa kompyuterning sichqoncha va klaviaturasini boshqara olmaydi.** Boshqarish uchun o'quvchida o'rnatiladigan desktop ilova
(Windows/macOS) kerak. Telefon: iOS'da mumkin emas, Androidda maxsus ilova huquqi (Accessibility) kerak. Desktop ilova bo'lmasa
"Boshqarishni so'rash" tugmasini yashiring va faqat ko'rishni qoldiring.

Buyruqlar backend orqali o'tmaydi, LiveKit data kanali bilan to'g'ridan-to'g'ri o'quvchiga boradi (kechikish kam bo'lishi uchun):

```js
room.localParticipant.publishData(encoder.encode(JSON.stringify(cmd)), {
  reliable: cmd.t !== 'move', topic: 'remote-control', destinationIdentities: [`user-${access.student.id}`],
});
```

| `t` | Maydonlar |
|---|---|
| `move` | `x, y` |
| `down`, `up` | `x, y, button: left \| right \| middle` |
| `wheel` | `x, y, dx, dy` |
| `keydown`, `keyup` | `code` (`KeyboardEvent.code`), `mods: [ctrl, shift, alt, meta]` |
| `text` | `text` |

Har buyruqda `access_id` ham bo'lsin. `x, y` ulashilgan ekranga nisbatan 0 dan 1 gacha. `move` ni soniyasiga 30 tadan oshirmang.

O'quvchi ilovasi har buyruqda **majburiy** tekshiradi, bittasi mos kelmasa buyruqni tashlab yuboradi:

- yuboruvchi `participant.identity === "user-" + access.teacher.id`;
- `access_id` joriy access, `status: active` va `control: true`;
- butun ekran ulashilgan (bitta oyna yoki tab emas).

Boshqarish paytida o'quvchida doim ko'rinadigan chiziq tursin: "Malika Karimova kompyuteringizni boshqarmoqda" va "To'xtatish" tugmasi. Tugma va
tez klavish (masalan Esc ni 3 marta) buyruqlarni **darhol** ilovaning o'zida to'xtatadi, keyin `stop/` ni chaqiradi. WebSocket yoki LiveKit
uzilsa ham boshqarish darhol to'xtasin. Parol maydonlari va tizim oynalariga buyruq yubormang.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Dars jonli emas; o'quvchi hozir darsda emas yoki guruhda yo'q; ekran allaqachon ochiq; so'rov muddati tugagan; jonli dars serveriga ulanib bo'lmadi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | So'rovni guruh o'qituvchisi emas, boshqa odam yubordi |
| 404 | Dars yoki so'rov topilmadi (begona so'rov ham) |

## Bog'liq hujjatlar

- [Mikrofon, kamera va ekran ruxsati](media-sorovlari.md)
- [Doska WebSocket hodisalari](../../websocket/doska.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Modul indeksi](README.md)
