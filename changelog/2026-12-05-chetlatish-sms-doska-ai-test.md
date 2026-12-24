# 2026-12-05: chetlatish natijasi, demo SMS holati, doska va AI test qoidalari

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Chetlatish javobida `removed`

**Endpointlar:** `POST /api/v1/live/ban/`

**So'rov/javob farqi:** javobga `removed` (bool) qo'shildi.

**Frontend nima qiladi:** `removed: false` bo'lsa "o'quvchi hali xonada bo'lishi mumkin" ogohlantirishini ko'rsating va qayta urinish imkonini bering.

## 2. Demo o'qituvchi javobida `smsSent`

**Endpointlar:** `POST /api/admin/v1/demo-teachers`

**So'rov/javob farqi:** javobga `smsSent: true | false | null` qo'shildi.

**Frontend nima qiladi:** `false` bo'lsa admin panelda "SMS ketmadi" ogohlantirishini ko'rsating.

## 3. Qisman o'chirish: birovning chizig'i

**Endpointlar:** `POST /api/v1/board/<lesson_id>/replace/`

**Nima o'zgardi:** o'qituvchi bo'lmagan foydalanuvchi birovning chizig'ini faqat o'chira oladi: bo'laklar asl chiziq ustida bo'lishi shart, `color` va `width` e'tiborga olinmaydi.

**So'rov/javob farqi:** chetga chiqqan bo'laklarga `403`; juda ko'p nuqtaga `400`.

**Frontend nima qiladi:** bo'laklarni faqat asl chiziq nuqtalaridan tuzing; `403` kelsa chiziqni doskaning joriy holatidan qayta chizing.

## 4. AI testda Listening audiosi biriktirilmasa

**Nima o'zgardi:** test e'lon qilinmay qoralama bo'lib qoladi va bildirishnoma matni shuni aytadi.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:** hech narsa.

## Tegishli hujjatlar

- [Taklif va chetlatish](../api/live/taklif-va-chetlatish.md)
- [Demo o'qituvchi](../api/admin-panel/demo-oqituvchi.md)
- [Qisman o'chirish](../api/board/qisman-ochirish.md)
- [AI bilan test yaratish](../api/quizzes/ai-test-yaratish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
