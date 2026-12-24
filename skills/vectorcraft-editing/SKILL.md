---
name: vectorcraft-editing
description: Draw the scenes of a reel in VectorCraft from a script of steps run in a single command, pass by pass with a look after each (how to compose and draw them is skills/illustration/SKILL.md), and edit the library icons inside them over MCP; one need at a time. Named parts that move in AniCraft, SVG export and its check. Stage 04 of WORKFLOW.md, after the scenes (gate 2) and the icons (gate 3) are approved.
---

# رسم المشاهد وتعديل الأيقونات في VectorCraft (المرحلة 04)

الرسم بسكربت (§4)، وتعديل الأيقونات بـMCP (§3)، لحاجة واحدة في كل خطوة. الأوامر من وثائق VectorCraft 0.26.0، ومعطيات أي أمر:
`python3 tools/craft_run.py --params vectorcraft-cli <كلمة>`.

## 0. اقرأ قبل البدء (إلزامي)

- `WORKFLOW.md` §3.1 و§3.2؛ ومن `skills/vector-sourcing/SKILL.md`: §6، ومعه §3 و§4 إن كانت أيقونة ستُعدَّل.
- `skills/illustration/SKILL.md` كله: كيف يُرسم المشهد. وهذه المهارة أوامره.
- `rules/DESIGN.md` §1–§4، و`rules/REELS-FORMAT.md` §2، والمشاهد المعتمدة (`script/scenes-v<k>.md`)، و`vectors/plan.md`، و`learned.md`.

## 1. حاجة واحدة في كل خطوة [ملزم]

رسم المشهد يُرسم (§4)، والأيقونة التي قررت المرحلة 03 تعديلها تُعدَّل (§3). كل حاجة إلى آخرها، ثم التالية (رافت، 2026-12-20).

## 2. خادم MCP

```bash
python3 tools/mcp_call.py start --name vec --log <video>/vectors/N03/edit/vectorcraft-calls.jsonl --images <video>/vectors/N03/edit/renders \
    --server "vectorcraft-cli mcp --headless --automation-read-root <video>/vectors --automation-write-root <video>/vectors/N03/edit"
python3 tools/mcp_call.py call --name vec open_file '{"path": "<video>/vectors/N03/edit/N03.vectorcraft"}'
```

- الجذران مساران مطلقان موجودان، والكتابة في مجلد تعديل الأيقونة وحده؛ ولرسم بسكربت في `edit/renders` وحده (`WORKFLOW.md` §3.2).
- الأدوات: `open_file`، و`inspect_document` (الطبقات والمعرّفات والحدود والألوان)، و`command_list` و`run_command`
  (أي أمر)، و`draw_shape` و`draw_path`، و`render_preview` (صورة اللوح دون تعديل)، و`export`، و`save_file`.
- `inspect_document` على رسم كبير يعيد شجرته كلها؛ يُحدَّد بـ`depth` (0 لهيكل الطبقات)، أو `ids`، أو `kind`، أو `limit`/`offset`.
- الجلسة تعمل على نسختها من الملف: بعد كل بناء `open_file` من جديد.

## 3. تعديل أيقونة

1. `open_file {"path": "<video>/vectors/N03/candidates/04-....svg"}`، ثم فورًا
   `save_file {"path": "<video>/vectors/N03/edit/N03.vectorcraft"}`: ملف `.vectorcraft` هو الأصل والإثبات.
2. التعديل المكتوب في `vectors/plan.md`:

| التعديل | الأوامر |
|---|---|
| **الألوان** | `recolor.colors` يسرد ألوان الرسم، ثم `select.all`، ثم `recolor.apply {"map": {"#ff0000": "#0055ff"}}` على المحدد. `recolor.reduce` يجمع الألوان المتقاربة إن كثرت |
| **حذف جزء** | `edit.clear {"ids": [...]}`، بمعرّفاته من `inspect_document` |
| **إضافة جزء** | `draw_shape` (`"shape": "rectangle"` أو `ellipse` أو `polygon` أو `star` أو `line`) أو `draw_path` (`points` أو `d`)، بلونه واسمه في النداء نفسه (`fill`، `stroke`، `strokeWidth`، والخط المتقطع `dash`) |
| **دمج رسمين** | `file.place` للثاني، ثم موضعه وحجمه بأوامر `transform` |
| **فصل الأجزاء للتحريك** | `object.group` للأشكال التي تتحرك معًا، ثم `object.setProps {"id": ..., "name": "part-<الاسم>"}`؛ ومحور كل جزء دائرة صغيرة داخله اسمها `pivot-<الاسم>` عند مفصله (§5) |

- إن فاز في لوحة الأنماط (المرحلة 05) نمط يخالف ألوان رسم، يعود ذلك الرسم إلى هنا بإصدار جديد: `select.all` ثم `recolor.apply` بخريطة `recolour` نفسها، في آخر سكربت الرسم.

## 4. رسم المشهد بسكربت

`edit/N03.jsonl`، في كل سطر خطوة `{"command": "<الأمر>", "params": {...}}`، يبني الرسم من لوح فارغ في كل تشغيل، ويحفظه ويصدّره ويصوّره:

```bash
mkdir -p <video>/vectors/N03/edit/renders
python3 tools/craft_run.py <video>/vectors/N03/edit/N03-run.jsonl -- vectorcraft-cli run --commands <video>/vectors/N03/edit/N03.jsonl \
    --export <video>/vectors/N03/edit/N03.vectorcraft --export <video>/vectors/N03/edit/N03.svg --export <video>/vectors/N03/edit/renders/look.png --height 640
```

يقف عند أول خطأ ويسمّي خطوته، ولا يكتب شيئًا. لوح الرسم هو الإطار، والتكوين المعتمد في بطاقة المشهد يُرسم عليه كله، من الكبير إلى الصغير
(`skills/illustration/SKILL.md` §3): **دفعة، ثم نظرة إلى `look.png`، ثم الدفعة التالية في آخر السكربت**. الإحداثيات بالنقاط، والمحور y إلى أسفل،
والأصل أعلى يسار اللوح.

1. **أول السكربت**: `file.new {"width": 1080, "height": 1920}`، ثم طبقة لكل عمق ولكل جزء يتحرك، من الخلف إلى الأمام:
   `layer.new {"name": "part-<الاسم>", "top": true}`، والجزء داخل جزء `layer.newSublayer {"parent": "$2.id", "name": "part-<الاسم>"}`. ثم
   `paint.setStroke {"none": true}`، وإلا أخذ كل شكل خطًا أسود.
   و`"$N.id"` معرّف ما صنعته الخطوة N، والعد من 0، فالسطر الأول 0.
2. **الأشكال**: `path.create {"d": "...", "onLayer": "$2.id"}`، و`shape.rectangle` و`shape.ellipse` (`x`، `y`، `width`، `height`)، و`shape.polygon`
   و`shape.star` و`shape.line`. `onLayer` يضع الشكل على طبقته متى رُسم. وأداتا MCP `draw_shape` و`draw_path` ليستا أمرين هنا.
3. **الأيقونة المختارة** داخل الرسم، على ما يحملها: `layer.setCurrent {"id": "$2.id"}` لطبقته، ثم
   `file.place {"path": "<video>/vectors/N05/chosen.svg", "rect": [x, y, width, height]}` فتدخل محددة، ثم لونها
   `recolor.apply {"map": {"#000000": "#rrggbb"}}` (ما رُسم بـ`currentColor` يدخل أسود).
4. **بعد كل شكل**، وهو محدد: لونه `paint.setFill {"color": "#rrggbb"}`، وإن لزم اسمه وشفافيته `object.setProps {"name": "...", "opacity": 60}`.

## 5. التصدير والفحص والتسجيل

1. **الأيقونة المعدلة**: `save_file {"path": "<video>/vectors/N03/edit/N03.vectorcraft"}`، ثم
   `export {"path": "<video>/vectors/N03/edit/N03.svg", "format": "svg", "options": {"styling": "presentation", "outlineText": true, "objectIds": "layerNames", "decimals": 2, "units": "px"}}`:
   وفي SVG الأيقونة والرسم تصير كل طبقة أو مجموعة `<g>` معرّفها اسمها، ولا نص داخل الرسم. `objectIds: "minimal"` يحذف الأسماء فتضيع الأجزاء.
2. **رسم بأجزاء تتحرك**: `python3 tools/vector_rig_check.py <video>/vectors/N03/edit/N03.svg --out <video>/vectors/N03/rig`.
   - اتفاقية الأسماء: `part-<name>` طبقة أو مجموعة تتحرك قطعة واحدة، والجزء داخل جزء ابنه ويتحرك معه؛ و`pivot-<name>` دائرة صغيرة داخل الجزء،
     مركزها نقطة دورانه. الأسماء حروف لاتينية صغيرة وأرقام وشرطات.
   - المحور عند المفصل. الأداة تفشل محورين في موضع واحد، ومحورًا خارج جزئه، ومحور ابن خارج أبيه، وابنًا بلا محور. وجزء لا أب له
     ولا يدور حول مفصل لا يحتاج دائرة: محوره مركزه.
   - وتفشل: نصًا داخل الرسم، وصورة نقطية، و`<style>`، ورابطًا خارجيًا، ومرشحًا (توهج، ظل)، ومعرّفات مكررة.
   - `rig-sheet.png` يُري كل جزء مائلًا ±15° حول مفصله، و`anicraft/` فيه ملف لكل جزء، و`static.svg` لما ليس في جزء، تبنيها `tools/scene.py`.
3. **الرسم**: `python3 tools/vectors.py add --dir <video>/vectors/N03 --file <video>/vectors/N03/edit/N03.svg --how drawn --meaning "<معناه>" --note "<ما رُسم بجملة>"`
   يجعله رسم الحاجة، ويكتب `drawing.png`: الإطار كما خرج من التصدير، وعليه النظرة الأخيرة (`skills/illustration/SKILL.md` §6). **والأيقونة المعدلة**: `--how edited --from 4 --note "<ما عُدّل بجملة>"`، ثم `preview` و`pick`
   (`skills/vector-sourcing/SKILL.md` §3 و§4).
