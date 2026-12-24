---
name: vectorcraft-drawing
description: Draw the reel's scenes in VectorCraft, each a full 1080×1920 frame built by one command from a script of steps, from large shapes to detail with a look after each pass, in named parts that move in AniCraft; and edit library icons the same way. Holds the command recipes proven on VectorCraft 0.26.0 and what reaches AniCraft. Stage 04 of WORKFLOW.md, and whenever a drawing is changed later.
---

# الرسم في VectorCraft

ما يُرسم ولماذا: بطاقة المشهد و`rules/DESIGN.md`. وهنا كيف يُرسم. سطر لكل خطوة في `vectors/N03/edit/N03.jsonl`، وأمر واحد يبني كل رسم من لوح فارغ:

```bash
python3 tools/vectors.py draw <video>
```

يبني كل سكربت أحدث من رسمه (أو ما يسميه `--need N03,N07`)، ويصوّره، ويفصل أجزاءه، ويقارنه بما سيرسمه AniCraft. وما يفشل منها لا يوقف غيره، ورسالته بسطره ومعطيات أمره.
وأسطر السكربت التي ليست خطوات، وما يفشله الأمر، في `python3 tools/vectors.py --help`.

## 1. من الكبير إلى الصغير

تمريرة، ثم بناء ونظرة، ثم التمريرة التالية:

1. **الكتل**: الإطار كله بأشكال كبيرة وألوان قليلة. في صورته الصغيرة من `look.png` تُعرف البؤرة والفكرة، وإلا يُصلح التكوين الآن. وما لا يُعرف فيها يُكبَّر أو يُدمج
   في غيره أو يُحذف. لا تفصيل قبل أن تنجح هذه النظرة.
2. **المحيط**: كل شيء مهم يُعرف لو مُلئ بلون واحد، وما يلتبس محيطه بما خلفه يُحرَّك أو يُدار حتى يظهر.
3. **الضوء والحجم والملمس** كما في الهوية، بمنطق واحد في الرسم كله. أشكال مقصوصة بمحيط ما تقع عليه، لا مؤثرات.
4. **التفصيل** آخرًا، وأكثره عند البؤرة؛ ومعه الأيقونات.

**النظرة** إلى `look.png` ثم `drawing.png` و`rig/rig-sheet.png`:

- **الرسم وحده أولًا**: يُكتب في سجل الجولة ما يُرى فيه، كل شيء بالاسم الذي يعطيه له من لم يقرأ الاسكربت. ثم تُفتح البطاقة، وما قُرئ غيرَه يُعاد رسمه أو تُغيَّر فكرته.
- بجانب بطاقته ورسوم المشاهد المجاورة: هل تُرى البؤرة أولًا، وهل هو من هوية الريل نفسها؟
- محيط يلتبس بما خلفه، أو فجوة عند مفصل، أو حافة مكشوفة، أو خط قوي تحت مكان النص؟

يُصلح أولًا ما يضعف الفكرة ولو أعاد التكوين، ثم الباقي.

## 2. الأجزاء التي تتحرك

- **كل ما يتحرك وحده طبقة** اسمها `part-<الاسم>` من أول السكربت، ومعها كل طبقة عمق تتحرك مع الكاميرا، وكل ما يدخل أو يخرج أو يتبدل. جزء داخل جزء يتبعه، وما يُرسم فوق
  جزء يتحرك جزء هو أيضًا، لأن ما ليس في جزء يُجمع خلفيةً واحدة تحت الكل.
- **المحور** دائرة صغيرة داخل الجزء اسمها `pivot-<الاسم>`، مركزها المفصل الذي يدور حوله. وجزء لا أب له ولا يدور حول مفصل لا يحتاجها.
- **ما تكشفه الحركة مرسوم**: ما خلف الجزء كامل، والجزء مكتمل تحت ما يغطيه، والطبقات تتجاوز حواف اللوح بقدر حركتها.
- **حالة ثانية للشيء** حاجة برقمها، تُرسم على لوح بالمقاس نفسه وفي موضع الأولى.
- **رسم لعدة مشاهد**: سطر `scene` لكل مشهد يحمله، فتخرج صورته كما يُرى فيه، بلا الأجزاء التي لم تدخل بعد ومن موضع كاميرته. والمكان قد يمتد خارج اللوح فتصل إليه الكاميرا.

## 3. وصفات الأوامر

الإحداثيات بالبكسل من أعلى يسار اللوح، وy إلى أسفل. وأي أمر آخر ومعطياته: `python3 tools/commands.py vectorcraft <كلمة>`.

```json
{"command": "file.new", "params": {"width": 1080, "height": 1920}}
{"command": "paint.setStroke", "params": {"none": true, "defaultsOnly": true}}
{"command": "layer.new", "params": {"name": "back", "top": true}, "as": "back"}
{"command": "layer.new", "params": {"name": "part-lid", "top": true}, "as": "lid"}
{"command": "layer.newSublayer", "params": {"parent": "@lid", "name": "part-knob"}, "as": "knob"}
{"command": "path.create", "params": {"d": "M100 900 C300 600 780 600 980 900 Z", "onLayer": "@lid"}, "as": "dome"}
{"command": "paint.setFill", "params": {"color": "#rrggbb"}}
```

- `"as"` يسمّي ما صنعته الخطوة، و`"@الاسم"` معرّفه بعدها. والشكل يخرج محددًا، فما بعده من ألوان وخصائص له.
- السطر الثاني يمنع خطًا أسود حول كل شكل. ولون التعبئة تأخذه الأشكال بعده حتى يتغير.

| المطلوب | الخطوات، والشكل محدد |
|---|---|
| شكل | `path.create {d}`، و`shape.rectangle` و`shape.ellipse {x, y, width, height}`، و`shape.polygon {cx, cy, radius, sides}`، و`shape.star {cx, cy, radius1, radius2, points}`، وكلها تأخذ `onLayer` |
| خط | `paint.setStroke {"color"}` ثم `stroke.set {"weight": 6, "cap": "round", "join": "round"}`؛ ثم سطر `defaultsOnly` نفسه ليقف لما بعده |
| خط بعرض متغير | `stroke.widthProfile.set {"ids": ["@line"], "points": [[0, 0.1, 0.1], [0.5, 1, 1], [1, 0.1, 0.1]]}` (الموضع من 0 إلى 1، ثم جانباه نسبةً إلى سُمكه) |
| تدرج | `paint.setFill {"gradient": {"kind": "linear", "start": [x, y], "end": [x, y], "stops": [{"offset": 0, "color": "#rrggbb", "opacity": 100}, …]}}`؛ و`radial` من مركزه إلى حافته |
| اسم وشفافية | `object.setProps {"name", "opacity": 60}` |
| قص شكل بمحيط آخر | القاص أعلى ما يُحدد ويفقد لونه، فيُرسم المحيط ثانية فوق `light` باسم `mask`، ثم `object.clippingMask.make {"ids": ["@light", "@mask"]}` |
| توحيد أو طرح | `object.pathfinder.unite {ids}`، و`object.pathfinder.minusFront {ids}` |
| تكرار | `object.group {ids}`، ثم `edit.duplicate {"ids", "dx", "dy"}`، ثم `object.transformEach {"scaleH": 80, "scaleV": 80, "rotate": 15}` |
| نقل | `object.move {"ids", "dx", "dy"}` |
| حافة خشنة | `effect.apply {"effect": "distort.roughen", "params": {"size": 8, "detail": 8}}` |
| أيقونة في الرسم | `layer.setCurrent {"id": "@lid"}`، ثم `file.place {"path": "<video>/vectors/N05/chosen.svg", "rect": [x, y, width, height]}`، ثم `recolor.apply {"map": {"#000000": "#rrggbb"}}` |

`edit.duplicate` وأوامر `pathfinder` تجيب بقائمة، فيسمّيها `"as": ["a", "b"]`.

**ما لا يصل إلى AniCraft** كما رُسم، فيوقف الأمر رسمه، ويُري الفرق في `arrived.png`:

| لا يصل | مكانه |
|---|---|
| نمط المزج (Multiply وغيره)، والظل، والتوهج، والتمويه | أشكال وتدرجات؛ أو `blend` و`filters` للجزء في سكربت المشهد |
| تدرج على خط، ونقش، وقناع شفافية | شكل ممتلئ، بلون أو بتدرج تتلاشى وقفته الأخيرة |
| شفافية مجموعة تتداخل أشكالها | شفافية لكل شكل وحده |

## 4. تعديل أيقونة

قبل الرسم الذي يحملها. أول سطر في سكربتها المرشح الذي يبدأ منه، ثم خطواته:

```json
{"from": 4, "note": "<ما يُعدَّل بجملة>"}
```

```bash
python3 tools/vectors.py inspect <video> N03 4      # أشكال المرشح بمعرّفاتها وألوانها
```

- اللون: `select.all` ثم `recolor.apply {"map": {"#ff0000": "#0055ff"}}`. والحذف: `edit.clear {"ids": [...]}`. والإضافة والتجميع كما في الرسم.
- أجزاؤها التي تتحرك: `object.group {ids}`، ثم `object.setProps {"name": "part-<الاسم>"}`.
- `draw` يضيفها مرشحًا في قائمة حاجتها، ثم `preview` و`pick` بجانب أصلها (`skills/icon-sourcing/SKILL.md` §2 و§3).

## 5. تجربة قيمة

```bash
python3 tools/mcp_call.py start <video> vectorcraft N03
python3 tools/mcp_call.py call vectorcraft run_command '{"command": "object.move", "params": {"ids": [12], "dx": 40, "dy": 0}}'
python3 tools/mcp_call.py call vectorcraft render_preview '{}'
```

والمعرّفات من `inspect_document '{"depth": 1}'`. وما يثبت يُكتب في السكربت، والجلسة تُفتح من جديد بعد كل بناء.
