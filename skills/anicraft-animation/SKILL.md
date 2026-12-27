---
name: anicraft-animation
description: Animate the reel's scenes in AniCraft at 1080×1920 and 30 fps, each from a short script that says what is on the stage, when it enters and how it moves; the opening of a stage gathers what scenes are built from and begins their scripts from their cards, one command builds them, checks them and shows their moments, and another exports their frames and a preview with the voice. Holds what was proven by running AniCraft 0.3.0. Stages 04 and 05 of WORKFLOW.md, and whenever a scene's motion is changed later.
---

# تحريك المشاهد في AniCraft

الفتح يطبع لكل مشهد لم يُبنَ بطاقته، وهي خطته، وما يُبنى منه، وسكربته وقد بدأ منها. تُضاف الحركة والخروج كلها تحت ما بدأ به، ثم `python3 tools/scene.py build <video> S03 S04`.

- فجوة عند مفصل تُصلح في سكربت الرسم، لا هنا ولا بحركة أصغر. و`alpha` على جزء لا يشمل ما يتبعه.
- المؤثر والمزج في `add`: `"filters": [{"type": "glow", "blur_x": 10, "blur_y": 10, "strength": 1, "quality": 3, "inner": false, "knockout": false, "color": {"r": 1, "g": 1, "b": 1, "a": 1}}]`،
  أو `{"type": "adjust_color", "brightness": 0, "contrast": 0, "saturation": 0, "hue": 0}`. وما يتغير منهما في وسط المشهد أسطر `cmd`: `symbol.set_kind {"symbol": "@N03.outer#symbol", "kind": "movie_clip"}`، ثم عند كل وقت
  `timeline.goto {"frame": 0}`، و`layer.select {"layer": "@N03.outer", "select": true}`، و`element.set_filters {"filters": […]}`.
- شفافية جزء تتداخل أشكاله: `layer.set_opacity`، ولا مفاتيح لها.
- مؤثر لون على الكاميرا يلوّن النص أيضًا. وما تصل إليه الكاميرا أو تتجاوزه بتقريب شديد لا يُرسم.
- `timeline.create_tween` عند إطار بلا مفتاح يغيّر القطعة التي قبله.
