# Autentifikatsiya va akkauntlar

Umumiy qoidalar: [../UMUMIY.md](../UMUMIY.md). Kirish, token yangilash va chiqish tafsiloti ham o'sha yerda.

## Ro'yxatdan o'tish va kirish

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/register/` | hammaga | `{username (@ belgisisiz), password, role: teacher\|parent\|student, first_name, last_name, phone, phone_token?, email?, email_token?}` -> `201` foydalanuvchi + `access`, `refresh` |
| GET | `/api/v1/auth/register/options/` | hammaga | `{email_required, email_available, phone_available}`: forma shunga qarab chiziladi |
| POST | `/api/v1/auth/register/phone/request/` | hammaga | `{phone}` -> `{sent, expires_in, retry_after}` |
| POST | `/api/v1/auth/register/phone/verify/` | hammaga | `{phone, code}` -> `{phone_token, ...}` |
| POST | `/api/v1/auth/register/email/request/` | hammaga | `{email}` -> `{sent, expires_in, retry_after}` |
| POST | `/api/v1/auth/register/email/verify/` | hammaga | `{email, code}` -> `{email_token, expires_in}` |
| POST | `/api/v1/auth/login/` | hammaga | `{username, password}` -> tokenlar yoki 2FA talabi |
| POST | `/api/v1/auth/2fa/login/` | hammaga | `{challenge_token, code}` -> `{access, refresh}` |
| POST | `/api/v1/auth/social/<provider>/` | hammaga | `provider`: `google` yoki `apple`. `{id_token, role?, first_name?, last_name?}`. Javob: `200` tokenlar; `200` 2FA talabi; `201` yangi foydalanuvchi + tokenlar; `200` `{signup_required, email, first_name, last_name}` (rol tanlatib qayta yuboring) |
| POST | `/api/v1/auth/token/refresh/` | hammaga | `{refresh}` |
| POST | `/api/v1/auth/logout/` | kirgan | `{refresh, device_id?}` -> `204` |
| GET | `/api/v1/auth/username-available/?username=` | kirgan | `{available, valid, suggestions}` |

Email boshqa odamning akkauntida bo'lsa ro'yxatdan o'tish, profil tahriri va email almashtirish `email` maydonida xato qaytaradi. Bitta odamning bog'langan rol-akkauntlari bir xil emailda bo'lishi mumkin.

## Profil

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/me/` | kirgan | Profil (maydonlar quyida) |
| PUT, PATCH | `/api/v1/auth/me/` | kirgan | Profilni tahrirlash (avatar uchun multipart) |
| DELETE | `/api/v1/auth/me/` | kirgan | Akkauntni o'chirish, `{password?}` |
| DELETE | `/api/v1/auth/me/avatar/` | kirgan | Avatarni o'chirish |
| GET | `/api/v1/auth/me/stats/` | kirgan | `{groups, students, experience_years}` |
| POST | `/api/v1/auth/me/email/request/` | kirgan | `{email}`: yangi emailga kod |
| POST | `/api/v1/auth/me/email/confirm/` | kirgan | `{email, code}` |
| POST | `/api/v1/auth/me/phone/request/` | kirgan | `{phone}` |
| POST | `/api/v1/auth/me/phone/confirm/` | kirgan | `{phone, code}` |
| POST | `/api/v1/auth/email/send-code/` | kirgan | Joriy emailni tasdiqlash kodi |
| POST | `/api/v1/auth/email/verify/` | kirgan | `{code}` -> `{verified}` |
| POST | `/api/v1/auth/phone/send-code/` | kirgan | Joriy telefonni tasdiqlash kodi |
| POST | `/api/v1/auth/phone/verify/` | kirgan | `{code}` -> `{verified}` |
| GET | `/api/v1/auth/me/certificates/` | `certificate.manage` | O'qituvchi sertifikatlari |
| POST | `/api/v1/auth/me/certificates/` | `certificate.manage` | multipart `file, title, issuer, issued_year` |
| DELETE | `/api/v1/auth/me/certificates/<id>/` | `certificate.manage` | |
| GET | `/api/v1/auth/me/ratings/` | `rating.view_own` | O'qituvchiga qo'yilgan baholar |

`me` maydonlari: `id, username, first_name, last_name, middle_name, role, phone, email, invite_code, avatar, avg_rating, rating_count, certificates, is_approved, preferred_language, lesson_reminder_minutes, linked_accounts, available_roles, role_switch_blocked (null | phone_required | student_not_allowed), birth_date, city, bio, experience_years, subject, parent_phone, password_changed_at, two_factor_enabled, notify_messages, notify_email, email_verified, phone_verified, phone_verified_at, target_band (0-1600), theme (light | dark | system), text_size (small | medium | large), grade, must_change_password, notify_child_absent, notify_child_new_device, notify_homework_due, muted_kinds (ko'pi bilan 50), can_create_tests, email_setup_required, email_setup_deadline`.

`email_setup_required: true` bo'lsa foydalanuvchiga email qo'shishni eslating (`email_setup_deadline` shu sanani bildiradi, `null` bo'lishi mumkin).

## Parol va ikki bosqichli himoya

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/password/reset/request/` | hammaga | `{phone}` yoki `{email}`. Noma'lum telefon `404`; yuborish xizmati ulanmagan bo'lsa `503` |
| POST | `/api/v1/auth/password/reset/verify/` | hammaga | `{phone \| email, code}` -> `{reset_token, expires_in}` |
| POST | `/api/v1/auth/password/reset/confirm/` | hammaga | `{reset_token, password}` -> `{ok}` |
| POST | `/api/v1/auth/password/change/` | kirgan | `{current_password, new_password}` -> `{password_changed_at}` |
| GET | `/api/v1/auth/2fa/` | kirgan | `{enabled}` |
| POST | `/api/v1/auth/2fa/enable/` | kirgan | `{password}` |
| POST | `/api/v1/auth/2fa/confirm/` | kirgan | `{code}` |
| POST | `/api/v1/auth/2fa/disable/` | kirgan | `{password}` |

## Seanslar va kirish tarixi

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/sessions/` | kirgan | `[{id, device, ip, city, last_active, is_current}]` |
| DELETE | `/api/v1/auth/sessions/<id>/` | kirgan | Seansni yopish |
| POST | `/api/v1/auth/sessions/logout-others/` | kirgan | `{revoked}` |
| GET | `/api/v1/auth/logins/` | kirgan | `?student=&device=phone\|tablet\|computer&group=device&from=&to=&page=&page_size=`. `page` berilmasa massiv (ko'pi bilan 50) |
| POST | `/api/v1/auth/logins/<id>/recognize/` | `link.view` | Ota-ona: "Bu farzandim" |

`group=device` bilan har qurilma bitta qator: `device, browser, os, device_type, last_login_at, first_login_at, login_count, last_ip, location, country, session_active, is_current, last_login_id, last_seen_at`. Qurilmalar oxirgi faollik (`last_seen_at`) bo'yicha tartiblangan. Farzand uchun (`student=`) `analytics` roziligi o'chirilgan bo'lsa `403 consent_required`.

## Akkauntlarni bog'lash va rol almashtirish

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/account-links/` | kirgan | `{username, password}` -> `201 {account, linked_accounts}` |
| POST | `/api/v1/auth/switch/<account_id>/` | kirgan | Bog'langan akkauntga o'tish -> `{access, refresh, user}` |
| POST | `/api/v1/auth/switch-role/` | kirgan | `{role}`. `409 account_exists`: shu rolda alohida akkaunt bor, `account-links/` bilan bog'lang |

`me.available_roles` va `me.role_switch_blocked` rol almashtirish tugmasi holatini bildiradi.

## Ota-ona va farzand

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| POST | `/api/v1/auth/children/` | `child.create` | Farzand (o'quvchi) akkaunti yaratish: `{username, password, first_name, last_name, parent_phone?, course_id? (o'qituvchi), grade?}` |
| GET | `/api/v1/auth/links/` | kirgan | Bog'lanishlar ro'yxati |
| POST | `/api/v1/auth/links/request/` | `link.request` | `{username}` yoki `{invite_code}` -> `201` yoki `200` |
| POST | `/api/v1/auth/links/<id>/respond/` | `link.respond` | O'quvchi: `{action: approve \| decline}` |
| POST | `/api/v1/auth/links/<id>/cancel/` | `link.request` | So'rovni bekor qilish |
| POST | `/api/v1/auth/links/<id>/remind/` | `link.request` | Eslatma, sutkasiga bir marta (`429`) |
| POST, DELETE | `/api/v1/auth/links/<id>/unlink/` | `link.request` | Bog'lanishni uzish |
| POST, DELETE | `/api/v1/auth/links/<id>/` | `link.request` | Yuqoridagi bilan bir xil |
| GET | `/api/v1/auth/children/<student_id>/sessions/` | `link.view` | Farzand seanslari |
| POST | `/api/v1/auth/children/<student_id>/sessions/logout-all/` | `link.view` | `{ended}` |
| DELETE | `/api/v1/auth/children/<student_id>/sessions/<session_id>/` | `link.view` | |
| GET | `/api/v1/auth/consents/` | `consent.manage` | Roziliklar |
| POST | `/api/v1/auth/consents/` | `consent.manage` | `{student, kind, granted}` |

Bog'lanish maydonlari: `id, parent, student, status, created_at, responded_at, grade, courses_count, last_seen_at, is_online, expires_at, reminded_at`.

## Foydalanuvchi qidirish va o'qituvchilar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/users/search/?q=` | o'qituvchi, ota-ona, o'quvchi; boshqalar uchun `user.manage` | Kamida 2 belgi; boshidagi `@` e'tiborga olinmaydi |
| GET | `/api/v1/auth/teachers/` | `user.manage` | O'qituvchilar statistikasi |
| GET | `/api/v1/auth/teachers/pending/` | `user.manage` | Tasdiq kutayotganlar |
| GET | `/api/v1/auth/teachers/video-stats/` | `user.manage` | |
| POST | `/api/v1/auth/teachers/<id>/approve/` | `user.manage` | |
| GET | `/api/v1/auth/teachers/<id>/stats/` | `user.manage` | |
| GET | `/api/v1/auth/teachers/<id>/ratings/` | `user.manage` | |

## Admin endpointlari (`/api/v1/admin/`)

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| PATCH | `/api/v1/admin/users/<id>/test-access/` | `user.manage` | `{enabled}`: test yaratish xizmati |
| GET | `/api/v1/admin/certificates/?status=pending\|verified\|rejected\|all` | `user.manage` | |
| POST | `/api/v1/admin/certificates/<id>/verify/` | `user.manage` | |
| POST | `/api/v1/admin/certificates/<id>/reject/` | `user.manage` | `{reason}` |
| GET | `/api/v1/admin/reports/?status=open\|resolved\|dismissed` | `user.manage` | Chat shikoyatlari |
| GET | `/api/v1/admin/reports/<id>/` | `user.manage` | |
| POST | `/api/v1/admin/reports/<id>/resolve/` | `user.manage` | |
| POST | `/api/v1/admin/reports/<id>/dismiss/` | `user.manage` | |
| POST | `/api/v1/admin/reports/<id>/unblock/` | `user.manage` | |
