# Guruh o'quvchilari

O'quvchini yozish va chiqarish, ro'yxat va qidiruv.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/courses/<id>/enroll/` | `course.enroll` | `{student_id?}` (yoki `student`) -> `201` yoki `200` |
| POST | `/api/v1/courses/<id>/unenroll/` | `course.enroll` | `{student_id?}` -> `{removed}`. O'qituvchi o'quvchini chiqarsa o'quvchiga `enrollment.removed` xabari boradi. Qayta qo'shilganda asl birinchi qo'shilgan sana tiklanadi ([davomat](davomat.md)) |
| GET | `/api/v1/courses/<id>/students/` | guruh o'qituvchisi yoki admin | `?with_presence=1` -> `[{id, name, username, avatar, is_online, last_seen}]` |
| GET | `/api/v1/courses/<id>/search-students/?q=` | guruh o'qituvchisi yoki admin | Qo'shish uchun o'quvchi qidirish (pastga qarang) -> `[{...user, enroll_status}]`, 10 tagacha |

## Guruhga qo'shish uchun qidiruv (`search-students`)

- **Login** yoki **taklif kodi** bo'yicha: butun platformadagi o'quvchilar.
- **Ism va familiya** bo'yicha: faqat guruh o'qituvchisiga 1:1 yozgan o'quvchilar (suhbati ochiq yoki so'rovi kutilayotgan). Bloklangan suhbat sanalmaydi.
- Boshidagi `@` ixtiyoriy: `@krv006` va `krv006` bir xil.
- Kamida 2 belgi. Tartib: login aniq mos kelgan birinchi, keyin ism bo'yicha topilganlar, keyin qolgan login mosliklari.
- `enroll_status`: o'quvchining shu guruhdagi holati (`approved`, `pending`, ...) yoki `null`.

## Guruhdan chiqarilganda (2026-12-22)

O'quvchi shu guruhning jonli darsidan va ovozli xonasidan darhol chiqariladi, doska (`4403`) va chat (`removed`, keyin `4403`) ulanishlari yopiladi. Ilova bunday uzilishda qayta ulanmasin, guruhlar ro'yxatini yangilasin.

Guruhda bo'lmagan qidiruv natijasida `phone` va `invite_code` `null` ([kim ko'radi](../../umumiy/rollar-va-ruxsatlar.md)).

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q); O'quvchi sizga bog'lanmagan yoki guruh sizniki emas |
| 404 | Guruh yoki o'quvchi topilmadi; login yoki taklif kodi kiritilmagan |

## Bog'liq hujjatlar

- [Farzand akkaunti](../auth/farzand-akkaunti.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)

## O'qituvchi qo'shganda (2026-12-06)

O'qituvchining `enroll` so'rovi har doim ham darhol `approved` emas: notanish o'quvchi uchun bu taklif (`status: "pending"`, `invited: true`), o'quvchi yoki tasdiqlangan ota-ona qabul qiladi. Batafsil: [O'qituvchi taklifi](oqituvchi-taklifi.md).
