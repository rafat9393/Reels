# المرحلة 04: رسم المشاهد في VectorCraft، وتعديل الأيقونات، وفصل الأجزاء

مدخلها ومخرجها ومعيار إنجازها وبوابتها في جدول `WORKFLOW.md` §3. ترسم تكوين كل مشهد المعتمد في البوابة 2، وتعدّل
الأيقونات المعتمدة في البوابة 3.

- **المهارة (إلزامية):** `skills/illustration/SKILL.md` للرسم، و`skills/vectorcraft-editing/SKILL.md` لأوامره، ومنها «اقرأ قبل البدء».
- **الأدوات المطلوبة** (`tools/tools_check.py --stage 04`): VectorCraft بخادم MCP يجيب بجذريه، وبايثون، وPillow، ومُصيِّر SVG.
- **مجلد العمل:** `<video>/vectors/N<nn>/edit/` للتعديل والرسم، و`N<nn>/rig/` لفحص الأجزاء وفصلها. خادم VectorCraft يكتب في `edit/` وحده.
- **الخطة والجولات** (`rules/ROUNDS.md` §1): الخطة في قسم «المرحلة 04» في `vectors/plan.md`.
- **حاجة واحدة في كل خطوة** [ملزم] (رافت، 2026-12-20): تُفتح، وتُعدَّل أو تُرسم، وتُصدَّر وتُفحص وتُعاين وتُختار، ثم التالية.
- **معيار الإنجاز:** كل حاجة في الخطة لها `edit/N<nn>.vectorcraft` وسجل نداءاته، ومرّت `vectors.py add` (والأيقونة المعدلة `preview` ثم
  `pick`)؛ وكل رسم
  بأجزاء تتحرك مرّ `vector_rig_check.py --sheet --split` بلا فشل؛ و`vectors.py board` على الريل كله.
- **ملفات الإثبات:** لكل حاجة `edit/N<nn>.vectorcraft` و`edit/N<nn>.svg` و`edit/vectorcraft-calls.jsonl` و`edit/renders/` و`pick.json`، وللرسم `drawing.png`؛
  ولرسم بأجزاء `rig/report.txt` و`rig/rig-sheet.png` و`rig/anicraft/split.json`؛ وللريل `board-v<k>.png`.
- **إن فشل VectorCraft** في أمر: توقف في تلك الحاجة، واكتب الأمر ورسالة الخطأ وما جرّبته (`WORKFLOW.md` §3.1).
- **البوابة 4:** «التالي» من رافت يعتمد رسوم الريل بإصدار اللوحة. التسليم: كل رسم بمقاس الإطار (`drawing.png`) بجانب تكوينه في بطاقته، وكل أيقونة قبل التعديل وبعده، وورقة
  الأجزاء لكل رسم يتحرك، واللوحة. وسطور `assets/registry.jsonl` الجديدة، لطلب دمج صغير بعد الاعتماد.
