# Qiymat chegaralari

Son, sana va matn maydonlarining chegaralari. Chegaradan tashqari qiymat saqlanmaydi va qirqilmaydi: `400` keladi, sabab `error.details.<maydon>` da. Formada shu chegarani oldindan qo'ying (`maxLength`, `min`, `max`), `400` matnini maydon ostida ko'rsating.

## Sana va vaqt

| Maydon | Qayerda | Chegara |
|---|---|---|
| `starts_at` | dars, imtihon | hozirdan 2 yil oldin va 2 yil keyin oralig'ida |
| `start_date` | dars jadvali | shu oraliq |
| `opens_at`, `due_at` | test | shu oraliq, `due_at` `opens_at` dan keyin |
| `due_at` | uy vazifasi | shu oraliq |
| `scheduled_at` | ovozli xona | kelajakda, ko'pi bilan 2 yil |

Tahrirlashda o'zgarmagan eski sana qayta tekshirilmaydi, shuning uchun eski yozuvni saqlash mumkin.

## Son

| Maydon | Qayerda | Chegara |
|---|---|---|
| `duration_min` | dars | 1-720 daqiqa |
| `time_limit_minutes` | test | 1-600 daqiqa yoki `null` |
| `max_attempts` | test | 1-20 yoki `null` |
| `questions_per_attempt` | test | 1-1000 yoki `null` |
| `order` | test savoli | 0-10 000 |
| `lesson_reminder_minutes` | profil | 0-1440 daqiqa |

## Matn (belgi)

| Maydon | Qayerda | Ko'pi bilan |
|---|---|---|
| `title` | uy vazifasi, kanal, material, imtihon shabloni bandi | 200 |
| `title`, `topic` | savollar bankidan test | 200 |
| `exam_name` | AI test | 120 |
| `group` | imtihon shabloni bandi (`details.items`) | 50 |
| `description` | guruh, klub, dars, test, uy vazifasi | 5000 |
| `description` | kanal, dars bahosi | 2000 |
| `extra_instructions` | uy vazifasi | 5000 |
| `comment` | uy vazifasini topshirish va qoralamasi | 10 000 |
| `grade` | uy vazifasi bahosi yozuvi | 40 |
| `teacher_comment`, qayta topshirish izohi, o'qituvchiga savol | uy vazifasi | 2000 |
| natija matnlari (AI izohini tahrirlash) | uy vazifasi | 5000 |
| `teacher_note` / `late_reason` | davomat | 2000 / 200 |
| `comment` | imtihonni qo'lda baholash | 2000 |
| `subject` / `message` | murojaat | 200 / 5000 |
| `text` | admin javobi va e'loni | 5000 |
| `text` | chat xabari | 4000 |
| `comment` | spam shikoyati | 1000 |
| `recording_title` | darsni yakunlash | 200 |
| `reason` | sertifikatni rad etish | 1000 |
| matn va formula / kod | doskadagi yozuv (`details.stroke`) | 2000 / 6000 |
| `title` | doska varag'i | 120 |

Matndagi yarim emoji (kesilgan belgi) xato bermaydi, olib tashlanadi.

## Bog'liq hujjatlar

- [Xato formati](xato-formati.md)
- [Umumiy shartnoma indeksi](README.md)
