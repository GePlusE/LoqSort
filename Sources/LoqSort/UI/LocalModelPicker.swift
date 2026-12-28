import SwiftUI

/// The user may select a suggested/installed local GGUF tag or enter any compatible tag.
struct LocalModelPicker: View {
    @Environment(\.brandTheme) private var theme
    let options: LocalModelOptions?
    @Binding var modelName: String
    var showSuggestions = false
    @State private var custom = false
    private let customTag = "__custom_model__"

    private var selected: LocalModelChoice? {
        options?.choices.first { $0.tag == modelName }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let options {
                HStack {
                    Label(
                        options.memoryGB > 0
                            ? "\(options.memoryGB) GB unified memory" : "Memory unavailable",
                        systemImage: "memorychip")
                    Spacer()
                    Label(
                        options.freeGB.map { "\($0) GB free" } ?? "Storage unavailable",
                        systemImage: "internaldrive")
                }
                .font(.caption).foregroundStyle(.secondary)
                if showSuggestions {
                    if !custom && selected != nil {
                        VStack(spacing: 0) {
                            ForEach(Array(options.choices.prefix(3))) { choice in
                                Button {
                                    custom = false
                                    modelName = choice.tag
                                } label: {
                                    HStack(spacing: 8) {
                                        Image(
                                            systemName: !custom && modelName == choice.tag
                                                ? "largecircle.fill.circle" : "circle"
                                        )
                                        .foregroundStyle(
                                            !custom && modelName == choice.tag
                                                ? theme.tint : Color.secondary)
                                        Text(choice.title).font(.callout.weight(.medium))
                                        if choice.tag == options.recommended {
                                            Text("Suggested").font(.caption).foregroundStyle(
                                                theme.text)
                                        }
                                        Spacer(minLength: 4)
                                        if choice.installed {
                                            Text("Installed").font(.caption).foregroundStyle(.green)
                                        } else if let size = choice.sizeGB {
                                            Text(
                                                "~\(size.formatted(.number.precision(.fractionLength(0...1)))) GB"
                                            )
                                            .font(.caption).foregroundStyle(.secondary)
                                        }
                                    }
                                    .padding(.horizontal, 12).padding(.vertical, 8)
                                    .contentShape(Rectangle())
                                }
                                .buttonStyle(.plain)
                                .accessibilityLabel(
                                    choiceLabel(choice, recommended: options.recommended)
                                )
                                .accessibilityAddTraits(
                                    !custom && modelName == choice.tag ? .isSelected : [])
                                if choice.tag != options.choices.prefix(3).last?.tag {
                                    Divider().padding(.leading, 32)
                                }
                            }
                        }
                        .background(.quaternary.opacity(0.35), in: .rect(cornerRadius: 8))
                    }
                    HStack {
                        Menu("More Models…") {
                            ForEach(options.choices) { choice in
                                Button(choiceLabel(choice, recommended: options.recommended)) {
                                    custom = false
                                    modelName = choice.tag
                                }
                            }
                            Divider()
                            Button("Enter Another Local GGUF Tag…") {
                                custom = true
                                modelName = ""
                            }
                        }
                        if let selected, !options.choices.prefix(3).contains(selected), !custom {
                            Text(selected.title).font(.caption).foregroundStyle(.secondary)
                                .lineLimit(1)
                        }
                        Spacer(minLength: 0)
                    }
                } else {
                    Picker(
                        "Local model",
                        selection: Binding(
                            get: {
                                custom || selected == nil ? customTag : modelName
                            },
                            set: { choice in
                                custom = choice == customTag
                                if !custom { modelName = choice } else { modelName = "" }
                            })
                    ) {
                        ForEach(options.choices) { choice in
                            Text(choiceLabel(choice, recommended: options.recommended)).tag(
                                choice.tag)
                        }
                        Text("Choose another local GGUF model…").tag(customTag)
                    }
                    .labelsHidden()
                    .accessibilityLabel("Choose local model")
                    .pickerStyle(.menu)
                }
                if custom || selected == nil {
                    TextField("Ollama model name and tag", text: $modelName)
                        .textFieldStyle(.roundedBorder)
                        .accessibilityLabel("Custom local GGUF model name and tag")
                }
                if let selected {
                    Text(
                        selected.fits == false
                            ? "This installed model may be too large for this Mac. Choose a smaller one if it fails."
                            : selected.fits == nil
                                ? "Installed local model; hardware fit has not been estimated."
                                : selected.tag == options.recommended
                                    ? "Suggested for this Mac, with room for macOS. Model quality still needs a dry run."
                                    : "Smaller or alternative model; test its filing quality in a dry run."
                    )
                    .font(.caption).foregroundStyle(
                        selected.fits == false ? Color.orange : Color.secondary
                    )
                    .fixedSize(horizontal: false, vertical: true)
                } else {
                    Text(
                        options.recommended == nil
                            ? "No suitable download was found for the detected memory and storage. You can enter an existing compatible GGUF model."
                            : "Enter any compatible local Ollama tag. Cloud and non-GGUF models are blocked."
                    )
                    .font(.caption).foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                }
            } else {
                TextField("Local model name and tag", text: $modelName)
                    .textFieldStyle(.roundedBorder)
                    .accessibilityLabel("Local model name and tag")
                Text("Check this Mac to see model suggestions and installed models.")
                    .font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private func choiceLabel(_ choice: LocalModelChoice, recommended: String?) -> String {
        var parts = [choice.title]
        if let size = choice.sizeGB {
            parts.append("~\(size.formatted(.number.precision(.fractionLength(0...1)))) GB")
        }
        if choice.tag == recommended { parts.append("Suggested") }
        if choice.installed { parts.append("Installed") }
        if choice.fits == false { parts.append("May be too large") }
        return parts.joined(separator: " · ")
    }
}
