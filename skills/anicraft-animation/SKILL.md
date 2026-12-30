---
name: anicraft-animation
description: Animate the composed scenes in AniCraft. Stages 04 and 05, and whenever a scene's motion is changed.
---

# تحريك المشاهد في AniCraft

سكربت كل مشهد كما رُكّب في المرحلة 02 تُضاف إليه الحركة كلها من بطاقته: ما يحدث لموضوع المشهد مع كل سطر، وبأي مفاصله وأجزائه، ثم ما حوله، والكاميرا بين أبعاد المشهد، وكل فعل سطر واحد بما يتحرك فيه معًا وحالاته المتتابعة. ويُعدَّل فيه كل ما تحتاجه، ثم `python3 tools/scene.py build <video> S03 S04`.

- ما لا يتحرك كما ينبغي عند مفصل أو محور يُعدَّل رسمه (`skills/vectorcraft-drawing/SKILL.md` §2)، لا هنا ولا بحركة أصغر، ولا يُترك ساكنًا. و`alpha` على جزء لا يشمل ما يتبعه.
- لون الشيء في `add`: `"filters": [{"type": "adjust_color", "brightness": 0, "contrast": 0, "saturation": 0, "hue": 0}]`. وما يتغير منه في وسط المشهد أسطر `cmd`: `symbol.set_kind {"symbol": "@N03.<thing>#symbol", "kind": "movie_clip"}`، ثم عند كل وقت
  `timeline.goto {"frame": 0}`، و`layer.select {"layer": "@N03.<thing>", "select": true}`، و`element.set_filters {"filters": […]}`.
- مؤثر لون على الكاميرا يلوّن النص أيضًا. وما تصل إليه الكاميرا أو تتجاوزه بتقريب شديد لا يُرسم، والأقرب أولًا.
- `timeline.create_tween` عند إطار بلا مفتاح يغيّر القطعة التي قبله.
