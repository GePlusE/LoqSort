import SwiftUI

struct HealthView: View {
    let model: AppModel
    @State private var confirmOnline = false
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 24) {
                Label("Local processing", systemImage: "lock.shield").font(
                    .title2.weight(.semibold)
                )
                .gridProbe("health-title", area: "", edge: "=health<")
                Text(
                    "Checks the PDF reader, installed Ollama version, selected local model, private connection and local journal on this Mac without using the internet."
                )
                .foregroundStyle(.secondary).gridProbe("health-intro", area: "", edge: "=health<")
                if model.checks.isEmpty {
                    if model.busy {
                        ProgressView(model.status)
                    } else {
                        Button("Check This Mac") { model.health() }
                    }
                } else {
                    VStack(spacing: 0) {
                        ForEach(model.checks) { check in
                            HStack(alignment: .top, spacing: 12) {
                                Image(
                                    systemName: check.ok
                                        ? "checkmark.circle.fill" : "exclamationmark.triangle.fill"
                                )
                                .foregroundStyle(check.ok ? Color.green : .orange)
                                .accessibilityLabel(check.ok ? "Passed" : "Needs attention")
                                VStack(alignment: .leading, spacing: 4) {
                                    Text(check.name).font(.headline)
                                    Text(check.detail).foregroundStyle(.secondary)
                                }
                                Spacer()
                            }.padding(16)
                            if check.id != model.checks.last?.id { Divider().padding(.leading, 16) }
                        }
                    }.background(.quaternary.opacity(0.4), in: .rect(cornerRadius: 12))
                    Button("Check Again") { model.health() }.disabled(model.busy)
                }
                Divider()
                VStack(alignment: .leading, spacing: 8) {
                    Text("Ollama updates (optional)").font(.headline)
                    Text(
                        "Only this explicit check connects to Ollama’s official release page on GitHub. No documents, folder names, model names or installed version are sent. No model or installer is downloaded and nothing is updated."
                    )
                    .foregroundStyle(.secondary)
                    if let comparison = model.ollamaVersionComparison {
                        LabeledContent("Installed version", value: comparison.installed)
                        LabeledContent("Latest stable release", value: comparison.latest)
                        Text(comparison.message).foregroundStyle(.secondary)
                    }
                    Button("Check for Ollama Updates…") { confirmOnline = true }.disabled(
                        model.busy)
                }
            }.padding(24).frame(maxWidth: .infinity, alignment: .leading)
        }.onAppear { if model.checks.isEmpty && !model.busy { model.health() } }
            .alert("Check the latest Ollama release online?", isPresented: $confirmOnline) {
                Button("Check Online") { model.checkOllamaUpdates() }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text(
                    "A single version lookup will connect to api.github.com. GitHub receives ordinary connection information such as your IP address. No document information is sent and no update is installed."
                )
            }
    }
}
