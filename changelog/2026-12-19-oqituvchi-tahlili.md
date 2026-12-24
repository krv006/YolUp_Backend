# 2026-12-19: o'qituvchi tahlili — guruhlar va o'quvchilar kesimi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Uchta yangi endpoint

**Endpointlar:** yangi `GET /api/v1/analytics/teacher/overview/`, `GET /api/v1/analytics/teacher/courses/<id>/`,
`GET /api/v1/analytics/teacher/students/<id>/`. Hammasida `?range=7d|30d|90d|all` (standart `30d`).

**Nima o'zgardi:** o'qituvchi "Tahlil" bo'limida guruhlarni solishtiradi, guruh ichida har o'quvchini va bitta
o'quvchining to'liq natijalarini ko'radi: davomat, vazifalar, testlar, ball, oldingi davrga nisbatan o'zgarish.
Kimga e'tibor kerakligi va sababi tayyor matn bilan keladi.

**So'rov/javob farqi:** eski `GET /api/v1/analytics/me/` va `me/trends/` o'zgarmadi. Yangi javob qisqartirilgan holda:

```json
{
  "range": "30d",
  "totals": {"groups_count": 3, "students_count": 42, "attendance_rate": 86.4, "homework_completion": 71.0, "score": 78.2, "pending_reviews": 5, "attention_count": 4},
  "deltas": {"attendance_rate": 3.1, "homework_completion": -4.0, "score": 1.5},
  "trends": {"labels": ["20 Noy", "25 Noy"], "attendance_rate": [82.0, 88.5], "homework_completion": [70.0, null], "score": [75.1, 79.0]},
  "groups": [{"id": "...", "title": "Algebra", "students_count": 14, "attendance_rate": 90.2, "score": 81.0, "attention_count": 1}],
  "attention_students": [{"id": "...", "name": "Bobur", "course_title": "Algebra", "attention": "high",
    "reasons": [{"code": "absence_streak", "value": 3, "message": "Ketma-ket 3 ta darsga kelmadi"}]}]
}
```

**Frontend nima qiladi:**

1. "Tahlil" sahifasi: tepada davr tanlash va `totals` kartalari (`deltas` bilan), `trends` grafigi, `groups` jadvali,
   "E'tibor kerak" va "Eng yaxshilar" ro'yxatlari.
2. Guruh qatori bosilsa guruh sahifasi (`courses/<id>/`), o'quvchi bosilsa o'quvchi sahifasi (`students/<id>/`).
3. `null` qiymatni "0%" emas, "—" deb ko'rsating.

## Tegishli hujjatlar

- [O'qituvchi tahlili](../api/analytics/oqituvchi-tahlili.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
