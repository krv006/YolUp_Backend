# 2026-12-18: guruhga yozilish (Postgres) tuzatildi, davomat hamma ekranda bir xil, boshqa tuzatishlar

**Holat: main** (PR #8; productionga chiqqani alohida tasdiqlanmagan).

## 1. Guruhga yozilish so'rovi (`POST /api/v1/courses/<id>/enroll/`)

**Nima o'zgardi:** yozilish so'rovi Postgresda tranzaksiyasiz ishlayotgan edi, shuning uchun "Qo'shilish" bosilganda server xato (`500`) qaytarishi mumkin edi. Endi so'rov to'liq tranzaksiyada. Javob formati o'zgarmadi: yangi so'rov `201`, takroriy `200`, `status: "pending"`.

**Frontend nima qiladi:** hech narsa. Avval "Qo'shilish" bosilganda javob kelmasa, endi `201` + `pending` keladi; "So'rov yuborildi" holatini ko'rsating.

## 2. Davomat hamma ekranda bir xil qoidada

**Endpointlar:** `GET /analytics/me/`, `GET /dashboard/teacher/`, `GET /analytics/child/<id>/summary/`, `GET /analytics/children/summary/`.

**Nima o'zgardi:** guruhga keyin qo'shilgan o'quvchi qabuldan oldingi darslar uchun "kelmadi" hisoblanmaydi. Ilgari faqat guruh davomati hisoboti shunday edi, endi tahlil, dashboard va ota-ona ko'rinishi ham. Maydon nomlari o'zgarmadi, qiymatlar to'g'rilandi. [Davomat](../api/lessons/davomat.md).

**Frontend nima qiladi:** hech narsa.

## 3. Boshqa tuzatishlar (javob formati o'zgarmaydi)

- Mikrofon/kamera so'rovini rad etishda noma'lum o'quvchi uchun `404` qaytadi (avval `500`): `POST /live/deny-mic/`, `POST /live/deny-camera/`.
- Vazifa javobidagi matnda NUL belgisi (`\u0000`) olib tashlanadi (avval `500`): `POST /homework/assignments/<id>/submit/`.
- AI izohini tahrirlash (`PATCH /homework/submissions/<id>/result/`) Postgresda xato bermaydi.
- Ommaviy dars qo'shishda (`POST /lessons/bulk/`) turli guruhlarning darslari bo'lsa, har guruh o'quvchilari o'z guruhi uchun `lesson.scheduled` oladi.
- Ikki bosqichli himoya (2FA) kirish sessiyasi muddati 10 daqiqada qoladi (kod muddati 5 daqiqaga oshgani uni uzaytirib yubormaydi).
- Dars yozuvini birlashtirish va fon ishlari so'rov ulanishini yopib qo'ymaydi.

## 4. Bildirishnoma kartasi

`lesson.scheduled`, `enrollment.requested`, `homework_submitted` uchun ro'yxatdagi `title` va `category` to'g'rilandi (avval "E'lon" / "Yangi vazifa" chiqardi): [bildirishnomalar](../api/notifications/inbox.md).

## Tegishli hujjatlar

- [Davomat](../api/lessons/davomat.md)
- [Guruhga qo'shilish](../api/lessons/guruhga-qoshilish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
