---
name: icon-sourcing
description: Find, preview and pick the small icons that the reel's drawings carry, as one family, and the photo of a real subject where the text names one. Searches the open library whose style fits the reel's identity first, and others or the web only when nothing in it fits; judges the likely ones at their real size on the colour of what carries them; decides for each one whether it is used as it is, edited in VectorCraft, or drawn. Stage 03 of WORKFLOW.md; its preview and pick serve edited icons in stage 04 too.
---

# الأيقونات والصور الحقيقية

الأيقونة تفصيل على شيء في الرسم يحملها، وليست الرسم (`rules/DESIGN.md` §3). وأيقونات الريل عائلة واحدة، فتُبحث وتُرى معًا.

كل القرارات في ملف واحد، `<video>/vectors/icons.json`، يكتبه المنفذ ويزيد عليه مع كل خطوة. حقوله في `python3 tools/vectors.py --help`:

```json
{"N03": {"meaning": "<ما يجب أن يُفهم>", "q": "<كلمات إنجليزية بفواصل>", "libs": "<المكتبة>",
         "size": <حجمها على الإطار>, "surface": "<لون ما يحملها>", "ink": "<لونها>"}, "N07": {...}}
```

## 1. البحث

```bash
python3 tools/vectors.py search <video>
```

`surface` من صورة الرسم الذي يحمل الأيقونة. وابدأ بالمكتبة التي أسلوبها من هوية الريل، ولا تتسع إلى غيرها أو إلى الويب إلا إن لم يصلح منها شيء. بحث ثانٍ بكلمات أو مكتبة
أخرى يزيد على القائمة نفسها. وترتيب النتائج يقيس مطابقة الاسم لا الجودة.

| الأسلوب | المكتبات |
|---|---|
| خط | `lucide`، `tabler`، `phosphor`، `heroicons` |
| شكل ممتلئ بلون واحد | `tabler`، `phosphor`، `heroicons`، `game-icons` (الأفكار والأدوات والأفعال) |
| ملون | `fluent-emoji`، `noto-emoji`، `twemoji`، `openmoji` |
| من الويب | `iconify`، `openverse`، `wikimedia` |

## 2. المعاينة

```bash
python3 tools/vectors.py preview <video>
```

`"only": [2, 5]` ما قد يصلح من القائمة. وتُفتح `vectors/sheet.png` وصفحاته كلها: كل مرشح بحجمه على سطحه، ومغبّشًا، وبنصف الحجم. أيها يُعرف من نظرة، وأيها من عائلة البقية؟

## 3. القرار

- **كما هي**: `"choose": 5`، و`"why"`، و`"rejected"` (ما خرج ولماذا)، ثم `python3 tools/vectors.py pick <video>`. ولا يُقبل إلا مرشح في آخر معاينة.
- **تعديل**: قريبة تحتاج حذف جزء أو إضافته، أو فصل ما يتحرك منها. يُكتب في `vectors/plan.md` المرشح وما يُعدَّل فيه، ويُعدَّل في المرحلة 04.
- **رسم**: ما لم يوجد يُرسم في المرحلة 04 جزءًا من رسمه.

والأيقونة نفسها تُعاد برقمها حيث يقول المشهد المعنى نفسه.

## 4. الصورة الحقيقية

شيء أو شخص أو مكان محدد يسمّيه النص. تُنزَّل المرشحات من Wikimedia Commons أو Openverse إلى `vectors/N05/candidates/`، وتُكتب في `icons.json` بصفحاتها بدل البحث:
`"photos": {"a.jpg": "<الصفحة>"}`؛ ثم `search` و`preview` و`pick` كما في الأيقونات. وإن لم توجد صورة صالحة يعود المشهد إلى المرحلة 02 بتكوين آخر.

## 5. اللوحة

```bash
python3 tools/vectors.py board <video> --version 1
```

كل ما اختير في صورة واحدة، دليل البوابة 3، ثم البوابة 4 ومعه الرسوم.
