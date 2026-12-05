# Tahlil, dashboard, monitoring, materiallar, qidiruv, support, yordam

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md).

## Tahlil (`/api/v1/analytics/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/analytics/dashboard/summary/` | `audit.view` | Platforma ko'rsatkichlari |
| GET | `/api/v1/analytics/dashboard/trends/?period=day\|week\|month\|year` | `audit.view` | |
| GET | `/api/v1/analytics/me/` | `stats.view_own` | O'z statistikasi |
| GET | `/api/v1/analytics/me/trends/?period=` | `stats.view_own` | |
| GET | `/api/v1/analytics/child/<student_id>/summary/` | `link.view` | |
| GET | `/api/v1/analytics/child/<student_id>/scores/?range=8w\|6m\|all` | `link.view` | |
| GET | `/api/v1/analytics/child/<student_id>/rank/?course=&month=` | `link.view` | |
| GET | `/api/v1/analytics/children/summary/?period=week\|month` | `link.view` | Hamma farzandlar |

Farzand bo'yicha endpointlarda `analytics` roziligi o'chirilgan bo'lsa `403 consent_required`.

## Dashboard (`/api/v1/dashboard/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/dashboard/teacher/` | o'qituvchi | |
| GET | `/api/v1/dashboard/activity/?limit=` (50 gacha) | kirgan | `[{id, category, title, body, link_type, link_id, created_at}]` |

## Monitoring (`/api/v1/monitoring/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/monitoring/current/?host=` | `audit.view` | Ma'lumot yo'q bo'lsa `204` |
| GET | `/api/v1/monitoring/history/?hours=&host=` | `audit.view` | |
| GET | `/api/v1/monitoring/client-health/?hours=&lesson=&user=` | `audit.view` | Mijoz qurilmalari hisobotlari |

## Materiallar (`/api/v1/materials/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/materials/?course=&lesson=<id>\|general&kind=pdf\|doc\|audio\|video\|image\|other&search=` | kirgan (o'ziga ko'rinadigan guruhlar) | Fayllar, chatga yuborilganlari ham (`source: upload \| chat`) |
| POST | `/api/v1/materials/` | guruh o'qituvchisi | multipart `course, file, title, lesson?` |
| DELETE | `/api/v1/materials/<id>/` | guruh o'qituvchisi yoki admin | |
| GET | `/api/v1/materials/<id>/file/?inline=1` | guruhni ko'ra oladigan | |
| GET | `/api/v1/materials/courses/` | kirgan | Guruh papkalari: `[{id, title, kind, subject, file_count, recording_count, board_count}]` |
| GET | `/api/v1/materials/courses/<course_id>/lessons/` | guruhni ko'ra oladigan | `{course, general {available, file_count}, lessons [{id, title, starts_at, status, file_count, upload_count, has_recording, has_board}]}` |
| GET | `/api/v1/materials/lessons/<lesson_id>/` | guruhni ko'ra oladigan | Dars papkasi: fayllar, yozuv, doska PDF'i |
| GET | `/api/v1/materials/lessons/<lesson_id>/board.pdf` | guruhni ko'ra oladigan | Oxirida `/` yo'q |

**"Umumiy" papka** (darssiz fayllar va chatga yuborilgan fayllar) faqat o'qituvchi va adminga ochiq. O'quvchi va ota-onada `general.available: false`; tugmani yashiring.

Material maydonlari: `id, course_id, course_title, lesson_id, title, name, size, kind, mime, url, source, uploaded_by, created_at`.

## Qidiruv

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/search/?q=&type=all\|groups\|lessons\|quizzes\|messages\|people&page=&page_size=` | kirgan | `q` kamida 2 belgi, `page_size` 50 gacha -> `{count, next, previous, results, counts}` |

Odam qidiruvida boshidagi `@` e'tiborga olinmaydi.

## Support (`/api/v1/support/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/support/tickets/` | kirgan | Massiv (100 gacha). Admin: `?all=1&status=` |
| POST | `/api/v1/support/tickets/` | kirgan | `{subject, message, category?, device_info? {user_agent, language, platform, screen, url}, attachments}` -> `201` |
| GET | `/api/v1/support/tickets/<id>/` | murojaat egasi yoki admin | Ochilganda o'qilgan deb belgilanadi |
| POST | `/api/v1/support/tickets/<id>/reply/` | murojaat egasi yoki admin | `{message, attachments}` |
| POST | `/api/v1/support/tickets/<id>/close/` | murojaat egasi yoki admin | |
| POST | `/api/v1/support/tickets/<id>/rate/` | murojaat egasi | `{stars: 1-5, tags, comment}` (izoh 500 belgigacha) |
| GET | `/api/v1/support/attachments/<id>/` | murojaat egasi yoki admin | Himoyalangan fayl |

Biriktirma: PNG, JPG, PDF; son va hajm chegarasi `help/config/` da. Admin javobida ovozli xabar ham bo'lishi mumkin (audio mime).

Murojaat maydonlari: `id, number, category, subject, status, created_at, updated_at, last_message, user, queue_position, queue_minutes, unread, rating, messages [{id, body, from_staff, author, created_at, attachments}]`.

## Yordam markazi (`/api/v1/help/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/help/config/` | hammaga | `{online, reply_minutes, hours, telegram, telegram_url, phone, attachments {max_mb, max_files}}` |
| GET | `/api/v1/help/videos/?role=&category=` | kirgan | |
| GET | `/api/v1/help/faq/?role=` | kirgan | |
| POST | `/api/v1/help/feedback/` | kirgan | `{article, helpful, reason?, comment?, language?}` -> `201` |

## Holat va hujjat

| Method | Yo'l | Kim | Izoh |
|---|---|---|---|
| GET | `/api/health/` | hammaga | `200` yoki `503` |
| GET | `/api/schema/` | productionda standart holatda yopiq | OpenAPI sxemasi |
| GET | `/api/docs/` | productionda standart holatda yopiq | Swagger UI |
