# Guruh o'quvchilari

O'quvchini yozish va chiqarish, ro'yxat va qidiruv.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/courses/<id>/enroll/` | `course.enroll` | `{student_id?}` (yoki `student`) -> `201` yoki `200` |
| POST | `/api/v1/courses/<id>/unenroll/` | `course.enroll` | `{student_id?}` -> `{removed}` |
| GET | `/api/v1/courses/<id>/students/` | guruh o'qituvchisi yoki admin | `?with_presence=1` -> `[{id, name, username, avatar, is_online, last_seen}]` |
| GET | `/api/v1/courses/<id>/search-students/?q=` | guruh o'qituvchisi yoki admin | Qo'shish uchun o'quvchi qidirish |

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
