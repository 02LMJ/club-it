import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/utils/validators.dart';
import '../../core/widgets/app_button.dart';
import '../../core/widgets/app_card.dart';
import '../../core/widgets/app_text_field.dart';
import '../../core/widgets/error_banner.dart';
import 'auth_provider.dart';

/// 비밀번호를 잊었을 때 (로그인 화면 → 비밀번호를 잊으셨나요?)
/// 1) 관리자에게 문의해 임시 비밀번호를 받음
/// 2) 이 화면에서 이메일 + 임시 비밀번호 확인
/// 3) 맞으면 router가 '새 비밀번호 설정' 화면으로 보냄 (임시 비밀번호는 다시 묻지 않음)
/// 나중에 서버에 메일 인증 코드가 생기면 2)를 '메일로 받은 코드'로 바꾸면 됨
class ForgotPasswordScreen extends StatefulWidget {
  const ForgotPasswordScreen({super.key});

  @override
  State<ForgotPasswordScreen> createState() => _ForgotPasswordScreenState();
}

class _ForgotPasswordScreenState extends State<ForgotPasswordScreen> {
  final _formKey = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _temp = TextEditingController();
  bool _isLoading = false;
  String? _errorMessage;

  @override
  void dispose() {
    _email.dispose();
    _temp.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() => _errorMessage = null);
    if (!_formKey.currentState!.validate()) return;

    setState(() => _isLoading = true);
    try {
      await context.read<AuthProvider>().loginWithTempPassword(
            email: _email.text,
            tempPassword: _temp.text.trim(),
          );
      // 성공하면 router가 새 비밀번호 설정 화면으로 이동
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _errorMessage = e.statusCode == 401
          ? '이메일 또는 임시 비밀번호가 올바르지 않습니다.'
          : e.message); // 429 여러 번 틀림 등
    } catch (_) {
      if (mounted) {
        setState(() => _errorMessage = '확인하지 못했어요. 잠시 후 다시 시도해주세요.');
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('비밀번호 찾기')),
      body: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(AppSizes.pagePadding),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              AppCard(
                padding: const EdgeInsets.all(AppSizes.cardPadding),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(Icons.support_agent_rounded,
                        color: AppColors.accent),
                    const SizedBox(width: AppSizes.gapM),
                    Expanded(
                      child: Text(
                        '관리자에게 문의하면 본인 확인 후 임시 비밀번호를 발급해 드려요.\n'
                        '받은 임시 비밀번호를 아래에 입력하면 새 비밀번호를 정할 수 있어요.',
                        style: AppTextStyles.body,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: AppSizes.gapXL),
              AppTextField(
                controller: _email,
                label: '이메일',
                hintText: 'example@cbnu.ac.kr',
                keyboardType: TextInputType.emailAddress,
                textInputAction: TextInputAction.next,
                validator: Validators.email,
                enabled: !_isLoading,
              ),
              const SizedBox(height: AppSizes.gapL),
              AppTextField(
                controller: _temp,
                label: '임시 비밀번호',
                hintText: '관리자에게 받은 10자리',
                obscureText: true,
                textInputAction: TextInputAction.done,
                onSubmitted: (_) => _submit(),
                validator: (v) =>
                    (v ?? '').trim().isEmpty ? '임시 비밀번호를 입력해주세요.' : null,
                enabled: !_isLoading,
              ),
              const SizedBox(height: AppSizes.gapXL),
              if (_errorMessage != null) ...[
                ErrorBanner(message: _errorMessage!),
                const SizedBox(height: AppSizes.gapM),
              ],
              AppButton(
                label: '확인',
                isLoading: _isLoading,
                onPressed: _submit,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
