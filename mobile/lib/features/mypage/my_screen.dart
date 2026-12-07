import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../core/router/route_paths.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/widgets/app_card.dart';
import '../../core/widgets/confirm_dialog.dart';
import '../auth/auth_provider.dart';

/// S10 마이 탭
/// 내 정보 / (관리자) 관리자 메뉴 / 비밀번호 변경 / 로그아웃 / 회원 탈퇴(관리자 제외)
/// 가입한 동아리·가입 신청 현황은 [내 동아리] 탭으로 옮김
class MyScreen extends StatelessWidget {
  const MyScreen({super.key});

  Future<void> _logout(BuildContext context) async {
    final auth = context.read<AuthProvider>();
    final ok = await showConfirmDialog(
      context,
      title: '로그아웃',
      message: '로그아웃할까요?',
      confirmLabel: '로그아웃',
    );
    if (ok) await auth.logout();
  }

  @override
  Widget build(BuildContext context) {
    final user = context.watch<AuthProvider>().user;

    return Scaffold(
      appBar: AppBar(title: const Text('마이')),
      body: ListView(
        padding: const EdgeInsets.all(AppSizes.pagePadding),
        children: [
          // 내 정보
          AppCard(
            child: Row(
              children: [
                CircleAvatar(
                  radius: 26,
                  backgroundColor: AppColors.tagBackground,
                  child: Text(
                    (user?.name.isNotEmpty ?? false) ? user!.name[0] : '?',
                    style: AppTextStyles.title,
                  ),
                ),
                const SizedBox(width: AppSizes.gapL),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(user?.name ?? '-', style: AppTextStyles.subtitle),
                      const SizedBox(height: 2),
                      Text(user?.email ?? '',
                          style: AppTextStyles.bodySecondary),
                      if (user?.studentNo != null)
                        Text('학번 ${user!.studentNo}',
                            style: AppTextStyles.bodySecondary),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSizes.gapXL),

          // 관리자: 관리자 메뉴 카드
          if (user?.isAdmin ?? false) ...[
            const _AdminCard(),
            const SizedBox(height: AppSizes.gapXL),
          ],

          AppCard(
            padding: EdgeInsets.zero,
            child: Column(
              children: [
                ListTile(
                  leading: const Icon(Icons.lock_outline_rounded),
                  title: const Text('비밀번호 변경'),
                  onTap: () => context.push(RoutePaths.changePassword),
                ),
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.palette_outlined),
                  title: const Text('디자인 미리보기 (개발용)'),
                  onTap: () => context.push(RoutePaths.designPreview),
                ),
                const Divider(height: 1),
                ListTile(
                  leading: const Icon(Icons.logout),
                  title: const Text('로그아웃'),
                  onTap: () => _logout(context),
                ),
              ],
            ),
          ),
          // 관리자 계정은 탈퇴 불가 (서버 규칙)
          if (!(user?.isAdmin ?? false)) ...[
            const SizedBox(height: AppSizes.gapM),
            Center(
              child: TextButton(
                onPressed: () => context.push(RoutePaths.withdraw),
                style: TextButton.styleFrom(
                  foregroundColor: AppColors.textHint,
                ),
                child: const Text('회원 탈퇴'),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// 관리자 전용: 관리자 메뉴로 가는 카드
class _AdminCard extends StatelessWidget {
  const _AdminCard();

  @override
  Widget build(BuildContext context) {
    return AppCard(
      onTap: () => context.push(RoutePaths.admin),
      child: Row(
        children: [
          const CircleAvatar(
            radius: 26,
            backgroundColor: AppColors.tagBackground,
            child: Icon(
              Icons.admin_panel_settings_outlined,
              color: AppColors.textPrimary,
            ),
          ),
          const SizedBox(width: AppSizes.gapL),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('관리자 메뉴', style: AppTextStyles.subtitle),
                const SizedBox(height: 2),
                Text(
                  '사용자 검색 · 동아리 등록 권한 관리',
                  style: AppTextStyles.bodySecondary,
                ),
              ],
            ),
          ),
          const Icon(Icons.chevron_right_rounded, color: AppColors.textHint),
        ],
      ),
    );
  }
}
