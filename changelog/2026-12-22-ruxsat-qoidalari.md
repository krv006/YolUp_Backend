# 2026-12-22: ruxsat qoidalari

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. `phone` va `invite_code`

**Endpointlar:** foydalanuvchi obyekti keladigan hamma joy (chat a'zolari, guruh katalogi, qidiruv, bog'lanishlar, takliflar)

**Nima o'zgardi:** bu ikki maydon faqat o'ziga, administratorga, guruh o'qituvchisiga va tasdiqlangan ota-ona/farzandga qiymat bilan keladi.

**So'rov/javob farqi:** maydonlar joyida, qolganlarga qiymati `null`. **Buzuvchi o'zgarish**, agar ilova `phone` ni doim matn deb kutsa.

**Frontend nima qiladi:** `null` bo'lsa telefon qatori va qo'ng'iroq tugmasini yashiring.

## 2. Guruhdan chiqarish va chetlatish

**Endpointlar:** `POST /api/v1/courses/<id>/unenroll/`, `DELETE /api/v1/clubs/<id>/members/<student_id>/`, `POST /api/v1/live/ban/`; `ws/chat/`, `ws/board/`

**Nima o'zgardi:** guruhdan chiqarilgan o'quvchi jonli dars va ovozli xonadan ham chiqariladi, chat va doska ulanishlari `4403` bilan yopiladi. Chetlatilganda doska ulanishi yopiladi.

**Frontend nima qiladi:** `4403` da qayta ulanmang, guruhlar ro'yxatini yangilang.

## 3. Jonli dars va doska

**Endpointlar:** `POST /api/v1/live/request-mic/`, `request-camera/`, `grant-mic/`, `grant-camera/`, `invite/`, `focus/`; `/api/v1/board/<lesson_id>/...`

**Nima o'zgardi:** mikrofon va kamera so'rovi hamda taklif faqat jonli darsda ishlaydi. O'quvchi xonada bo'lmasa ruxsat berish tushunarli `400` qaytaradi. Doskada chizish ruxsati dars tugashi yoki guruhdan chiqish bilan tugaydi.

**Frontend nima qiladi:** bu tugmalarni faqat `status: "live"` da ko'rsating, `400` matnini foydalanuvchiga chiqaring.

## 4. Ovozli xona

**Endpointlar:** `POST /api/v1/voice-rooms/<id>/close/`, `POST /api/v1/voice-rooms/<id>/raise-hand/`

**Nima o'zgardi:** yopilgan xonadan hamma darhol chiqariladi. Taklif bilan kiriladigan xonada so'rovi tasdiqlanmagan odam qo'l ko'tara olmaydi (`403`).

**Frontend nima qiladi:** media ulanishi uzilganda xona oynasini yoping.

## 5. Tasdig'i olib tashlangan o'qituvchi

**Endpointlar:** `GET /api/v1/courses/`, `GET /api/v1/lessons/`, `GET /api/v1/schedule/`

**Nima o'zgardi:** bunday o'qituvchiga `403`.

**Frontend nima qiladi:** `me.is_approved: false` bo'lsa bu sahifalar o'rniga "Tasdiq kutilmoqda" holatini ko'rsating.

## 6. Chat

**Endpointlar:** `PATCH /api/v1/chat/messages/<id>/`, `POST /api/v1/chat/rooms/<id>/messages/`

**Nima o'zgardi:** yozish huquqi yo'q odam eski xabarini ham tahrirlay olmaydi (`403`). Vazifa kartasi faqat e'lon qilingan va butun guruhga berilgan vazifa uchun (`400`).

**Frontend nima qiladi:** tugmalarni `capabilities` bo'yicha ko'rsating.

## Tegishli hujjatlar

- [Rollar va ruxsatlar](../umumiy/rollar-va-ruxsatlar.md)
- [Guruh o'quvchilari](../api/lessons/guruh-oquvchilari.md)
- [Mikrofon va kamera](../api/live/media-sorovlari.md)
- [Taklif va chetlatish](../api/live/taklif-va-chetlatish.md)
- [Chizish ruxsati](../api/board/chizish-ruxsati.md)
- [Ovozli xonalar](../api/voice-rooms/xonalar.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
