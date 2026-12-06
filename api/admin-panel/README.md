# Admin panel API (`/api/admin/v1/`)

Bu alohida shartnoma, asosiy API'dan farqi:

- javob va so'rov maydonlari **camelCase**;
- URL oxirida `/` **yo'q**;
- hamma endpoint `user.manage` ruxsatini talab qiladi (admin, super_admin).

Kirish asosiy API orqali (`POST /api/v1/auth/login/`), `Authorization: Bearer <access>`. Xato formati umumiy: [xato formati](../../umumiy/xato-formati.md). Rasm va avatar manzillari (`avatarUrl`) to'liq URL ko'rinishida.

| Fayl | Nimani qamraydi |
|---|---|
| [sessiya.md](sessiya.md) | Joriy admin va chiqish. Panelga kirgan admin ma'lumoti va chiqish. |
| [bildirishnomalar-va-belgilar.md](bildirishnomalar-va-belgilar.md) | Panel bildirishnomalari va menyu belgilari. Sidebar sonlari va admin bildirishnomalari. |
| [dashboard.md](dashboard.md) | Panel dashboard'i. Umumiy ko'rsatkichlar va dinamika. |
| [tariflar.md](tariflar.md) | Tariflar. Tarif ko'rinishi, narx va limitlarni o'zgartirish. |
| [obunalar.md](obunalar.md) | O'qituvchi obunasi va to'lovlari. Obunani ko'rish, tarifga o'tkazish, uzaytirish, eslatma va tarix. |
| [oqituvchilar.md](oqituvchilar.md) | O'qituvchilar ro'yxati va statistikasi. Ro'yxat, statistika va test yaratish ruxsati. |
| [arizalar.md](arizalar.md) | O'qituvchi arizalari. Arizani tasdiqlash yoki rad etish. |
| [demo-oqituvchi.md](demo-oqituvchi.md) | Demo o'qituvchi yaratish. Sinov muddatli o'qituvchi akkaunti ochish. |
| [tizim-holati.md](tizim-holati.md) | Tizim holati va mijoz qurilmalari. Yuklama, tarix va foydalanuvchi qurilmalari. |
| [dars-yozuvlari.md](dars-yozuvlari.md) | Dars yozuvlari ro'yxati. Tayyor yozuvlar. |
| [support.md](support.md) | Panel: support murojaatlari. Murojaatlar, javob va yopish. |
| [shikoyatlar.md](shikoyatlar.md) | Panel: shikoyatlar. Shikoyatlar va qaror. |
| [elonlar.md](elonlar.md) | E'lonlar. E'lon yuborish, qabul qiluvchi qidirish va o'qiganlar. |
| [batch.md](batch.md) | Panel: bir nechta GET bitta so'rovda (`POST /api/admin/v1/batch`). |
| [real-vaqt.md](real-vaqt.md) | Panel: real vaqt. `ws/notifications/` ga ulanish, token yangilanishi, `supportTicket` va badge'lar. |

Umumiy shartnoma: [../../umumiy/README.md](../../umumiy/README.md). O'zgarishlar: [../../CHANGELOG.md](../../CHANGELOG.md).
