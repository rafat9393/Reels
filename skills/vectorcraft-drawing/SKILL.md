---
name: vectorcraft-drawing
description: Draw the reel's images in VectorCraft, each place and everything that stands apart on a sheet - whole from its flat shapes, numbered, with what moves by itself in it gathered into a named part, joined shapes separated and what is behind them completed - and built by one command from a script, with a look beside the image after each pass. Holds the command recipes proven on VectorCraft 0.26.0 and what reaches AniCraft. Stage 03 of WORKFLOW.md, and whenever a drawing is changed later.
---

# الرسم في VectorCraft

لكل صورة من صور الريل رسم، سكربته `vectors/N03/edit/N03.jsonl` سطر لكل خطوة، وأمر واحد يبني كل رسم من لوح فارغ: `python3 tools/vectors.py draw <video>`.

## 1. من الصورة إلى رسمها

المحيطات تأخذها الأداة من الصورة، والمنفذ يقرر ما يُصنع منها. والفتح يكتب سكربت كل رسم: سطر للمكان `bg`، أو لكل شيء في صورته باسمه، يأخذ أشكاله كلها. فالباقي ما يتحرك وحده داخل شيء، وما خرج أضعف من صورته.

ولما فيه ما يتحرك وحده يرقّم الفتح أشكال الصورة بجانبها، ومواضعها المزدحمة مكبّرة. وحيث وُجد الجزء باسمه يأتي ملوّنًا وسطره مكتوبًا: يُصحَّح ما أخطأ فيه، ويُكتب `pivot` إن كان فارغًا، ويُجمع بالأرقام ما لم يوجد.
ولصورة أخرى، أو موضع منها:

```bash
python3 tools/images.py shapes <video> N03
python3 tools/images.py shapes <video> N03 --at 320,900,400,500     # يسار، أعلى، عرض، ارتفاع
```

لكل شيء وكل جزء فيه سطر بعد السطرين الأولين (§2)، من الخلف إلى الأمام:

```json
{"part": "outer", "shapes": "rest"}
{"part": "outer.inner", "shapes": [6], "pivot": [600, 760], "inside": {"6": "M… Z"}, "behind": {"6": "M… Z"}, "fill": {"6": {"color": "#rrggbb"}}}
```

- **الاسم** ما في جدول «الصور»: الشيء باسمه، وما يتحرك فيه بعد نقطة، فيتبعه حيث ذهب. وما يتحرك في المكان باسمه وحده.
- **`"shapes": "rest"`** كل ما في الشيء، أو في صورة المكان، ولم يأخذه سطر غيره. و`"but": [41]` معه يستثني ما زاد في الصورة، فيذوب فيما حوله.
- **`pivot`** المفصل الذي يدور حوله الجزء.
- **`inside`** يفصل شيئين جمعهما لون واحد وبقيا برقم واحد، والأداة تفصلهما وحدها حيث يضيق ما بينهما: الجزء يأخذ من الشكل ما داخل هذا المحيط، والباقي لمن يذكره بلا `inside`. ويكفي أن يدق حيث يقطع اللون المشترك، فهناك يصير حافة الجزء.
- **`behind`** محيط الشكل حيث يختفي تحت ما أمامه، لما تكشفه الحركة. وبلا `behind` يمتد كل شكل تحت ما أمامه من نفسه، فلا فراغ، ويكفي ذلك حركة صغيرة.
- **`fill`** لون غير لون الصورة، أو تدرج، كما في `paint.setFill`.
- **ما ليس شكلًا في الصورة يُرسم** بأوامر §2 على طبقة الجزء، واسمها في الخطوات بعده `"@outer"`: خط انقطع، أو ما نقص أو أخطأ فيه المولّد، وما يُفهم به الشيء ويضيع على هاتف.

وموضع من الرسم يُكبَّر، والصورة بجانبه، بـ`python3 tools/images.py grid <video> N03 --at …`.

## 2. وصفات الأوامر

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
| تدرج | `paint.setFill {"gradient": {"kind": "linear", "start": [x, y], "end": [x, y], "stops": [{"offset": 0, "color": "#rrggbb", "opacity": 100}, …]}}`؛ و`radial` من مركزه إلى حافته |
| اسم وشفافية | `object.setProps {"name", "opacity": 60}` |
| قص شكل بمحيط آخر | القاص أعلى ما يُحدد ويفقد لونه، فيُرسم المحيط ثانية فوق `light` باسم `mask`، ثم `object.clippingMask.make {"ids": ["@light", "@mask"]}` |

مزج، أو ظل، أو توهج، أو تمويه، أو قناع شفافية، أو تدرج على خط، لا يصل إلى AniCraft كما رُسم فيوقف الأمر رسمه: مكانه شكل ممتلئ بلون أو تدرج، أو `blend` و`filters` للجزء في سكربت المشهد. والشفافية لكل شكل وحده، لا لمجموعة تتداخل أشكالها.
