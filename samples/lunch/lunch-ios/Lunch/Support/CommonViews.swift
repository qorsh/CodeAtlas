import SwiftUI

/// 목록이 비었거나 불러오지 못했을 때 가운데에 보여 주는 안내.
struct EmptyStateView: View {
    let systemImage: String
    let title: String
    var message: String?

    var body: some View {
        VStack(spacing: 8) {
            Image(systemName: systemImage)
                .font(.system(size: 40))
                .foregroundStyle(.secondary)
            Text(title)
                .font(.headline)
            if let message {
                Text(message)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
            }
        }
        .padding(32)
    }
}

extension View {
    // 문구가 들어오면 알림창으로 보여 주고, 닫으면 비운다.
    func errorAlert(_ message: Binding<String?>, title: String = "알림") -> some View {
        alert(title, isPresented: message.isPresent, presenting: message.wrappedValue) { _ in
            Button("확인", role: .cancel) {}
        } message: { text in
            Text(text)
        }
    }
}

extension Binding where Value == String? {
    // 값이 있으면 true. false 를 넣으면 값을 비운다.
    var isPresent: Binding<Bool> {
        Binding<Bool>(
            get: { wrappedValue != nil },
            set: { isPresented in
                if !isPresented {
                    wrappedValue = nil
                }
            }
        )
    }
}
