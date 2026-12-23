# Darsni uzaytirish

Jonli dars rejadagi vaqtidan cho'zilsa, o'qituvchi uni shu yerdan uzaytiradi. Ustiga chiqib qolgan keyingi darslari ham shuncha suriladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/lessons/<id>/extend/` | `lesson.finish` (dars o'qituvchisi) | `{minutes, current_duration_min?}` -> `200` dars maydonlari + `shifted` |

## Maydonlar

- `minutes`: necha daqiqaga uzaytirish. Butun son, 1 dan boshlab.
- `current_duration_min`: ilova hozir ko'rib turgan `duration_min`. **Har doim yuboring:** tugma ikki marta bosilsa yoki javob yo'qolib so'rov qayta ketsa, dars ikkinchi marta uzaymaydi (`200`, o'zgarishsiz, `shifted: []`).
- Javobdagi `duration_min` va `ends_at` yangi qiymatlar.
- `shifted`: surilgan darslar, `[{id, title, course_title, old_starts_at, starts_at}]`. Bo'sh bo'lishi mumkin.

```json
{
  "duration_min": 135,
  "ends_at": "2026-12-24T18:15:00+05:00",
  "shifted": [
    {"id": "…", "title": "Geometriya", "course_title": "9-B",
     "old_starts_at": "2026-12-24T18:00:00+05:00", "starts_at": "2026-12-24T18:15:00+05:00"}
  ]
}
```

## Qoidalar

- Faqat jonli dars uzaytiriladi.
- Uzaytirishlar bilan dars jami 240 daqiqadan oshmaydi.
- Shu o'qituvchining keyingi rejalashtirilgan darsi yangi tugash vaqtining ustiga chiqsa, `minutes` ga suriladi; u ham navbatdagisiga tegsa, zanjir davom etadi. Orada bo'sh vaqt yetsa dars o'rnida qoladi.
- Surilgan darsning o'quvchilari va tasdiqlangan ota-onalariga `lesson.rescheduled` bildirishnomasi ketadi ("... darsi o'qituvchi tomonidan ... ga surildi"). Dars eslatmalari yangi vaqtga qayta yoqiladi.

## Tugashiga 10 daqiqa qolganda

O'qituvchiga `kind: "lesson.ending_soon"` bildirishnomasi keladi (ilova ichida va push; email yo'q):

- `link_type: "lesson"`, `link_id`: dars id;
- `data: {lesson_id, course_id, duration_min, ends_at, extend_options: [10, 15, 20]}`.

**Ilova nima qiladi:** darsda "Davom ettirasizmi?" oynasini ko'rsatadi: `extend_options` tugmalari va qo'lda son kiritish. Javob `extend/` ga `current_duration_min` bilan yuboriladi. Oynani `ends_at - 10 daqiqa` da ilovaning o'zi ham ochishi mumkin (bildirishnoma bir daqiqagacha kechikishi mumkin). Uzaytirilgandan keyin so'rov yangi tugash vaqtidan oldin yana bir marta keladi.

## Javob berilmasa

Dars avtomatik yakunlanadi: o'qituvchi oxirgi marta kirgan paytdan `duration_min + 30` daqiqa o'tgach, lekin birinchi boshlanishdan `duration_min + 60` daqiqadan kech emas. Qayta kirish bu chegarani cho'zmaydi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Dars jonli emas; `minutes` yo'q yoki noto'g'ri; jami davomiylik 240 daqiqadan oshadi |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda `lesson.finish` yo'q |
| 404 | Dars topilmadi (boshqa o'qituvchining darsi ham) |

## Bog'liq hujjatlar

- [Darsni yakunlash va bekor qilish](darsni-yakunlash-va-bekor-qilish.md)
- [Darslar](darslar.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Modul indeksi](README.md)
