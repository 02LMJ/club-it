import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/widgets/app_button.dart';
import '../../core/widgets/app_card.dart';
import '../../core/widgets/app_text_field.dart';
import '../../core/widgets/confirm_dialog.dart';
import '../auth/auth_provider.dart';

/// 회원 탈퇴 (마이 → 회원 탈퇴)
/// 지워지는 것·남는 것 안내 → 비밀번호 확인 → 탈퇴 → 로그아웃되어 시작 화면으로
/// - 비밀번호가 틀리면 입력칸에 안내 (로그아웃되지 않음)
/// - 회장인 동아리가 있으면 서버 안내 문구를 그대로 보여줌
class WithdrawScreen extends StatefulWidget {
  const WithdrawScreen({super.key});

  @override
  State<WithdrawScreen> createState() => _WithdrawScreenState();
}

class _WithdrawScreenState extends State<WithdrawScreen> {
  final _formKey = GlobalKey<FormState>();
  final _password = TextEditingController();
  bool _agreed = false;
  bool _isLoading = false;
  String? _passwordError;
  String? _errorMessage;

  @override
  void dispose() {
    _password.dispose();
    super.dispose();
  }

  Future<void> _withdraw() async {
    setState(() {
      _passwordError = null;
      _errorMessage = null;
    });
    if (!_formKey.currentState!.validate()) return;

    final ok = await showConfirmDialog(
      context,
      title: '회원 탈퇴',
      message: '정말 탈퇴할까요?\n탈퇴하면 되돌릴 수 없어요.',
      confirmLabel: '탈퇴',
      destructive: true,
    );
    if (!ok || !mounted) return;

    final auth = context.read<AuthProvider>();
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _isLoading = true);
    try {
      await auth.deleteAccount(_password.text);
      // 로그아웃되면 router가 시작 화면으로 보냄
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(const SnackBar(
            content: Text('탈퇴가 완료되었어요. 그동안 이용해 주셔서 감사합니다.')));
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        if (e.statusCode == 401) {
          _passwordError = '비밀번호가 올바르지 않습니다.';
        } else {
          _errorMessage = e.message; // 회장인 동아리가 있음 등
        }
      });
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('회원 탈퇴')),
      body: Form(
        key: _formKey,
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(AppSizes.pagePadding),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
            Text('탈퇴하기 전에 확인해 주세요', style: AppTextStyles.title),
            const SizedBox(height: AppSizes.gapL),
            const _InfoCard(
              icon: Icons.delete_outline_rounded,
              title: '삭제되는 정보',
              lines: [
                '이름, 이메일, 비밀번호',
                '가입한 동아리와 가입 신청 내역',
                '즐겨찾기, 알림',
              ],
            ),
            const SizedBox(height: AppSizes.gapM),
            const _InfoCard(
              icon: Icons.chat_bubble_outline_rounded,
              title: '남는 정보',
              lines: [
                '작성한 게시물과 댓글은 "(탈퇴한 사용자)"로 남아요.',
                '지우고 싶은 글이 있으면 탈퇴 전에 직접 삭제해 주세요.',
              ],
            ),
            const SizedBox(height: AppSizes.gapM),
            const _InfoCard(
              icon: Icons.groups_outlined,
              title: '동아리 회장이라면',
              lines: [
                '회장인 동아리가 있으면 탈퇴할 수 없어요.',
                '동아리 부원 목록에서 다른 부원에게 회장을 위임한 뒤 탈퇴해 주세요.',
              ],
            ),
            const SizedBox(height: AppSizes.gapXL),
            AppTextField(
              controller: _password,
              label: '비밀번호 확인',
              hintText: '현재 비밀번호',
              obscureText: true,
              errorText: _passwordError,
              validator: (v) =>
                  (v ?? '').isEmpty ? '비밀번호를 입력해주세요.' : null,
            ),
            const SizedBox(height: AppSizes.gapS),
            CheckboxListTile(
              value: _agreed,
              onChanged: (v) => setState(() => _agreed = v ?? false),
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              activeColor: AppColors.primary,
              title: Text('위 내용을 확인했으며 탈퇴에 동의합니다.',
                  style: AppTextStyles.body),
            ),
            if (_errorMessage != null) ...[
              const SizedBox(height: AppSizes.gapS),
              Text(_errorMessage!,
                  style:
                      AppTextStyles.caption.copyWith(color: AppColors.error)),
            ],
            const SizedBox(height: AppSizes.gapL),
            AppButton(
              label: '탈퇴하기',
              isLoading: _isLoading,
              onPressed: _agreed ? _withdraw : null,
            ),
          ],
          ),
        ),
      ),
    );
  }
}

class _InfoCard extends StatelessWidget {
  const _InfoCard({
    required this.icon,
    required this.title,
    required this.lines,
  });

  final IconData icon;
  final String title;
  final List<String> lines;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      padding: const EdgeInsets.all(AppSizes.cardPadding),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: AppColors.textSecondary),
          const SizedBox(width: AppSizes.gapM),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: AppTextStyles.label),
                const SizedBox(height: 4),
                for (final line in lines)
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Text('· $line', style: AppTextStyles.bodySecondary),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
