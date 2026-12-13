# Solar system artwork

The system renderer uses original materials generated for Age of the Stars.
The nebula and dust use the procedural field from the opening sequence.
The other maps use noise, craters, bands, cloud vortices and hand-plotted
coastlines. Ship sprites come from the existing fleet renderer.

Each planetary JPG is an equirectangular map. The renderer projects these
textures onto spheres and lights them from the left. Earth has a dedicated
map. Other Terran worlds use generated continents. The cloud mask rotates
independently. The lights mask is a stylized settlement pattern, visible
only on the night side of an inhabited planet. The lava mask adds fissures
to volcanic terrain. Keep the lights and lava masks the same size as the
Earth and volcanic maps respectively. The cloud and lights masks share the
same projection grid. With Living environments enabled, a second wind layer,
cloud shadows and rotating storms are computed at runtime. City lights use
the surveyed planet's terrain and population, independently of lava.

The stellar layers use a 2048 × 1024 plasma texture, a cropped corona and a
4 × 5 sheet of solar prominence samples. The star class controls the palette.
In the source corona, the center of the star is at (−58, 470) and its radius
is 310 pixels. The animation uses the display clock and respects the game's
Animated effects setting.

The optional system zoom uses `zoom-stars.jpg`. It contains five complete
stellar discs in the same order as the galaxy inspector portraits. Each
768-pixel square shows a star of radius 155 pixels, rendered from the
system plasma, corona and prominence layers. Planets and ships are drawn
from the current survey and the fleet visible to the player.
