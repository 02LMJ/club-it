import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/utils/validators.dart';
import '../../core/widgets/app_button.dart';
import '../../core/widgets/app_text_field.dart';
import '../../core/widgets/error_banner.dart';
import 'auth_provider.dart';
import 'privacy_notice.dart';

/// S02 회원가입 (이름·학번·이메일·인증 코드·비밀번호 — 서버 DB 기준)
/// 1) 학교 메일을 적고 '인증 코드 받기' → 2) 메일로 온 6자리 입력 → 3) 개인정보 동의 후 가입
/// 가입에 성공하면 바로 로그인되고, router가 홈으로 이동시킨다.
class SignupScreen extends StatefulWidget {
  const SignupScreen({super.key});

  @override
  State<SignupScreen> createState() => _SignupScreenState();
}

class _SignupScreenState extends State<SignupScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameController = TextEditingController();
  final _studentNoController = TextEditingController();
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  final _confirmController = TextEditingController();
  final _codeController = TextEditingController();

  bool _isLoading = false;
  bool _agreed = false;
  bool _sendingCode = false;
  bool _codeSent = false;
  String? _codeInfo; // 코드 보낸 뒤 안내 문구

  /// 코드를 다시 받을 수 있을 때까지 남은 초 (서버도 60초 제한)
  int _resendWait = 0;
  Timer? _resendTimer;
  String? _errorMessage;
  AutovalidateMode _autovalidate = AutovalidateMode.disabled;

  @override
  void dispose() {
    _nameController.dispose();
    _studentNoController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    _confirmController.dispose();
    _codeController.dispose();
    _resendTimer?.cancel();
    super.dispose();
  }

  void _startResendTimer(int seconds) {
    _resendTimer?.cancel();
    setState(() => _resendWait = seconds);
    _resendTimer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) {
        t.cancel();
        return;
      }
      setState(() => _resendWait = _resendWait > 0 ? _resendWait - 1 : 0);
      if (_resendWait == 0) t.cancel();
    });
  }

  Future<void> _sendCode() async {
    FocusScope.of(context).unfocus();
    final emailError = Validators.email(_emailController.text);
    if (emailError != null) {
      setState(() => _errorMessage = emailError);
      return;
    }
    setState(() {
      _sendingCode = true;
      _errorMessage = null;
    });
    try {
      await context
          .read<AuthProvider>()
          .requestSignupCode(_emailController.text);
      if (!mounted) return;
      setState(() {
        _codeSent = true;
        _codeInfo = '${_emailController.text.trim()}(으)로 인증 코드를 보냈어요. '
            '메일이 안 보이면 스팸함도 확인해 주세요.';
      });
      _startResendTimer(60);
    } on ApiException catch (e) {
      if (mounted) setState(() => _errorMessage = e.message);
    } catch (_) {
      if (mounted) setState(() => _errorMessage = '인증 코드를 보내지 못했어요.');
    } finally {
      if (mounted) setState(() => _sendingCode = false);
    }
  }

  static String? _validateCode(String? value) {
    final v = value?.trim() ?? '';
    if (v.isEmpty) return '메일로 받은 인증 코드를 입력해 주세요.';
    if (!RegExp(r'^\d{6}$').hasMatch(v)) return '인증 코드는 숫자 6자리예요.';
    return null;
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    setState(() => _autovalidate = AutovalidateMode.onUserInteraction);
    if (!_formKey.currentState!.validate()) return;
    if (!_agreed) {
      setState(() => _errorMessage = '개인정보 수집·이용에 동의해야 가입할 수 있어요.');
      return;
    }

    // 화면이 바뀐 뒤에도 알림을 띄울 수 있도록 미리 가져둠
    final messenger = ScaffoldMessenger.of(context);
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });
    try {
      await context.read<AuthProvider>().signup(
            name: _nameController.text,
            studentNo: _studentNoController.text,
            email: _emailController.text,
            password: _passwordController.text,
            code: _codeController.text,
          );
      messenger.showSnackBar(
        const SnackBar(content: Text('회원가입이 완료됐어요.')),
      );
    } on ApiException catch (e) {
      if (mounted) setState(() => _errorMessage = e.message);
    } catch (_) {
      if (mounted) setState(() => _errorMessage = '알 수 없는 오류가 발생했어요.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('회원가입')),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: Form(
                key: _formKey,
                autovalidateMode: _autovalidate,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    AppTextField(
                      controller: _nameController,
                      label: '이름',
                      hintText: '홍길동',
                      textInputAction: TextInputAction.next,
                      validator: Validators.name,
                      enabled: !_isLoading,
                    ),
                    const SizedBox(height: AppSizes.gapL),
                    AppTextField(
                      controller: _studentNoController,
                      label: '학번',
                      hintText: '숫자 10자리 (예: 2024040001)',
                      keyboardType: TextInputType.number,
                      textInputAction: TextInputAction.next,
                      validator: Validators.studentNo,
                      enabled: !_isLoading,
                    ),
                    const SizedBox(height: AppSizes.gapL),
                    AppTextField(
                      controller: _emailController,
                      label: '이메일',
                      hintText: 'example@cbnu.ac.kr',
                      keyboardType: TextInputType.emailAddress,
                      textInputAction: TextInputAction.next,
                      validator: Validators.email,
                      enabled: !_isLoading && !_sendingCode,
                    ),
                    const SizedBox(height: AppSizes.gapS),
                    AppButton(
                      label: _resendWait > 0
                          ? '인증 코드 다시 받기 ($_resendWait초)'
                          : (_codeSent ? '인증 코드 다시 받기' : '인증 코드 받기'),
                      variant: AppButtonVariant.outlined,
                      isLoading: _sendingCode,
                      onPressed:
                          _isLoading || _resendWait > 0 ? null : _sendCode,
                    ),
                    if (_codeInfo != null) ...[
                      const SizedBox(height: AppSizes.gapS),
                      Text(_codeInfo!, style: AppTextStyles.caption),
                    ],
                    const SizedBox(height: AppSizes.gapL),
                    AppTextField(
                      controller: _codeController,
                      label: '인증 코드',
                      hintText: '메일로 받은 숫자 6자리',
                      keyboardType: TextInputType.number,
                      textInputAction: TextInputAction.next,
                      maxLength: 6,
                      validator: _validateCode,
                      enabled: !_isLoading,
                    ),
                    const SizedBox(height: AppSizes.gapL),
                    AppTextField(
                      controller: _passwordController,
                      label: '비밀번호',
                      hintText: '8자 이상',
                      obscureText: true,
                      textInputAction: TextInputAction.next,
                      validator: Validators.newPassword,
                      enabled: !_isLoading,
                    ),
                    const SizedBox(height: AppSizes.gapL),
                    AppTextField(
                      controller: _confirmController,
                      label: '비밀번호 확인',
                      hintText: '비밀번호를 한 번 더 입력',
                      obscureText: true,
                      textInputAction: TextInputAction.done,
                      onSubmitted: (_) => _submit(),
                      validator: Validators.confirmPassword(
                        () => _passwordController.text,
                      ),
                      enabled: !_isLoading,
                    ),
                    const SizedBox(height: AppSizes.gapL),
                    _ConsentRow(
                      value: _agreed,
                      enabled: !_isLoading,
                      onChanged: (v) => setState(() => _agreed = v),
                    ),
                    const SizedBox(height: AppSizes.gapL),
                    if (_errorMessage != null) ...[
                      ErrorBanner(message: _errorMessage!),
                      const SizedBox(height: AppSizes.gapM),
                    ],
                    AppButton(
                      label: '가입하기',
                      isLoading: _isLoading,
                      onPressed: _submit,
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}


/// [필수] 개인정보 수집·이용 동의 체크 + 내용 보기
class _ConsentRow extends StatelessWidget {
  const _ConsentRow({
    required this.value,
    required this.enabled,
    required this.onChanged,
  });

  final bool value;
  final bool enabled;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Checkbox(
          value: value,
          onChanged: enabled ? (v) => onChanged(v ?? false) : null,
          activeColor: AppColors.primary,
        ),
        Expanded(
          child: GestureDetector(
            onTap: enabled ? () => onChanged(!value) : null,
            child: Text(
              '[필수] 개인정보 수집·이용에 동의해요',
              style: AppTextStyles.body,
            ),
          ),
        ),
        TextButton(
          onPressed: () => showPrivacyNotice(context),
          child: const Text('내용 보기'),
        ),
      ],
    );
  }
}
