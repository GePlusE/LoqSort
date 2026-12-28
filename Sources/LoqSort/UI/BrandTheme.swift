import AppKit
import SwiftUI

/// LoqSort's indigo accent is separate from semantic status colors.
struct BrandTheme {
    var useSystemAccent = false
    var dark = false
    var increasedContrast = false

    var tint: Color {
        if useSystemAccent { return .accentColor }
        return dark
            ? Color(red: 0.45, green: 0.31, blue: 0.70)
            : Color(red: 0.36, green: 0.25, blue: 0.64)
    }

    var text: Color {
        if useSystemAccent { return .accentColor }
        if dark {
            return increasedContrast
                ? Color(red: 0.88, green: 0.83, blue: 1.0)
                : Color(red: 0.76, green: 0.68, blue: 0.96)
        }
        return increasedContrast
            ? Color(red: 0.28, green: 0.17, blue: 0.50)
            : Color(red: 0.34, green: 0.23, blue: 0.61)
    }

    var selection: Color { text.opacity(increasedContrast ? 0.28 : dark ? 0.20 : 0.12) }

    var onTint: Color {
        guard useSystemAccent,
            let color = NSColor.controlAccentColor.usingColorSpace(.sRGB)
        else { return .white }
        let components = [color.redComponent, color.greenComponent, color.blueComponent].map {
            $0 <= 0.04045 ? $0 / 12.92 : pow(($0 + 0.055) / 1.055, 2.4)
        }
        let luminance = 0.2126 * components[0] + 0.7152 * components[1] + 0.0722 * components[2]
        return luminance > 0.18 ? .black : .white
    }
}

private struct BrandThemeKey: EnvironmentKey {
    static let defaultValue = BrandTheme()
}

extension EnvironmentValues {
    var brandTheme: BrandTheme {
        get { self[BrandThemeKey.self] }
        set { self[BrandThemeKey.self] = newValue }
    }
}

/// The same monochrome icon is used for the native menu bar and app wordmark.
struct BrandGlyph: View {
    var size: CGFloat = 16
    var body: some View {
        if let image = AppIdentity.menuIcon {
            Image(nsImage: image).renderingMode(.template).resizable().scaledToFit().frame(
                width: size, height: size)
        } else {
            Image(systemName: "folder").font(.system(size: size))
        }
    }
}
