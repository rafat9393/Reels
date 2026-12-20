---
name: vectorcraft-editing
description: Edit a library vector in VectorCraft over MCP, or draw one from scratch when nothing comes close, for one need of a reel at a time. Recolour it to the reel, remove or add a part, combine two drawings, or split it into named parts that move in AniCraft; export SVG, check it, and let it compete on the need's preview sheet. Stage 04 of WORKFLOW.md, after gate 3 approved the plan for that need.
---

# تعديل الرسوم أو رسمها في VectorCraft (المرحلة 04)

VectorCraft محرر رسوم متجهية مفتوح المصدر من عائلة AniCraft وFilmCraft نفسها، وكل ما فيه أمر يصل إليه الوكيل عبر MCP. هنا يعدّل
المنفذ رسمًا من المكتبات أو يرسم رسمًا جديدًا، **لحاجة واحدة في كل خطوة**.

**الحالة**: كل أمر هنا **موثّق** في وثائق VectorCraft (`docs/mcp.md` في مستودع `storytold/vectorcraft`، الإصدار 0.26.0، قُرئت
2026-12-20)، و**لم يُشغَّل بعد في Reels**. أول ريل يعاير كل خطوة، وتُكتب النتيجة في `project/STATUS.md` §3. قبل أول نداء:
`command_list {"filter": "<كلمة>"}` للأمر الذي تحتاجه، وما يعيده الإصدار المثبت يغلب ما هنا.

## 0. اقرأ قبل البدء (إلزامي)

- `skills/vector-sourcing/SKILL.md` (البحث والمعاينة والقرار)، و`WORKFLOW.md` §3.1 و§3.2.
- `rules/DESIGN.md` §3 (التكوين وأسلوب الرسوم)، ولوحة الأنماط إن وُجدت (`style/`).
- بطاقة المشهد: معنى الحاجة، وحجمها، وحركتها المقصودة.

## 1. لكل حاجة قرار واحد، ثم خطوة واحدة [ملزم]

قرار رافت (2026-12-20). لكل حاجة، بعد البحث في المكتبات والويب والنظر في ورقة المعاينة (`skills/vector-sourcing/SKILL.md` §3–§5):

1. **يُستعمل كما هو**: رسم جيد يقول المعنى ويناسب الريل. هذا الأصل، ولا VectorCraft.
2. **يُعدَّل في VectorCraft**: رسم قريب يحتاج تغيير ألوانه، أو حذف جزء أو إضافته، أو دمجه برسم آخر، أو فصل أجزائه لتتحرك (§3).
3. **يُرسم من الصفر في VectorCraft**: فقط إن لم يقترب منه أي رسم، وبعد أن جُرّب التعديل أو الدمج (§4).

القرار يُكتب في `pick.json` (`why`) قبل أي عمل. ثم **خطوة واحدة لحاجة واحدة**: تُفتح حاجة، وتُعدَّل أو تُرسم، وتُصدَّر وتُفحص وتُعاين
وتُختار، ثم الحاجة التالية. لا يُعدَّل رسمان ولا يُرسم رسمان في خطوة واحدة.

## 2. الخادم

```bash
vectorcraft-cli mcp --headless --automation-read-root <video>/vectors --automation-write-root <video>/vectors/N03/edit
```

- الجذران مساران مطلقان موجودان، والكتابة في مجلد تعديل الحاجة وحده، فترفض الأداة كتابة خارجه. أدوات Craft لا تبدأ دونهما.
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name vec --server "<الأمر أعلاه>" --log <video>/vectors/N03/edit/vectorcraft-calls.jsonl --images <video>/vectors/N03/edit/renders`،
  ثم نداء واحد في كل أمر (`WORKFLOW.md` §3.2).
- الأدوات التي يحتاجها التعديل: `open_file`، و`inspect_document` (الطبقات والمعرّفات والحدود والألوان)، و`command_list` و`run_command`
  (أي أمر)، و`draw_shape` و`draw_path` (شكل واحد في كل نداء)، و`render_preview` (صورة اللوح دون تعديل)، و`export`، و`save_file`.
- الإحداثيات بالنقاط، والمحور y إلى أسفل، والأصل أعلى يسار أول لوح.

## 3. التعديل

ابدأ دائمًا من مرشح في `vectors/N03/candidates/`:

1. `open_file {"path": "<video>/vectors/N03/candidates/04-....svg"}`، ثم فورًا
   `save_file {"path": "<video>/vectors/N03/edit/N03.vectorcraft"}`: ملف `.vectorcraft` هو الأصل والإثبات.
2. `inspect_document`، ثم `render_preview`: اعرف أجزاء الرسم ومعرّفاتها قبل أن تلمسه.
3. التعديل الذي قرره §1، أمرًا أمرًا، و`render_preview` بعد كل تغيير يُرى:

| التعديل | الأوامر (تُؤكَّد بـ`command_list`) |
|---|---|
| **الألوان** نحو اتجاه الألوان في `vectors/plan.md` | `recolor.colors` يسرد ألوان الرسم، ثم `recolor.apply {"map": {"#ff0000": "#0055ff"}}`. `recolor.reduce` يجمع الألوان المتقاربة إن كثرت |
| **حذف جزء** | حدده بمعرّفه من `inspect_document`، والحذف بالأمر الذي يعيده `command_list {"filter": "delete"}` أو `"clear"` |
| **إضافة جزء** | `draw_shape` (مستطيل، بيضاوي، مضلع، نجمة) أو `draw_path` (`points` أو `d`)، بلونه واسمه في النداء نفسه |
| **دمج رسمين** | `file.place` لرسم ثانٍ من `candidates/`، ثم موضعه وحجمه بأوامر `command_list {"filter": "transform"}` |
| **فصل الأجزاء للتحريك** | `object.group` للأشكال التي تتحرك معًا، ثم `object.setProps {"id": ..., "name": "part-<الاسم>"}`؛ ومحور كل جزء دائرة صغيرة داخله اسمها `pivot-<الاسم>` عند مفصله (§5) |

- لا تغيّر معنى الرسم ولا تشوّهه حتى يصير رسمًا آخر: إن احتاج ذلك فالقرار رسم جديد.
- الألوان: نحو **اتجاه الألوان** الذي كتبه المنفذ في `vectors/plan.md` (المرحلة 03)، لتنسجم الرسوم معًا. لوحة الأنماط (المرحلة 05)
  تأتي بعد هذه المرحلة؛ إن فاز فيها نمط يخالف ألوان رسم، يعود ذلك الرسم إلى هنا بإصدار جديد (`WORKFLOW.md` §3، «تغيير بعد الاعتماد»).
  رسم يدخل ريلًا بألوانه الأصلية لا يحتاج تعديلًا لذلك وحده.

## 4. الرسم من الصفر (آخر الطرق)

يبدأ بلوح جديد بمقاس الحاجة، ويُرسم **شكلًا واحدًا في كل نداء** (`draw_shape` أو `draw_path`)، و`render_preview` بعد كل مجموعة أشكال.
لا كود يحسب المسارات أو النقاط (`WORKFLOW.md` §3.2). مبادئ الرسم المسطح الجيد (من المراجع في §8، لا وصفة ثابتة):

- **من أشكال بسيطة**: دوائر ومستطيلات ومثلثات ومنحنيات قليلة، يُعرف منها الشيء بنظرة. الشخص رأس وجذع وذراعان، لا صورة شخصية.
- **لغة شكل واحدة**: هندسية كلها أو عضوية كلها، وزوايا متكررة (15° ومضاعفاتها)، وانحناءات الزوايا بنصف قطر واحد.
- **ألوان قليلة**: من 3 إلى 6، ولون غالب يغطي نحو نصف الرسم، والألوان معتمة. التمييز بين الأشكال المتجاورة بدرجة اللون لا بالشفافية.
- **سُمك خط واحد أو اثنان** للرسم كله، ولا خط أرفع من 1.5 بكسل بأصغر حجم يظهر به.
- **مسافات تُرى**: لا شكل ولا فراغ بين شكلين أصغر من أن يُرى على الهاتف بحجم الحاجة.
- **ينسجم مع جيرانه**: يُرسم وبجانبه الرسوم المختارة للمشهد نفسه (`vectors.py preview --with`)، بأسلوبها وسُمكها.

## 5. التصدير والفحص والمنافسة

1. `save_file {"path": "<video>/vectors/N03/edit/N03.vectorcraft"}`.
2. `export {"path": "<video>/vectors/N03/edit/N03.svg", "format": "svg", "options": {"styling": "presentation", "outlineText": true, "objectIds": "layerNames", "decimals": 2, "units": "px"}}`:
   كل مجموعة تصير `<g>` معرّفها اسمها، والألوان سمات على الأشكال، ولا نص داخل الرسم. `objectIds: "minimal"` يحذف الأسماء فتضيع الأجزاء.
3. **رسم بأجزاء تتحرك**: `python3 tools/vector_rig_check.py <video>/vectors/N03/edit/N03.svg --id N03 --size <أكبر عرض> --min-size <أصغر عرض> --angle 15 --out <video>/vectors/N03/rig --sheet --split`.
   - اتفاقية الأسماء: `part-<name>` مجموعة تتحرك قطعة واحدة، والجزء داخل جزء ابنه ويتحرك معه؛ و`pivot-<name>` دائرة صغيرة داخل الجزء،
     مركزها نقطة دورانه. الأسماء حروف لاتينية صغيرة وأرقام وشرطات.
   - **المحور عند المفصل**: حيث يتصل الجزء بأبيه (الكتف للذراع، والعمود لذراع الميزان)، لا في مركز الرسم. الأداة تفشل محورين في
     موضع واحد، ومحورًا خارج جزئه، ومحور ابن خارج أبيه.
   - وتفشل: نصًا داخل الرسم، وصورة نقطية، و`<style>`، ورابطًا خارجيًا، ومرشحًا (توهج، ظل)، ومعرّفات مكررة، وجزءًا بلا محور.
   - انظر إلى `rig-sheet.png`: كل جزء مائل ±15° حول مفصله، بلا فجوة عند المفصل. `anicraft/` فيه ملف لكل جزء لـ`skills/anicraft-parts/SKILL.md`.
4. **المنافسة**: `python3 tools/vectors.py add --dir <video>/vectors/N03 --file <video>/vectors/N03/edit/N03.svg --how edited --from 4 --note "<ما عُدّل بجملة>"`
   (`--how drawn` للرسم من الصفر)، ثم `preview` من جديد. المعدَّل أو المرسوم يقف في الورقة بجانب أفضل المرشحين، ولا يُختار إلا إن
   كان الأجود (`skills/vector-sourcing/SKILL.md` §5)، ثم `pick` كالعادة.

## 6. الجولات

- الجولة الأولى: التعديل أو الرسم، ثم `render_preview` وورقة المعاينة.
- المراجعة (`rules/ROUNDS.md` §1): انظر إلى الرسم بحجمه على الإطار وبجانب جيرانه ومرجع الشكل. هل يقول المعنى من بعيد؟ هل ينسجم؟
  هل يتحرك كل جزء من مفصله في `rig-sheet.png`؟
- الجولة الثانية تبدأ بأضعف ما فيه. السجل في `pick.json` (`why` و`rejected`) وفي `--note`.

## 7. ما لا تفعله

- لا تعدّل حاجتين أو ترسمهما في خطوة واحدة (§1).
- لا ترسم من الصفر ما يقترب منه رسم في المكتبات أو الويب: عدّل ذلك الرسم.
- لا تعدّل ملف SVG بيدك أو بكود، ولا تولّد مسارات بكود: كل تعديل أمر في VectorCraft، وSVG يُصدَّر منه ولا يُحرَّر بعده.
- لا ترسم بأشكال Pillow أو صورة مولّدة بدل VectorCraft (`WORKFLOW.md` §3.1).
- إن لم ينجح MCP: توقف، واكتب الأمر ورسالة الخطأ، ولا تستعمل `vectorcraft-cli run` أو أداة أخرى بديلًا.

## 8. المصادر

- وثائق VectorCraft للخادم (MCP): https://github.com/storytold/vectorcraft/blob/main/docs/mcp.md
- IBM Design Language، الرسم المسطح: https://www.ibm.com/design/language/illustration/flat-style/design
- دليل الرسم المتجهي المسطح: https://getillustrations.com/blog/flat-vector-illustration-guide/
