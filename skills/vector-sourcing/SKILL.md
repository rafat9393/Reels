---
name: vector-sourcing
description: Find, preview and pick a library icon (or, for a real subject, a raster image) for every small icon in the approved scenes of a reel; the scenes' drawings are made in VectorCraft, never taken from a library. Searches the registry, the local open libraries and the web (Iconify, Openverse, Wikimedia Commons); draws the candidates on the 9:16 frame at their real size; per icon decides use as-is or edit in VectorCraft, one need per step; records the pick with its source. Stage 03 of WORKFLOW.md, before gate 3; its preview and pick also serve stage 04.
---

# اختيار الأيقونات (المرحلة 03)

المكتبات والويب للأيقونات الصغيرة داخل رسم المشهد، والرسم نفسه يُرسم في المرحلة 04 (`rules/DESIGN.md` §2). **حاجة واحدة في كل خطوة**.

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة `stages/03-vectors/STAGE.md`، و`rules/DESIGN.md` §1–§3، والنظام البصري المعتمد (`script/scenes-v<k>.md` §0)،
  ووصف المشاهد وقائمة الحاجات فيه، و`rules/REELS-FORMAT.md` §2 (المنطقة الآمنة).

## 1. السجل أولًا

```bash
python3 tools/vectors.py lookup "<كلمات المعنى>"
```

أيقونة اختيرت من قبل لمعنى قريب تُعاين مع مرشحي الحاجة.

## 2. سطر الحاجة

من قائمة الحاجات في المشاهد: المعنى، والدور في العالم، والحجم على الإطار، والخلفية، والحالات التي يمر بها.

- **شيء أو شخص أو مكان حقيقي محدد يذكره النص**: صورة (§7)، أو بطاقة نص إن لم توجد.

## 3. جمع المرشحين

```bash
python3 tools/vectors.py search --root ~/reels --out <video>/vectors/N03 --need N03 \
    --meaning "<المعنى>" --q "<كلمات إنجليزية مفصولة بفواصل>" [--per-lib 4] [--libs ...] [--local-only]
```

- المكتبات تسمّي بالإنجليزية. الأداة تبحث في المكتبات المحلية وفي الويب (Iconify وOpenverse وWikimedia Commons) إلا مع `--local-only`،
  وتنسخ المرشحين إلى `candidates/`، وتكتب `candidates.json` بمصدر كل مرشح وصفحته. ترتيبها يقيس مطابقة الاسم لا الجودة.
- ما يجده المنفذ في مكان آخر ينزّله SVG إلى `candidates/` ليُعاين مع البقية.
- مصدر فشل (الشبكة مثلًا) يُكتب في التسليم باسمه، ولا يُقال إنه بُحث فيه.

## 4. المعاينة الفعلية

```bash
python3 tools/vectors.py preview --dir <video>/vectors/N03 --size <الحجم> --surface "<سطح المشهد>" [--alt "<سطح ثان>"] \
    [--ink "<لون>"] [--with <video>/vectors/N01/chosen.svg] [--only 2,5,9] [--out-name sheet-all.png]
```

`sheet.png` يرسم لكل مرشح: في الإطار 9:16 مع المنطقة الآمنة وما اختير للمشهد (`--with`)، وبحجمه على سطحه، ومغبّشًا، وبنصف الحجم،
وعلى السطح الثاني. صفحات من ستة (`-p2`…)؛ افتحها كلها. نظرة سريعة على الكل بحجم صغير (`--out-name sheet-all.png`) ثم الكاملة للقائمة
القصيرة (`--only`) توفر الجهد. ما رسمه SVG بـ`currentColor` يُلوَّن بـ`--ink` (و`--alt-ink` على الثاني) ليُرى شكله، والملون يبقى بألوانه؛
وOpenMoji بأسلوب `black` بخطوط سوداء ثابتة لا تُلوَّن. `pick` لا يقبل إلا مرشحًا رُسم في `sheet.png` ولم
يتغير بعدها (`sheet.json`). والرسم نفسه يُعاد في مشهد آخر حيث يقول المعنى نفسه، برقم الحاجة نفسه.

## 5. القرار لكل أيقونة

| القرار | متى |
|---|---|
| **كما هي** | تنتمي إلى هوية الريل كما هي |
| **تعديل في VectorCraft** | قريبة تحتاج ألوان الهوية، أو حذف جزء أو إضافته، أو فصل أجزائها لتتحرك |

- ما لم يوجد يُرسم. التعديل في المرحلة 04 (`skills/vectorcraft-editing/SKILL.md`)، والأيقونة المعدلة تدخل ورقة حاجتها مرشحًا:

```bash
python3 tools/vectors.py add --dir <video>/vectors/N03 --file <video>/vectors/N03/edit/N03.svg --how edited --from 4 --note "<ما عُدّل>"
```

  `add` يرفض SVG ليس بجانبه ملف `.vectorcraft`. ورسم بأجزاء تتحرك يمر `vector_rig_check.py --sheet --split` قبل `add`.

## 6. القرار المكتوب

```bash
python3 tools/vectors.py pick --dir <video>/vectors/N03 --choose 3 --why "<لماذا>" [--rejected "<ما خرج ولماذا>"] \
    [--registry ~/reels/tools/repo/assets/registry.jsonl]
```

`pick.json` يحفظ القرار والمصدر، و`chosen.svg` نسخة المختار. سطر السجل يُرفع إلى المستودع بطلب دمج صغير بعد البوابة 3 أو 4.

## 7. صورة حقيقية لموضوع محدد

ابحث في Wikimedia Commons وOpenverse، ونزّل المرشحات إلى `vectors/N<nn>/candidates/`، ثم قارنها:

```bash
python3 tools/image_candidates.py --size <الحجم> --surface "<سطح>,<سطح>" --out <video>/vectors/N05 a.jpg b.png c.jpg
```

واكتب `pick.json` بالحقول نفسها يدويًا (المصدر، والصفحة، والسبب).

## 8. لوحة البوابتين 3 و4

```bash
python3 tools/vectors.py board --video <video> --out <video>/vectors/board-v1.png \
    --surfaces '{"N01": "<سطح مشهدها>", ...}' [--inks '{"N05": "<لون من الهوية>"}']
```

رسوم المشاهد إطارات كاملة بمنطقتها الآمنة، ثم الأيقونات، كلٌّ على سطح مشهده وبألوانه. ما رسمه SVG بـ`currentColor` يأخذ لون حاجته من `--inks`، وإلا يُرسم كما يرسمه SVG بلا لون (أسود).
اللوحة دليل البوابة 3، ثم البوابة 4 بعد التعديل والرسم.
