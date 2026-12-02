import SwiftUI

/// 사번과 PIN 으로 로그인하는 화면.
struct LoginView: View {
    @EnvironmentObject private var sessionStore: SessionStore
    @StateObject private var viewModel: LoginViewModel
    @FocusState private var focusedField: Field?

    private enum Field {
        case employeeNo, pin
    }

    init(dependencies: AppDependencies) {
        _viewModel = StateObject(wrappedValue: LoginViewModel(sessionStore: dependencies.sessionStore))
    }

    var body: some View {
        VStack(spacing: 24) {
            Spacer()
            header
            if let notice = sessionStore.notice {
                Text(notice)
                    .font(.footnote)
                    .foregroundStyle(.orange)
                    .multilineTextAlignment(.center)
            }
            fields
            submitButton
            Spacer()
            Text("버전 \(AppConfig.appVersion)")
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding(24)
        .frame(maxWidth: 420)
        .onAppear { focusedField = .employeeNo }
    }

    private var header: some View {
        VStack(spacing: 8) {
            Image(systemName: "fork.knife.circle.fill")
                .font(.system(size: 64))
                .foregroundStyle(.tint)
            Text("런치")
                .font(.largeTitle.bold())
            Text("사내 점심 사전주문")
                .foregroundStyle(.secondary)
        }
    }

    private var fields: some View {
        VStack(alignment: .leading, spacing: 12) {
            TextField("사번 (예: E1001)", text: $viewModel.employeeNo)
                .textFieldStyle(.roundedBorder)
                .autocorrectionDisabled()
                #if os(iOS)
                .textInputAutocapitalization(.characters)
                #endif
                .focused($focusedField, equals: .employeeNo)
                .submitLabel(.next)
                .onSubmit { focusedField = .pin }

            SecureField("PIN", text: $viewModel.pin)
                .textFieldStyle(.roundedBorder)
                #if os(iOS)
                .keyboardType(.numberPad)
                #endif
                .focused($focusedField, equals: .pin)
                .submitLabel(.go)
                .onSubmit(submit)

            if let message = viewModel.errorMessage {
                Text(message)
                    .font(.footnote)
                    .foregroundStyle(.red)
            }
        }
    }

    private var submitButton: some View {
        Button(action: submit) {
            HStack {
                if viewModel.isSubmitting {
                    ProgressView()
                }
                Text("로그인")
            }
            .frame(maxWidth: .infinity)
        }
        .buttonStyle(.borderedProminent)
        .controlSize(.large)
        .disabled(!viewModel.canSubmit)
    }

    private func submit() {
        Task { await viewModel.submit() }
    }
}
