---
name: vectorcraft-editing
description: Edit a library vector in VectorCraft over MCP, or draw one from scratch when nothing comes close, for one need of a reel at a time. Recolour it to the reel, remove or add a part, combine two drawings, or split it into named parts that move in AniCraft; export SVG, check it, and let it compete on the need's preview sheet. Stage 04 of WORKFLOW.md, after gate 3 approved the plan for that need.
---

# تعديل الرسوم أو رسمها في VectorCraft (المرحلة 04)

VectorCraft محرر رسوم متجهية، وكل ما فيه أمر يصل إليه الوكيل عبر MCP. هنا يعدّل المنفذ رسمًا أو يرسم رسمًا جديدًا، لحاجة واحدة في كل خطوة.

الأوامر من وثائق VectorCraft 0.26.0 (`docs/mcp.md`)، ولم تُشغَّل بعد في هذا المشروع. قبل أول نداء: `command_list {"filter": "<كلمة>"}`،
وما يعيده الإصدار المثبت يغلب ما هنا، وما خالفه يُكتب في ملف الحالة، قسم «ما خالف المهارات».

## 0. اقرأ قبل البدء (إلزامي)

- من `skills/vector-sourcing/SKILL.md`: §4 و§5 و§6 و§8؛ و`WORKFLOW.md` §3.1 و§3.2.
- `rules/DESIGN.md` §1–§4، والنظام البصري المعتمد (`script/scenes-v<k>.md` §0)، و`vectors/plan.md`.

## 1. لكل حاجة قرار واحد، ثم خطوة واحدة [ملزم]

قرار رافت (2026-12-20). لكل حاجة: يُستعمل كما هو، أو يُعدَّل في VectorCraft، أو يُرسم من الصفر فقط إن لم يقترب منه أي رسم. القرار يُكتب في
`pick.json` (`why`). ثم حاجة واحدة في كل خطوة: تُفتح، وتُعدَّل أو تُرسم، وتُصدَّر وتُفحص وتُعاين وتُختار، ثم التالية.

## 2. الخادم

```bash
vectorcraft-cli mcp --headless --automation-read-root <video>/vectors --automation-write-root <video>/vectors/N03/edit
```

- الجذران مساران مطلقان موجودان، والكتابة في مجلد تعديل الحاجة وحده. أدوات Craft لا تبدأ دونهما.
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name vec --server "<الأمر أعلاه>" --log <video>/vectors/N03/edit/vectorcraft-calls.jsonl --images <video>/vectors/N03/edit/renders`
  (`WORKFLOW.md` §3.2).
- الأدوات التي يحتاجها التعديل: `open_file`، و`inspect_document` (الطبقات والمعرّفات والحدود والألوان)، و`command_list` و`run_command`
  (أي أمر)، و`draw_shape` و`draw_path` (شكل واحد في كل نداء)، و`command_batch` (خطوات متتالية تكتبها بيدك: §2.1)، و`render_preview`
  (صورة اللوح دون تعديل)، و`export`، و`save_file`.
- `inspect_document` على رسم كبير يعيد شجرته كلها؛ يُحدَّد بـ`depth` (0 لهيكل الطبقات)، أو `ids`، أو `kind`، أو `limit`/`offset`.
- الإحداثيات بالنقاط، والمحور y إلى أسفل، والأصل أعلى يسار أول لوح.

### 2.1 الدفعة: أشكال جزء واحد في نداء واحد

`command_batch` (حتى 256 خطوة) مسموح (`WORKFLOW.md` §3.2) ما دامت كل قيمة فيه تكتبها بيدك، لجزء بصري واحد، ثم `render_preview`:

- خطوة الرسم `{"id": "draw_shape", "params": {...}}` أو `draw_path` بمعطيات الأداة نفسها، و`"$0.id"` تأخذ معرّف ما رسمته خطوة سابقة.
- **`"atomic": true` دائمًا**، باسم في `label`: تصير الدفعة خطوة تراجع واحدة. لكن الخطوات التي نُفذت قبل خطأ **تبقى** (مصدر
  `dispatch.rs`: «The steps that ran stay, as one undo step»). فإن عاد `isError` و`completed` أكبر من صفر: `run_command {"command": "edit.undo"}` مرة واحدة يزيل
  الدفعة كلها (وإن كان صفرًا فلم يتغير شيء، والتراجع يمحو خطوة قبلها)، ثم صحّح الخطوة التي فشلت وأرسل الدفعة من جديد.

## 3. التعديل

1. `open_file {"path": "<video>/vectors/N03/candidates/04-....svg"}`، ثم فورًا
   `save_file {"path": "<video>/vectors/N03/edit/N03.vectorcraft"}`: ملف `.vectorcraft` هو الأصل والإثبات.
2. التعديل الذي قرره §1:

| التعديل | الأوامر (تُؤكَّد بـ`command_list`) |
|---|---|
| **الألوان** | `recolor.colors` يسرد ألوان الرسم، ثم `recolor.apply {"map": {"#ff0000": "#0055ff"}}`. `recolor.reduce` يجمع الألوان المتقاربة إن كثرت |
| **حذف جزء** | حدده بمعرّفه من `inspect_document`، والحذف بالأمر الذي يعيده `command_list {"filter": "delete"}` أو `"clear"` |
| **إضافة جزء** | `draw_shape` (مستطيل، بيضاوي، مضلع، نجمة) أو `draw_path` (`points` أو `d`)، بلونه واسمه في النداء نفسه |
| **دمج رسمين** | `file.place` لرسم ثانٍ من `candidates/`، ثم موضعه وحجمه بأوامر `command_list {"filter": "transform"}` |
| **فصل الأجزاء للتحريك** | `object.group` للأشكال التي تتحرك معًا، ثم `object.setProps {"id": ..., "name": "part-<الاسم>"}`؛ ومحور كل جزء دائرة صغيرة داخله اسمها `pivot-<الاسم>` عند مفصله (§5) |

- إن فاز في لوحة الأنماط (المرحلة 05) نمط يخالف ألوان رسم، يعود ذلك الرسم إلى هنا بإصدار جديد.

## 4. الرسم من الصفر

لوح جديد بمقاس الحاجة، والرسم جزءًا بعد جزء (دفعة لكل جزء، §2.1)، و`render_preview` بعد كل جزء. كل نقطة ولون تكتبه بيدك؛ لا كود يحسب
المسارات (`WORKFLOW.md` §3.2).

## 5. التصدير والفحص والمنافسة

1. `save_file {"path": "<video>/vectors/N03/edit/N03.vectorcraft"}`.
2. `export {"path": "<video>/vectors/N03/edit/N03.svg", "format": "svg", "options": {"styling": "presentation", "outlineText": true, "objectIds": "layerNames", "decimals": 2, "units": "px"}}`:
   كل مجموعة تصير `<g>` معرّفها اسمها، والألوان سمات على الأشكال، ولا نص داخل الرسم. `objectIds: "minimal"` يحذف الأسماء فتضيع الأجزاء.
3. **رسم بأجزاء تتحرك**: `python3 tools/vector_rig_check.py <video>/vectors/N03/edit/N03.svg --id N03 --size <أكبر عرض> --min-size <أصغر عرض> --angle 15 --out <video>/vectors/N03/rig --sheet --split`.
   - اتفاقية الأسماء: `part-<name>` مجموعة تتحرك قطعة واحدة، والجزء داخل جزء ابنه ويتحرك معه؛ و`pivot-<name>` دائرة صغيرة داخل الجزء،
     مركزها نقطة دورانه. الأسماء حروف لاتينية صغيرة وأرقام وشرطات.
   - المحور عند المفصل. الأداة تفشل محورين في موضع واحد، ومحورًا خارج جزئه، ومحور ابن خارج أبيه.
   - وتفشل: نصًا داخل الرسم، وصورة نقطية، و`<style>`، ورابطًا خارجيًا، ومرشحًا (توهج، ظل)، ومعرّفات مكررة، وجزءًا بلا محور.
   - `rig-sheet.png` يُري كل جزء مائلًا ±15° حول مفصله، و`anicraft/` فيه ملف لكل جزء لـ`skills/anicraft-parts/SKILL.md`.
4. **المنافسة**: `python3 tools/vectors.py add --dir <video>/vectors/N03 --file <video>/vectors/N03/edit/N03.svg --how edited --from 4 --note "<ما عُدّل بجملة>"`
   (`--how drawn` للرسم من الصفر)، ثم `preview` و`pick` (`skills/vector-sourcing/SKILL.md` §4–§6).

## 7. ما لا تفعله

- لا تعدّل ملف SVG بيدك أو بكود: كل تعديل أمر في VectorCraft، وSVG يُصدَّر منه ولا يُحرَّر بعده.
- لا ترسم بـPillow أو صورة مولّدة بدل VectorCraft (`WORKFLOW.md` §3.1).
- إن لم ينجح MCP: توقف، واكتب الأمر ورسالة الخطأ، ولا تستعمل `vectorcraft-cli run` أو أداة أخرى بديلًا.
