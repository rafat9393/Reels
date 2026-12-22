---
name: vector-sourcing
description: Find, preview and pick a library vector (or, for a real subject, a raster image) for every need in the approved scenes of a reel. Searches the registry, the eleven local open libraries and the web (Iconify, Openverse, Wikimedia Commons); draws the candidates on the 9:16 frame at their real size; per need decides use as-is, edit in VectorCraft, or draw from scratch, one need per step; records the pick with its source. Stage 03 of WORKFLOW.md, before gate 3; its preview and pick also serve stage 04.
---

# اختيار الرسوم (المرحلة 03)

**الرسوم أجزاء عالم الريل** (`rules/DESIGN.md` §1–§2): النظام البصري المعتمد في البوابة 2 يقرر العالم وهويته، ورسوم المكتبات والويب
مادة خام لأجزائه: تُستعمل كما هي، أو تُعدَّل، أو يُرسم غيرها في VectorCraft (§5). **حاجة واحدة في كل خطوة**.

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة `stages/03-vectors/STAGE.md`، و`rules/DESIGN.md` §1–§3، والنظام البصري المعتمد (`script/scenes-v<k>.md` §0)،
  ووصف المشاهد وقائمة الحاجات فيه، و`rules/REELS-FORMAT.md` §2 (المنطقة الآمنة).

## 1. السجل أولًا

```bash
python3 tools/vectors.py lookup "<كلمات المعنى>"
```

رسم اختير من قبل لمعنى قريب يُعاين مع مرشحي الحاجة.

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
- **Open Peeps** بلا وسوم معنى: ابحث بالوضعية (`person,standing,sitting` أو `bust`) مع `--libs open-peeps --per-lib 8`.

## 4. المعاينة الفعلية

```bash
python3 tools/vectors.py preview --dir <video>/vectors/N03 --size <الحجم> --surface "<سطح المشهد>" [--alt "<سطح ثان>"] \
    [--ink "<لون>"] [--with <video>/vectors/N01/chosen.svg] [--only 2,5,9] [--out-name sheet-all.png]
```

`sheet.png` يرسم لكل مرشح: في الإطار 9:16 مع المنطقة الآمنة وما اختير للمشهد (`--with`)، وبحجمه على سطحه، ومغبّشًا، وبنصف الحجم،
وعلى السطح الثاني. صفحات من ستة (`-p2`…)؛ افتحها كلها. نظرة سريعة على الكل بحجم صغير (`--out-name sheet-all.png`) ثم الكاملة للقائمة
القصيرة (`--only`) توفر الجهد. ما رسمه SVG بـ`currentColor` يُلوَّن بـ`--ink` (و`--alt-ink` على الثاني) ليُرى شكله، والملون يبقى بألوانه؛
وOpen Doodles وOpenMoji بأسلوب `black` وOpen Peeps بخطوط سوداء ثابتة لا تُلوَّن. `pick` لا يقبل إلا مرشحًا رُسم في `sheet.png` ولم
يتغير بعدها (`sheet.json`). والرسم نفسه يُعاد في مشهد آخر حيث يقول المعنى نفسه، برقم الحاجة نفسه.

## 5. القرار لكل حاجة

| القرار | متى |
|---|---|
| **كما هو** | رسم يحمل دوره في العالم وينتمي إلى هويته كما هو |
| **تعديل في VectorCraft** | رسم قريب يحتاج ألوان الهوية، أو حذف جزء أو إضافته، أو دمجه برسم آخر، أو فصل أجزائه لتتحرك |
| **رسم من الصفر في VectorCraft** | لم يقترب منه أي مرشح |

- التعديل والرسم في المرحلة 04 (`skills/vectorcraft-editing/SKILL.md`)، والناتج يدخل ورقة الحاجة مرشحًا:

```bash
python3 tools/vectors.py add --dir <video>/vectors/N03 --file <video>/vectors/N03/edit/N03.svg --how edited --from 4 --note "<ما عُدّل>"
```

  `add` يرفض SVG ليس بجانبه ملف `.vectorcraft`، ويطلب `--from` للتعديل. ورسم بأجزاء تتحرك يمر `vector_rig_check.py --sheet --split` قبل `add`.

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

كل رسم على سطح مشهده وبألوانه. ما رسمه SVG بـ`currentColor` يأخذ لون حاجته من `--inks`، وإلا يُرسم كما يرسمه SVG بلا لون (أسود).
اللوحة دليل البوابة 3، ثم البوابة 4 بعد التعديل والرسم.
