---
name: anicraft-parts
description: Move parts inside one drawing in an AniCraft reel scene (a scale's beam tilts, a hand waves, a page turns, a door opens). Takes the per-part SVGs that tools/vector_rig_check.py --split wrote, builds one layer and symbol per part inside the scene's own AniCraft document, sets each pivot at its joint, parents the parts at frame 0, then animates and reviews with motion rules drawn from the principles of animation. Stages 05 and 06 of WORKFLOW.md, called from skills/anicraft-reels/SKILL.md §5.
---

# تحريك أجزاء الرسم في AniCraft (المرحلتان 06 و07)

حين يقول وصف المشهد إن جزءًا من رسم يتحرك (ذراع الميزان تميل، يد تلوّح، صفحة تنقلب، باب يُفتح)، يُبنى الرسم في مستند المشهد نفسه
طبقةً لكل جزء، ويدور كل جزء حول مفصله ويتبع أباه.

**الحالة**: الأوامر هنا **موثّقة** في وثائق AniCraft (§9)، والفصل بالأداة **جُرِّب** (`vector_rig_check.py --split` على رسم بأربعة أجزاء).
**لم يُبنَ رسم بأجزاء في AniCraft بعد في Reels**: أول مشهد يعاير الخطوات (§8)، وما خالفها يُكتب في ملف الحالة، قسم «ما خالف المهارات».

## 0. اقرأ قبل البدء (إلزامي)

- `skills/anicraft-reels/SKILL.md` §1–§4 (الخادم، والمستند، والمفاتيح والتخفيف، والجولات).
- `skills/vectorcraft-editing/SKILL.md` §3 و§5 (كيف تُسمّى الأجزاء ومحاورها وكيف تُفصل).
- `<video>/vectors/N03/rig/anicraft/split.json` و`rig-sheet.png` للرسم.

## 1. الفصل إلزامي

استيراد الرسم كاملًا في AniCraft يسطّح مجموعاته (تجربة رافت، 2026-12-17)، فلا تُحدَّد الأجزاء بعده. لذلك لا يُحرَّك جزء إلا من ملفات
الفصل:

- الرسم المختار فيه مجموعات `part-<name>` ودوائر `pivot-<name>` (يُعدّ في VectorCraft إن لم تكن فيه).
- `vector_rig_check.py ... --split` نجح، وفي `rig/anicraft/` ملف SVG لكل جزء (كل ملف بمقاس لوح الرسم كله، فيه جزؤه وحده بلا دوائر
  المحاور)، و`split.json`: الطبقات من الأسفل إلى الأعلى، ولكل جزء أبوه و`pivot_px` (المحور بالبكسل على لوح الرسم بالمقاس `--size`)
  و`own_bbox_px` و`own_center_px`.

إن لم يتجزأ الرسم: عُد إلى VectorCraft وافصله، لا تقصّه في AniCraft ولا بأداة أخرى.

## 2. البناء داخل مستند المشهد

كل أمر يكتبه النموذج بعد النظر في آخر لقطة. خطوة لكل `anicraft_run_script`، فيسمّي الخطأ خطوته. الأجزاء تُبنى في `scene.anicraft` نفسه،
لا في مستند منفصل.

1. **الموضع والحجم أولًا**: قرر من التكوين مركز الرسم على الإطار (X، Y) ومقياسه s. لوح الرسم W×H من `split.json` (`stage`). مركز كل
   ملف جزء هو مركز الرسم، لأن كل ملف بمقاس اللوح كله.
2. **طبقة ورمز لكل جزء**، بترتيب `layers_bottom_to_top`:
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

- **الربط بين الطبقات** (parenting): الأصل لكل رسم في Reels (ميزان، باب، يد، صفحة، آلة). الابن يتبع موضع أبيه ودورانه ومقياسه (لا لونه
  ولا شفافيته)، ومفاتيحه في فضاء أبيه، والسلسلة حتى 64 طبقة. **الربط بعد المفاتيح يثبّت الجزء في وضعية عشوائية**، لذلك الإطار 0.
- **الهيكل العظمي** (armature، `bone.add`، `bone.set_limits`، `bone.pose`، `bone.solve`): لشخصية تمشي أو ذراع تصل إلى هدف فقط.
  **لم يُجرَّب** عبر MCP على رموز من ملفات الفصل. إن احتجته، جرّبه على `file.new_sample {"which": "arm"}` أولًا في مستند مؤقت خارج المشهد،
  واكتب ما رأيت. طبقة الهيكل لا تتبع أبًا، لكنها تقود.
- جزء يقوده الهيكل لا يأخذ مفتاح دوران بيده.

## 4. قواعد كل حركة

القيم يقررها المنفذ من معنى المشهد ويعايرها بالنظر (`rules/DESIGN.md` §4)؛ هذه قواعد الجودة لا وصفة.

| القاعدة | افعل | تحقق |
|---|---|---|
| **الربط في الإطار 0** | §2 خطوة 4 | `layer.parents {"frame": 0}` = `split.json` |
| **الدوران تحت الجذر** | الموضع والمقياس على الجزء الجذر وحده، والدوران لما تحته | لا مفاتيح `x` أو `y` أو `scale` على جزء غير الجذر، إلا التنفس |
| **التخفيف** | أذرع وإيماءات تبطئ في أولها وآخرها، باسم من `ease.list` يناسب الحركة | لا حركة خطية لجزء يتأرجح |
| **التمهيد والتجاوز والاستقرار** | حركة قبل الحركة في الاتجاه المعاكس قليلًا، ثم تجاوز الهدف قليلًا، ثم استقرار | الإطارات المفتاحية في `renders/` تُظهر الثلاثة لحركة مهمة |
| **التداخل** | الابن يتأخر عن أبيه 2–4 إطارات (كفة الميزان بعد ذراعه) | قمة دوران الابن بعد قمة أبيه |
| **لا توأمين** | جزآن متناظران لا يتحركان معًا تمامًا: فرق إطار أو اثنين أو مدى مختلف | لا منحنيان متطابقان إطارًا بإطار |
| **السكون المتحرك** | رسم يمثل شخصًا لا يتجمد: تنفس أو ميل رأس خفيف بدورة | لا أكثر من 8 إطارات متطابقة له إلا سكونًا مقصودًا مكتوبًا |
| **الحلقة تُغلق** | حركة متكررة: آخر إطار يصل إلى الأول بالسرعة نفسها | لا قفزة عند التكرار |
| **المفصل بلا فجوة** | الدوران في حدود ما يغطيه تداخل الجزأين | لا شفافية عند المفصل في أي إطار |

التمدد والانضغاط للأشياء (كرة، شيء يسقط)، لا لأطراف شخص صلبة.

## 5. المراجعة

مع جولات `skills/anicraft-reels/SKILL.md` §4، ولكل رسم بأجزاء:

- **الوضعيات**: `anicraft_render` لكل وضعية مفتاحية، بجانب بعضها. هل تُقرأ الإيماءة من الشكل وحده؟
- **المسار**: لقطات حركة واحدة متتالية: هل مسار اليد أو الكفة قوس ناعم بلا قفزات؟
- **المفاصل**: كبّر لقطة أقصى دوران عند كل مفصل: فجوة أو جزء يظهر من تحت آخر؟
- **الحلقة**: الإطار الأخير والأول متجاوران.
- **التجمد**: `media_check.py seq` يكشف الإطارات المتطابقة.

## 6. الإصلاح

- **فجوة عند مفصل**: تُصلح في VectorCraft (تداخل دائري أوسع حول المحور)، ثم التصدير والفصل من جديد. لا تُرقَّع في AniCraft.
- **جزء يدور حول نقطة خاطئة**: المحور في VectorCraft (`pivot-<name>`) أو `modify.transformation_point` هنا، وأيهما الخطأ يُكتب.
- **حركة آلية أو جامدة**: أخّر الأبناء، واكسر التناظر، وأضف سكونًا متحركًا.
- **قفزة عند التكرار**: طابق الطرفين والتخفيف عند الوصل.
- **فشل AniCraft على الرسم**: توقف واكتب الأمر والخطأ في سجل المشهد؛ الرسم يتحرك كاملًا بدل أجزائه إن قبل وصف المشهد ذلك، ولا أداة أخرى.

## 7. ما لا تفعله

- لا تستورد الرسم كاملًا ثم تحاول فصل أجزائه في AniCraft (§1).
- لا تربط الطبقات بعد وضع مفاتيح.
- لا تولّد المفاتيح أو الزوايا بكود (`WORKFLOW.md` §3.2).
- لا تحرّك جزءًا لا يقول تحريكه شيئًا من معنى المشهد.

## 8. لم يُجرَّب بعد

- استيراد ملفات الفصل إلى المكتبة ووضعها: حدود الرمز (لوح كامل أم أشكال الجزء).
- `modify.transformation_point` و`layer.set_parent` و`layer.parents` عبر MCP على هذه الرموز.
- الهيكل العظمي كله (`bone.*`)، والنوابض (`bone.set_spring`)، والتشويه بالدبابيس (`warp.*`).
- قبل الاعتماد على أي منها: قل إنه لم يُجرَّب، وجرّبه على جزأين، واكتب ما حدث.

## 9. المصادر

- أوامر AniCraft: https://github.com/storytold/anicraft/blob/main/docs/guide/reference/commands.md
- الحركة الوسيطة والتخفيف: https://github.com/storytold/anicraft/blob/main/docs/guide/tweens.md
- الأقنعة والكاميرا والعظام: https://github.com/storytold/anicraft/blob/main/docs/guide/masks-guides-camera-bones.md
- ربط الطبقات: https://github.com/storytold/anicraft/blob/main/docs/adr/0113-layer-parenting.md
- العظام والحركة العكسية: https://github.com/storytold/anicraft/blob/main/docs/adr/0043-bones-and-inverse-kinematics.md
- مبادئ التحريك الاثنا عشر: https://en.wikipedia.org/wiki/Twelve_basic_principles_of_animation
- التحريك بالقطع (cutout) في Godot: https://github.com/godotengine/godot-docs/blob/stable/tutorials/animation/cutout_animation.rst
