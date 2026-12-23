---
name: anicraft-parts
description: Move parts inside one drawing in an AniCraft reel scene (a scale's beam tilts, a hand waves, a page turns, a door opens). Takes the per-part SVGs that tools/vector_rig_check.py wrote, builds one layer and symbol per part inside the scene's own AniCraft document, sets each pivot at its joint, parents the parts at frame 0, then animates. Stages 06 and 07 of WORKFLOW.md, called from skills/anicraft-reels/SKILL.md §4.
---

# تحريك أجزاء الرسم في AniCraft (المرحلتان 06 و07)

حين يتحرك جزء من رسم، يُبنى الرسم في مستند المشهد (`scene.anicraft`) طبقةً لكل جزء، ويدور كل جزء حول مفصله ويتبع أباه.

## 0. اقرأ قبل البدء (إلزامي)

- `skills/anicraft-reels/SKILL.md` §1–§3، و`skills/vectorcraft-editing/SKILL.md` §5.
- `<video>/vectors/N03/rig/anicraft/split.json` و`rig-sheet.png` للرسم.

## 1. الفصل إلزامي

استيراد الرسم كاملًا في AniCraft يسطّح مجموعاته (تجربة رافت، 2026-12-17)، فلا يُحرَّك جزء إلا من ملفات الفصل في `rig/anicraft/`، التي يكتبها
`vector_rig_check.py` حين ينجح: ملف SVG لكل جزء على لوح الرسم كله، و`static.svg` لما ليس في جزء، و`split.json`: مقاس اللوح (`artboard`)،
والطبقات من الأسفل إلى الأعلى، ولكل جزء أبوه ومحوره (`pivot`) بإحداثيات اللوح.

إن لم يتجزأ الرسم، أو ظهرت فجوة عند مفصل: عُد إلى VectorCraft ثم افصله من جديد، لا تقصّه في AniCraft ولا بأداة أخرى.

## 2. البناء داخل مستند المشهد

مركز الرسم على الإطار (X، Y) ومقياسه s، ولوحه W×H من `artboard`. رسم المشهد بلوح الإطار: X = 540، وY = 960، وs = 1.

1. **طبقة ورمز لكل جزء**، بترتيب `layers_bottom_to_top`، وتحتها طبقة `static.svg` إن وُجد:
   - `layer.new {"name": "N03-<part>"}`
   - `file.import_to_library {"path": "<video>/vectors/N03/rig/anicraft/<part>.svg", "name": "N03-<part>"}` يصنع رمزًا مركزه مركز اللوح.
   - `library.place {"symbol": <id من library.items>, "x": X, "y": Y}` لكل الأجزاء بالموضع نفسه، ثم `element.set_transform {"sx": s, "sy": s}` إن لم يكن 1.
2. **المحور**، بعد الحجم: على كل جزء `modify.transformation_point` عند `pivot` في رسم المشهد، وإلا `X + (pivot.x - W/2)·s` و`Y + (pivot.y - H/2)·s`. تحقق: دوّر كل
   جزء ±15° (`element.set_transform {"rotation": 15}`)، و`anicraft_render`، وقارن بـ`rig-sheet.png`، ثم أعد الدوران إلى 0.
3. **الربط**: `layer.set_parent {"parent": <طبقة الأب>, "layer": <طبقة الابن>}` لكل جزء له أب في `split.json`، **في الإطار 0 قبل أي
   مفتاح**، لأن الربط بعد المفاتيح يثبّت الجزء في وضعية عشوائية. تحقق: `layer.parents {"frame": 0}` يطابق `split.json`،
   و`anicraft_render` للإطار 0 يطابق الرسم.
4. **احفظ**: `file.save {"path": "<video>/scenes/S03/scene.anicraft", "confirm": true}`.

## 3. الربط أم الهيكل العظمي

- **الربط بين الطبقات**: الابن يتبع موضع أبيه ودورانه ومقياسه (لا لونه ولا شفافيته)، ومفاتيحه في فضاء أبيه، والسلسلة حتى 64 طبقة.
- **الهيكل العظمي** (`bone.add`، `bone.set_limits`، `bone.pose`، `bone.solve`): لشخصية تمشي أو ذراع تصل إلى هدف فقط، ويُجرَّب على
  `file.new_sample {"which": "arm"}` أولًا في مستند مؤقت خارج المشهد. طبقته لا تتبع أبًا، وجزء يقوده لا يأخذ مفتاح دوران بيده.
