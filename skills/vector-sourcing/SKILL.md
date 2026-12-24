---
name: vector-sourcing
description: Find, preview and pick a library icon (or, for a real subject, a raster image) for every small icon in the approved scenes of a reel; the scenes' drawings are made in VectorCraft, never taken from a library. Searches the library whose style fits the reel, and others or the web only when nothing in it fits; draws the likely candidates of several icons on one sheet, at their real size on the colour of what carries them; per icon decides use as-is or edit in VectorCraft; records the pick with its source. Stage 03 of WORKFLOW.md, before gate 3; its preview and pick also serve stage 04.
---

# اختيار الأيقونات (المرحلة 03)

المكتبات والويب للأيقونات التي يحملها رسم المشهد، والرسم نفسه يُرسم في المرحلة 04 (`rules/DESIGN.md` §2). وأيقونات الريل عائلة واحدة، فتُرى معًا.

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة `stages/03-vectors/STAGE.md`، و`rules/DESIGN.md` §1 و§2.
- النظام البصري المعتمد وبطاقات المشاهد بحاجاتها (`script/scenes-v<k>.md`).

## 1. سطر الحاجة

من جدول الحاجات في بطاقة المشهد: المعنى، والرسم الذي يحمل الأيقونة. وحجمها حجم ما يحملها هناك. وشيء أو شخص أو مكان حقيقي محدد يذكره النص: صورة
(§5)، أو بطاقة نص إن لم توجد.

## 2. البحث

`<video>/vectors/icons.json` يكتبه المنفذ ويزيد عليه مع كل خطوة، وفيه لكل أيقونة:

```json
{"N03": {"meaning": "<المعنى>", "q": "<كلمات إنجليزية مفصولة بفواصل>", "libs": "<المكتبة>",
         "size": <الحجم>, "surface": "<لون ما يحملها في الرسم>", "ink": "<لونها>"}, "N07": {...}}
```

```bash
python3 tools/vectors.py search --dir <video>/vectors
```

وكل أمر هنا يعمل على أيقونات الملف كلها، أو على ما يسميه `--need N03,N07`.

- **ابدأ بالمكتبة التي أسلوبها من هوية الريل** (أسماؤها وأساليبها في `tools/libraries.json`)، ولا تتسع إلى غيرها أو إلى الويب (`iconify`، `openverse`،
  `wikimedia`) إلا إن لم يصلح منها شيء. تغيير `q` أو `libs` ثم البحث من جديد يزيد على القائمة نفسها.
- الأداة تسرد ما طابق الكلمات بمصدره؛ وترتيبها يقيس مطابقة الاسم لا الجودة. ومصدر فشل يُكتب في التسليم باسمه.

## 3. المعاينة الفعلية

```bash
python3 tools/vectors.py preview --dir <video>/vectors
```

`"only": [2, 5]` في `icons.json` ما قد يصلح من القائمة. و`vectors/sheet.png` (وصفحاته `-p2`…، تُفتح كلها) يرسم كلًّا منها بحجمه على سطحه، ومغبّشًا، وبنصف الحجم،
وعلى سطح ثان إن كُتب `"alt"`؛ وورقة أيقونة وحدها في مجلدها. ما رسمه SVG بـ`currentColor` يُلوَّن بـ`ink` (و`"alt_ink"` على الثاني)، والملون يبقى بألوانه؛
وOpenMoji بأسلوب `black` خطوط سوداء ثابتة.

## 4. القرار لكل أيقونة

- **كما هي**: شكلها من هوية الريل، ولونها يُعطى لها داخل الرسم (المرحلة 04). تُختار بـ`"choose": 5` و`"why"` و`"rejected"` (ما خرج ولماذا) في
  `icons.json`، ثم `python3 tools/vectors.py pick --dir <video>/vectors`. لا يقبل إلا مرشحًا رُسم في آخر معاينة ولم يتغير بعدها.
  `pick.json` يحفظ القرار والمصدر، و`chosen.svg` نسخة المختار.
- **تعديل في VectorCraft**: قريبة تحتاج حذف جزء أو إضافته، أو فصل أجزائها لتتحرك. تُعدَّل في المرحلة 04
  (`skills/vectorcraft-editing/SKILL.md` §3)، فتصير مرشحًا في قائمتها، وتُعاين مع أصلها وتُختار.
- **ما لم يوجد** يُرسم في المرحلة 04.

المختارة توضع داخل رسمها في المرحلة 04 (`skills/vectorcraft-editing/SKILL.md` §4). والأيقونة نفسها تُعاد في مشهد آخر حيث يقول المعنى نفسه، برقم الحاجة نفسه.

## 5. صورة حقيقية لموضوع محدد

ابحث في Wikimedia Commons وOpenverse، ونزّل المرشحات إلى `vectors/N<nn>/candidates/`، ثم قارنها:

```bash
python3 tools/image_candidates.py --size <الحجم> --surface "<سطح>,<سطح>" --out <video>/vectors/N05 a.jpg b.png c.jpg
```

انسخ المختارة إلى `chosen.png` في مجلد الحاجة، واكتب بجانبها `pick.json` بيدك:
`{"need": "N05", "meaning": "...", "source": "...", "name": "...", "page": "...", "why": "...", "file": "chosen.png"}`.

## 6. لوحة البوابتين 3 و4

```bash
python3 tools/vectors.py board --dir <video>/vectors --out <video>/vectors/board-v1.png
```

رسوم المشاهد إطارات كاملة، ثم الصور والأيقونات، والأيقونة على سطحها وبلونها من `icons.json`. اللوحة دليل البوابة 3، ثم البوابة 4 بعد التعديل والرسم.
