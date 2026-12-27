---
name: vectorcraft-drawing
description: Draw the reel's images in VectorCraft, each place and everything that stands apart on a sheet - whole from its flat shapes, numbered, with what moves by itself in it gathered into a named part, joined shapes separated and what is behind them completed - and built by one command from a script, with a look beside the image after each pass. Holds the command recipes proven on VectorCraft 0.26.0 and what reaches AniCraft. Stage 03 of WORKFLOW.md, and whenever a drawing is changed later.
---

# الرسم في VectorCraft

## 1. من الصورة إلى رسمها

المحيطات تأخذها الأداة من الصورة، والفتح يكتب بها سكربت كل رسم: سطر للمكان `bg`، أو لكل شيء في صورته باسمه، يأخذ أشكاله كلها. فالباقي ما يتحرك وحده داخل شيء، ثم ما خرج أضعف من صورته.

وصورة فيها ما يتحرك وحده يرقّم الفتح أشكالها بجانبها، ومواضعها المزدحمة مكبّرة. وحيث وُجد الجزء باسمه يأتي ملوّنًا وسطره مكتوبًا: يُصحَّح ما أخطأ فيه، ويُكتب `pivot` إن كان فارغًا، وسطر ما لم يوجد.
ولصورة أخرى، أو موضع منها:

```bash
python3 tools/images.py shapes <video> N03
python3 tools/images.py shapes <video> N03 --at 320,900,400,500     # يسار، أعلى، عرض، ارتفاع
```

لكل شيء وكل جزء فيه سطر، من الخلف إلى الأمام:

```json
{"part": "outer", "shapes": "rest"}
{"part": "outer.inner", "shapes": "M560 520 L700 540 L690 790 L540 780 Z", "pivot": [600, 760], "inside": {"6": "M… Z"}, "behind": {"6": "M… Z"}}
```

- **الاسم** ما في جدول «الصور»: الشيء باسمه، وما يتحرك فيه بعد نقطة، فيتبعه حيث ذهب. وما يتحرك في المكان باسمه وحده.
- **`"shapes"`** محيط يُرسم حول الجزء على الصورة بنقاط قليلة، فيأخذ كل شكل أكثره داخله وليس في جزء أمامه؛ أو أرقام أشكاله `[6, 9]`؛ أو `"rest"`: كل ما في الشيء، أو في صورة المكان، ولم يأخذه سطر غيره.
  و`"but": [41]` مع المحيط و`rest` يستثني ما ليس منه؛ وما لا يأخذه سطر يذوب فيما حوله.
- **`pivot`** المفصل الذي يدور حوله الجزء، أو الشيء الذي يحمله غيره، وعنده يقع كل شكل يتبدل إليه مكان ما قبله.
- **`inside`** يفصل شيئين جمعهما لون واحد وبقيا برقم واحد، والأداة تفصلهما وحدها حيث يضيق ما بينهما: الجزء يأخذ من الشكل ما داخل هذا المحيط، والباقي لمن يذكره بلا `inside`. ويكفي أن يدق حيث يقطع اللون المشترك، فهناك يصير حافة الجزء.
- **`behind`** محيط الشكل حيث يختفي تحت ما أمامه، لما تكشفه الحركة. وبلا `behind` يمتد كل شكل تحت ما أمامه من نفسه، فلا فراغ، ويكفي ذلك حركة صغيرة.

## 2. ما يُصلح في الرسم

- **اللون**: `"fill": {"6": {"color": "#rrggbb"}}` في سطر الجزء، لون غير لون الصورة، أو تدرج كما في `paint.setFill`.
- **ما ليس شكلًا في الصورة يُرسم** بالأوامر أدناه على طبقة الجزء، واسمها في الخطوات بعده `"@outer"`: خط انقطع، أو ما نقص أو أخطأ فيه المولّد، وما يُفهم به الشيء ويضيع على هاتف.
- **موضع من الرسم يُكبَّر**، والصورة بجانبه تحت شبكة مرقّمة: `python3 tools/images.py grid <video> N03 --at 320,900,400,500`.

الإحداثيات بالبكسل من أعلى يسار اللوح، وy إلى أسفل. وأي أمر آخر ومعطياته: `python3 tools/commands.py vectorcraft <كلمة>`.

```json
{"command": "path.create", "params": {"d": "M100 900 C200 700 380 640 540 720 S860 860 980 700 L980 1300 L100 1300 Z", "onLayer": "@outer"}, "as": "shape"}
{"command": "paint.setFill", "params": {"color": "#rrggbb"}}
```

الشكل يخرج محددًا، فما بعده من ألوان وخصائص له. ولون التعبئة تأخذه الأشكال بعده حتى يتغير.

| المطلوب | الخطوات، والشكل محدد |
|---|---|
| شكل | `path.create {d}`، و`shape.rectangle` و`shape.ellipse {x, y, width, height}`، و`shape.polygon {cx, cy, radius, sides}`، و`shape.star {cx, cy, radius1, radius2, points}`، وكلها تأخذ `onLayer` |
| خط | `paint.setStroke {"color"}` ثم `stroke.set {"weight": 6, "cap": "round", "join": "round"}`؛ ثم `paint.setStroke {"none": true, "defaultsOnly": true}` ليقف لما بعده |
| تدرج | `paint.setFill {"gradient": {"kind": "linear", "start": [x, y], "end": [x, y], "stops": [{"offset": 0, "color": "#rrggbb", "opacity": 100}, …]}}`؛ و`radial` من مركزه إلى حافته |
| اسم وشفافية | `object.setProps {"name", "opacity": 60}` |
| قص شكل بمحيط آخر | القاص أعلى ما يُحدد ويفقد لونه، فيُرسم المحيط ثانية فوق `light` باسم `mask`، ثم `object.clippingMask.make {"ids": ["@light", "@mask"]}` |

مزج، أو ظل، أو توهج، أو تمويه، أو قناع شفافية، أو تدرج على خط، لا يصل إلى AniCraft كما رُسم فيوقف الأمر رسمه: مكانه شكل ممتلئ بلون أو تدرج، أو `blend` و`filters` للجزء في سكربت المشهد. والشفافية لكل شكل وحده، لا لمجموعة تتداخل أشكالها.
