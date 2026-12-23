---
name: anicraft-reels
description: Build and animate one reel scene in AniCraft from one script of steps run in a single command, at 1080×1920 and 30 fps, from the scene card, the approved drawings and icons (SVG) and the text cards (PNG); look closer and try fine edits over MCP, then export a PNG sequence for FilmCraft. Use in stage 06 for the model scene and in stage 07 for every other scene, and when a scene's motion is changed after gate 6 or 7.
---

# تحريك مشهد الريل في AniCraft (المرحلتان 06 و07)

سكربت واحد يبني المشهد كله (الخلفية والرسوم وبطاقات النص وحركتها)، ثم يُصدَّر تسلسل PNG يدخل FilmCraft. التصميم للمنفذ من معنى المشهد؛
هنا كيف يُنفَّذ في AniCraft وما يُفحص.

الأوامر من وثائق AniCraft 0.3.0. قبل سكربت المشهد النموذج: `anicraft_commands` (§6) بالكلمات `import`، `tween`، `export`، `transform`،
`stage`، `camera`؛ وما خالف ما هنا يُكتب (`WORKFLOW.md` §3.2). وفي المرحلة 07 يكفي ما كتبه `scenes/model.md`.

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة (`stages/06-first-scene/STAGE.md` أو `stages/07-scenes/STAGE.md` ومعها `scenes/model.md`)، و`WORKFLOW.md` §3.1 و§3.2.
- `rules/DESIGN.md` كله، و`rules/ARABIC-TEXT.md` §5–§6، و`rules/REELS-FORMAT.md` §2–§3.
- وصف المشهد في `script/scenes-v<k>.md`، ومرجعه، و`pick.json` لكل رسم فيه، و`cards.json` لبطاقات نصه.

## 1. سكربت المشهد

`scenes/S03/scene.json` مصفوفة خطوات `{"cmd": "<الأمر>", "params": {...}}` تبني المشهد من مستند فارغ في كل تشغيل، **وإطاراتها تبدأ من 0**:

```bash
mkdir -p <video>/scenes/S03/renders
python3 tools/craft_run.py --show 3-9 <video>/scenes/S03/scene-run.json -- anicraft-cli run --sample <video>/scenes/S03/scene.json
```

`--sample` مكان ملف يُفتح، و`file.new` في أول خطوة يبدله بمستند فارغ. التشغيل يقف عند أول خطأ ويسمّي خطوته، ولا يحفظ شيئًا. وترتيب السكربت:

1. **الأصول**: `file.new {"width": 1080, "height": 1920, "fps": 30}`، ثم `doc.set_stage {"background": "<لون>"}`، ثم الطبقات والرسوم والبطاقات
   والكاميرا (§2). شغّلها وحدها أول مرة، فالردود التي تطبعها `--show` هي معرّفات الطبقات والرموز والصور لبقية السكربت. المعرّفات تُعطى بترتيب
   الخطوات: إعادة البناء تعيدها نفسها، والأصل الجديد يُضاف في آخر الأصول، وتُقرأ من جديد إن تغيّر ملف رسم.
2. **المشهد**: الوضع على الطبقات والحركة (§2 و§3).
3. **الحفظ، ثم لقطات المراجعة**: `file.save {"path": "<video>/scenes/S03/scene.anicraft", "confirm": true}`، ثم لكل لحظة تُنظر
   `file.export_png {"path": "<video>/scenes/S03/renders/f045.png", "frame": 45, "scale": 0.5, "confirm": true}`. وما يتغيّر بعد الحفظ
   من أجل لقطة لا يدخل المشهد.

`FAIL` مع `left_out`: تجاوز رسم الإطار حد العمل في AniCraft فرُسم ناقصًا، وهذا يمنع التسليم: بسّط ما سبّبه (فك رمز متداخل، أو قلّل التكرار).

## 2. المسرح والطبقات

1. المشهد النموذج (المرحلة 06) يبدأ من النمط المعتمد في البوابة 5، وبقية المشاهد (المرحلة 07) من `scenes/model.md`. وكل مشهد يبدأ من حالة
   آخر المشهد الذي قبله: ما بقي من العالم يوضع كما انتهى هناك، إلا إن كتبت البطاقة قطعًا وسببه.
2. **طبقة لكل عنصر** (`layer.new {"name": "N03-<الاسم>"}` فوق الطبقة النشطة)، وبطاقات النص فوق الكل، ثم `camera.add` إن تحركت الكاميرا.
3. **الاستيراد إلى المكتبة**:
   - رسم: `file.import_to_library {"path": "<video>/vectors/N03/chosen.svg", "name": "N03"}` يصنع رمزًا رسوميًا (`symbol`).
   - صور خطوات الأسطر (`L01-02.type/01.png`…): `file.drop {"paths": [...], "to": "library"}`، حتى 64 ملفًا، ومعرّفاتها (`bitmap`) بترتيبها.
   - الخلفية: أشكال في AniCraft، أو رسم أو صورة من المرحلتين 03 و04، أو طبقات من `tools/backgrounds.py`.
4. **الوضع**: `layer.select {"layer": <id>}`، ثم `library.place {"symbol": <id>, "x": ..., "y": ...}` (أو `"bitmap"`) يضعه ومركزه على x وy
   ويحدده. ثم **الحجم** بـ`element.set_transform {"sx": ..., "sy": ...}`، ثم **نقطة التحويل** بـ`modify.transformation_point {"x": ..., "y": ...}`،
   قبل أي مفتاح.
5. **الطول**: إطارات المشهد `frames` في `voice/timings.json`. تُمدّ كل طبقة إلى آخر إطار بـ`timeline.insert_frame`.
6. **بطاقات النص**: لا تُكبَّر فوق 100% ولا تُمد، وخطوات السطر كلها في الموضع نفسه على طبقته.
7. **تباين النص** بعد أول بناء: لقطة بمقاس 1 بلا بطاقات (بعد الحفظ `layer.toggle_visible {"layer": <id>, "on": false}` لطبقات النص)، ثم
   `python3 tools/text_contrast.py <الإطار> --ink <لون النص> --accent <لون التمييز> --card <video>/text/v1/<المجموعة>/L01-02.png@<x>,<y>`
   لكل بطاقة بموضعها (أو `--box <موضع النص>`). اللون الذي يعيده يُعطى لـ`text_cards.py --surface` إن أُعيدت البطاقات.

## 3. الحركة

أزمنة الدخول من «تسلسل الظهور» و`voice/timings.json` بطرح بداية المشهد.

**مؤثر الكتابة** (للنص وحده): خطوات السطر على طبقة واحدة، كل خطوة مفتاح فارغ عند إطارها (`timeline.insert_blank_keyframe`) توضع فيه
صورتها وحدها، تبدأ مع بداية نطق السطر، وكل خطوة إطار واحد على الأقل (`max_frames_per_step` في `cards.json`). البطاقة بلا تجاوز ولا ارتداد، وتبقى حتى ينتهي نطقها.

**المفتاحان والتخفيف**:

1. `timeline.goto {"frame": <أول إطار>}`، ثم `layer.select {"layer": <id>, "select": true}` يحدد عنصر الطبقة دون معرّفه، ثم قيمته الأولى
   (`element.set_transform`، `element.set_alpha`).
2. `timeline.insert_keyframe {"layer": <id>, "frame": <آخر إطار>}`، ثم `timeline.goto` إليه، واضبط القيمة الأخيرة.
3. `timeline.create_tween {"layer": <id>, "frame": <أول إطار>, "easing": "<اسم>"}`. أسماء التخفيف من `ease.list`.

**الكاميرا**: `camera.set` يضبطها عند إطار (المركز، والإزاحة، والتقريب، والدوران)، و`layer.set_depth` يعطي
الطبقة عمقًا خلف المسرح، و`layer.set_attached` يثبّتها على الشاشة، و`camera.info` و`layer.depths` للقراءة.
- **طبقات بطاقات النص تُثبَّت** (`layer.set_attached`).
- مؤثر اللون على الكاميرا (`style`، `tint`، `brightness`) يلوّن الطبقات المثبتة أيضًا، أي النص: يُقاس التباين بعده.
- مفاتيح العمق خطية، ولا تتزحزح إن أُدرجت إطارات بعدها: مُدّ الطبقات قبلها.
- لا عمق داخل رمز.
- طبقة تصل إليها الكاميرا أو تتجاوزها بتقريب شديد لا تُرسم.

**حركتان على عنصر واحد**: رمز داخل رمز بـ`modify.convert_to_symbol`.

**التمويه والتوهج والظل والمزج** لجزء من الرسم: الرمز المستورد `graphic` ولا يقبلها، فيُحوَّل أولًا بـ`symbol.set_kind {"kind": "movie_clip"}`، ثم
`element.set_filters {"filters": [{"type": "glow", ...}]}` أو `element.set_blend {"mode": "multiply"}`. وشفافية جزء كامل: `layer.set_opacity`.

**حالة ثانية لشيء**: مفتاح جديد عند لحظتها، ثم `element.swap_symbol {"symbol": <رمز الحالة الثانية>}`، فتحل في الموضع نفسه.

القطع والذوبان بين المشاهد في FilmCraft (المرحلة 08)، لا هنا.

## 4. حركة جزء داخل الرسم

`skills/anicraft-parts/SKILL.md`: الرسم مفصول أجزاءً من المرحلة 04، ويُبنى هنا طبقةً لكل جزء. استيراد الرسم كاملًا يسطّح أجزاءه.

## 5. التصدير والفحص

من ملف المشهد الذي حفظه السكربت:

```bash
python3 tools/craft_run.py <video>/scenes/S03/export-run.json -- anicraft-cli exec <video>/scenes/S03/scene.anicraft \
    file.export_png_sequence '{"dir": "<video>/scenes/S03/tmp/", "scale": 0.25, "confirm": true}'
```

1. **الفحص على هذا التصدير الصغير**: `python3 tools/media_check.py seq <video>/scenes/S03/tmp --frames <frames من timings.json> --size 270x480`:
   العدد والترقيم، وحدود الفشل (`rules/DESIGN.md` §7)، ولحظات الدخول (+) والخروج (−) لتُقارن بتسلسل الظهور. فشل مقصود في بطاقة المشهد يمر
   بـ`--allow <الفحص> --why "<السبب>"`.
2. **التصدير الكامل** حين يمر: الأمر نفسه بـ`{"dir": "<video>/scenes/S03/frames/", "background": true, "confirm": true}` (`false` فقط لطبقة شفافة
   فوق مشهد آخر في FilmCraft)، ثم الفحص نفسه عليه بلا `--size`.
3. **المعاينة بصوت رافت**: `python3 tools/media_check.py preview <video> --scenes S03 --audio <video>/voice/<الملف> --audio-start <start المشهد من timings.json> --out <video>/scenes/S03/qa/preview.mp4`.
   وبعد آخر مشهد في المرحلة 07 الريل كله: `preview <video> --audio <video>/voice/<الملف> --out <video>/renders/preview-v<k>.mp4`.
4. اكتب سطر المشهد في «تقدم المشاهد» في الحالة.

## 6. MCP: النظر من قرب والتعديل الدقيق

```bash
anicraft-cli mcp --automation-read-root <video> --automation-write-root <video>/scenes/S03/renders
```

- بلا `--headless`: AniCraft يعمل بلا نافذة افتراضيًا ويرفض هذه الراية. والجذران مساران مطلقان موجودان، وجذر الكتابة لا يشمل ملف المشهد (`WORKFLOW.md` §3.2).
- **بعد كل بناء يُفتح الملف من جديد**، لأن الجلسة تعمل على نسختها: `anicraft_run {"command": "file.open", "params": {"path": "<video>/scenes/S03/scene.anicraft", "confirm": true}}`.
  ورده يسرد طبقات المشهد ومفاتيحه كلها، فلقطات الجولات من السكربت (§1)، لا من هنا.
- الأدوات: `anicraft_commands`، و`anicraft_run` (أمر واحد)، و`anicraft_document`، و`anicraft_render` (إطار PNG «كما يُصدَّر»، والإطارات من 0).
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name ani ... --log <video>/scenes/S03/anicraft-calls.jsonl --images <video>/scenes/S03/renders`.
