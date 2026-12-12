# AI izohini tahrirlash

O'qituvchi AI yozgan izohlarni (savol bo'yicha tahlil, to'g'ri javob, xatolar, umumiy xulosa) o'quvchiga ko'rinishidan
oldin yoki keyin tuzatadi. Baho bu yerda o'zgarmaydi: u [baholash](baholash.md) orqali qo'yiladi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| PATCH | `/api/v1/homework/submissions/<id>/result/` | guruh o'qituvchisi (`homework.assign`) | `{feedback?, questions?, summary?}` -> `200`, yangilangan topshiriq (o'qituvchi ko'rinishi) |

## Maydonlar

Faqat yuborilgan maydonlar o'zgaradi, qolgani avvalgidek qoladi.

| Maydon | Turi | Nima |
|---|---|---|
| `feedback` | matn | Umumiy izoh (`result.feedback`) |
| `questions` | massiv | `[{question_number, analysis?, expected_solution?, correct_answer?, student_answer?, mistakes?, suggestions?}]` |
| `summary` | obyekt | `{strengths?, weaknesses?, topics_to_review?, recommendations?}`, har biri matnlar massivi |

- `question_number` — `result.questions[].question_number` dagi raqam. Shu raqamli savol natijada bo'lishi shart.
- Matn maydonlari 5000 belgigacha. `mistakes`, `suggestions` va `summary` ro'yxatlari 30 tagacha matn; bo'sh qatorlar tashlanadi.
- Savol balli (`score`) va umumiy baho o'zgarmaydi.

Misol:

```json
{
  "questions": [
    {"question_number": 3, "analysis": "K-H2 to'g'ri, K-H4 da alkan deb yozish kerak edi.", "mistakes": ["K-H4: alken emas, alkan"]}
  ],
  "summary": {"weaknesses": ["Organik birikmalar nomlanishi"]}
}
```

## Qoidalar

- Faqat `pending_review` yoki `done` holatidagi topshiriqda. `checking` (AI hali ishlayapti) holatida 400.
- O'quvchi tahrirlangan `result` ni ko'radi (tasdiqlangandan keyin). AI'ning asl natijasi `ai_result` da o'zgarmay qoladi.
- Tahrirlangan natijada `result.edited_by_teacher: true`.
- Tasdiqlangan (`done`) topshiriq tahrirlansa o'quvchiga "natija yangilandi" bildirishnomasi boradi.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Hech qanday maydon yuborilmadi; topshiriq tahrirlanadigan holatda emas; noto'g'ri tur; `question_number` yo'q yoki natijada bunday savol yo'q |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Guruh o'qituvchisi emas |
| 404 | Topshiriq topilmadi |

## Bog'liq hujjatlar

- [Baholash](baholash.md)
- [Topshiriq maydonlari](topshiriqlar.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Modul indeksi](README.md)
