# Testlar (`/api/v1/quizzes/`) va o'quvchi AI

**Test yaratish xizmati:** `POST` bilan test yaratadigan endpointlar (qo'lda, import, AI, nusxa berish) `quiz.create` dan tashqari yoqilgan xizmatni ham talab qiladi (`me.can_create_tests`). Quyida bu "+ xizmat" deb belgilangan. Yoqilmagan bo'lsa `403 permission_denied`.

| Fayl | Nimani qamraydi |
|---|---|
| [testlar.md](testlar.md) | Testlar. Test ro'yxati, yaratish, ko'rish, tahrirlash, e'lon qilish va o'chirish. |
| [savol-tuzilishi.md](savol-tuzilishi.md) | Savol tuzilishi, rasm va audio. Savol turlari, maydonlari, savol rasmi va guruh audiosi. |
| [guruhga-berish.md](guruhga-berish.md) | Testni guruhga berish va auditoriya. Testni nusxalab guruhga berish va kimlar yechishini tanlash. |
| [javob-taklifi.md](javob-taklifi.md) | AI to'g'ri javob taklifi. Savollarga to'g'ri javobni AI taklif qiladi; natija saqlanmaydi. |
| [eksport.md](eksport.md) | Testni fayl qilib yuklab olish. PDF, Word, Excel, CSV yoki JSON. |
| [yechish.md](yechish.md) | Testni yechish. O'quvchi testni boshlaydi, qoralama saqlaydi va javob topshiradi. |
| [natijalar.md](natijalar.md) | Test natijalari. Urinishlar, yechmaganlar, savollar statistikasi, eksport va guruhga ulashish. |
| [fayldan-import.md](fayldan-import.md) | Fayldan import va shablon. Word, Excel yoki JSON fayldan test yaratish; tayyor shablon. |
| [matn-va-google-import.md](matn-va-google-import.md) | Matn, Google Doc va ochiq Google Form'dan import. Havola yoki matndan test yaratish. |
| [google-forms-oauth.md](google-forms-oauth.md) | Google Form'ni to'g'ri javoblar bilan import. Forma egasi Google bilan ulanadi. |
| [ai-test-yaratish.md](ai-test-yaratish.md) | AI bilan test yaratish. Material, qoida yoki standart asosida testni AI yaratadi. |
| [mini-test-va-savol-banki.md](mini-test-va-savol-banki.md) | Xatolar bo'yicha mini test va savol bankidan test. Mavjud natija yoki bankdan tez test yig'ish. |
| [oquvchi-ai.md](oquvchi-ai.md) | O'quvchi AI yordamchisi. Xato javobni tushuntirish va mashq savollari. |

Umumiy shartnoma: [../../umumiy/README.md](../../umumiy/README.md). O'zgarishlar: [../../CHANGELOG.md](../../CHANGELOG.md).
