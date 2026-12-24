# المرحلة 04: رسم المشاهد في VectorCraft، وتعديل الأيقونات، وفصل الأجزاء

ترسم تكوين كل مشهد المعتمد في البوابة 2 إطارًا كاملًا بخلفيته، وتضع فيه أيقوناته المعتمدة في البوابة 3. ما لا يحمله الرسم هنا لا يعوّضه التحريك.

- **المهارة (إلزامية):** `skills/illustration/SKILL.md` للرسم، و`skills/vectorcraft-editing/SKILL.md` لأوامره، ومنها «اقرأ قبل البدء».
- **الأدوات المطلوبة:** `tools/tools_check.py --stage 04`.
- **الخطة والجولات** (`rules/ROUNDS.md`): في قسم «المرحلة 04» في `vectors/plan.md`، وجولتان لكل رسم كما لكل مشهد في 07: على كتله، ثم على ما خرج من
  التصدير (`skills/illustration/SKILL.md` §3 و§6).
- **معيار الإنجاز:** كل رسم مرّ `vectors.py draw` بلا فشل، وكل أيقونة معدلة `add` ثم `preview` ثم `pick`؛ و`vectors.py board` على الريل كله.
- **ملفات الإثبات:** لكل حاجة `edit/N<nn>.vectorcraft` و`edit/N<nn>.svg` و`pick.json`، وللرسم سكربته
  `edit/N<nn>.jsonl` وناتجه `edit/N<nn>-run.jsonl` و`drawing.png`؛ ولرسم بأجزاء `rig/report.txt` و`rig/rig-sheet.png` و`rig/anicraft/split.json`؛ وللريل `board-v<k>.png`.
- **البوابة 4:** «التالي» من رافت يعتمد رسوم الريل بإصدار اللوحة. التسليم: كل رسم بمقاس الإطار (`drawing.png`) بجانب تكوينه في بطاقته، وكل
  أيقونة قبل التعديل وبعده، وورقة الأجزاء لكل رسم يتحرك، واللوحة.
