import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/router/route_paths.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/utils/validators.dart';
import '../../core/widgets/app_button.dart';
import '../../core/widgets/app_card.dart';
import '../../core/widgets/app_text_field.dart';
import '../auth/auth_provider.dart';

/// 비밀번호 변경 (PATCH /auth/me/password)
/// - 마이 → 비밀번호 변경: 바꾸면 안내 후 이전 화면으로
/// - 관리자가 임시 비밀번호를 발급한 계정: 로그인 직후 이 화면으로 강제 이동 (router)
///   뒤로 가기 대신 [로그아웃]만 있고, 바꾸면 로그아웃되어 로그인 화면으로 (새 비밀번호로 직접 로그인)
///   '비밀번호를 잊으셨나요?'에서 임시 비밀번호를 이미 확인했으면 새 비밀번호만 입력
class ChangePasswordScreen extends StatefulWidget {
  const ChangePasswordScreen({super.key});

  @override
  State<ChangePasswordScreen> createState() => _ChangePasswordScreenState();
}

class _ChangePasswordScreenState extends State<ChangePasswordScreen> {
  final _formKey = GlobalKey<FormState>();
  final _current = TextEditingController();
  final _next = TextEditingController();
  final _confirm = TextEditingController();
  bool _isLoading = false;
  String? _currentError;
  String? _nextError;
  String? _errorMessage;

  @override
  void dispose() {
    _current.dispose();
    _next.dispose();
    _confirm.dispose();
    super.dispose();
  }

  String? _validateNext(String? value) {
    final base = Validators.newPassword(value);
    if (base != null) return base;
    final current = context.read<AuthProvider>().tempPassword ?? _current.text;
    if (value == current) return '현재 비밀번호와 다른 비밀번호를 입력해주세요.';
    return null;
  }

  Future<void> _submit() async {
    setState(() {
      _currentError = null;
      _nextError = null;
      _errorMessage = null;
    });
    if (!_formKey.currentState!.validate()) return;

    final auth = context.read<AuthProvider>();
    final forced = auth.mustChangePassword;
    final current = auth.tempPassword ?? _current.text;
    final messenger = ScaffoldMessenger.of(context);
    final router = GoRouter.of(context);
    setState(() => _isLoading = true);
    try {
      await auth.changePassword(
        currentPassword: current,
        newPassword: _next.text,
      );
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
            content: Text(forced
                ? '비밀번호를 변경했어요. 새 비밀번호로 로그인해 주세요.'
                : '비밀번호를 변경했어요.')));
      // 임시 비밀번호였으면(이미 로그아웃됨) 로그인 화면으로, 마이에서 들어왔으면 이전 화면으로
      if (forced) {
        router.go(RoutePaths.login);
      } else if (router.canPop()) {
        router.pop();
      } else {
        router.go(RoutePaths.my);
      }
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        switch (e.statusCode) {
          case 401:
            _currentError = '현재 비밀번호가 올바르지 않습니다.';
          case 400 || 422:
            _nextError = e.message;
          default:
            _errorMessage = e.message; // 429 여러 번 틀림 등
        }
      });
    } catch (_) {
      if (mounted) {
        setState(() => _errorMessage = '비밀번호를 바꾸지 못했어요. 잠시 후 다시 시도해주세요.');
      }
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final forced = auth.mustChangePassword;
    // '비밀번호를 잊으셨나요?'에서 임시 비밀번호를 이미 확인함 → 다시 묻지 않음
    final verified = forced && auth.tempPassword != null;

    return Scaffold(
      appBar: AppBar(
        title: Text(forced ? '새 비밀번호 설정' : '비밀번호 변경'),
        automaticallyImplyLeading: !forced,
        actions: [
          if (forced)
            TextButton(
              onPressed: () => context.read<AuthProvider>().logout(),
              child: const Text('로그아웃'),
            ),
        ],
      ),
      body: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(AppSizes.pagePadding),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (forced) ...[
                AppCard(
                  padding: const EdgeInsets.all(AppSizes.cardPadding),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Icon(Icons.lock_reset_rounded,
                          color: AppColors.accent),
                      const SizedBox(width: AppSizes.gapM),
                      Expanded(
                        child: Text(
                          verified
                              ? '임시 비밀번호가 확인됐어요.\n'
                                  '앞으로 사용할 새 비밀번호를 정해 주세요.'
                              : '관리자가 발급한 임시 비밀번호로 로그인했어요.\n'
                                  '계속 이용하려면 새 비밀번호로 바꿔 주세요.',
                          style: AppTextStyles.body,
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: AppSizes.gapXL),
              ],
              if (!verified) ...[
                AppTextField(
                  controller: _current,
                  label: forced ? '임시 비밀번호' : '현재 비밀번호',
                  hintText: forced ? '관리자에게 받은 임시 비밀번호' : '현재 비밀번호',
                  obscureText: true,
                  textInputAction: TextInputAction.next,
                  errorText: _currentError,
                  validator: Validators.loginPassword,
                  enabled: !_isLoading,
                ),
                const SizedBox(height: AppSizes.gapL),
              ],
              AppTextField(
                controller: _next,
                label: '새 비밀번호',
                hintText: '8자 이상',
                obscureText: true,
                textInputAction: TextInputAction.next,
                errorText: _nextError,
                validator: _validateNext,
                enabled: !_isLoading,
              ),
              const SizedBox(height: AppSizes.gapL),
              AppTextField(
                controller: _confirm,
                label: '새 비밀번호 확인',
                hintText: '새 비밀번호를 한 번 더 입력',
                obscureText: true,
                textInputAction: TextInputAction.done,
                onSubmitted: (_) => _submit(),
                validator: Validators.confirmPassword(() => _next.text),
                enabled: !_isLoading,
              ),
              if (_errorMessage != null) ...[
                const SizedBox(height: AppSizes.gapM),
                Text(
                  _errorMessage!,
                  style: AppTextStyles.caption.copyWith(color: AppColors.error),
                ),
              ],
              const SizedBox(height: AppSizes.gapXL),
              AppButton(
                label: forced ? '새 비밀번호 저장' : '비밀번호 변경',
                isLoading: _isLoading,
                onPressed: _submit,
              ),
              if (!forced) ...[
                const SizedBox(height: AppSizes.gapM),
                Center(
                  child: Text(
                    '현재 비밀번호가 기억나지 않으면 로그아웃 후\n'
                    '로그인 화면의 "비밀번호를 잊으셨나요?"를 눌러 주세요.',
                    textAlign: TextAlign.center,
                    style: AppTextStyles.caption
                        .copyWith(color: AppColors.textHint),
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
