---
name: anicraft-reels
description: Animate one reel scene in AniCraft at 1080×1920 and 30 fps from a short script (scene.jsonl) that says what is on the stage, when it enters and how it moves; tools/scene.py gathers what the scene is built from, builds it in AniCraft, checks it and shows its moments in one command, then exports the PNG sequence and a preview with the voice. Moving the parts of a drawing about their joints is here too. Use in stage 06 for the model scene and in stage 07 for every other scene, and when a scene's motion is changed after gate 6 or 7.
---

# تحريك مشهد الريل في AniCraft (المرحلتان 06 و07)

سكربت قصير يقول ما على المسرح، ومتى يدخل، وكيف يتحرك، و`tools/scene.py` ينفذه في AniCraft خطوة خطوة ويفحصه ويعرض لحظاته. القرار كله لك:
الأداة لا تختار قيمة.

## 0. اقرأ قبل البدء (إلزامي)

- صيغة السكربت كاملة: `python3 tools/scene.py --help`.
- المرحلة 06: `WORKFLOW.md` §3.1 و§3.2، و`rules/DESIGN.md` كله، و`rules/ARABIC-TEXT.md` §5 و§6، و`rules/REELS-FORMAT.md` §2 و§3.
- المرحلة 07: `rules/DESIGN.md` §4 و§7، والباقي في `scenes/model.md`.

## 1. ما يُبنى منه المشهد

```bash
python3 tools/scene.py brief <video> S03
```

رد واحد فيه بطاقة المشهد والهوية، وأسطره بأزمنتها من بداية المشهد، ورسومه بأجزائها ومحاورها وصورها، وكيف انتهى المشهد الذي قبله، و`scenes/model.md`،
و`learned.md`. انظر معه إلى صورة كل رسم وإلى آخر إطار من المشهد السابق، ثم اكتب الخطة في `notes.md`.

## 2. السكربت: `scenes/S03/scene.jsonl`

- **يُكتب كاملًا مرة واحدة** من الخطة، ثم يُصلح بتعديل أسطره.
- **الرسم يدخل بخلفيته**: `{"add": "N03"}` يضع أجزاءه كلها طبقات، ومعها ما ليس جزءًا (`static`)، كما رُسم على الإطار. لا خلفية أخرى تحته ولا بديل عنها.
- **يبدأ من حالة ما قبله** بـ`continue`، إلا إن كتبت البطاقة قطعًا وسببه. ما غيّرته أسطر `cmd` في ذلك المشهد لا ينتقل، فيُكتب هنا من جديد.
- **أجزاء الرسم**: كل جزء يدور ويكبر حول محوره ويتبع أباه. إن ظهرت فجوة عند مفصل عُد إلى VectorCraft وافصله من جديد (`skills/vectorcraft-editing/SKILL.md` §5)،
  لا تقصّه هنا. وظهور جزء تدريجيًا (`alpha`) لا يشمل ما يتبعه.
- **العمق** (`depth`) لأجزاء الرسم البعيدة يجعلها تتحرك أقل مع الكاميرا، ولا يغيّر شيئًا والكاميرا ساكنة إلا أن الأعمق يُرسم خلف الأقرب.

## 3. البناء والنظر

```bash
python3 tools/scene.py build <video> S03 [--look 1.2,3.4]
python3 tools/scene.py build <video> S03 --full
```

- **خطأ في السكربت أو أمر رفضه AniCraft**: يُطبع كل ما رُفض دفعة واحدة بمعطيات أمره، ولا يُحفظ شيء. أصلحها كلها ثم أعد البناء.
- **`qa/look.png`**: آخر إطار من المشهد السابق، ثم لحظات هذا المشهد كلها بمقاس قريب من الهاتف. عليها تُراجع الجولات: هل يكمل ما قبله، وهل يُرى كل معنى
  لحظة نطقه، وهل يبقى الإطار ممتلئًا في كل لحظة؟ وما لا يُعرف فيها يُكبَّر أو يُدمج في الرسم أو يُحذف. و`--look` يخرج لحظات بالمقاس الكامل لتُرى من قرب.
- **الجولة الأخيرة** بـ`--full`: كل لحظة بالمقاس الكامل في `renders/`، ويُنظر إليها كلها (`rules/ROUNDS.md` §1).
- **الفحوص مع كل بناء**: عدد الإطارات، والمنطقة الآمنة للنص وبقاؤه حتى ينتهي نطقه، وتباينه على ما خلفه فعلًا في كل لحظة، وحدود `rules/DESIGN.md` §7. النتيجة في
  `qa/report.txt`. و`left_out`: تجاوز رسم الإطار حد العمل في AniCraft، فبسّط ما سبّبه (فك رمز متداخل، أو قلّل التكرار).

## 4. التصدير والمعاينة

```bash
python3 tools/scene.py export <video> S03
python3 tools/scene.py export <video> --out <video>/renders/preview-v1.mp4
```

الأول إطارات المشهد الكاملة في `frames/` ومعاينته بصوت رافت في `qa/preview.mp4`؛ والثاني الريل كله. ما صُدّر بعد آخر بناء له لا يُصدَّر ثانية، فيعمل تصدير مشهد
في الخلفية ويبدأ العمل على التالي.

## 5. أوامر AniCraft المباشرة

سطر `cmd` لما لا تغطيه بقية الأسطر. معطيات أي أمر: `python3 tools/craft_run.py --params anicraft-cli <كلمة>`. ومما ثبت بتشغيل 0.3.0 أو من مصدره:

- الإطارات من 0. وتقريب الكاميرا في `camera.set` نسبة مئوية: 100 الإطار كله.
- `timeline.create_tween` عند إطار بلا مفتاح يُطبَّق على القطعة التي قبله، بلا رسالة.
- المؤثرات (`element.set_filters`) والمزج (`element.set_blend`) لا يقبلهما إلا رمز حُوّل بـ`symbol.set_kind {"kind": "movie_clip"}`.
- شفافية جزء كامل متداخل الأشكال: `layer.set_opacity`، ولا مفاتيح لها.
- مؤثر لون على الكاميرا يلوّن النص أيضًا. وما تصل إليه الكاميرا أو تتجاوزه بتقريب شديد لا يُرسم. ولا عمق داخل رمز.
- الهيكل العظمي (`bone.add`، `bone.set_limits`، `bone.pose`، `bone.solve`) لشخصية تمشي أو ذراع تصل إلى هدف فقط. طبقته لا تتبع أبًا، وجزء يقوده لا يأخذ مفتاح
  دوران بيده.

القطع والذوبان بين المشاهد في FilmCraft (المرحلة 08)، لا هنا.

## 6. MCP: تجربة قيمة قبل كتابتها

```bash
python3 tools/mcp_call.py start --name ani --log <video>/scenes/S03/anicraft-calls.jsonl --images <video>/scenes/S03/renders \
    --server "anicraft-cli mcp --automation-read-root <video> --automation-write-root <video>/scenes/S03/renders"
python3 tools/mcp_call.py call --name ani anicraft_run '{"command": "file.open", "params": {"path": "<video>/scenes/S03/scene.anicraft", "confirm": true}}'
```

- الجذران مساران مطلقان موجودان، بلا `--headless`. وبعد كل بناء يُفتح الملف من جديد، لأن الجلسة تعمل على نسختها.
- `anicraft_run` (أمر واحد، وجوابه داخل `result`)، و`anicraft_document`، و`anicraft_render` (إطار كما يُصدَّر).
