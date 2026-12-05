# Admin panel API (`/api/admin/v1/`)

Bu alohida shartnoma, asosiy API'dan farqi:

- javob va so'rov maydonlari **camelCase**;
- URL oxirida `/` **yo'q**;
- hamma endpoint `user.manage` ruxsatini talab qiladi (admin, super_admin).

Kirish asosiy API orqali (`POST /api/v1/auth/login/`), `Authorization: Bearer <access>`. Xato formati umumiy: [../UMUMIY.md](../UMUMIY.md). Rasm va avatar manzillari (`avatarUrl`) to'liq URL ko'rinishida.

## Sessiya va umumiy

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/me` | `{id, name, avatarUrl, role}` |
| POST | `/api/admin/v1/auth/logout` | `{refresh, device_id?}` -> `204` |
| GET | `/api/admin/v1/badges` | `{pendingApplicants, openTickets, newComplaints}` |
| GET | `/api/admin/v1/notifications` | `{items, unreadCount}` |
| POST | `/api/admin/v1/notifications/read` | `{ids: [matn]}` -> `204` |

## Dashboard

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/dashboard/summary` | |
| GET | `/api/admin/v1/dashboard/trends?period=day\|week\|month\|year` | |

## Tariflar

Tarif kalitlari: `start`, `pro`, `business`, `demo`.

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/plans/overview` | |
| PUT | `/api/admin/v1/plans` | `{<tarif>: {priceMonthly, trialDays (faqat demo; boshqalarda null), limits: {maxStudents, maxGroups, groupSize}}}` -> `204` |
| GET | `/api/admin/v1/plans/<plan_id>/teachers` | |

## O'qituvchilar va obuna

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/teachers/roster` | |
| GET | `/api/admin/v1/teachers/<id>/subscription` | |
| GET | `/api/admin/v1/teachers/<id>/stats` | Jumladan `attendanceRate, homeworkSubmitRate, testsCreated` |
| GET | `/api/admin/v1/teachers/<id>/payments` | `[{id, planId, amount, months, paidAt, kind}]`, yangisi birinchi |
| POST | `/api/admin/v1/teachers/<id>/move-plan` | `{planId: start \| pro \| business, months: 1 \| 3 \| 6}`: obuna bugundan boshlanadi |
| POST | `/api/admin/v1/teachers/<id>/extend-trial` | `{days: 1-365}`; faqat demo, aks holda `409` |
| POST | `/api/admin/v1/teachers/<id>/extend-subscription` | `{months: 1 \| 3 \| 6}`; muddat tugamagan bo'lsa tugash kunidan, tugagan bo'lsa bugundan; demo uchun `409` |
| POST | `/api/admin/v1/teachers/<id>/payment-reminder` | `204` |
| PATCH | `/api/admin/v1/teachers/<id>/test-creation` | `{enabled}` -> `{name, enabled}` |
| POST | `/api/admin/v1/teacher-applicants/<id>/approve` | Arizani tasdiqlash |
| POST | `/api/admin/v1/teacher-applicants/<id>/reject` | `{reason?}` (500 belgigacha) -> `204`; tasdiqlangan yoki allaqachon rad etilgan bo'lsa `409` |
| POST | `/api/admin/v1/demo-teachers` | `{name (3+ belgi), subject (2+), phone, trialDays (1-90), source?: instagram \| telegram \| referral \| other, sendSms?}` -> `201`. Kirish ma'lumotlari javobda kelmaydi, `sendSms: true` bo'lsa SMS bilan yuboriladi. Telefon band bo'lsa `409` |

Tarif limitlari hisobot va ogohlantirish uchun.

## Tizim

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/system/health` | Jumladan `activeConnections` |
| GET | `/api/admin/v1/system/server-history?hours=` | Jumladan `uptimePercent` |
| GET | `/api/admin/v1/system/client-health?hours=` | Jumladan `avgLatencyMs, videoResolution, micActive`; `packetLossPercent` hozircha `null` |
| GET | `/api/admin/v1/system/recordings?limit=` (1-100, standart 20) | `[{id, lessonTitle, teacherName, durationMinutes, sizeMb, quality, recordedAt}]`; `sizeMb` `null` bo'lishi mumkin, `quality` hozircha `null` |

## Support

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/support/tickets` | |
| POST | `/api/admin/v1/support/tickets/<id>/replies` | JSON `{text}` yoki multipart `text` + `attachments` (rasm, PDF, ovozli xabar: webm, ogg, mp3, m4a, wav). Yopilgan murojaatga `409` |
| POST | `/api/admin/v1/support/tickets/<id>/close` | |

## Shikoyatlar

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/complaints` | Har birida `number` va `chat {kind: private \| group, title}` |
| POST | `/api/admin/v1/complaints/<id>/approve` | Qaror allaqachon qabul qilingan bo'lsa `409` |
| POST | `/api/admin/v1/complaints/<id>/reject` | |

## E'lonlar

| Method | Yo'l | So'rov va javob |
|---|---|---|
| GET | `/api/admin/v1/announcements` | |
| POST | `/api/admin/v1/announcements` | `{audience: {kind: "all"} \| {kind: "user", userId}, text, title? (120 belgigacha)}` -> `201` |
| GET | `/api/admin/v1/announcements/recipients?q=` | Qabul qiluvchi qidirish |
| GET | `/api/admin/v1/announcements/<id>/readers` | |
