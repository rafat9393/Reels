---
name: anicraft-animation
description: Animate the reel's scenes in AniCraft at 1080×1920 and 30 fps, each from the short script that composed it in stage 02, which gains here how everything on the stage moves; the opening of a stage gathers what scenes are built from, one command builds them, checks them and shows their moments, and another exports their frames and a preview with the voice. Holds what was proven by running AniCraft 0.3.0. Stages 04 and 05 of WORKFLOW.md, and whenever a scene's motion is changed later.
---

# تحريك المشاهد في AniCraft

سكربت كل مشهد كما رُكّب في المرحلة 02 تُضاف إليه الحركة كلها من بطاقته: ما يحدث لموضوع المشهد مع كل سطر، وبأي أجزائه، ثم ما حوله والكاميرا، وكل فعل سطر واحد بما يتحرك فيه معًا وحالاته المتتابعة. ويُعدَّل فيه كل ما تحتاجه، ثم `python3 tools/scene.py build <video> S03 S04`.

- فجوة عند مفصل تُصلح في سكربت الرسم، لا هنا ولا بحركة أصغر. و`alpha` على جزء لا يشمل ما يتبعه.
- المؤثر والمزج في `add`: `"filters": [{"type": "glow", "blur_x": 10, "blur_y": 10, "strength": 1, "quality": 3, "inner": false, "knockout": false, "color": {"r": 1, "g": 1, "b": 1, "a": 1}}]`،
  أو `{"type": "adjust_color", "brightness": 0, "contrast": 0, "saturation": 0, "hue": 0}`. وما يتغير منهما في وسط المشهد أسطر `cmd`: `symbol.set_kind {"symbol": "@N03.<thing>#symbol", "kind": "movie_clip"}`، ثم عند كل وقت
  `timeline.goto {"frame": 0}`، و`layer.select {"layer": "@N03.<thing>", "select": true}`، و`element.set_filters {"filters": […]}`.
- شفافية جزء تتداخل أشكاله: `layer.set_opacity`، ولا مفاتيح لها.
- مؤثر لون على الكاميرا يلوّن النص أيضًا. وما تصل إليه الكاميرا أو تتجاوزه بتقريب شديد لا يُرسم.
- `timeline.create_tween` عند إطار بلا مفتاح يغيّر القطعة التي قبله.
