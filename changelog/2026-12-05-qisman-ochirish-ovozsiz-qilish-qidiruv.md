# 2026-12-05: doskada qisman o'chirish, bitta o'quvchini ovozsiz qilish, yangi qidiruv qoidasi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Doskada qisman o'chirish

**Endpointlar:** `POST /api/v1/board/<lesson_id>/replace/`; doska WebSocket'ida `board_replace`.

**Nima o'zgardi:** chiziqning bir qismini o'chirib, qolgan bo'laklarini saqlash mumkin.

**So'rov/javob farqi:** yangi endpoint va yangi hodisa.

**Frontend nima qiladi:** silgich uchun shu endpointdan foydalaning va `board_replace` hodisasini qabul qiling.

## 2. Bitta o'quvchini ovozsiz qilish

**Endpointlar:** `POST /api/v1/live/mute/`

**Nima o'zgardi:** `mute-all` dagi istisnolar ro'yxatisiz bitta o'quvchining mikrofoni yoki kamerasi o'chiriladi.

**So'rov/javob farqi:** yangi endpoint.

**Frontend nima qiladi:** ishtirokchi yonidagi "o'chirish" tugmasini shu endpointga ulang.

## 3. Odamlar qidiruvi (**Buzuvchi o'zgarish**)

**Endpointlar:** `GET /api/v1/auth/users/search/`, `GET /api/v1/search/?type=people`

**Nima o'zgardi:** `@` bilan boshlangan so'rov butun platformadan login bo'yicha, `@` siz so'rov faqat 1:1 suhbatdoshlar orasidan ism bo'yicha qidiradi. Avval boshidagi `@` e'tiborga olinmas edi.

**So'rov/javob farqi:** javob shakli o'zgarmagan, natijalar to'plami o'zgargan.

**Frontend nima qiladi:** `@` belgisini so'rovdan olib tashlamang; qidiruv maydonida "yangi odamni `@login` bilan toping" degan maslahat ko'rsating.

## Tegishli hujjatlar

- [Qisman o'chirish](../api/board/qisman-ochirish.md)
- [Bitta o'quvchini ovozsiz qilish](../api/live/bitta-oquvchini-ovozsiz-qilish.md)
- [Foydalanuvchi qidirish](../api/auth/foydalanuvchi-qidirish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
