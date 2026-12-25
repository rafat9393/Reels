---
name: vectorcraft-drawing
description: Draw the reel's scenes in VectorCraft, each a full 1080×1920 frame made from its generated image - its flat shapes, numbered, are gathered into named parts that move in AniCraft, joined ones separated and what is behind them completed - and built by one command from a script, with a look beside the image after each pass. Holds the command recipes proven on VectorCraft 0.26.0 and what reaches AniCraft. Stage 03 of WORKFLOW.md, and whenever a drawing is changed later.
---

# الرسم في VectorCraft

ما يُرسم في صورته المعتمدة `images/N03`، ولماذا في بطاقة مشهده. وهنا كيف يُصنع منها. سطر لكل خطوة في `vectors/N03/edit/N03.jsonl`، وأمر واحد يبني كل رسم من لوح فارغ:

```bash
python3 tools/vectors.py draw <video>
```

يبني كل سكربت أحدث من رسمه (أو ما يُسمّى بعده: `N03 N07`)، ويصوّره بجانب صورته، ويفصل أجزاءه، ويقارنه بما سيرسمه AniCraft. وما يفشل منها لا يوقف غيره، ورسالته بسطره ومعطيات أمره.
وأسطر السكربت التي ليست خطوات، وما يفشله الأمر، في `python3 tools/vectors.py --help`.

## 1. من الصورة إلى أجزاء

```bash
python3 tools/images.py shapes <video> N03 N04 N05                  # كل صورة وبجانبها أشكالها مرقمة، ومواضعها المزدحمة مكبّرة
python3 tools/images.py shapes <video> N03 --at 320,900,400,500     # موضع آخر منها مكبّرًا
```

المحيطات تأخذها الأداة من الصورة، والمنفذ يقرر ما يُصنع منها. لكل جزء سطر في السكربت بعد السطرين الأولين (§3)، من الخلف إلى الأمام:

```json
{"part": "outer", "shapes": [4, 9]}
{"part": "inner", "in": "outer", "shapes": [6], "pivot": [600, 760], "inside": {"6": "M… Z"}, "behind": {"6": "M… Z"}, "fill": {"6": {"color": "#rrggbb"}}}
```

- **`inside`** يفصل شيئين جمعهما لون واحد وبقيا برقم واحد، والأداة تفصلهما وحدها حيث يضيق ما بينهما: الجزء يأخذ من الشكل ما داخل هذا المحيط، والباقي للجزء الذي يذكره بلا `inside`. ويكفي أن يدق حيث يقطع اللون المشترك، فهناك يصير حافة الجزء.
- **`behind`** محيط الشكل حيث يختفي تحت ما أمامه، لما تكشفه الحركة. وبلا `behind` يمتد كل شكل تحت ما أمامه من نفسه، فلا فراغ، ويكفي ذلك حركة صغيرة. وما يصعب تخيّله خلف جزء كبير يُولَّد: الصورة نفسها
  بلا ذلك الجزء، `images/bare-N03`.
- **`fill`** لون غير لون الصورة، أو تدرج، كما في `paint.setFill`.
- شكل لا يُذكر في جزء يذوب فيما حوله: به يزول ما زاد في الصورة.
- **ما ليس شكلًا في الصورة يُرسم** بأوامر §3 على طبقة الجزء، واسمها في الخطوات بعده `"@outer"`: خط انقطع، أو ما نقص أو أخطأ فيه المولّد، وما يُفهم به المشهد ويضيع على هاتف. وصورة حقيقية لشخص أو مكان تُرسم كلها بها، فوق
  شبكتها (`images.py grid`)، بأسلوب «الهوية» وألوانها.

سكربتات الدفعة تُكتب معًا، ويبنيها أمر واحد. ثم تمر كل جولة على رسومها واحدًا بعد آخر: تُفتح صور الرسم، ثم في خطوة واحدة يُصلح ما وُجد فيه ويُبنى وتُفتح صور الذي بعده:

- **`look.png`**: الصورة، ثم الرسم، ثم ما خالف فيه الرسم صورته بالوردي، ثم الاثنان من بعيد، وتحتها أكبر ما خالفها مكبّرًا في الاثنين. أين الرسم أضعف من صورته؟ شيء ناقص، أو شيئان التصقا، أو خط شارد أو منقطع. يُكتب ذلك في سجل
  الجولة، وموضع آخر يُكبَّر بـ`python3 tools/images.py grid <video> N03 --at …`.
- **`parts.png`**: الرسم بلا كل جزء: هل بقي مكانه شيء منه؟ وهل يقف خلفه شيء مفهوم بقدر ما ستكشفه حركته؟ ثم الجزء مُدارًا حول محوره، أو بألوانه وبقية الرسم رمادية إن لم يكن له محور: هل فيه كل ما هو منه، ولا شيء من غيره؟ والوردي مكان لم
  يُرسم. والرسم الذي أُعيد بناؤه يسمّي ما تغير من صوره وحده، وصور أجزائه كلها في `rig/rig-sheet.png`.
- من بعيد: هل تسبق العين إلى ما تسبق إليه في الصورة؟ وهل من خط قوي تحت مكان النص؟

يُصلح أولًا ما يضعف الفكرة. والنظرة الأخيرة إلى `drawing.png` بحجمه الكامل.

## 2. الأجزاء التي تتحرك

- **كل ما يتحرك وحده جزء**، ومعه كل طبقة عمق تتحرك مع الكاميرا، وكل ما يدخل أو يخرج أو يتبدل، وما يُرسم فوق جزء يتحرك. جزء داخل جزء (`in`) يتبعه.
- **`pivot`** المفصل الذي يدور حوله الجزء. وجزء لا أب له ولا يدور حول مفصل لا يحتاجه.
- **حالة ثانية للشيء** رسم برقمه وصورته، على لوح بالمقاس نفسه وفي موضع الأولى.
- **رسم لعدة مشاهد**: سطر `scene` لكل مشهد يحمله، فتخرج صورته كما يُرى فيه، بلا الأجزاء التي لم تدخل بعد ومن موضع كاميرته. والمكان قد يمتد خارج اللوح فتصل إليه الكاميرا.

## 3. وصفات الأوامر

الإحداثيات بالبكسل من أعلى يسار اللوح، وy إلى أسفل. وأي أمر آخر ومعطياته: `python3 tools/commands.py vectorcraft <كلمة>`.

```json
{"command": "file.new", "params": {"width": 1080, "height": 1920}}
{"command": "paint.setStroke", "params": {"none": true, "defaultsOnly": true}}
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

`edit.duplicate` وأوامر `pathfinder` تجيب بقائمة، فيسمّيها `"as": ["a", "b"]`.

**ما لا يصل إلى AniCraft** كما رُسم، فيوقف الأمر رسمه، ويُري الفرق في `arrived.png`:

| لا يصل | مكانه |
|---|---|
| نمط المزج (Multiply وغيره)، والظل، والتوهج، والتمويه | أشكال وتدرجات؛ أو `blend` و`filters` للجزء في سكربت المشهد |
| تدرج على خط، ونقش، وقناع شفافية | شكل ممتلئ، بلون أو بتدرج تتلاشى وقفته الأخيرة |
| شفافية مجموعة تتداخل أشكالها | شفافية لكل شكل وحده |

## 4. تجربة قيمة

```bash
python3 tools/mcp_call.py start <video> vectorcraft N03
python3 tools/mcp_call.py call vectorcraft run_command '{"command": "object.move", "params": {"ids": [12], "dx": 40, "dy": 0}}'
python3 tools/mcp_call.py call vectorcraft render_preview '{}'
```

والمعرّفات من `inspect_document '{"depth": 1}'`. وما يثبت يُكتب في السكربت، والجلسة تُفتح من جديد بعد كل بناء.
