# LoqSort visual identity

The app's icon is a custom folder and keyhole drawn as vector layers in Icon Composer. Indigo represents local control and the archive; it does not assert that the entire Finder archive is encrypted. The menu bar uses the same custom silhouette in a monochrome template image. System appearance determines its foreground color.

## Brand theme

`Sources/LoqSort/UI/BrandTheme.swift` is the single source of app accent colors. LoqSort defaults to its indigo accent; Settings > Appearance can instead follow the Mac accent. Light, dark and increased contrast are supported. Use `theme.tint` for native controls and primary fills, `theme.text` for accent-colored symbols and text, `theme.selection` for selected rows, and `theme.onTint` for text on custom accent fills. Do not recolor semantic green success, orange uncertainty or red error indicators. Keep backgrounds neutral and use system typography and materials.

Use native controls and the existing `Space` spacing scale; prefer a restrained accent on one primary action and selection state. All document previews retain their original visual content. New views must be inspected in light, dark and compact appearances with synthetic fixtures.

## App icon and menu bar

`Icon/AppIcon.icon` holds the editable native icon art. `Icon/MenuBarIcon.svg` is the editable monochrome menu-bar mark, rasterized into the app bundle at build time as a template. Do not change the silhouette independently of the primary icon or use SF Symbols as app icon artwork. The fallback Finder icon follows the same motif for command-line-only development environments.
