# حالة الفيديو

انسخ هذا القالب إلى `REELS-videos/<video-id>/00-state.md` في تهيئة المرحلة 01 (`WORKFLOW.md` §5). يُحدَّث عند كل انتقال، ويزيد `state_version`
واحدًا: في `save_mode: auto` تُعدَّل الحقول المتغيرة ويُضاف سطر السجل، وفي `new-file` و`print` يُكتب كاملًا. الحقول بأسمائها الإنجليزية كما هي.

```
workflow: WORKFLOW.md (reels)
repo_ref: main@<أول 7 أحرف من آخر commit، أو «غير معروف»>
state_version: 1
updated_on: YYYY-MM-DD HH:MM (Asia/Amman)
updated_by: <المنفذ>
video_id: <video-id>
topic: <موضوع النص بسطر، كما فهمه المنفذ>
genre: <النوع، كما قررته المرحلة 01>
source: source/summary.txt (<عدد الكلمات> كلمة)
save_mode: auto | new-file | print
stage_done: <آخر مرحلة اعتُمدت: none، 01 ... 08>
stage_current: <المرحلة الجارية>
stage_status: in_progress | delivered | changes_requested | approved
output_version: <إصدار مخرج المرحلة الجارية: v1، v2...>
stage_next: <المرحلة التالية>
gate: gate-1-script | gate-2-scenes | gate-3-picks | gate-4-vectors | gate-5-style | gate-6-model-scene | gate-7-scenes | gate-8-reel
voice: awaited | supplied (voice/<الملف>، voice/<ملف التوقيتات>)   (يُطلب في آخر المرحلة 05، والمرحلة 06 لا تبدأ دونه)
stage_04: needed | skipped (لا تعديل ولا رسم ولا فصل أجزاء، باعتماد البوابة 3)
gate_status: n/a | pending | approved
reel_length_s: <مجموع مدد المشاهد المعتمدة>
```

## مجلد العمل (`WORKFLOW.md` §2.1)

| البيئة | المسار الكامل | أُنشئ | آخر فحص: الأمر والناتج | التاريخ |
|---|---|---|---|---|
| | ~/reels/videos/<video-id>/ | | `cd ... && pwd && cat .video-id` ← | |

## الأدوات المثبتة

| الأداة | الإصدار | المسار | التحقق | التاريخ |
|---|---|---|---|---|
| VectorCraft | 0.26.0 | ~/reels/tools/bin/vectorcraft-cli | SHA256SUMS | |
| AniCraft | 0.3.0 | ~/reels/tools/bin/anicraft-cli | SHA256SUMS | |
| FilmCraft | 0.21.1 | ~/reels/tools/bin/filmcraft-cli | SHA256SUMS | |
| Cairo وReadex Pro | google/fonts ba5b6e5 | ~/reels/tools/fonts/ | بصمة الخط | |
| Pillow (مع raqm) وcairosvg وnumpy | 13.0.0، 2.9.1، 2.5.3 | ~/reels/tools/venv/ | | |
| المكتبات المفتوحة | الالتزامات في tools/libraries.json | ~/reels/library-src/ | عدد المدخلات في الفهرس | |
| ffmpeg وffprobe | | النظام | | |

## فحص الأدوات (`WORKFLOW.md` §3.1)

| المرحلة | الأداة | النتيجة (من `tools_check.py`) | التاريخ |
|---|---|---|---|
| 01 | | | |

## البوابات

| البوابة | ما اعتُمد (الإصدار) | التاريخ |
|---|---|---|
| 1: الاسكربت | | |
| 2: المشاهد والمراجع وحاجات الرسوم | | |
| 3: الاختيارات وخطة التعديل والرسم | | |
| 4: رسوم الريل | | |
| 5: النمط والبطاقات | | |
| 6: المشهد النموذج | | |
| 7: حركة المشاهد | | |
| 8: الريل والحزمة | | |

## تقدم المشاهد (المرحلتان 06 و07)

| المشهد | المدة | الجولات | `media_check.py seq` | ملاحظة |
|---|---|---|---|---|
| S01 | | | | |

## ما خالف المهارات

أمر أو خطوة في مهارة أو بطاقة لم تعمل كما كُتبت، أو عملت بطريقة أخرى (الأدوات لم تُشغَّل بعد في هذا المشروع، فأول ريل يعايرها).
سطر لكل واحدة: المرحلة، وما تقوله المهارة، وما حدث فعلًا، وما نجح بدلًا منه. لا يُكتب في المستودع (`WORKFLOW.md` §2)؛ رافت ينقله إلى القواعد.

| المرحلة | المهارة أو البطاقة | ما تقوله | ما حدث | ما نجح |
|---|---|---|---|---|

## ملاحظات رافت المفتوحة

- لا شيء.

## السجل

سطر لكل كتابة، الأحدث آخرًا. لا يُحذف منه شيء.

| state_version | التاريخ | المرحلة | الحدث | المخرج وإصداره | ملاحظة |
|---|---|---|---|---|---|
| 1 | | 01 | بدأت التهيئة | 00-state.md | |
