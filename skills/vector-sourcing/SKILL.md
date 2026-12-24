---
name: vector-sourcing
description: Find, preview and pick a library icon (or, for a real subject, a raster image) for every small icon in the approved scenes of a reel; the scenes' drawings are made in VectorCraft, never taken from a library. Searches the local open libraries and the web (Iconify, Openverse, Wikimedia Commons); draws the candidates on the 9:16 frame at their real size; per icon decides use as-is or edit in VectorCraft, one need per step; records the pick with its source. Stage 03 of WORKFLOW.md, before gate 3; its preview and pick also serve stage 04.
---

# اختيار الأيقونات (المرحلة 03)

المكتبات والويب للأيقونات التي يحملها رسم المشهد، والرسم نفسه يُرسم في المرحلة 04 (`rules/DESIGN.md` §2). **حاجة واحدة في كل خطوة**.

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة `stages/03-vectors/STAGE.md`، و`rules/DESIGN.md` §1–§3، و`rules/REELS-FORMAT.md` §2 (المنطقة الآمنة).
- النظام البصري المعتمد وبطاقات المشاهد بحاجاتها (`script/scenes-v<k>.md`).

## 1. سطر الحاجة

من جدول الحاجات في بطاقة المشهد: المعنى، والرسم الذي يحمل الأيقونة. وحجمها حجم ما يحملها هناك. وشيء أو شخص أو مكان حقيقي محدد يذكره النص: صورة
(§5)، أو بطاقة نص إن لم توجد.

## 2. جمع المرشحين

```bash
python3 tools/vectors.py search --root ~/reels --out <video>/vectors/N03 --need N03 \
    --meaning "<المعنى>" --q "<كلمات إنجليزية مفصولة بفواصل>" [--per-lib 4] [--libs ...] [--local-only]
```

- المكتبات تسمّي بالإنجليزية. الأداة تبحث في المكتبات المحلية وفي الويب (Iconify وOpenverse وWikimedia Commons) إلا مع `--local-only`،
  وتنسخ المرشحين إلى `candidates/`، وتكتب `candidates.json` بمصدر كل مرشح وصفحته. ترتيبها يقيس مطابقة الاسم لا الجودة.
- ما يجده المنفذ في مكان آخر ينزّله SVG إلى `candidates/` ليُعاين مع البقية.
- مصدر فشل (الشبكة مثلًا) يُكتب في التسليم باسمه، ولا يُقال إنه بُحث فيه.

## 3. المعاينة الفعلية

```bash
python3 tools/vectors.py preview --dir <video>/vectors/N03 --size <الحجم> --surface "<سطح المشهد>" [--alt "<سطح ثان>"] \
    [--ink "<لون>"] [--with <video>/vectors/N01/chosen.svg] [--only 2,5,9]
```

`sheet.png` يرسم لكل مرشح: في الإطار 9:16 مع المنطقة الآمنة وما اختير للمشهد (`--with`)، وبحجمه على سطحه، ومغبّشًا، وبنصف الحجم،
وعلى السطح الثاني. صفحات من ستة (`-p2`…)؛ افتحها كلها. ما رسمه SVG بـ`currentColor` يُلوَّن بـ`--ink` (و`--alt-ink` على الثاني) ليُرى شكله،
والملون يبقى بألوانه؛ وOpenMoji بأسلوب `black` بخطوط سوداء ثابتة لا تُلوَّن.

## 4. القرار لكل أيقونة

- **كما هي**: تنتمي إلى هوية الريل كما هي. تُختار هنا:

  ```bash
  python3 tools/vectors.py pick --dir <video>/vectors/N03 --choose 3 --why "<لماذا>" [--rejected "<ما خرج ولماذا>"]
  ```

  لا يقبل إلا مرشحًا رُسم في آخر معاينة ولم يتغير بعدها. `pick.json` يحفظ القرار والمصدر، و`chosen.svg` نسخة المختار.
- **تعديل في VectorCraft**: قريبة تحتاج ألوان الهوية، أو حذف جزء أو إضافته، أو فصل أجزائها لتتحرك. تُعدَّل في المرحلة 04
  (`skills/vectorcraft-editing/SKILL.md` §3 و§5)، ثم تعود إلى ورقتها مرشحًا بـ`vectors.py add --how edited`، فتُعاين مع أصلها (`--only`) وتُختار.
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
python3 tools/vectors.py board --video <video> --out <video>/vectors/board-v1.png \
    --surfaces '{"N01": "<سطح مشهدها>", ...}' [--inks '{"N05": "<لون من الهوية>"}']
```

رسوم المشاهد إطارات كاملة بمنطقتها الآمنة، ثم الأيقونات والصور، كلٌّ على سطح مشهده وبألوانه. ما رسمه SVG بـ`currentColor` يأخذ لون حاجته
من `--inks`، وإلا يُرسم أسود. اللوحة دليل البوابة 3، ثم البوابة 4 بعد التعديل والرسم.
