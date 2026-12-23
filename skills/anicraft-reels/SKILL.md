---
name: anicraft-reels
description: Build and animate one reel scene in AniCraft over MCP, at 1080×1920 and 30 fps, from the scene card, the approved drawings and icons (SVG) and the text cards (PNG), then export a PNG sequence for FilmCraft. Use in stage 06 for the model scene and in stage 07 for every other scene, and when a scene's motion is changed after gate 6 or 7.
---

# تحريك مشهد الريل في AniCraft (المرحلتان 06 و07)

AniCraft يبني المشهد كله (الخلفية والرسوم وبطاقات النص وحركتها) ويصدّر تسلسل PNG يدخل FilmCraft. التصميم للمنفذ من معنى المشهد؛ هنا كيف
يُنفَّذ في AniCraft وما يُفحص.

الأوامر من وثائق AniCraft 0.3.0 (`docs/mcp.md` و`docs/guide/reference/commands.md`)، ولم تُشغَّل بعد في هذا المشروع. قبل أول نداء في كل
جلسة: `anicraft_commands` بالكلمات `import`، `tween`، `export`، `transform`، `stage`، `camera`؛ وما يعيده الإصدار المثبت يغلب ما هنا، وما
خالفه يُكتب في ملف الحالة، قسم «ما خالف المهارات».

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة (`stages/06-first-scene/STAGE.md` أو `stages/07-scenes/STAGE.md` ومعها `scenes/model.md`)، و`WORKFLOW.md` §3.1 و§3.2.
- `rules/DESIGN.md` كله، و`rules/ARABIC-TEXT.md` §5–§6، و`rules/REELS-FORMAT.md` §2–§3.
- وصف المشهد في `script/scenes-v<k>.md`، ومرجعه، و`pick.json` لكل رسم فيه، و`cards.json` لبطاقات نصه.

## 1. الخادم

```bash
anicraft-cli mcp --automation-read-root <video> --automation-write-root <video>/scenes/S03
```

- بلا `--headless`: AniCraft يعمل بلا نافذة افتراضيًا ويرفض هذه الراية.
- الجذران مساران مطلقان موجودان: القراءة من مجلد الفيديو كله، والكتابة في مجلد المشهد وحده.
- الأدوات: `anicraft_commands`، و`anicraft_run` (أمر واحد)، و`anicraft_run_script` (أوامر متتالية، تتوقف عند أول خطأ وتسمّي خطوته)،
  و`anicraft_document` (المسرح والطبقات والمفاتيح والمكتبة والتحديد)، و`anicraft_render` (إطار PNG «كما يُصدَّر»).
- **الإطارات في معطيات MCP تبدأ من 0.**
- أمر يستبدل ملفًا يُرفض حتى يحمل `"confirm": true`.
- **رد ناجح قد يحمل صورة ناقصة**: إن تجاوز رسم الإطار حد العمل في AniCraft يُرسم ناقصًا والنداء ناجح، ويقول الرد ذلك: `"left_out": true` في
  `file.export_png_sequence`، و«Not the whole frame» في `anicraft_render`. هذا يمنع التسليم: بسّط ما سبّبه (فك رمز متداخل، أو قلّل التكرار)
  ثم صدّر من جديد. `tools/mcp_call.py` يكتب `FAIL partial` ويخرج بالرمز 1 عند ذلك.
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name ani ... --log <video>/scenes/S03/anicraft-calls.jsonl --images <video>/scenes/S03/renders`
  (`WORKFLOW.md` §3.2).

## 2. المسرح والطبقات

0. المشهد النموذج (المرحلة 06) يبدأ من النمط المعتمد في البوابة 5، وبقية المشاهد (المرحلة 07) من `scenes/model.md`. وكل مشهد يبدأ من حالة
   آخر المشهد الذي قبله: ما بقي من العالم يوضع كما انتهى هناك، إلا إن كتبت البطاقة قطعًا وسببه.
1. **المستند**: `file.new {"width": 1080, "height": 1920, "fps": 30}`، ثم `doc.set_stage {"background": "<لون>"}`.
2. **الطول**: إطارات المشهد `frames` في `voice/timings.json`. تُمدّ كل طبقة إلى آخر إطار بـ`timeline.insert_frame`.
3. **طبقة لكل عنصر**، وبطاقات النص فوق الكل.
   - الخلفية: أشكال في AniCraft، أو رسم أو صورة من المرحلتين 03 و04، أو طبقات من `tools/backgrounds.py`. أي صورة:
     `file.import_to_library` ثم `library.place {"bitmap": <id>, "x": 540, "y": 960}`.
   - `layer.new {"name": "N03-hourglass"}` باسم الحاجة.
   - رسم: `file.import_to_library {"path": "<video>/vectors/N03/chosen.svg"}` يصنع رمزًا رسوميًا باسم الملف، ثم
     `library.place {"symbol": <id من library.items>, "x": ..., "y": ...}` يضعه ومركزه على x وy.
4. **الحجم**: `element.set_transform {"sx": ..., "sy": ...}`.
5. **نقطة التحويل**: `modify.transformation_point {"x": ..., "y": ...}` قبل أي مفتاح.
6. **تباين النص قبل النص**: `anicraft_render` لإطار بلا بطاقات (`"scale": 1`)، ثم
   `python3 tools/text_contrast.py <الإطار> --ink <لون النص> --accent <لون التمييز> --card <video>/text/v1/<المجموعة>/L01-02.png@<x>,<y>`
   لكل بطاقة بموضعها (أو `--box <موضع النص>`). اللون الذي يعيده يُعطى لـ`text_cards.py --surface` إن أُعيدت البطاقات.
7. **بطاقات النص**: لا تُكبَّر فوق 100% ولا تُمد. صور خطوات السطر (`L01-02.type/01.png`…) كلها في نداء واحد
   (`file.drop {"paths": [...], "to": "library"}`، حتى 64 ملفًا)، ثم وضعها في الموضع نفسه على طبقة السطر ومفاتيح ظهورها في
   `anicraft_run_script` واحد، ثم `anicraft_render` لأول خطوة ووسطاها وآخرها.
8. **احفظ**: `file.save {"path": "<video>/scenes/S03/scene.anicraft"}`.

### 2.1 لوحة الأنماط الأربعة (مرة لكل ريل)

```bash
python3 tools/style_board.py draw --spec <video>/style/board-v1.json --out <video>/style/v1
python3 tools/style_board.py pick --board <video>/style/v1/board.json --choose 3 --why "..." --rejected "1: ...; 2: ...; 4: ..."
```

- `board-v1.json` يكتبه المنفذ بيده، والصيغة في رأس الأداة. إطار من AniCraft (`anicraft_render`) يدخل نمطًا بـ`"frame"`.
- الأداة تفشل نمطين متشابهين، وكل نمط ضعيف تباين النص أو خارج المنطقة الآمنة.

## 3. الحركة

كل مفتاح وقيمة يكتبها النموذج بنفسه بعد النظر في آخر لقطة (`WORKFLOW.md` §3.2). أزمنة الدخول من «تسلسل الظهور» و`voice/timings.json`
بطرح بداية المشهد.

**مؤثر الكتابة** (للنص وحده): خطوات السطر على طبقة واحدة، كل خطوة مفتاح شفافية يُظهرها ويُخفي التي قبلها، تبدأ مع بداية نطق السطر،
وكل خطوة إطار واحد على الأقل (`max_frames_per_step` في `cards.json`). البطاقة بلا تجاوز ولا ارتداد، وتبقى حتى ينتهي نطقها.

**المفتاحان والتخفيف**:

1. `timeline.goto {"frame": <أول إطار>}`، وحدد العنصر (`element.select {"ids": [...]}`)، واضبط قيمته الأولى (`element.set_transform`،
   `element.set_alpha`).
2. `timeline.insert_keyframe {"layer": <id>, "frame": <آخر إطار>}`، ثم `timeline.goto` إليه، واضبط القيمة الأخيرة.
3. `timeline.create_tween {"layer": <id>, "frame": <أول إطار>, "easing": "<اسم>"}`. أسماء التخفيف من `ease.list`.

**الكاميرا** (من مصدر 0.3.0، `crates/engine/src/cmds_camera.rs`؛ يُؤكَّد بـ`anicraft_commands {"filter": "camera"}`): `camera.add` يضيف طبقتها،
و`camera.set` يضبطها عند إطار (المركز، والإزاحة، والتقريب، والدوران)، و`layer.set_depth` يعطي الطبقة عمقًا خلف المسرح، و`layer.set_attached`
يثبّت الطبقة على الشاشة، و`camera.info` و`layer.depths` للقراءة.
- **طبقات بطاقات النص تُثبَّت** (`layer.set_attached`).
- مؤثر اللون على الكاميرا (`style`، `tint`، `brightness`) يلوّن الطبقات المثبتة أيضًا، أي النص: يُقاس التباين بعده.
- مفاتيح العمق خطية، ولا تتزحزح إن أُدرجت إطارات بعدها: مُدّ الطبقات قبلها.
- لا عمق داخل رمز.
- طبقة تصل إليها الكاميرا أو تتجاوزها بتقريب شديد لا تُرسم.
- إن لم تُعد أوامر الكاميرا: مفاتيح على كل طبقة عدا النص، ويُكتب ذلك في «ما خالف المهارات».

**حركتان على عنصر واحد**: رمز داخل رمز بـ`modify.convert_to_symbol`.

**التمويه والتوهج والظل والمزج** لجزء من الرسم: الرمز المستورد `graphic` ولا يقبلها، فيُحوَّل أولًا بـ`symbol.set_kind {"kind": "movie_clip"}`، ثم
`element.set_filters {"filters": [{"type": "glow", ...}]}` أو `element.set_blend {"mode": "multiply"}`. وشفافية جزء كامل: `layer.set_opacity`.

**حالة ثانية لشيء**: مفتاح جديد عند لحظتها، ثم `element.swap_symbol {"symbol": <رمز الحالة الثانية>}`، فتحل في الموضع نفسه.

القطع والذوبان بين المشاهد في FilmCraft (المرحلة 08)، لا هنا.

## 4. الجولات

`rules/ROUNDS.md` §1، بلقطات `anicraft_render` في `renders/`، وسجلها في `scenes/S<nn>/notes.md`.

## 5. حركة جزء داخل الرسم

`skills/anicraft-parts/SKILL.md`. الرسم يُفصل أجزاءً في المرحلة 04 (`skills/vectorcraft-editing/SKILL.md` §3 و§5)، ثم يُبنى هنا طبقةً لكل
جزء. استيراد الرسم كاملًا يسطّح أجزاءه.

## 6. التصدير والفحص

1. `file.export_png_sequence {"dir": "<video>/scenes/S03/frames/", "background": true}` (`false` فقط لطبقة شفافة فوق مشهد آخر في FilmCraft).
2. `python3 tools/media_check.py seq <video>/scenes/S03/frames --frames <frames من timings.json>`: العدد
   والترقيم والمقاس، وحدود الفشل (`rules/DESIGN.md` §7)، ولحظات الدخول (+) والخروج (−) لتُقارن بتسلسل الظهور. فشل مقصود في بطاقة المشهد
   يمر بـ`--allow <الفحص> --why "<السبب>"`.
3. `python3 tools/media_check.py preview <video> --scenes S03 --audio <video>/voice/<الملف> --out <video>/scenes/S03/qa/preview.mp4`. وبعد آخر
   مشهد في المرحلة 07: `preview <video> --out <video>/renders/preview-v<k>.mp4`.
4. احفظ المشروع، واكتب سطر المشهد في «تقدم المشاهد» في الحالة.

## 7. ما لا تفعله

- لا تولّد المفاتيح أو المواضع بكود، ولا تكتب ملف `.anicraft` بيدك (`WORKFLOW.md` §3.2).
- لا تكتب نصًا عربيًا بأداة النص في AniCraft (`rules/ARABIC-TEXT.md` §1).
- لا تحرّك بـffmpeg أو Pillow إن تعذّر AniCraft (`WORKFLOW.md` §3.1).
- لا تضع رسمًا لم يُعتمد في البوابة 4.
