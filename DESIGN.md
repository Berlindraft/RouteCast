# RouteCast design

## Direction

An alpine operations dashboard with a deep-blue sky and frosted slate surfaces. Keep the map dominant while showing the recommendation and alternatives next to it on desktop. Use the landscape as decorative context and keep text and controls in HTML.

## Type and color

- Space Grotesk Variable for headings, numerals, and the wordmark.
- Manrope Variable for fields, paragraphs, and controls.
- Navy ink `#14243d`, slate secondary text `#405574`, frosted paper `#eef3fc`, and blue actions `#1666a8`.
- Route identity uses blue, teal, and violet. Weather uses green, gold, orange, red, and violet from Low through No Travel. Keep labels visible alongside colors.

## Layout and interaction

Place the trip form, map, and route comparison in three columns on desktop. Move comparison under the map at 1010px and below, with a direct jump from the forecast controls. Stack the form above the map at 680px and below.

Use the green comparison summary for the recommended route and give a reason based on the actual ranking. Route rows select the map focus and checkpoint table. Show High and Severe mileage in each row and use the same risk colors for the mileage bar and legend. The forecast chart shows the selected route's highest checkpoint risk at each displayed hour. Playback begins only on request, and route scores use individual checkpoint arrival times. Use visible keyboard focus, accessible control labels, and 44px primary controls.

## Alpine banner

The bundled `frontend/public/alpine-banner.webp` was generated with the built-in ImageGen tool.

> Create a photorealistic ultrawide 3:1 website-banner background for a weather-aware road-routing dashboard. Pure landscape photograph only. From a high altitude viewpoint, dramatic Rocky Mountain snow peaks on the RIGHT half of the frame, with the largest ridgeline at x=78% and mid-to-high in frame; wintry blue slate twilight, a hint of peach dawn reflected on the highest snow at right, textured indigo cloud layers and soft white valley fog across the right lower third. LEFT HALF is clear negative space, a deep navy overcast sky with restrained low contrast and a barely visible distant silhouette, composed expressly so a white headline will remain legible over it. Cinematic but realistic, no neon, no overlays, no lines, no grids, no icons, absolutely no letters, no text, no watermark, no UI. Keep visual detail in the upper right half with gentle blue-gray haze on lower edges for a smooth fade into the site.
