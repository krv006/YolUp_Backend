# Profil

O'z profilini ko'rish, tahrirlash, avatarni yuklash va o'chirish, akkauntni o'chirish, o'qituvchi ko'rsatkichlari.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/me/` | kirgan | Profil (maydonlar quyida) |
| PUT, PATCH | `/api/v1/auth/me/` | kirgan | Profilni tahrirlash (avatar uchun multipart) |
| DELETE | `/api/v1/auth/me/` | kirgan | Akkauntni o'chirish, `{password?}` |
| POST, PUT | `/api/v1/auth/me/avatar/` | kirgan (hamma rol) | multipart `avatar` (yoki `image`): JPEG, PNG, WebP, 10 MB gacha -> `200`, `me` obyekti |
| DELETE | `/api/v1/auth/me/avatar/` | kirgan | Avatarni o'chirish |
| GET | `/api/v1/auth/me/stats/` | kirgan | `{groups, students, experience_years}` |

## Til

`preferred_language` (`uz`, `ru`, `en`). Har kirishda (login, ro'yxatdan o'tish, Google/Apple, 2FA, akkaunt almashtirish) so'rovning `Accept-Language` sarlavhasi shu maydonga yoziladi; keyin `PATCH /api/v1/auth/me/` bilan o'zgartiriladi.

## `me` maydonlari

`me` maydonlari: `id, username, first_name, last_name, middle_name, role, phone, email, invite_code, avatar, avg_rating, rating_count, certificates, is_approved, preferred_language, lesson_reminder_minutes, linked_accounts, available_roles, role_switch_blocked (null | phone_required | student_not_allowed), birth_date, city, bio, experience_years, subject, parent_phone, password_changed_at, two_factor_enabled, notify_messages, notify_email, email_verified, phone_verified, phone_verified_at, target_band (0-1600), theme (light | dark | system), text_size (small | medium | large), grade, must_change_password, notify_child_absent, notify_child_new_device, notify_homework_due, muted_kinds (ko'pi bilan 50), can_create_tests, email_setup_required, email_setup_deadline`.

`email_setup_required: true` bo'lsa foydalanuvchiga email qo'shishni eslating (`email_setup_deadline` shu sanani bildiradi, `null` bo'lishi mumkin).

Rasm, ism, familiya yoki login o'zgarsa o'zingizning hamma qurilmangizga va sizni ko'radiganlarga [`user_updated`](../../websocket/bildirishnomalar.md) keladi.

`app_tour_seen` (bool): ilova bilan tanishtiruv oynasi ko'rilgan. `false` bo'lsagina ko'rsating, tugatilsa yoki o'tkazib yuborilsa `PATCH {"app_tour_seen": true}` yuboring.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Maydon xatosi; rasm yo'q, buzilgan, 10 MB dan katta yoki formati boshqa; email boshqa akkauntda ishlatilgan; akkauntni o'chirishda parol noto'g'ri |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Admin o'z akkauntini o'chira olmaydi |

## Bog'liq hujjatlar

- [Email va telefonni tasdiqlash](email-va-telefon.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
