---
name: scene-design
description: From the approved script and Rafat's recorded voice, split the reel into scenes on the voice's own timing, find for each scene what its words are about, seen itself, and what happens to it, choose the reel's look from four, have every place and everything in it generated whole and apart, and compose the scenes from them with their text; written as scene cards, the reel's images and a script for each scene. Stage 02 of WORKFLOW.md, and whenever an approved scene or its image is changed.
---

# المشاهد وصورها

من صوت رافت إلى بطاقات المشاهد في `script/scenes-v<k>.md`، ثم صورها في `images/`، ثم سكربت كل مشهد الذي يركّبه منها. البطاقات من القالب بعناوينه وجداوله كما هي لأن الأدوات تقرؤها.

**الصعوبة بقدر ما يُرسم**: عدد الأشكال ودقة أصغر الخطوط، والمظهر الاحترافي يصنعه التكوين واللون والضوء لا كثرتها.
ففكرة يصعب رسمها، أو يقوم معناها على شفافية أو وهج، تحل محلها أخرى تقول المعنى نفسه بقوتها، لا أضعف منها. ومعروف بعينه يُبسَّط إلى ما يُعرف به، ولا يحل محله غيره.

## 1. الأفكار

فكرة كل مشهد في بطاقته (`rules/DESIGN.md`)، للريل كله معًا. والمشهد من نطق أول سطر فيه إلى نطق أول سطر في الذي يليه: إن ضاق على تحوله أو طال عليه تغيّر جمع أسطره أو تحوله، لا الصوت.

```bash
python3 tools/script_check.py <video> --scenes     # البطاقات كاملة، ومدة كل مشهد من الصوت
```

## 2. ما يُركَّب منه الريل

مع إصلاح الأفكار يُكتب في آخر ملف المشاهد، تحت العنوان `## 3. الصور`، جدول واحد لصور الريل كله، من تكوين المشاهد وتحولها، ويُفحص بـ`script_check.py <video> --scenes`. وتُطلب معه الأنماط الأربعة (§3).

```markdown
| الصورة | الشيء | كيف يُرى فيها | ما يتحرك وحده منه |
|---|---|---|---|
| N01 | | <المكان> | لا شيء |
| N02 | `<thing>` | <هيئته> | `<part>` ما هو، و`<part>` ما هو |
```

والصورة إما مكان وإما أشياء:

- **المكان** وحده في صورته، `N01`: يملأ الإطار، وليس فيه من سيقف فيه ولا ما سيتحرك. ويخدم كل مشهد يقع فيه، فلكل مشهد قربه منه وموضعه فيه.
- **الأشياء** معًا على صورة واحدة خلفيتها لون واحد، `N02`: كل من في المشاهد وكل ما ينتقل أو يدخل أو يخرج، كل منه كامل وبعيد عن غيره. ولكل شيء صف باسمه، واسمه في المشاهد `N02.<thing>`، بالإنجليزية وبحروف صغيرة وشرطات. وما يتكرر نسخ من صورة واحدة.
- **الإنسان أو الكائن جسد واحد يتحرك بأجزائه**: ما يفعله في «التحول» يفعله رأسه ويداه وما يمسكه، وهو باقٍ أمامنا. فتُسمّى أجزاؤه هذه في «ما يتحرك وحده منه»، وتُرى في صورته بارزة عن بقيته.
- **ما يتبدل شكله** صف لكل شكل، شيئًا كان أو وجه إنسان. والوجه يحمله الجسد ويتحرك معه، والجسد في صفه بلاه. ولا تُطلب للشخص وقفة كاملة ثانية إلا لما لا تصل إليه أجزاء الأولى، ولها أجزاؤها هي أيضًا.
- **كل ما لشخص واحد على صورة واحدة**، فيبقى هو نفسه. وما بقي من أشياء الريل، ولو كانت لمشاهد مختلفة، يجتمع بقدر ما تتسع له الصورة، وما يكبر في مشهده يكبر فيها: ما كُبّر فوق ضعف حجمه خشنت حدوده.
- **«كيف يُرى فيها»** ما يجعله من مشهده: هيئته، ومن أي ارتفاع يُرى، وإلى أين يتجه، ومن أين ضوؤه، كما في المكان الذي سيقف فيه.
- **«ما يتحرك وحده منه»** جواب في كل صف: اسم كل ما يدور أو يتحرك داخل الشيء أو المكان وهو باقٍ فيه، بالإنجليزية، ما هو في الصورة لا حركته، وبه يُفصل في المرحلة 03؛ أو «لا شيء».

## 3. الصور

ملفاتها في `images/`، بصيغة png أو jpg أو webp. ووصف كل صورة هذا كاملًا، وفي مكان `<…>` أسطر نوعها:

```text
Scene: <…>

Flat vector explainer illustration, vertical 9:16.
Smooth stylized shapes with natural silhouettes and crisp edges, neither plain geometry nor intricate detail. No outlines. 2 to 3 flat tones per object.
<…>
Vivid, harmonious colors with strong contrast, chosen to suit the subject: <الألوان>.
No text, letters, numbers, icons or symbols. No texture, soft gradients, glow, blur or transparency.
```

**النمط**:

```text
Scene: <المشهد النموذج في أقوى لحظاته، بتكوينه في هذا النمط>

One clear focal subject, few supporting elements.
People have simple readable faces. Objects have no faces.
Moving parts clearly separated from each other and from the background.
A large calm area of one flat color for text, placed where the composition suits it.
Important elements away from the side edges and the bottom.
```

**المكان**:

```text
Scene: <المكان، ومن أين ننظر إليه>, empty: no people, and none of what will stand or move in it.

Few supporting elements, large simple areas.
```

**الأشياء**، بترتيب صفوفها في الجدول، فبه تعرف الأدوات أسماءها:

```text
Scene: <العدد> separate items, in rows from left to right: 1. <كيف يُرى الأول>, with <ما يتحرك وحده منه> clearly separated from the rest of it. 2. <كيف يُرى الثاني>.

Each item complete as described, well apart from the others and from the edges.
People have simple readable faces. Objects have no faces.
One flat plain <لون لا يوجد في شيء منها> background, with no shadow on it.
```

وما لا ينتظر من الصور صورة قبله يُطلب معًا:

1. **أربعة أنماط**، `look-1` إلى `look-4`: المشهد الذي يمثّل الريل أصدق تمثيل، ويُكتب «المشهد النموذج» في رأس الملف. تختلف فعلًا في ألوانها وتكوينها، لا في أسلوب الرسم. ويغلب ما يناسب المحتوى، ويتسع لمشاهد الريل كلها، ويبقى واضحًا على هاتف، ومنه تُكتب «الهوية» في رأس الملف، وتكوينه في بطاقة المشهد النموذج.
2. **صور الجدول**، `N01`، `N02`…: ألوانها ألوان «الهوية» بكلماتها نفسها في كل صورة، والصورة الفائزة تُعطى للمولّد مع كل وصف مرجعًا للأسلوب، ومعها لمن يعود في صورة ثانية أول صورة ظهر فيها. ومن كان في إحداهما يُضاف إلى الوصف: `Same character as the reference image.`

وكل معروف يحدده النص بعينه يُكتب اسمه، وطرازه أو زمنه كما في `source/summary.txt`، في «كيف يُرى فيها»، وتُعطى صورته الحقيقية مع كل وصف هو فيه، ومنها أوصاف الأنماط، ومعها سطر الشبه: `A recognizable likeness of <اسمه> as in reference image <ترتيبها بين المرفقات>, drawn in this same flat style.`
وسطر ما له وجه يحل محل جملة الوجوه: `People have simple readable faces.` للشخص، و`Objects have no faces.` لغيره كتمثال. وما لا صورة له يُعرف بما اشتهر به، والشخص بلباس عصره أيضًا.

وبعد كل دفعة توضع في مجلدها، الأنماط ثم الصور:

```bash
python3 tools/images.py sheet <video>
```

بلا مولّد صور عند المنفذ: يرسل لرافت وصف كل صورة كاملًا باسم ملفها، وما يُرفق به من الصور مرجعًا بترتيبها، وما ليس عنده منها باسمه، وملف الفيديو `<video-id>.zip`، وينتظرها منه. ومع أوصاف صور الجدول النمط المختار ولماذا، ليطلب غيره إن أراد قبل أن يولّدها.

## 4. المشاهد مركّبة

لكل مشهد سكربته `scenes/S<nn>/scene.jsonl`: المكان، ومن فيه وما فيه بمواضعه وأحجامه، وما يدخل ويخرج ويتبدل وينتقل ولحظته، ومكان كل سطر ولونه، وسطر `sound` لما يُسمع عند كل تحول مهم. تُكتب كلها معًا، وتأخذ في المرحلتين 04 و05 بقية حركتها.

```bash
python3 tools/board.py <video>
```

وحجم السطر من وزنه في الاسكربت (ومقاس حروفه بجانبه في الفتح)، فلا يُصغَّر ليقف: يُزاح من مكانه ما يزاحمه، أو يأخذ مكانًا آخر. وما نقص المشهد من شيء أو هيئة يُضاف صفه وتُطلب صورته.
