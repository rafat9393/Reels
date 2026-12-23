---
name: anicraft-parts
description: Move parts inside one drawing in an AniCraft reel scene (a scale's beam tilts, a hand waves, a page turns, a door opens). Takes the per-part SVGs that tools/vector_rig_check.py --split wrote, builds one layer and symbol per part inside the scene's own AniCraft document, sets each pivot at its joint, parents the parts at frame 0, then animates. Stages 06 and 07 of WORKFLOW.md, called from skills/anicraft-reels/SKILL.md §5.
---

# تحريك أجزاء الرسم في AniCraft (المرحلتان 06 و07)

حين يتحرك جزء من رسم، يُبنى الرسم في مستند المشهد طبقةً لكل جزء، ويدور كل جزء حول مفصله ويتبع أباه.

الأوامر من وثائق AniCraft، والفصل بالأداة جُرِّب (`vector_rig_check.py --split` على رسم بأربعة أجزاء). لم يُبنَ رسم بأجزاء في AniCraft بعد:
ما لم يُجرَّب في §8، وما خالف الخطوات يُكتب في ملف الحالة، قسم «ما خالف المهارات».

## 0. اقرأ قبل البدء (إلزامي)

- `skills/anicraft-reels/SKILL.md` §1–§4.
- `skills/vectorcraft-editing/SKILL.md` §3 و§5.
- `<video>/vectors/N03/rig/anicraft/split.json` و`rig-sheet.png` للرسم.

## 1. الفصل إلزامي

استيراد الرسم كاملًا في AniCraft يسطّح مجموعاته (تجربة رافت، 2026-12-17)، فلا تُحدَّد الأجزاء بعده. لذلك لا يُحرَّك جزء إلا من ملفات
الفصل:

- الرسم المختار فيه مجموعات `part-<name>` ودوائر `pivot-<name>` (يُعدّ في VectorCraft إن لم تكن فيه).
- `vector_rig_check.py ... --split` نجح، وفي `rig/anicraft/` ملف SVG لكل جزء (كل ملف بمقاس لوح الرسم كله، فيه جزؤه وحده بلا دوائر
  المحاور)، و`split.json`: الطبقات من الأسفل إلى الأعلى، ولكل جزء أبوه و`pivot_px` (المحور بالبكسل على لوح الرسم بالمقاس `--size`)
  و`own_bbox_px` و`own_center_px`. وما ليس في جزء يُكتب في `static.svg` (`static` في `split.json`).

إن لم يتجزأ الرسم: عُد إلى VectorCraft وافصله، لا تقصّه في AniCraft ولا بأداة أخرى.

## 2. البناء داخل مستند المشهد

الأجزاء تُبنى في `scene.anicraft` نفسه.

1. **الموضع والحجم**: مركز الرسم على الإطار (X، Y) ومقياسه s. لوح الرسم W×H من `split.json` (`stage`). مركز كل
   ملف جزء هو مركز الرسم، لأن كل ملف بمقاس اللوح كله.
2. **طبقة ورمز لكل جزء**، بترتيب `layers_bottom_to_top`، وتحتها طبقة `static.svg` إن وُجد (ما يُرسم فوق جزء يتحرك يكون جزءًا هو أيضًا):
   - `layer.new {"name": "N03-<part>"}`
   - `file.import_to_library {"path": "<video>/vectors/N03/rig/anicraft/<part>.svg", "name": "N03-<part>"}` يصنع رمزًا رسوميًا.
   - `library.place {"symbol": <id من library.items>, "x": X, "y": Y}`، ثم `element.set_transform {"sx": s, "sy": s}` إن لزم.
   - **غير موثّق**: هل حدود الرمز لوح SVG كله أم أشكال الجزء وحدها. بعد وضع أول جزأين: `anicraft_render` للإطار 0، وقارنه بـ`rig-sheet.png`.
     إن انزاح جزء، ضعه في `X - W·s/2 + own_center_px.x·s` و`Y - H·s/2 + own_center_px.y·s`. اكتب أيهما نجح في سجل المشهد.
   - بديل إن أساء الاستيراد إلى المكتبة: `file.import {"path": ..., "layer": ...}`، ثم تحديد محتوى الطبقة و
     `modify.convert_to_symbol {"name": "N03-<part>", "kind": "graphic"}`.
3. **المحور**: على كل جزء `modify.transformation_point` عند `X - W·s/2 + pivot_px.x·s` و`Y - H·s/2 + pivot_px.y·s`. تحقق: دوّر كل
   جزء ±15° (`element.set_transform {"rotation": 15}`)، و`anicraft_render`، وقارن بـ`rig-sheet.png`، ثم أعد الدوران إلى 0.
4. **الربط** (§3): `layer.set_parent {"parent": <طبقة الأب>, "layer": <طبقة الابن>}` لكل جزء له أب في `split.json`، **في الإطار 0 قبل
   أي مفتاح**. تحقق: `layer.parents {"frame": 0}` يطابق `split.json`، و`anicraft_render` للإطار 0 يطابق الرسم النظيف.
5. **احفظ**: `file.save {"path": "<video>/scenes/S03/scene.anicraft", "confirm": true}`.

## 3. الربط أم الهيكل العظمي

- **الربط بين الطبقات** (parenting): الابن يتبع موضع أبيه ودورانه ومقياسه (لا لونه
  ولا شفافيته)، ومفاتيحه في فضاء أبيه، والسلسلة حتى 64 طبقة. **الربط بعد المفاتيح يثبّت الجزء في وضعية عشوائية**، لذلك الإطار 0.
- **الهيكل العظمي** (armature، `bone.add`، `bone.set_limits`، `bone.pose`، `bone.solve`): لشخصية تمشي أو ذراع تصل إلى هدف فقط.
  **لم يُجرَّب** عبر MCP على رموز من ملفات الفصل. إن احتجته، جرّبه على `file.new_sample {"which": "arm"}` أولًا في مستند مؤقت خارج المشهد،
  واكتب ما رأيت. طبقة الهيكل لا تتبع أبًا، لكنها تقود.
- جزء يقوده الهيكل لا يأخذ مفتاح دوران بيده.

## 4. ما يخص AniCraft في الحركة

- الربط في الإطار 0 قبل أي مفتاح، والتحقق بـ`layer.parents {"frame": 0}`.
- فجوة عند مفصل تُصلح في VectorCraft (تداخل أوسع حول المحور) ثم الفصل من جديد، لا في AniCraft.
- إن فشل AniCraft على الرسم: توقف واكتب الأمر والخطأ في سجل المشهد؛ الرسم يتحرك كاملًا بدل أجزائه إن قبل وصف المشهد ذلك، ولا أداة أخرى.

## 8. لم يُجرَّب بعد

- حدود الرمز عند استيراد ملفات الفصل (لوح كامل أم أشكال الجزء).
- `modify.transformation_point` و`layer.set_parent` و`layer.parents` عبر MCP على هذه الرموز.
- الهيكل العظمي (`bone.*`)، والنوابض (`bone.set_spring`)، والتشويه بالدبابيس (`warp.*`).
