---
name: vectorcraft-drawing
description: Draw the reel's scenes in VectorCraft, each a full 1080×1920 frame made over its generated image, read from a numbered grid, and built by one command from a script of steps, from pose and large shapes to detail with a look beside the image after each pass, in named parts that move in AniCraft; and edit library icons the same way. Holds the command recipes proven on VectorCraft 0.26.0 and what reaches AniCraft. Stage 04 of WORKFLOW.md, and whenever a drawing is changed later.
---

# الرسم في VectorCraft

ما يُرسم في صورته المعتمدة `images/N03`، ولماذا في بطاقة مشهده. وهنا كيف يُرسم فوقها. سطر لكل خطوة في `vectors/N03/edit/N03.jsonl`، وأمر واحد يبني كل رسم من لوح فارغ:

```bash
python3 tools/vectors.py draw <video>
```

يبني كل سكربت أحدث من رسمه (أو ما يسميه `--need N03,N07`)، ويصوّره بجانب صورته، ويفصل أجزاءه، ويقارنه بما سيرسمه AniCraft. وما يفشل منها لا يوقف غيره، ورسالته بسطره ومعطيات أمره.
وأسطر السكربت التي ليست خطوات، وما يفشله الأمر، في `python3 tools/vectors.py --help`.

## 1. فوق الصورة

```bash
python3 tools/images.py grid <video> N03                                                  # الصورة تحت شبكة بإحداثيات اللوح
python3 tools/images.py grid <video> N03 --at 320,900,400,500 --at 600,300,300,300     # مواضع منها مكبّرة، وبجانبها ما رُسم لها
```

المواضع والأطوال والميول تُقرأ من الشبكة ولا تُقدَّر، والألوان من الصورة. للكتل يكفي الإطار كله، وكل محيط بعدها يُقرأ من موضعه مكبّرًا: منه وحده تخرج اليد والوجه والمنحنى
كما في الصورة. ولا يُنقل خطأ المولّد: ما زاد أو نقص أو التحم بغيره يُرسم صحيحًا، وما لا يُعرف على هاتف يُترك.

تمريرة، ثم بناء ونظرة، ثم التمريرة التالية:

1. **الوقفة والكتل**: ميل كل جزء من الجسم وطوله، وأين يلمس شيء شيئًا، والفراغات بينها. أشكال كبيرة بألوان قليلة حتى تقع محيطاتها على محيطات الصورة: وقفة تيبّست هنا لا يصلحها تفصيل.
2. **المحيط**: للمنحنى نقطة عند كل انعطاف، و`S` بعد `C` يكمله أملس؛ والزاوية حيث في الصورة زاوية وحدها.
3. **الضوء والظل** بمنطق الصورة في الرسم كله، أشكالًا مقصوصة بمحيط ما تقع عليه، لا مؤثرات. وحيث يغطي شيء شيئًا ظل يفصل بينهما.
4. **التفصيل** آخرًا، وأكثره عند البؤرة؛ ومعه الأيقونات. وما يُفهم به المشهد يُرسم أوضح مما في الصورة إن كان يضيع على هاتف.

**النظرة** إلى `look.png`، وفيه الصورة، ثم الرسم، ثم محيطات الرسم فوق الصورة، ثم الاثنان من بعيد؛ وبعده `drawing.png` و`rig/rig-sheet.png`:

- **أين الرسم أضعف من صورته؟** محيط خرج عن موضعه، أو وقفة تيبّست، أو منحنى تكسّر، أو يد صارت كتلة، أو شيئان التصقا، أو تعبير بهت. يُكتب ذلك في سجل الجولة، ويُكبَّر موضعه بـ`grid --at` قبل إصلاحه.
- من بعيد: هل تسبق العين إلى ما تسبق إليه في الصورة؟
- فجوة عند مفصل، أو حافة مكشوفة، أو خط قوي تحت مكان النص؟

يُصلح أولًا ما يضعف الفكرة، وتُعاد الجولة ما بقي في الرسم ضعف يُرى على هاتف وليس في الصورة.

## 2. الأجزاء التي تتحرك

- **كل ما يتحرك وحده طبقة** اسمها `part-<الاسم>` من أول السكربت، ومعها كل طبقة عمق تتحرك مع الكاميرا، وكل ما يدخل أو يخرج أو يتبدل. جزء داخل جزء يتبعه، وما يُرسم فوق
  جزء يتحرك جزء هو أيضًا، لأن ما ليس في جزء يُجمع خلفيةً واحدة تحت الكل.
- **المحور** دائرة صغيرة داخل الجزء اسمها `pivot-<الاسم>`، مركزها المفصل الذي يدور حوله. وجزء لا أب له ولا يدور حول مفصل لا يحتاجها.
- **ما تكشفه الحركة مرسوم**، ولو لم تُظهره الصورة: ما خلف الجزء كامل، والجزء مكتمل تحت ما يغطيه، والطبقات تتجاوز حواف اللوح بقدر حركتها. وما يصعب تخيّله خلف جزء كبير يُولَّد: الصورة نفسها
  بلا ذلك الجزء، `images/bare-N03`.
- **حالة ثانية للشيء** حاجة برقمها وصورتها، تُرسم على لوح بالمقاس نفسه وفي موضع الأولى.
- **رسم لعدة مشاهد**: سطر `scene` لكل مشهد يحمله، فتخرج صورته كما يُرى فيه، بلا الأجزاء التي لم تدخل بعد ومن موضع كاميرته. والمكان قد يمتد خارج اللوح فتصل إليه الكاميرا.

## 3. وصفات الأوامر

الإحداثيات بالبكسل من أعلى يسار اللوح، وy إلى أسفل. وأي أمر آخر ومعطياته: `python3 tools/commands.py vectorcraft <كلمة>`.

```json
{"command": "file.new", "params": {"width": 1080, "height": 1920}}
{"command": "paint.setStroke", "params": {"none": true, "defaultsOnly": true}}
{"command": "layer.new", "params": {"name": "back", "top": true}, "as": "back"}
{"command": "layer.new", "params": {"name": "part-outer", "top": true}, "as": "outer"}
{"command": "layer.newSublayer", "params": {"parent": "@outer", "name": "part-inner"}, "as": "inner"}
{"command": "path.create", "params": {"d": "M100 900 C200 700 380 640 540 720 S860 860 980 700 L980 1300 L100 1300 Z", "onLayer": "@outer"}, "as": "shape"}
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
| أيقونة في الرسم | `layer.setCurrent {"id": "@outer"}`، ثم `file.place {"path": "<video>/vectors/N05/chosen.svg", "rect": [x, y, width, height]}`، ثم `recolor.apply {"map": {"#000000": "#rrggbb"}}` |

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
