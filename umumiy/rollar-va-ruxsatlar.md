# Rollar va ruxsatlar

Rollar: `student`, `teacher`, `parent`, `admin`, `super_admin`. Ro'yxatdan o'tishda faqat `teacher`, `parent`, `student`.

**Tasdiqlanmagan o'qituvchida** (`me.is_approved = false`) hech qanday ruxsat yo'q.

`super_admin` barcha ruxsatlarga ega.

| Rol | Ruxsat kalitlari |
|---|---|
| `admin` | `course.view`, `course.moderate`, `lesson.view`, `lesson.cancel`, `attendance.view`, `audit.view`, `user.manage`, `notification.send`, `quiz.view`, `exam.view` |
| `teacher` | `course.create`, `course.edit`, `course.view`, `course.enroll`, `lesson.schedule`, `lesson.edit`, `lesson.cancel`, `lesson.finish`, `lesson.view`, `room.token`, `room.moderate`, `room.leave`, `voice.create`, `voice.join`, `attendance.view`, `chat.use`, `homework.assign`, `homework.view`, `notification.send_students`, `child.create`, `quiz.create`, `quiz.view`, `exam.manage`, `exam.view`, `certificate.manage`, `rating.view_own`, `stats.view_own` |
| `student` | `course.view`, `course.enroll`, `lesson.view`, `lesson.rate`, `room.token`, `room.leave`, `voice.join`, `link.respond`, `attendance.view`, `chat.use`, `homework.submit`, `homework.view`, `quiz.view`, `quiz.attempt`, `exam.view`, `exam.take`, `stats.view_own` |
| `parent` | `chat.use` (shaxsiy chat va farzandi orqali a'zo bo'lgan kanallar), `child.create`, `link.request`, `link.view`, `consent.manage`, `course.view`, `course.enroll`, `lesson.view`, `attendance.view`, `homework.view`, `quiz.view`, `exam.view` |

Ota-ona faqat bog'lanishi **tasdiqlangan** farzandining ma'lumotlarini ko'radi.

## Telefon va taklif kodini kim ko'radi (2026-12-22)

Foydalanuvchi obyektidagi `phone` va `invite_code` maydonlari doim keladi, lekin qiymati faqat quyidagilarga qaytadi, qolganlarga `null`:

- foydalanuvchining o'zi;
- administrator;
- uning guruhi o'qituvchisi;
- tasdiqlangan bog'lanishdagi ota-ona va farzand.

Guruhdoshlar, katalogdagi o'qituvchi, qidiruv natijasi, taklif qilingan lekin hali qo'shilmagan o'quvchi va kutilayotgan bog'lanishda `null`. Ilova `null` bo'lsa telefon qatori va qo'ng'iroq tugmasini yashirsin.

## Bog'liq hujjatlar

- [Umumiy shartnoma indeksi](README.md)
