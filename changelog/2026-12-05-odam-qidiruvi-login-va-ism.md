# 2026-12-05: odam qidiruvi — login platformadan, ism suhbatdoshlardan, `@` ixtiyoriy

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `@` ixtiyoriy

**Endpointlar:** `GET /api/v1/auth/users/search/?q=`, `GET /api/v1/search/?type=people&q=`, `GET /api/v1/courses/<id>/search-students/?q=`

**Nima o'zgardi:** avval `@krv006` login bo'yicha topardi, `krv006` esa hech narsa qaytarmasdi (faqat ism qidiruvi edi). Endi ikkalasi bir xil natija beradi.

**So'rov/javob farqi:** javob maydonlari o'zgarmadi.

## 2. Qidiruv qoidasi

- **Login:** butun platformadan (guruhga qo'shishda taklif kodi ham).
- **Ism va familiya:** faqat siz bilan 1:1 suhbati (ochiq yoki kutilayotgan) bor odamlar orasidan. Guruhga qo'shish qidiruvida bu o'qituvchiga yozgan o'quvchilar: o'qituvchi yangi guruh ochganda unga yozgan o'quvchini ismi bilan topib taklif qila oladi.
- Tartib: login aniq mos kelgan birinchi, keyin ism bo'yicha topilganlar, keyin qolgan login mosliklari.

**Frontend nima qiladi:**

- So'rovdan `@` ni olib tashlash yoki qo'shish shart emas, foydalanuvchi yozganini yuboring.
- `@` siz so'rovda "faqat ism" yoki "natija yo'q" deb taxmin qiluvchi mantiq bo'lsa, olib tashlang.

## 3. Eslatma: materiallardagi "Umumiy" papka

Backend o'zgarmadi: "Umumiy" papka o'quvchi va ota-onaga allaqachon yopiq. `GET /api/v1/materials/courses/<id>/lessons/` javobida ularga `general.available: false` va `file_count: 0`, `?lesson=general` ro'yxati bo'sh, fayl havolasi 403. Frontend hozir papkani o'quvchiga ham ko'rsatyapti: `general.available` `false` bo'lsa "Umumiy" kartasini chizmang.

## Tegishli hujjatlar

- [Foydalanuvchi qidirish](../api/auth/foydalanuvchi-qidirish.md)
- [Global qidiruv](../api/search/qidiruv.md)
- [Guruh o'quvchilari](../api/lessons/guruh-oquvchilari.md)
- [Materiallar papkalari](../api/materials/papkalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
