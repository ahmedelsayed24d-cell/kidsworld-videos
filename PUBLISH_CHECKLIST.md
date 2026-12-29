# قائمة نشر فيديوهات عالم الأطفال (Kids World)

آخر مراجعة للبيانات والملفات: `9d1242f` (`videos/*.json` + `videos/*.mp4`).

## الفيديوهات الجاهزة للنشر (5 فيديوهات)

| # | المعرّف (`slug`) | النوع | المدة | الحجم | العنوان |
| --- | --- | --- | --- | --- | --- |
| 1 | `body-parts` | طويل | 74.5 ث | 4.29 MB | بنعمل إيه بأعضاء جسمنا؟ 🐥✋ #أطفال #تعلم |
| 2 | `body-parts-short` | Short | 23.0 ث | 1.20 MB | تعرف تعمل زي الكتكوت؟ 🐥✋ #Shorts #أطفال |
| 3 | `brushing-teeth` | طويل | 74.0 ث | 3.12 MB | ليه الكتكوت صحي فجأة قبل ما ينام؟ 🪥🐥 #أطفال #تعلم |
| 4 | `brushing-teeth-short` | Short | 23.0 ث | 0.98 MB | الكتكوت نسي حاجة مهمة قبل النوم! 🪥🐥 #Shorts #أطفال |
| 5 | `counting-1-5-short` | Short | 23.8 ث | 0.84 MB | تعالى نعد مع الكتكوت لحد 5! 🐥✋ #Shorts #أطفال |

## إعدادات موحّدة
- **مخصص للأطفال (`made_for_kids`):** نعم (`true`)
- **التصنيف (`category`):** `27` (تعليمي / Education)
- **الصوت:** `ar-EG-SalmaNeural` (`synthetic_audio: true` — مذكور داخل الوصف)

## ملاحظات مهمة قبل النشر
- فيديوهات الـ Shorts تحتوي على `{LONG_URL}` في الوصف. سكربت [`scripts/upload_youtube.py`](scripts/upload_youtube.py) يرفع الفيديوهات الطويلة أولاً ثم يستبدل `{LONG_URL}` تلقائياً.
- `counting-1-5-short` يشير إلى `counting-1-10`؛ لو الفيديو الطويل موجود بالفعل على القناة، مرّر رابطه عبر `COUNTING_LONG_URL` عند تشغيل الـ Workflow.

## تفعيل الرفع التلقائي عبر GitHub Actions
أضف الأسرار الثلاثة التالية في إعدادات المستودع (`Settings → Secrets and variables → Actions`):
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

بعد إضافتها، شغّل الـ Workflow باسم **Publish videos to YouTube** من تبويب **Actions** (الوضع الافتراضي: `unlisted` للمراجعة، ثم يتم حفظ الروابط في `published.json` لمنع تكرار الرفع).
