# O'qituvchi taklifi (o'quvchini guruhga qo'shish roziligi)

O'qituvchi o'quvchini guruhiga qo'shganda, ayrim hollarda bu darhol a'zolik emas, balki **taklif** bo'ladi: o'quvchi yoki uning tasdiqlangan ota-onasi qabul qilgandan keyingina o'quvchi guruhga kiradi.

## Qachon taklif, qachon darhol a'zo

`POST /api/v1/courses/<id>/enroll/` (o'qituvchi) natijasi:

| Holat | Natija |
|---|---|
| O'quvchi shu o'qituvchining boshqa guruhida o'qiydi (`approved`) | Darhol `approved` |
| O'quvchining o'zi shu guruhga so'rov yuborgan (`pending`, `invited: false`) | So'rov tasdiqlanadi: `approved` |
| Hisobni o'qituvchining o'zi yaratgan (`POST /auth/children/` + `course_id`) | Darhol `approved` |
| Boshqa hollarda | Taklif: `status: "pending"`, `invited: true` |
| O'quvchi taklifni rad etgan | `400`: qayta taklif yuborib bo'lmaydi, o'quvchi taklif havolasi orqali qo'shilishi mumkin |

Taklif qabul qilinmaguncha o'quvchi darslarga, guruh chatiga kirmaydi va o'qituvchi unga so'rovsiz shaxsiy xabar yoza olmaydi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/courses/invitations/` | o'quvchi (o'ziga), ota-ona (tasdiqlangan farzandlariga) | Javob kutayotgan takliflar, sahifalangan: `[{id, course, course_title, student, status, invited, invited_by, created_at}]` |
| POST | `/api/v1/courses/invitations/respond/` | o'quvchi yoki tasdiqlangan ota-ona | `{enrollment_id, action: "accept" \| "decline"}` -> enrollment (`status: approved` yoki `declined`) |

`EnrollmentSerializer` ga ikki maydon qo'shildi (enroll javobi, `requests`, `invitations`): `invited` (bool) va `invited_by` (o'qituvchi, `UserSerializer` ko'rinishida yoki `null`).

Boshqa yo'llar:

- O'quvchi taklif qilingan guruhga o'zi yozilsa (`enroll` yoki taklif havolasi `join`) — taklif qabul qilingan hisoblanadi.
- O'qituvchining `GET /courses/requests/` ro'yxatida o'z takliflari ko'rinmaydi; ularni `requests/respond/` bilan tasdiqlab bo'lmaydi (`400`).
- Taklifni bekor qilish: `POST /courses/<id>/unenroll/ {student_id}`.

## Bildirishnomalar

| `kind` | Kimga | Qachon |
|---|---|---|
| `enrollment.invited` | O'quvchi va tasdiqlangan ota-onalari | O'qituvchi taklif yubordi. `link_type: "enrollment_invitation"`, `link_id` — enrollment id, `data: {enrollment_id, course_id}` |
| `enrollment.invitation_accepted` | O'qituvchi | Taklif qabul qilindi (`link_type: "course"`) |
| `enrollment.invitation_declined` | O'qituvchi | Taklif rad etildi (`link_type: "course"`) |

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | `action` noto'g'ri; o'quvchi taklifni rad etgan (qayta taklif); o'qituvchi o'z taklifini tasdiqlamoqchi |
| 404 | Taklif topilmadi (boshqa odamniki yoki allaqachon javob berilgan) |

## Bog'liq hujjatlar

- [Guruh o'quvchilari](guruh-oquvchilari.md)
- [Guruhga qo'shilish va taklif havolasi](guruhga-qoshilish.md)
